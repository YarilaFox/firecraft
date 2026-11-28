"""Cache the exact upstream mozjs dependency with TLS and release SHA-256 checks."""
import hashlib
from pathlib import Path
import shutil
import urllib.request

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / 'tools/downloads/libmozjs-x86_64-pc-windows-msvc.tar.gz'
SHA256 = '0c27eeb99fdf441f38c67f7eee84bbfc47ec095d2e52f0773ef8724571c182bd'
URL = ('https://github.com/servo/mozjs/releases/download/mozjs-sys-v153.8.0-0/'
       + ARCHIVE.name)


def verified():
    if not ARCHIVE.is_file():
        return False
    with ARCHIVE.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest() == SHA256


if __name__ == '__main__':
    if not verified():
        ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
        temporary = ARCHIVE.with_suffix('.download')
        with urllib.request.urlopen(URL, timeout=60) as response, temporary.open('wb') as output:
            shutil.copyfileobj(response, output)
        with temporary.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != SHA256:
                raise RuntimeError('Upstream release SHA-256 mismatch')
        temporary.replace(ARCHIVE)
    print('Verified mozjs dependency only; browser compilation is still required.')
