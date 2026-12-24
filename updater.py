"""Public repository updates, staged and verified before replacing application files.
Local data is never touched: model/, cache.sqlite3, .venv/, jobs/, traductions/."""
import hashlib,json,os,re,shutil,tempfile,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parent
VERSION='1.7.0'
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
                     (API+path+'?ref='+ref,{'Accept':'application/vnd.github.raw','User-Agent':'PolyGLT-updater'})):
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
 if not (root/'app.py').is_file() or not (root/'core.py').is_file():sys.exit('Dossier PolyGLT introuvable : '+str(root))
 found=re.search(r"^VERSION='([0-9.]+)'",(root/'updater.py').read_text(encoding='utf-8'),re.M)
 VERSION=found.group(1) if found else '0.0.0'
 m=check()
 if not m:print('PolyGLT est à jour ('+VERSION+').')
 else:
  install(m,root);print('PolyGLT '+VERSION+' → '+m['version']+' installé dans '+str(root)+'. Relancez l’application.')

# These helpers must travel inside the original eight-file updater manifest.
# Never put tokens on a command line or in the application folder.
def _mac_secret(account,action,payload):
 import ctypes as c
 sec=c.CDLL('/System/Library/Frameworks/Security.framework/Security')
 cf=c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
 ptr,u32,sz=c.c_void_p,c.c_uint32,c.c_char_p
 def function(lib,name,args,result=c.c_int32):
  fn=getattr(lib,name);fn.argtypes=args;fn.restype=result;return fn
 prefix=[ptr,u32,sz,u32,sz];args=(None,len(b'PolyGLT'),b'PolyGLT',len(account),account)
 find=function(sec,'SecKeychainFindGenericPassword',prefix+[c.POINTER(u32),c.POINTER(ptr),c.POINTER(ptr)])
 add=function(sec,'SecKeychainAddGenericPassword',prefix+[u32,sz,c.POINTER(ptr)])
 change=function(sec,'SecKeychainItemModifyAttributesAndData',[ptr,ptr,u32,sz])
 delete=function(sec,'SecKeychainItemDelete',[ptr])
 release=function(cf,'CFRelease',[ptr],None)
 free=function(sec,'SecKeychainItemFreeContent',[ptr,ptr])
 item=ptr();data=ptr();size=u32()
 try:
  status=find(*args,c.byref(size),c.byref(data),c.byref(item))
  if status==-25300:
   if action!='save':return None
   status=add(*args,len(payload),payload,None)
  elif not status:
   if action=='get':return c.string_at(data,size.value) if data else None
   status=delete(item) if action=='forget' else change(item,None,len(payload),payload)
  if status:raise OSError('Trousseau indisponible')
 finally:
  if data:free(None,data)
  if item:release(item)

def _win_secret(account,action,payload):
 import ctypes as c
 from ctypes import wintypes as w
 class Credential(c.Structure):
  _fields_=[('Flags',w.DWORD),('Type',w.DWORD),('TargetName',w.LPWSTR),
            ('Comment',w.LPWSTR),('LastWritten',w.FILETIME),('CredentialBlobSize',w.DWORD),
            ('CredentialBlob',c.c_void_p),('Persist',w.DWORD),('AttributeCount',w.DWORD),
            ('Attributes',c.c_void_p),('TargetAlias',w.LPWSTR),('UserName',w.LPWSTR)]
 vault=c.WinDLL('Advapi32.dll',use_last_error=True)
 ref=c.POINTER(Credential)
 vault.CredReadW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,c.POINTER(ref)]
 vault.CredFree.argtypes=[c.c_void_p];vault.CredFree.restype=None
 vault.CredWriteW.argtypes=[ref,w.DWORD]
 vault.CredDeleteW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD]
 name='PolyGLT/'+account.decode('ascii')
 if action=='save':
  buf=c.create_string_buffer(payload)
  cred=Credential(Type=1,TargetName=name,UserName='PolyGLT',Persist=2,
                  CredentialBlob=c.addressof(buf),CredentialBlobSize=len(payload))
  if vault.CredWriteW(c.byref(cred),0):return
 elif action=='forget':
  if vault.CredDeleteW(name,1,0):return
 else:
  value=ref()
  if vault.CredReadW(name,1,0,c.byref(value)):
   try:return c.string_at(value.contents.CredentialBlob,value.contents.CredentialBlobSize)
   finally:vault.CredFree(value)
 if action!='save' and c.get_last_error()==1168:return
 raise OSError('Gestionnaire d’identifiants indisponible')

def service_secret(provider,action='get',settings=None):
 import sys
 if provider not in ('groq','azure') or action not in ('save','get','forget'):raise ValueError('Service invalide')
 backend={'darwin':_mac_secret,'win32':_win_secret}.get(sys.platform)
 if backend is None:raise OSError('Stockage sécurisé indisponible')
 payload=json.dumps(settings).encode() if action=='save' else b''
 if len(payload)>2200:raise ValueError('Identifiant trop long')
 raw=backend(provider.encode('ascii'),action,payload)
 if action=='get' and raw:
  data=json.loads(raw)
  if not isinstance(data,dict) or not isinstance(data.get('key'),str):raise ValueError('Identifiant invalide')
  return data

def migrate_shortcut(root=ROOT):
 """Only migrate the shortcut generated for this exact installation, without overwriting another one."""
 import sys,subprocess
 root=Path(root)
 try:
  if sys.platform=='darwin':
   old=Path.home()/'Desktop/POLYGLOT.command';new=old.with_name('PolyGLT.command')
   if new.exists() or new.is_symlink() or old.is_symlink() or not old.is_file() or old.stat().st_size>8192:return
   expected=subprocess.check_output(['/bin/bash','-c',"""printf '#!/bin/bash\\nexec %q\\n' "$1" """,'launcher',str(root/'launch_mac.command')],timeout=3)
   if old.read_bytes()!=expected:return
   os.link(old,new);old.unlink()
  elif sys.platform=='win32':
   # Confirm the target through Windows Shell, including a redirected Desktop.
   script="""$d=[Environment]::GetFolderPath('Desktop')
$o=Join-Path $d 'POLYGLOT.lnk'
$n=Join-Path $d 'PolyGLT.lnk'
if ((Test-Path -LiteralPath $o) -and !(Test-Path -LiteralPath $n)) {
 $s=(New-Object -ComObject WScript.Shell).CreateShortcut($o)
 if (($s.TargetPath -eq $env:GLT_LAUNCH) -and !$s.Arguments) { [IO.File]::Move($o,$n) }
}"""
   subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],
     env={**os.environ,'GLT_LAUNCH':str(root/'launch_windows.bat')},timeout=5,
     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=0x08000000)
 except (OSError,subprocess.SubprocessError):pass
