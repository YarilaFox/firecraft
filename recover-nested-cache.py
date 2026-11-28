"""Recover cbindgen's separate lockfile dependencies, verifying every SHA-256.

No compiler configuration changes and no removal of build artifacts.
"""
import hashlib
import json
from pathlib import Path
import shutil
import ssl
import tomllib
import urllib.request

ROOT = Path(__file__).resolve().parent
registry = ROOT / '.cargo-cache/registry'
report = {'tls_backend': ssl.OPENSSL_VERSION, 'packages': []}
context = ssl.create_default_context()
# Cargo also needs sparse index metadata to resolve optional dependencies.
# Reuse missing entries from the user's standard cache without overwriting any.
report['index_entries_reused'] = 0
for source_index in (Path.home() / '.cargo/registry/index').glob('*/.cache'):
    destination = registry / 'index' / source_index.parent.name / '.cache'
    if not destination.parent.is_dir():
        continue
    for entry in source_index.rglob('*'):
        if entry.is_file():
            target_entry = destination / entry.relative_to(source_index)
            if not target_entry.exists():
                target_entry.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(entry, target_entry)
                report['index_entries_reused'] += 1
for lock in registry.glob('src/*/mozjs_*/Cargo.lock'):
    cache = registry / 'cache' / lock.parent.parent.name
    cache.mkdir(parents=True, exist_ok=True)
    for package in tomllib.loads(lock.read_text(encoding='utf-8'))['package']:
        if not package.get('source', '').startswith('registry+'):
            continue
        name, version = package['name'], package['version']
        filename = f'{name}-{version}.crate'
        target = cache / filename
        entry = {'file': filename, 'expected_sha256': package['checksum']}
        try:
            if target.exists():
                data = target.read_bytes()
                entry['source'] = 'project cache'
            else:
                local = next((Path.home() / '.cargo/registry/cache').glob('*/' + filename), None)
                if local:
                    data = local.read_bytes()
                    entry['source'] = 'user cache'
                else:
                    entry['source'] = f'https://static.crates.io/crates/{name}/{version}/download'
                    with urllib.request.urlopen(entry['source'], context=context, timeout=30) as response:
                        data = response.read()
            entry['sha256'] = hashlib.sha256(data).hexdigest()
            if entry['sha256'] != package['checksum']:
                raise ValueError('Checksum mismatch; cache not changed')
            if not target.exists():
                temporary = target.with_suffix('.verified-part')
                temporary.write_bytes(data)
                temporary.replace(target)
            entry['status'] = 'verified'
        except Exception as error:
            entry['status'] = 'failed'
            entry['error'] = str(error)
        report['packages'].append(entry)
out = ROOT / 'build-logs/nested-cache-recovery.json'
out.write_text(json.dumps(report, indent=2), encoding='utf-8')
failures = [p for p in report['packages'] if p['status'] != 'verified']
print(f"Verified {len(report['packages']) - len(failures)} packages; failures: {failures}")
raise SystemExit(bool(failures) or not report['packages'])
