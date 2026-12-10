"""Public repository updates, staged and verified before replacing application files."""
import hashlib,json,os,re,shutil,tempfile,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parent
VERSION='0.8.0'
BASE='https://raw.githubusercontent.com/khaltu-pixel/Polyglot/'
ALLOWED={'app.py','core.py','workshop.py','setup_model.py','updater.py','assets/style.css','assets/sky.jpg','README.txt'}
def get(path,ref='main'):
 with urllib.request.urlopen(BASE+ref+'/'+path,timeout=10) as r:
  return r.read(8_000_001)
def version(v):
 if not re.fullmatch(r'\d+\.\d+\.\d+',v):raise ValueError('Version invalide')
 return tuple(map(int,v.split('.')))
def check():
 m=json.loads(get('update-manifest.json'))
 if version(m['version'])<=version(VERSION):return None
 if not re.fullmatch(r'[0-9a-f]{40}',m['commit']) or not m['files'] or not set(m['files'])<=ALLOWED:raise ValueError('Manifest invalide')
 return m
def install(m,root=ROOT):
 root=Path(root)
 if version(m['version'])<=version(VERSION):raise ValueError('Version ancienne')
 if not re.fullmatch(r'[0-9a-f]{40}',m['commit']) or not m['files'] or not set(m['files'])<=ALLOWED:raise ValueError('Manifest invalide')
 with tempfile.TemporaryDirectory(dir=root) as t:
  stage=Path(t); backup=stage/'backup'; changed=[]
  for name,digest in m['files'].items():
   raw=get(name,m['commit'])
   if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('Intégrité incorrecte')
   p=stage/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
   if p.suffix=='.py':compile(raw,name,'exec')
  try:
   for name in m['files']:
    dest=root/name;b=backup/name;b.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(dest,b)
    os.replace(stage/name,dest);changed.append(name)
  except Exception:
   for name in reversed(changed):shutil.copy2(backup/name,root/name)
   raise
  saved=root/'.update-backup'
  if saved.exists():shutil.rmtree(saved)
  shutil.copytree(backup,saved)
