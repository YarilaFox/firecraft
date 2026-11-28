"""Package the existing release executable without invoking Cargo or changing Servo config."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "servo"


def main():
    if "--copy-dlls" in sys.argv:
        sys.path[:0] = [str(SOURCE), str(SOURCE / "python")]
        import mach_bootstrap
        sys.path[:0] = [str(SOURCE / p) for p in mach_bootstrap.SEARCH_PATHS]
        from mach.registrar import Registrar
        for name, category in mach_bootstrap.CATEGORIES.items():
            Registrar.register_category(name, category["short"], category["long"], category["priority"])
        from servo.build_commands import copy_windows_dlls_to_build_directory
        from servo.platform.build_target import BuildTarget
        return 0 if copy_windows_dlls_to_build_directory(
            sys.argv[2], BuildTarget("x86_64-pc-windows-msvc"),
            sys.argv[4] == "true", destination=sys.argv[3]
        ) else 1

    binary = SOURCE / "target/release/servoshell.exe"
    if not binary.is_file():
        raise RuntimeError("No compiled EXE to package. Run npm run build first.")
    # Read the features actually compiled, rather than changing build settings.
    fingerprints = list((binary.parent / ".fingerprint").glob("servoshell-*/bin-servoshell.json"))
    if not fingerprints:
        raise RuntimeError("Missing executable build fingerprint.")
    fingerprint = max(fingerprints, key=lambda p: p.stat().st_mtime_ns)
    media = 'media-gstreamer' in json.loads(fingerprint.read_text())['features']
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = ROOT / "dist" / ("FireCraft-" + stamp)
    output.mkdir(parents=True)
    # Preserve the EXE before any packaging work, even if DLL collection fails.
    saved = output / binary.name
    shutil.copy2(binary, saved)
    assert hashlib.sha256(saved.read_bytes()).hexdigest() == digest
    environment = os.environ.copy()
    environment["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run([
        str(SOURCE / ".venv/Scripts/python.exe"), str(Path(__file__).resolve()),
        "--copy-dlls", str(binary), str(output), str(media).lower()
    ], cwd=SOURCE, env=environment)
    if result.returncode:
        print(f"Packaging failed; preserved EXE: {saved}")
        return result.returncode
    shutil.copytree(SOURCE / "resources", output / "resources")
    for name in ("LICENSE", "LICENSE_WHATWG_SPECS"):
        shutil.copy2(SOURCE / name, output / name)
    if media:
        shutil.copytree(SOURCE / 'target/dependencies/gstreamer/1.0/msvc_x86_64/share/licenses',
                        output / 'gstreamer-licenses')
    manifest = {
        "executable_sha256": digest, "media_enabled": media,
        "compiled": False, "source_executable": str(binary),
        "files": {str(p.relative_to(output)): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in output.rglob("*") if p.is_file()},
    }
    (output / "package.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Packaged without compilation: {saved}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
