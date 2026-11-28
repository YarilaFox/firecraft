"""Install the official LLVM tools locally without changing Windows settings."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import urllib.request

ROOT = Path(__file__).resolve().parent
VERSION = "21.1.8"
NAME = f"LLVM-{VERSION}-win64.exe"
URL = f"https://github.com/llvm/llvm-project/releases/download/llvmorg-{VERSION}/{NAME}"
SHA256 = "7a5386c26497db1691f320121e5b113364dd0274b98e55f15f4dbc00c0450113"
SIZE = 374129373


def main():
    archive = ROOT / "tools/downloads" / NAME
    archive.parent.mkdir(parents=True, exist_ok=True)
    sevenzip = shutil.which("7z") or r"C:\Program Files\7-Zip\7z.exe"
    if not Path(sevenzip).is_file():
        raise RuntimeError("7-Zip is required to extract the official LLVM installer.")
    if not archive.is_file() or hashlib.file_digest(archive.open("rb"), "sha256").hexdigest() != SHA256:
        # Independent HTTP ranges keep downloads practical on slow connections.
        chunk = 8 * 1024 * 1024
        def download(index):
            start, end = index * chunk, min((index + 1) * chunk, SIZE) - 1
            part = archive.with_suffix(f".part{index}")
            if part.exists() and part.stat().st_size == end - start + 1:
                return part
            request = urllib.request.Request(URL, headers={"Range": f"bytes={start}-{end}"})
            with urllib.request.urlopen(request, timeout=120) as response:
                if response.status != 206 or response.headers.get("Content-Range") != f"bytes {start}-{end}/{SIZE}":
                    raise RuntimeError("Unexpected download range response")
                with part.open("wb") as output:
                    shutil.copyfileobj(response, output)
            if part.stat().st_size != end - start + 1:
                raise RuntimeError("Incomplete LLVM download")
            print(f"Downloaded part {index + 1}", flush=True)
            return part
        with ThreadPoolExecutor(max_workers=8) as pool:
            parts = list(pool.map(download, range((SIZE + chunk - 1) // chunk)))
        with archive.open("wb") as output:
            for part in parts:
                with part.open("rb") as source:
                    shutil.copyfileobj(source, output)
        if hashlib.file_digest(archive.open("rb"), "sha256").hexdigest() != SHA256:
            raise RuntimeError("LLVM SHA-256 verification failed; archive was not extracted")
        for part in parts:
            part.unlink()
    destination = ROOT / "tools/llvm"
    subprocess.run([sevenzip, "x", str(archive), f"-o{destination}", "-y", "-bso0"], check=True)
    versions = {}
    for tool in ("clang-cl.exe", "lld-link.exe"):
        versions[tool] = subprocess.check_output([str(destination / "bin" / tool), "--version"], text=True).strip()
        print(versions[tool])
    (destination / "installation.json").write_text(json.dumps({
        "url": URL, "sha256": SHA256, "versions": versions,
        "method": "Official installer extracted locally with 7-Zip; no system settings changed"
    }, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
