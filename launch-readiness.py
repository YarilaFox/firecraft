"""Report the first launch milestone without executing native code."""
import json
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def check():
    binary = ROOT / 'servo/target/release/servoshell.exe'
    digest = None
    if binary.is_file():
        with binary.open('rb') as executable:
            digest = hashlib.file_digest(executable, 'sha256').hexdigest()
    fingerprints = list((binary.parent / '.fingerprint').glob('servoshell-*/bin-servoshell.json'))
    media_enabled = False
    if fingerprints:
        latest = max(fingerprints, key=lambda p: p.stat().st_mtime_ns)
        media_enabled = 'media-gstreamer' in json.loads(latest.read_text())['features']
    report = {
        'priority': 1,
        'milestone': 'Launch our browser and verify example.com before UI work',
        'executable': str(binary),
        'executable_present': binary.is_file(),
        'size_bytes': binary.stat().st_size if binary.is_file() else None,
        'sha256': digest,
        'media_enabled': media_enabled,
        'launch_verified': False,
        'visual_verified': False,
        'next_step': 'Launch and verify actual video and audio, then capture the real window. Experimental MediaSource is default-off; single-WebM playback and full MSE/YouTube compatibility remain unverified.',
        'reference_states': ['new tab', 'Google', 'address suggestions', 'menu'],
    }
    (ROOT / 'launch-readiness.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))
    return report


if __name__ == '__main__':
    report = check()
    sys.exit(0 if report['executable_present'] and report['media_enabled'] else 1)
