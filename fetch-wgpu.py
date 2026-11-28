import os, subprocess, re, urllib.request, json, hashlib
from pathlib import Path
root=Path(__file__).resolve().parent
registry=root/'.cargo-cache/registry'
index=next((registry/'index').glob('*/.cache'))
cache=next((registry/'cache').glob('*'))
env=os.environ.copy();env['CARGO_HOME']=str(root/'.cargo-cache')
def metadata(name):
 n=len(name); path=f'1/{name}' if n==1 else f'2/{name}' if n==2 else f'3/{name[0]}/{name}' if n==3 else f'{name[:2]}/{name[2:4]}/{name}'
 data=urllib.request.urlopen('https://index.crates.io/'+path,timeout=40).read()
 rows=[json.loads(line) for line in data.splitlines()]
 target=index/path;target.parent.mkdir(parents=True,exist_ok=True)
 target.write_bytes(b'\x03\x02\x00\x00\x00etag: "download"\x00'+b''.join(r['vers'].encode()+b'\x00'+json.dumps(r,separators=(',',':')).encode()+b'\x00' for r in rows))
 return rows
metadata('egui-wgpu');metadata('wgpu')
for attempt in range(100):
 p=subprocess.run(['cargo','fetch','--offline','--manifest-path',str(root/'servo/Cargo.toml')],env=env,capture_output=True,text=True,encoding='utf-8',errors='replace')
 if not p.returncode: print('Dependencies ready',flush=True);break
 out=p.stdout+p.stderr
 missing=re.search(r'no matching package named `([^`]+)`',out)
 download=re.search(r'failed to download `([^ ]+) v([^`]+)`',out)
 if missing: print('Index',missing[1],flush=True);metadata(missing[1]);continue
 if download:
  name,version=download.groups();print('Package',name,version,flush=True)
  rows=metadata(name);checksum=next(r['cksum'] for r in rows if r['vers']==version)
  data=urllib.request.urlopen(f'https://static.crates.io/crates/{name}/{name}-{version}.crate',timeout=60).read()
  assert hashlib.sha256(data).hexdigest()==checksum
  (cache/f'{name}-{version}.crate').write_bytes(data);continue
 print(out,flush=True);raise SystemExit(1)
else: raise SystemExit('Too many missing dependencies')
