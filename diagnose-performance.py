"""Inspect a binary, or opt in to a local Servo profiling session."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent
CATEGORIES = ("ScriptEvaluate", "Layout", "Painting", "Compositing")


def summarize_trace(path):
    """Use recorded spans only; overlapping spans must never be added together."""
    phases = {name: {"events": 0, "max_ms": None, "events_at_least_50_ms": 0}
              for name in CATEGORIES}
    if not path.exists():
        return phases
    with path.open(encoding="utf-8") as source:
        for line in source:
            if not line.startswith('{"category":'):
                continue
            event = json.loads(line.strip().rstrip(","))
            phase = phases.get(event["category"])
            if phase is None:
                continue
            duration = (event["endTime"] - event["startTime"]) / 1_000_000
            phase["events"] += 1
            phase["max_ms"] = max(phase["max_ms"] or 0, duration)
            phase["events_at_least_50_ms"] += duration >= 50
    return phases


def inspect(binary):
    data = binary.read_bytes()
    modes = [mode for mode, marker in (
        ("Debug", b"FireCraft build: Debug (debug_assertions=true)"),
        ("Release", b"FireCraft build: Release (debug_assertions=false)"),
    ) if marker in data]
    return {"binary": str(binary), "sha256": hashlib.sha256(data).hexdigest(),
            "build_mode": modes[0] if len(modes) == 1 else "unknown (unmarked binary)",
            "renderer": "unknown until a rendering context is created"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=ROOT / "servo/target/release/servoshell.exe")
    parser.add_argument("--record", action="store_true", help="Launch browser; reproduce stall and close normally")
    parser.add_argument("--url", default="about:blank")
    args = parser.parse_args()
    binary = args.binary.resolve()
    report = inspect(binary)
    if not args.record:
        (ROOT / "build-logs").mkdir(exist_ok=True)
        (ROOT / "build-logs/performance-inspection.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 0
    if report["build_mode"].startswith("unknown"):
        parser.error("Build the instrumented browser first; old binaries lack the new profiling categories.")
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = ROOT / "build-logs" / ("performance-" + stamp)
    output.mkdir(parents=True)
    report["notes"] = [
        "Reproduce the actual freeze and close the browser normally to flush TSV and HTML.",
        "ScriptEvaluate includes synchronous layout and nested calls; timings are not additive.",
        "Compositing is inclusive CPU frame orchestration, including Painting; not GPU timing.",
        "No software signature does not prove hardware acceleration; inspect the full renderer string.",
        "Trace files can contain visited URLs; keep them local.",
    ]
    command = [str(binary), "--profile", str(output / "timings.tsv"),
               "--profiler-trace-path", str(output / "timeline.html"), args.url]
    report["command"] = command
    print(f"Recording to {output}. Reproduce the freeze, then close this browser normally.", flush=True)
    with (output / "runtime.log").open("w", encoding="utf-8") as log:
        result = subprocess.run(command, cwd=binary.parent, stdout=log, stderr=subprocess.STDOUT)
    report["exit_code"] = result.returncode
    lines = (output / "runtime.log").read_text(encoding="utf-8", errors="replace").splitlines()
    report["renderer_evidence"] = [line for line in lines if "FireCraft renderer:" in line]
    tsv = output / "timings.tsv"
    text = tsv.read_text(encoding="utf-8") if tsv.exists() else ""
    report["categories_recorded"] = {name: any(line.startswith(name + "\t") for line in text.splitlines())
                                     for name in CATEGORIES}
    report["phase_spans"] = summarize_trace(output / "timeline.html")
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
