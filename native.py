"""Build/run our source fork of Servo's native Rust shell. No alternate engine."""
import argparse
import datetime
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "servo"
REVISION = "f6c9dcd1348867c9f6333ee14013c2ceb4124c2d"


def release_build_executable(binary):
    """Release only this checkout's running preview before Cargo replaces it."""
    script = r'''
$ErrorActionPreference = 'Stop'
$target = $env:FIRECRAFT_BUILD_EXECUTABLE
Get-Process servoshell -ErrorAction SilentlyContinue | ForEach-Object {
    if ($_.Path -and [string]::Equals($_.Path, $target, [StringComparison]::OrdinalIgnoreCase)) {
        Write-Output "Closing build preview PID $($_.Id) to release $target"
        $null = $_.CloseMainWindow()
        if (-not $_.WaitForExit(5000)) {
            $_.Kill()
            if (-not $_.WaitForExit(5000)) { throw 'Build preview did not exit.' }
        }
    }
}
exit 0
'''
    environment = os.environ.copy()
    environment['FIRECRAFT_BUILD_EXECUTABLE'] = str(binary.resolve())
    subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', script],
                   env=environment, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["build", "run"])
    parser.add_argument("url", nargs="?", default="servo:newtab")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("This project targets native Windows desktop.")
    binary = SOURCE / "target/release/servoshell.exe"
    if args.command == "run" and not binary.is_file():
        parser.error("The custom browser executable is missing. Run npm run build after installing the Windows prerequisites in README.md.")
    if not (SOURCE / "ports/servoshell/Cargo.toml").is_file():
        parser.error("Servo source checkout missing; see README.md.")
    # Keep inherited Git settings from redirecting dependency fetches.
    git_environment = os.environ.copy()
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
                "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"):
        git_environment.pop(key, None)
    if args.command == "run":
        binary = SOURCE / "target/release/servoshell.exe"
        if not binary.is_file():
            parser.error("Servo executable has not been built. Run: python native.py build")
        return subprocess.call([str(binary), args.url], cwd=SOURCE)
    if not shutil.which("uv"):
        parser.error("uv is required by Servo's official build system.")
    logs = ROOT / "build-logs"
    logs.mkdir(exist_ok=True)
    previous_log = logs / 'servo-build.log'
    if previous_log.is_file():
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        shutil.copy2(previous_log, logs / f'servo-build-before-{stamp}.log')
    # Never silently ship the dummy backend: websites use canPlayType/MSE to
    # decide whether this browser can play their video.
    subprocess.run([sys.executable, str(ROOT / 'prepare-media.py')], check=True)
    command = ["uv", "run", "--frozen", "python", "mach", "build", "--release", "--media-stack", "gstreamer"]
    environment = git_environment.copy()
    environment["UV_CACHE_DIR"] = str(ROOT / ".uv-cache")
    environment["UV_PYTHON_INSTALL_DIR"] = str(ROOT / ".uv-python")
    environment["PYTHONIOENCODING"] = "utf-8"
    environment["CARGO_HOME"] = str(ROOT / ".cargo-cache")
    environment["CARGO_NET_GIT_FETCH_WITH_CLI"] = "true"
    environment["UV_SYSTEM_CERTS"] = "true"
    # Supported mozjs build-script input. Keep its Schannel downloader out of
    # the build when the exact upstream dependency is already verified locally.
    import importlib.util
    spec = importlib.util.spec_from_file_location("prepare_mozjs", ROOT / "prepare-mozjs.py")
    mozjs_archive = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mozjs_archive)
    if mozjs_archive.verified():
        environment["MOZJS_ARCHIVE"] = str(mozjs_archive.ARCHIVE)
    config_index = int(environment.get("GIT_CONFIG_COUNT", "0"))
    environment["GIT_CONFIG_COUNT"] = str(config_index + 1)
    environment[f"GIT_CONFIG_KEY_{config_index}"] = "http.sslBackend"
    environment[f"GIT_CONFIG_VALUE_{config_index}"] = "openssl"
    environment["GIT_CONFIG_COUNT"] = str(config_index + 2)
    environment[f"GIT_CONFIG_KEY_{config_index + 1}"] = "http.sslVerify"
    environment[f"GIT_CONFIG_VALUE_{config_index + 1}"] = "true"
    # Reuse an already installed stable toolchain only when its version exactly
    # matches upstream, avoiding rustup downloads into a restricted user folder.
    required = tomllib.loads((SOURCE / "rust-toolchain.toml").read_text())["toolchain"]["channel"]
    selected = environment.get("RUSTUP_TOOLCHAIN", "stable-x86_64-pc-windows-msvc")
    # Resolve only an installed toolchain; never trigger rustup installation.
    available = subprocess.run(["rustup", "toolchain", "list"], capture_output=True, text=True)
    if selected not in [line.split()[0] for line in available.stdout.splitlines() if line.strip()]:
        parser.error(f"Required installed toolchain unavailable: {selected}. No installation attempted.")
    installed = subprocess.run(["rustc", f"+{selected}", "-vV"], capture_output=True, text=True)
    targets = subprocess.run(["rustup", "target", "list", "--installed", "--toolchain", selected],
                             capture_output=True, text=True)
    environment["RUSTUP_TOOLCHAIN"] = selected
    with (logs / "servo-build.log").open("w", encoding="utf-8") as log:
        log.write(f"Servo upstream base: {REVISION}\nCommand: {' '.join(command)}\n")
        log.write(f"Rust toolchain: {environment.get('RUSTUP_TOOLCHAIN', required)}\n")
        log.write(available.stdout + available.stderr + installed.stdout + installed.stderr)
        log.write("Installed targets:\n" + targets.stdout + targets.stderr)
        if (installed.returncode or targets.returncode or
                f"release: {required}\n" not in installed.stdout or
                "host: x86_64-pc-windows-msvc\n" not in installed.stdout or
                "x86_64-pc-windows-msvc" not in targets.stdout.splitlines()):
            log.write("Toolchain does not match required version/host/target. No installation attempted.\nExit code: 1\n")
            print("Installed Rust does not match project requirements; see build log.")
            return 1
        log.write("Media stack: gstreamer (audio/video enabled). TLS verification enabled.\n")
        log.flush()
        # Fail before downloading the full dependency graph when the required
        # Windows compiler/SDK environment is absent. Use Servo's own detector.
        probe = subprocess.run(
            [sys.executable, "-c",
             "import sys; sys.path.insert(0, sys.argv[1]); "
             "from servo.visual_studio import find_msvc_installations; "
             "import json, dataclasses; "
             "print(json.dumps([dataclasses.asdict(i) for i in find_msvc_installations()]))", str(SOURCE / "python")],
            env=environment,
            capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
        if probe.returncode:
            setup_note = ""
            audit_path = logs / "windows-toolchain-audit.json"
            try:
                audit = json.loads(audit_path.read_text(encoding="utf-8"))
                incomplete = [item for item in audit.get("visual_studio_setup", [])
                              if item.get("isComplete") is False]
                if incomplete:
                    paths = ", ".join(str(item.get("installationPath")) for item in incomplete)
                    setup_note = (
                        f"Visual Studio installation is incomplete: {paths}\n"
                        "Finish the installation in Visual Studio Installer, then rerun npm run build.\n"
                    )
            except (OSError, ValueError, TypeError):
                pass
            message = (
                "Windows build prerequisite failed: no complete Visual Studio C++ toolchain was detected.\n"
                + setup_note
                +
                "Install Visual Studio Build Tools with Desktop development with C++, "
                "a Windows SDK >= 10.0.19041, and ATL, then run npm run build again.\n"
                "For an existing custom installation, set VSINSTALLDIR and "
                "VisualStudioVersion to its actual path and version.\n"
                "See servo/README.md for the complete Windows prerequisites.\n\n"
                + probe.stdout + probe.stderr
            )
            print(message)
            log.write(message + f"\nPrerequisite probe exit code: {probe.returncode}\n")
            return probe.returncode
        # Never start compilation while dependency fetching is failing.
        # Servo's Windows Cargo configuration explicitly requires LLVM, even
        # when Microsoft's C++ compiler and SDK are installed successfully.
        llvm_dirs = [ROOT / "tools/llvm/bin",
                     Path(environment.get("ProgramFiles", "C:/Program Files")) / "LLVM/bin"]
        if environment.get("LLVM_INSTALL_DIR"):
            llvm_dirs.insert(0, Path(environment["LLVM_INSTALL_DIR"]) / "bin")
        installations = json.loads(probe.stdout)
        vc_path = Path(installations[0]["vc_install_path"])
        # The selected MSVC STL, not the Windows SDK, sets this minimum.
        version_file = vc_path / "Auxiliary/Build/Microsoft.VCToolsVersion.default.txt"
        msvc_version = version_file.read_text().strip()
        header = vc_path / "Tools/MSVC" / msvc_version / "include/yvals_core.h"
        minimum = re.search(r"#if __clang_major__ < (\d+)", header.read_text())
        minimum_clang = int(minimum[1]) if minimum else 0
        llvm_dirs.append(vc_path / "Tools/Llvm/x64/bin")
        path_clang = shutil.which("clang-cl.exe", path=environment.get("PATH", ""))
        if path_clang:
            llvm_dirs.append(Path(path_clang).parent)
        llvm_bin = None
        log.write(f"MSVC {msvc_version}: {header}; minimum Clang {minimum_clang}\n")
        for candidate in llvm_dirs:
            if not all((candidate / tool).is_file() for tool in ("clang-cl.exe", "lld-link.exe")):
                continue
            version = subprocess.run([str(candidate / "clang-cl.exe"), "--version"],
                                     capture_output=True, text=True)
            match = re.search(r"clang version (\d+)", version.stdout)
            log.write(f"LLVM candidate {candidate}: {version.stdout}")
            if version.returncode == 0 and match and int(match[1]) >= minimum_clang:
                llvm_bin = candidate
                break
        if llvm_bin is None:
            message = f"No installed LLVM satisfies MSVC {msvc_version} (Clang >= {minimum_clang}).\n"
            message += (f"Requirement comes from {header}, not the Windows SDK. "
                        "No toolchain or STL headers were modified.\n")
            log.write(message)
            print(message)
            return 1
        if llvm_bin:
            environment["PATH"] = str(llvm_bin) + os.pathsep + environment.get("PATH", "")
            environment["LLVM_INSTALL_DIR"] = str(llvm_bin.parent)
            print(f"Using compatible LLVM: {llvm_bin}", flush=True)
        missing_llvm = [tool for tool in ("clang-cl.exe", "lld-link.exe")
                        if not shutil.which(tool, path=environment.get("PATH", ""))]
        if missing_llvm:
            message = (
                "Windows LLVM prerequisite missing: " + ", ".join(missing_llvm) + ".\n"
                "Visual Studio C++ was detected, but Servo also requires LLVM. "
                "Install LLVM, put its bin directory on PATH, or set LLVM_INSTALL_DIR "
                "to its installation folder. A portable copy can use app/tools/llvm/bin.\n"
                "Compilation was not started.\n"
            )
            print(message, end="")
            log.write(message + "Exit code: 1\n")
            return 1
        # cbindgen runs Cargo metadata using mozjs_collator_glue's own lockfile.
        # Validate both dependency graphs before enabling offline for children.
        manifests = [SOURCE / "Cargo.toml"] + list(
            lock.with_name("Cargo.toml") for lock in
            (ROOT / ".cargo-cache/registry/src").glob("*/mozjs_*/Cargo.lock")
            if lock.with_name("build.rs").is_file()
            and "cbindgen::generate" in lock.with_name("build.rs").read_text())
        with (logs / "cargo-fetch-before-build.log").open("w", encoding="utf-8") as fetch_log:
            for manifest in manifests:
                fetch_log.write(f"Checking complete cache: {manifest}\n")
                fetch_log.flush()
                fetch = subprocess.run(["cargo", "fetch", "--locked", "--offline",
                                        "--manifest-path", str(manifest)], cwd=SOURCE,
                                       env=environment, stdout=fetch_log, stderr=subprocess.STDOUT)
                fetch_log.write(f"Cargo cache verification exit code: {fetch.returncode}\n")
                fetch_log.flush()
                if fetch.returncode:
                    break
        if fetch.returncode:
            message = (f"Cargo cache is incomplete (exit {fetch.returncode}); compilation was not started. "
                       "See build-logs/cargo-fetch-before-build.log for the missing package/index entry. "
                       "Populate the cache with Cargo fetch in a Windows session with working TLS, "
                       "or recover verified packages from the user cache, then retry.\n")
            print(message, end="")
            log.write(message)
            return fetch.returncode
        environment["CARGO_NET_OFFLINE"] = "true"
        log.write("Main and nested Cargo caches verified; CARGO_NET_OFFLINE=true.\n")
        checkpoint_path = logs / "build-progress.json"
        checkpoint = {
            "revision": revision, "status": "compiling",
            "started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "target_directory": str(SOURCE / "target"),
            "log": str(logs / "servo-build.log"),
            "last_activity": "Resuming existing Cargo build artifacts",
        }

        def save_progress():
            checkpoint["updated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
            temporary = checkpoint_path.with_suffix(".tmp")
            temporary.write_text(json.dumps(checkpoint, indent=2) + "\n", encoding="utf-8")
            temporary.replace(checkpoint_path)

        release_build_executable(binary)
        save_progress()
        process = subprocess.Popen(command, cwd=SOURCE, env=environment, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True,
                                   encoding="utf-8", errors="replace")
        tls_credentials_failed = False
        for line in process.stdout:
            if line.strip():
                checkpoint["last_activity"] = line.strip()
                save_progress()
            if "SEC_E_NO_CREDENTIALS" in line:
                tls_credentials_failed = True
            print(line, end="", flush=True)
            log.write(line)
            log.flush()
        status = process.wait()
        checkpoint["status"] = "completed" if status == 0 else "failed"
        checkpoint["exit_code"] = status
        save_progress()
        if status and tls_credentials_failed:
            message = (
                "Dependency download failed: Windows Schannel could not acquire TLS credentials "
                "(SEC_E_NO_CREDENTIALS). Compilation has not completed. Retry from a Windows "
                "session with working HTTPS access to crates.io; TLS verification remains enabled.\n"
            )
            print(message, end="")
            log.write(message)
        log.write(f"\nExit code: {status}\n")
    if status:
        print("Servo build failed; see build-logs/servo-build.log. No replacement engine was built.")
    return status


if __name__ == "__main__":
    sys.exit(main())
