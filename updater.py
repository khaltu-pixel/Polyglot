"""Public repository updates, staged and verified before replacing application files.
Local data is never touched: model/, cache.sqlite3, .venv/, jobs/, traductions/."""
import hashlib,json,os,re,shutil,tempfile,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parent
VERSION='1.3.0'
BASE='https://raw.githubusercontent.com/khaltu-pixel/Polyglot/'
# Application files only. New top-level modules and assets may be added by later versions.
ALLOWED=re.compile(r'[a-z][a-z0-9_]*\.py|assets/[A-Za-z0-9_.-]+\.(css|jpg|png|svg)|README\.txt')
PROTECTED=('model','.venv','jobs','traductions','cache.sqlite3','.update-backup')
def get(path,ref='main'):
 with urllib.request.urlopen(BASE+ref+'/'+path,timeout=10) as r:
  return r.read(8_000_001)
def version(v):
 if not re.fullmatch(r'\d+\.\d+\.\d+',v):raise ValueError('Version invalide')
 return tuple(map(int,v.split('.')))
def valid(m):
 files=m.get('files') or {}
 return (re.fullmatch(r'[0-9a-f]{40}',m.get('commit','')) and files
         and all(ALLOWED.fullmatch(f) and not f.startswith(PROTECTED) and re.fullmatch(r'[0-9a-f]{64}',h) for f,h in files.items()))
def check():
 m=json.loads(get('update-manifest.json'))
 if version(m['version'])<=version(VERSION):return None
 if not valid(m):raise ValueError('Manifest invalide')
 return m
def install(m,root=ROOT):
 root=Path(root)
 if version(m['version'])<=version(VERSION):raise ValueError('Version ancienne')
 if not valid(m):raise ValueError('Manifest invalide')
 with tempfile.TemporaryDirectory(dir=root) as t:
  stage=Path(t); backup=stage/'backup'; changed=[]; added=[]
  for name,digest in m['files'].items():
   raw=get(name,m['commit'])
   if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('Intégrité incorrecte : '+name)
   p=stage/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
   if p.suffix=='.py':compile(raw,name,'exec')
  try:
   for name in m['files']:
    dest=root/name
    if dest.exists():
     b=backup/name;b.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(dest,b);changed.append(name)
    else:
     dest.parent.mkdir(parents=True,exist_ok=True);added.append(name)
    os.replace(stage/name,dest)
  except Exception:
   for name in reversed(changed):shutil.copy2(backup/name,root/name)
   for name in added:(root/name).unlink(missing_ok=True)
   raise
  saved=root/'.update-backup'
  if saved.exists():shutil.rmtree(saved)
  if backup.exists():shutil.copytree(backup,saved)
