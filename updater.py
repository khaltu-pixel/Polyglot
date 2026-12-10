"""Public repository updates, staged and verified before replacing application files.
Local data is never touched: model/, cache.sqlite3, .venv/, jobs/, traductions/."""
import hashlib,json,os,re,shutil,tempfile,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parent
VERSION='1.3.2'
BASE='https://raw.githubusercontent.com/khaltu-pixel/Polyglot/'
# Application files only. New top-level modules and assets may be added by later versions.
ALLOWED=re.compile(r'[a-z][a-z0-9_]*\.py|assets/[A-Za-z0-9_.-]+\.(css|jpg|png|svg)|README\.txt')
PROTECTED=('model','.venv','jobs','traductions','cache.sqlite3','.update-backup')
API='https://api.github.com/repos/khaltu-pixel/Polyglot/contents/'
def get(path,ref='main'):
 """Same file from two GitHub hosts: some networks block raw.githubusercontent.com ("No route to host")
 while api.github.com works. Integrity does not depend on the host: every file is checked by SHA-256."""
 errors=[]
 for url,headers in ((BASE+ref+'/'+path,{}),
                     (API+path+'?ref='+ref,{'Accept':'application/vnd.github.raw','User-Agent':'polyglot-updater'})):
  try:
   with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=15) as r:
    return r.read(8_000_001)
  except Exception as ex:errors.append(f"{url.split('/')[2]} : {getattr(ex,'reason',ex)}")
 raise OSError('GitHub injoignable — '+' ; '.join(errors)+'. Vérifiez la connexion, un VPN ou un bloqueur.')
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

if __name__=='__main__':
 # Manual update from a terminal:  python updater.py [application folder]
 # (with a folder, the version compared is the one installed there, not this file's)
 import sys
 root=Path(sys.argv[1]).expanduser().resolve() if len(sys.argv)>1 else ROOT
 if not (root/'app.py').is_file() or not (root/'core.py').is_file():sys.exit('Dossier POLYGLOT introuvable : '+str(root))
 found=re.search(r"^VERSION='([0-9.]+)'",(root/'updater.py').read_text(encoding='utf-8'),re.M)
 VERSION=found.group(1) if found else '0.0.0'
 m=check()
 if not m:print('POLYGLOT est à jour ('+VERSION+').')
 else:
  install(m,root);print('POLYGLOT '+VERSION+' → '+m['version']+' installé dans '+str(root)+'. Relancez l’application.')
