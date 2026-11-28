"""Extract Servo's pinned GStreamer SDK locally, without a system install."""
from pathlib import Path
import subprocess
import urllib.request
import zipfile
import shutil

ROOT = Path(__file__).resolve().parent
DEST = ROOT / 'servo/target/dependencies'
SDK = DEST / 'gstreamer/1.0/msvc_x86_64'
URL = 'https://github.com/servo/servo-build-deps/releases/download/msvc-deps/'


def main():
    downloads = ROOT / 'tools/downloads'
    downloads.mkdir(parents=True, exist_ok=True)
    DEST.mkdir(parents=True, exist_ok=True)
    if all((SDK / file).is_file() for file in (
        'bin/ffi-7.dll', 'bin/gst-inspect-1.0.exe', 'lib/pkgconfig/gstreamer-1.0.pc',
        'lib/gstreamer-1.0/gstlibav.dll', 'lib/gstreamer-1.0/gstvpx.dll',
    )):
        print('GStreamer SDK ready: ' + str(SDK), flush=True)
        return
    extractor = ROOT / 'tools/lessmsi/lessmsi.exe'
    if not extractor.is_file():
        archive = downloads / 'lessmsi-v2.12.9.zip'
        urllib.request.urlretrieve('https://github.com/activescott/lessmsi/releases/download/v2.12.9/lessmsi-v2.12.9.zip', archive)
        with zipfile.ZipFile(archive) as package:
            package.extractall(extractor.parent)
    for name, marker in (
        ('gstreamer-1.0-msvc-x86_64-1.22.8.msi', SDK / 'bin/gst-inspect-1.0.exe'),
        ('gstreamer-1.0-devel-msvc-x86_64-1.22.8.msi', SDK / 'lib/pkgconfig/gstreamer-1.0.pc'),
    ):
        if marker.is_file():
            continue
        archive = downloads / name
        if not archive.is_file():
            temporary = archive.with_suffix('.part')
            print('Downloading ' + name, flush=True)
            with urllib.request.urlopen(URL + name, timeout=120) as response, temporary.open('wb') as output:
                shutil.copyfileobj(response, output)
            temporary.replace(archive)
        print('Extracting ' + name, flush=True)
        staging = ROOT / archive.stem
        if not (staging / 'SourceDir').is_dir():
            with (downloads / (name + '.extract.log')).open('w') as log:
                subprocess.run([str(extractor), 'x', str(archive)], cwd=ROOT,
                               stdout=log, stderr=subprocess.STDOUT, check=True)
        for content in (staging / 'SourceDir').iterdir():
            if content.is_dir():
                shutil.copytree(content, DEST / content.name, dirs_exist_ok=True)
        if not marker.is_file():
            raise RuntimeError('SDK extraction did not produce ' + str(marker))
    print('GStreamer SDK ready: ' + str(SDK), flush=True)


if __name__ == '__main__':
    main()
