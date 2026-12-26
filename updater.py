"""Public repository updates, staged and verified before replacing application files.
Local data is never touched: model/, cache.sqlite3, .venv/, jobs/, traductions/."""
import hashlib,json,os,re,shutil,tempfile,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parent
VERSION='1.9.0'
BASE='https://raw.githubusercontent.com/khaltu-pixel/Polyglot/'
# Application files only. New top-level modules and assets may be added by later versions.
ALLOWED=re.compile(r'[a-z][a-z0-9_]*\.py|assets/[A-Za-z0-9_.-]+\.(css|jpg|png|svg)|README\.txt')
PROTECTED=('rapports','model','.venv','jobs','traductions','cache.sqlite3','.update-backup')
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
 if provider not in ('groq','azure','telemetry') or action not in ('save','get','forget'):raise ValueError('Service invalide')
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

# Technical reports. The legacy updater only accepts the eight original files.
# No book text, unrestricted logs, URLs, filenames, account or model prompts.
import time,threading,uuid,platform,sys,statistics,base64,http.client
from collections import Counter,defaultdict
from datetime import datetime,timezone
from importlib.metadata import version as package_version
from functools import lru_cache

_COUNTERS=set("""segments|passages anticipés|phrases|cache|copiés|reprises|redécoupages|secours NLLB|signalés|non traduits|phrases courtes revérifiées|phrases courtes révisées|titres approfondis|mots reconstitués|mots revérifiés|mots révisés|renvois de sommaire|termes du glossaire respectés|termes du glossaire réimposés|termes du glossaire non appliqués|mises en forme replacées|mises en forme non replacées|style alignement|style typographie|style original|style texte|style chevauchement|style sans correspondance|paragraphes mixtes|paragraphes fusionnés|pages OCR|pages OCR en cache|pages en place|scans en place|pages en annexe|couvertures annotées|phrases reliées entre pages|mises en page incompatibles|en-têtes harmonisés|renvois indisponibles|passages locaux|admissibles|hors ligne requis|secours temporaire|jetons Groq|inchangés Groq|corrections Groq|hors budget Groq|budget lots Groq|caractères Microsoft|caractères estimés Microsoft|caractères mesurés Microsoft|caractères incertains Microsoft|extraits relus|corrections appliquées|corrections écartées|relecture indisponible|jetons entrée API|jetons sortie API|Relecture Groq|réponses Groq|réponses Microsoft|passages en attente|validation Groq|corrections proposées Groq|rejets mémorisés Microsoft""".split('|'))
_COUNTERS.update(x+' '+p for p in ('Groq','Microsoft') for x in ('requêtes','cache','Traduction','passages écartés','attente ms','nouvelles tentatives'))
_COUNTERS.update({'motifs conservés','choix multiples','alternatives retenues','phrases approfondies','phrases révisées','termes revérifiés',
 'termes harmonisés','termes observés','variantes à vérifier','indices à vérifier','relectures avec contexte',
 'alertes avant relecture','contrôle contextuel indisponible','anciennes alertes réexaminées'})
_PHASES=('setup','read','translate','azure','groq','local','layout','review','convert','save','reuse')
_REASONS=set('protected overlap remaining primary review invalid disabled network timeout rate server auth budget size deferred meter internal exhausted minute hour tokens retry vide contrôle balisage ajout lignes heure nombres inchangé écart omission répétition tronqué glossaire'.split())|{'non traduit'}
_REASONS.update({'signe','contexte','négation','chiffres ajoutés','caractère illisible','sigle','dérive','terminologie'})
_EXT=set('epub pdf txt html htm xhtml htmlz pptx docx srt odt md mobi azw3 rtf fb2'.split())
_STATUS=('terminé','erreur','annulé','en pause','interrompu')
_ENGINE=('opus','nllb','nllb13')
_METRICS=set('bytes pages characters paragraphs sentences unique_segments segment_characters cpu_seconds cpu_pct rss_mb gpu_pct ram_gb cores threads beam duration_s cpm inference_calls model_segments inference_seconds cache_hits workers done total month remaining hour minute glossary_count output_bytes output_pages'.split())
_VERSIONS=('python','ctranslate2','transformers','pymupdf','lxml','azure','groq')
def _enum(s,allowed):
 return s if isinstance(s,str) and s in allowed else 'unknown'
def _numbers_only(obj,allowed):
 return {k:round(v,4) for k,v in obj.items() if k in allowed and type(v) in (float,int) and -1<=v<=10**12}
def _clean_event(e):
 row=_numbers_only(e,('batch','status','code','attempt','chars','items','ms','retry_ms','billed','tokens','item','length'))
 row.update(service=_enum(e.get('service'),('azure','groq','local','openai','file')),
            event=_enum(e.get('event'),('wait','success','error','reject','fallback','split','skip','cache_error','route')))
 if 'reason' in e:row['reason']=_enum(e['reason'],_REASONS)
 return row

def clean_report(d):
 """Construct a closed schema. Called again on disk reads before network use."""
 def checked(name,pattern):
  v=d.get(name)
  return v if isinstance(v,str) and re.fullmatch(pattern,v) else 'unknown'
 versions={k:v for k,v in d.get('versions',{}).items() if k in _VERSIONS and isinstance(v,str)
           and (re.fullmatch(r'\d{1,4}(?:\.\d{1,4}){0,3}',v) or v=='gpt-oss-120b')}
 return dict(schema=1,id=checked('id',r'[0-9a-f]{32}'),date=checked('date',r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ'),
    version=checked('version',r'\d+\.\d+\.\d+'),versions=versions,
    status=_enum(d.get('status'),_STATUS),cause=_enum(d.get('cause'),('none','cancel','pause','restart','io','format','memory','runtime','engine','unexpected')),
    src=checked('src','[a-z]{3}_[A-Z][a-z]{3}'),dst=checked('dst','[a-z]{3}_[A-Z][a-z]{3}'),
    format=_enum(d.get('format'),_EXT),target=_enum(d.get('target'),_EXT),
    system=_enum(d.get('system'),('Windows','Linux','Darwin')),
    arch=_enum(d.get('arch'),('arm64','aarch64','amd64','x86_64','x86')),
    engine=_enum(d.get('engine'),_ENGINE),tier=_enum(d.get('tier'),('F0','S1','S2','S3','S4','off')),
    device=_enum(d.get('device'),('cuda','cpu','none')),
    services=[p for p in ('azure','groq','local','openai','file') if p in d.get('services',[])],
    flags={k:d.get('flags',{}).get(k) is True for k in ('ocr','bilingual','reused','resumed')},
    metrics=_numbers_only(d.get('metrics',{}),_METRICS),
    stages_s=_numbers_only(d.get('stages_s',{}),_PHASES),stats=_numbers_only(d.get('stats',{}),_COUNTERS),
    issues=_numbers_only(d.get('issues',{}),_REASONS|{'unknown'}),
    events=[_clean_event(e) for e in d.get('events',[])])
@lru_cache(maxsize=1)
def _packages():
 v={'python':platform.python_version()}
 for p in _VERSIONS[1:5]:
  try:v[p]=package_version(p)
  except Exception:pass
 return v

def _resources():
 m={'cores':os.cpu_count() or 0}
 try:
  import psutil
  m.update(rss_mb=round(psutil.Process().memory_info().rss/2**20),ram_gb=round(psutil.virtual_memory().total/2**30))
 except Exception:
  try:
   import resource
   m['rss_mb']=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(2**20 if sys.platform=='darwin' else 1024))
  except Exception:pass
 if 'rss_mb' not in m and sys.platform=='win32':
  try:
   import ctypes as c
   from ctypes import wintypes as wt
   class Memory(c.Structure):
    _fields_=[('size',wt.DWORD),('faults',wt.DWORD),('peak',c.c_size_t),('resident',c.c_size_t),('rest',c.c_size_t*6)]
   info=Memory();info.size=c.sizeof(info)
   handle=c.windll.kernel32.GetCurrentProcess
   handle.restype=wt.HANDLE
   if c.windll.psapi.GetProcessMemoryInfo(wt.HANDLE(handle()),c.byref(info),info.size):m['rss_mb']=round(info.resident/2**20)
  except Exception:pass
 return m

class RunTrace:
 def __init__(self):
  self.start=self.last=time.monotonic();self.cpu=time.process_time()
  self.times=Counter();self.stage='setup'
 def tick(self,stage):
  now=time.monotonic();self.times[self.stage]+=now-self.last
  self.last=now;self.stage=stage

def snapshot(j,status,rep,trace=None,perf=None,cause='none'):
 o=j.get('options',{});perf=perf or {};net=rep.get('en_ligne',{})
 metrics=_resources();metrics.update(rep.get('_document',{}))
 for k in ('inference_calls','model_segments','inference_seconds','cache_hits','workers'):
  if k in perf:metrics[k]=perf[k]
 if perf.get('device')=='cuda':
  try:
   import pynvml as nv
   nv.nvmlInit()
   try:metrics['gpu_pct']=nv.nvmlDeviceGetUtilizationRates(nv.nvmlDeviceGetHandleByIndex(0)).gpu
   finally:nv.nvmlShutdown()
  except Exception:pass
 live=net.get('mesures',{})
 for k in ('month','remaining','hour','minute'):
  if k in live:metrics[k]=live[k]
 elapsed=max(.0001,time.monotonic()-trace.start) if trace else j.get('elapsed',0)
 if trace:
  trace.tick(trace.stage);cpu=time.process_time()-trace.cpu
  metrics.update(cpu_seconds=cpu,cpu_pct=100*cpu/elapsed)
 metrics.update(threads=o.get('threads'),beam=o.get('beam'),glossary_count=len(o.get('glossary') or []),
                done=j.get('done',0),total=j.get('total',0),duration_s=elapsed)
 if status=='terminé' and elapsed:metrics['cpm']=round(60*metrics.get('characters',0)/elapsed)
 fmt=Path(j.get('name','')).suffix.lower().lstrip('.')
 services=rep.get('_active',j.get('services',[]))
 versions=dict(_packages())
 if 'azure' in services:versions['azure']='3.0'
 if 'groq' in services:versions['groq']='gpt-oss-120b'
 return clean_report(dict(id=j['trace_id'],date=j['trace_date'],version=j.get('trace_version',VERSION),
    status=status,cause=cause,versions=versions,metrics=metrics,stages_s=dict(trace.times) if trace else rep.get('_stages',{}),
    src=o.get('src'),dst=o.get('dst'),format=fmt,target=rep.get('_target',o.get('target') or fmt),
    system=platform.system(),arch=platform.machine().lower(),engine=o.get('kind'),
    device=perf.get('device','none'),tier=live.get('tier','off'),services=services,
    flags=dict(ocr=bool(o.get('ocr')),bilingual=bool(o.get('bilingual')),reused=bool(perf.get('document_reused')),resumed=bool(j.get('attempt',1)>1)),
    stats={} if perf.get('document_reused') else rep.get('stats',{}),
    events=net.get('journal',[])+rep.get('_checks',[]),issues=Counter(_enum(x.get('type'),_REASONS) for x in rep.get('issues',[]) if isinstance(x,dict))))
def _atomic(path,d):
 path.parent.mkdir(parents=True,exist_ok=True)
 raw=json.dumps(d,ensure_ascii=False,sort_keys=True,allow_nan=False,indent=1)
 fd,tmp=tempfile.mkstemp(dir=path.parent)
 try:
  with os.fdopen(fd,'w',encoding='utf-8') as f:f.write(raw)
  os.replace(tmp,path)
 finally:Path(tmp).unlink(missing_ok=True)
def _rel(d):
 if any(d[k]=='unknown' for k in ('date','id','version')):raise ValueError('format')
 return Path(d['date'][:4])/d['date'][5:7]/d['version']/(d['id']+'.json')
def _read_report(p):
 if p.is_symlink() or p.stat().st_size>8_000_000:raise ValueError('taille')
 raw=json.loads(p.read_bytes())
 d=clean_report(raw)
 if d!=raw or list(_rel(d).parts)!=list(p.parts[-4:]):raise ValueError('schéma')
 return d
def history(root):
 for p in sorted(Path(root).glob('????/??/*/*.json'),reverse=True):
  try:yield _read_report(p)
  except (OSError,ValueError,TypeError,KeyError,AttributeError,RecursionError):continue

def analyse(reports):
 """Cold comparisons by pair, file type and processing route. No semantic scores."""
 groups=defaultdict(list);errors=Counter();rejections=Counter();stage=Counter()
 versions=defaultdict(list);engines=defaultdict(Counter);results=[];advice=[]
 for r in reports:
  v=r['version'];m=r['metrics'];f=r['flags'];stats=r['stats']
  versions[v].append(r)
  mode='+'.join(r['services']) or 'local'
  if r['cause'] not in ('none','pause','cancel'):
   errors[('travail',0,r['cause'])]+=1
  for e in r['events']:
   k=e['service'];reason=e.get('reason','unknown')
   if e['event']=='error':errors[(k,e.get('status',0),reason)]+=1
   if e['event']=='reject':
    rejections[(k,reason)]+=1;engines[k]['rejets']+=1
   if e['event']=='wait':engines[k]['attente ms']+=e.get('ms',0)
   if e['event']=='success':
    engines[k]['réponses']+=e.get('items',0);engines[k]['lots']+=1;engines[k]['caractères']+=e.get('chars',0);engines[k]['réseau ms']+=e.get('ms',0)
  for provider,c in [('azure','Traduction Microsoft'),('groq','Traduction Groq'),('local','passages locaux')]:
   engines[provider]['passages']+=stats.get(c,stats.get('segments',0) if provider=='local' and not r['services'] else 0)
  for name in ('alternatives retenues','phrases révisées','termes harmonisés'):
   engines['local'][name]+=stats.get(name,0)
  engines['groq']['avec contexte']+=stats.get('relectures avec contexte',0)
  engines['groq']['relus']=engines['groq']['relus']+stats.get('Relecture Groq',0)
  engines['groq']['corrigés']+=stats.get('corrections Groq',0)
  if f['reused'] or f['resumed'] or any(stats.get(x) for x in ('cache','cache Microsoft','cache Groq','pages OCR en cache')):continue
  if r['status']!='terminé' or not m.get('cpm'):continue
  stage.update(r['stages_s'])
  bucket=len(str(int(m.get('characters',0))))-1
  config=(r['src'],r['dst'],r['format'],r['target'],mode,r['engine'],r['tier'],m.get('beam'),m.get('threads'),r['system'],bucket)
  groups[config,v].append(m['cpm'])
 def byver(v):return tuple(int(i) for i in v.split('.'))
 summary=[];winners=defaultdict(list)
 for v in sorted(versions,key=byver):
  rows=versions[v];ok=[x for x in rows if x['status']=='terminé']
  rates=[x['metrics']['cpm'] for x in ok if x['metrics'].get('cpm') and not x['flags']['reused']]
  fails=sum(x['status']=='erreur' for x in rows)
  summary.append(dict(version=v,essais=len(rows),terminés=len(ok),échecs=fails,
     **{'interruptions':len(rows)-len(ok)-fails,'moyenne car/min hors réutilisation':round(statistics.mean(rates)) if rates else None,
     'échecs % hors interruptions':round(100*fails/(fails+len(ok)),1) if fails+len(ok) else None}))
 previous={}
 for (cfg,v),values in sorted(groups.items(),key=lambda x:byver(x[0][1])):
  med=round(statistics.median(values));prev=previous.get(cfg)
  gain=round(100*(med/prev-1),1) if prev and len(values)>=3 else None
  name=' → '.join(cfg[:2])+' · '+cfg[2]+' → '+cfg[3]
  label=f'{cfg[4]} / {cfg[5]} / {cfg[6]} / b{cfg[7]} / {cfg[8]} threads'
  results.append(dict(version=v,livre=name,configuration=label,système=cfg[9],taille='10^'+str(cfg[10]),n=len(values),
                      **{'médiane car/min':med,'évolution %':gain}))
  if len(values)>=3:
   previous[cfg]=med
   winners[name,cfg[9],cfg[10],v].append((med,label))
   if gain is not None and gain < -10:advice.append(f'{name} · {label} · {v} : vérifier le ralentissement de {abs(gain)} % à froid.')
 for (name,system,size,v),opts in winners.items():
  if len(opts)>1:
   med,label=max(opts)
   advice.append(f'{name} · {system} · 10^{size} caractères · {v} · meilleur débit observé à froid pour {label} ({med} car/min).')
 if len(summary)>1:
  a,b=summary[-2:]
  if min(a['terminés']+a['échecs'],b['terminés']+b['échecs'])>=3:
   d=b['échecs % hors interruptions']-a['échecs % hors interruptions']
   advice.append(f"Variation des échecs entre les deux dernières versions, tous profils confondus : {d:+.1f} points.")
 for k,fields in engines.items():
  if fields['réponses']:
   fields['rejets %']=round(100*fields['rejets']/fields['réponses'],1)
   if fields['réponses']>=20 and fields['rejets %']>=20:
    advice.append(f"{k} · {fields['rejets %']} % de rejets. Vérifier les faux positifs sur un échantillon avant de modifier les contrôles.")
 if stage:advice.append('Étape cumulée la plus longue à froid, attentes comprises · '+stage.most_common(1)[0][0])
 if errors:advice.append('Incident à examiner en premier · '+' / '.join(map(str,errors.most_common(1)[0][0])))
 if rejections:advice.append('Vérifier sur les textes le contrôle le plus déclenché · '+' / '.join(rejections.most_common(1)[0][0])+'. Un rejet peut être justifié.')
 return dict(versions=summary,profils=results,moteurs=[dict(service=k,**v) for k,v in engines.items()],
   incidents=[dict(service=k,http=h,motif=r,n=n) for (k,h,r),n in errors.most_common()],
   rejets=[dict(service=k,motif=r,n=n) for (k,r),n in rejections.most_common()],recommandations=advice)

# All requests go to a fixed API host. The token exists only in the system
# credential store / gh and in the Authorization header. Never follow redirects.
_TELEMETRY='PolyGLT-Telemetry'
class SyncError(Exception):pass

def _github(token,method,path,body=None):
 if not re.fullmatch('[A-Za-z0-9_]{12,512}',token):raise SyncError('Identifiant GitHub invalide')
 conn=http.client.HTTPSConnection('api.github.com',timeout=15)
 try:
  payload=None if body is None else json.dumps(body).encode()
  accept='application/vnd.github.object+json' if method=='GET' and '/contents/' in path else 'application/vnd.github+json'
  conn.request(method,path,body=payload,headers={'User-Agent':'PolyGLT','Accept':accept,
      'Content-Type':'application/json','Authorization':'Bearer '+token})
  res=conn.getresponse();data=res.read(1500001)
  if res.status not in (200,201):return res.status,{}
  if len(data)>1500000:raise SyncError('Réponse GitHub trop grande')
  return res.status,json.loads(data)
 except (OSError,http.client.HTTPException,ValueError):raise SyncError('Connexion GitHub indisponible') from None
 finally:conn.close()

def _gh_token():
 import subprocess
 exe=shutil.which('gh')
 if not exe:raise SyncError('GitHub CLI non installé')
 try:
  return subprocess.check_output([exe,'auth','token','--hostname','github.com'],timeout=8,
    stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,cwd=str(Path.home()),text=True,
    env={k:v for k,v in os.environ.items() if k not in ('GH_TOKEN','GITHUB_TOKEN','GH_HOST')}).strip()
 except Exception:raise SyncError('GitHub CLI non connecté') from None

def _repo(token,pin=None,create=False):
 status,who=_github(token,'GET','/user')
 owner=who.get('login','')
 if status!=200 or not re.fullmatch('[A-Za-z0-9-]{1,39}',owner) or not who.get('id'):
  raise SyncError('Compte GitHub inaccessible · HTTP '+str(status))
 name=owner+'/'+_TELEMETRY
 path='/repos/'+name
 status,r=_github(token,'GET',path)
 if status==404 and create and pin is None:
  status,r=_github(token,'POST','/user/repos',dict(name=_TELEMETRY,private=True,auto_init=True,has_issues=False,has_wiki=False))
 if status not in (200,201):raise SyncError('Dépôt privé inaccessible ou absent · HTTP '+str(status))
 if (r.get('private') is not True or r.get('visibility')!='private' or r.get('fork') or r.get('archived')
    or r.get('full_name','').lower()!=name.lower() or r.get('owner',{}).get('id')!=who['id']
    or type(r.get('id'))!=int or (pin is not None and r['id']!=pin)):
  raise SyncError('Dépôt non privé ou identité modifiée · envoi bloqué')
 if r.get('permissions',{}).get('push') is False:raise SyncError('Écriture GitHub non autorisée')
 return path,r['id']

def _transfer(token,pin,d,delete=False):
 d=clean_report(d)
 path=_repo(token,pin)[0]+'/contents/'+_rel(d).as_posix()
 payload=json.dumps(d,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
 if len(payload)>8000000:raise ValueError('taille')
 code,obj=_github(token,'GET',path)
 if code==200:
  if obj.get('encoding')=='none':
   # Above 1 MiB the Contents API omits the body. Compare the Git object ID.
   oid=hashlib.sha1(b'blob '+str(len(payload)).encode()+b'\0'+payload,usedforsecurity=False).hexdigest()
   same=obj.get('sha')==oid and obj.get('size')==len(payload)
  else:same=base64.b64decode(obj.get('content',''))==payload
  if obj.get('type')!='file' or not same:
   raise SyncError('Conflit de rapport · aucune substitution')
  if not delete:return
  method='DELETE';body=dict(message='Supprimer un rapport technique',sha=obj['sha'])
 elif code==404 and not delete:
  method='PUT';body=dict(message='Rapport technique PolyGLT',content=base64.b64encode(payload).decode('ascii'))
 else:raise SyncError('Vérification GitHub impossible · HTTP '+str(code))
 code,_=_github(token,method,path,body)
 if code not in (200,201):raise SyncError('Écriture GitHub impossible · HTTP '+str(code))

class Telemetry:
 """The local file is the durable outbox. Only an explicit link can start the network worker."""
 def __init__(self,root):
  self.path=Path(root)/'rapports';self.cfg=self.path/'.settings'
  self.lock=threading.RLock();self.signal=threading.Event()
  self.worker=None;self.message='';self.pin=None;self.mode=None;self.enabled=True
  if self.cfg.exists():
   try:
    opts=json.loads(self.cfg.read_bytes());self.enabled=opts['local'] is True
    if self.enabled and opts.get('mode') in ('gh','vault') and type(opts.get('pin'))==int:
     self.mode=opts['mode'];self.pin=opts['pin'];self._start()
   except Exception:self.message='Configuration invalide · synchronisation suspendue'
 def _store(self):
  _atomic(self.cfg,dict(local=self.enabled,pin=self.pin,mode=self.mode))
 def _start(self):
  if not self.worker or not self.worker.is_alive():
   self.worker=threading.Thread(target=self._loop,name='PolyGLT-sync',daemon=True);self.worker.start()
  self.signal.set()
 def connect(self,token=None):
  use_cli=token is None
  if use_cli:token=_gh_token()
  _,pin=_repo(token,create=use_cli)
  with self.lock:
   if not self.enabled:raise SyncError('Historique désactivé')
   if self.pin is not None and pin!=self.pin:raise SyncError('Dépôt différent de la première connexion')
   if not use_cli:service_secret('telemetry','save',{'key':token})
   self.pin=pin;self.mode='gh' if use_cli else 'vault'
   try:self._store()
   except OSError:self.mode=None;raise
   self.message='Dépôt privé vérifié';self._start()
 def disable(self,local=True):
  with self.lock:
   old=self.mode;self.mode=None;self.enabled=local;self._store();self.signal.set()
   if old=='vault':service_secret('telemetry','forget')
   self.message='Synchronisation désactivée'
 def begin(self,j):
  j['trace_id']=uuid.uuid4().hex;j['trace_date']=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
  j['trace_version']=VERSION;j['attempt']=j.get('attempt',0)+1
  j['trace_collect']=self.enabled
 def save(self,j,status,rep,trace=None,perf=None,cause='none'):
  if not self.enabled or not j.get('trace_collect'):return
  try:
   d=snapshot(j,status,rep,trace,perf,cause)
   path=self.path/_rel(d)
   if not path.exists():_atomic(path,d)
   self.signal.set()
  except Exception:self.message='Écriture du rapport impossible · vérifier le disque'
 def pending(self):
  for p in sorted(self.path.glob('????/??/*/*.json')):
   if not p.with_suffix('.sent').exists():yield p
 def _key(self):
  if self.mode=='gh':return _gh_token()
  if self.mode=='vault':return (service_secret('telemetry') or {}).get('key','')
  raise SyncError('Connexion suspendue')
 def send(self,p,delete=False):
  # Only the background thread or an explicit removal uses the network.
  # Never take the translation queue lock.
  if not self.enabled or not self.mode:return False
  pin=self.pin;d=_read_report(p);token=self._key()
  if not self.mode or self.pin!=pin or not p.exists():return False
  _transfer(token,pin,d,delete)
  if not delete and p.exists():_atomic(p.with_suffix('.sent'),pin)
  return True
 def remove(self,d,remote=False):
  p=self.path/_rel(clean_report(d))
  if remote and not self.send(p,True):raise SyncError('Connexion requise pour le retrait distant')
  p.unlink(missing_ok=True);p.with_suffix('.sent').unlink(missing_ok=True)
 def _loop(self):
  backoff=5
  while True:
   self.signal.wait(300);self.signal.clear()
   if not self.enabled or not self.mode:continue
   failed=False
   try:
    for p in self.pending():
     if not self.enabled or not self.mode:break
     try:
      if self.send(p):self.message='Dernier rapport synchronisé'
     except SyncError:raise
     except (ValueError,TypeError,AttributeError,RecursionError):
      self.message='Rapport non conforme ignoré';continue
     if self.signal.wait(1):break
   except SyncError as ex:self.message=str(ex);failed=True
   except Exception:self.message='Synchronisation suspendue · reprise automatique';failed=True
   if failed:
    # Newly completed jobs must not turn a remote outage into a busy loop.
    until=time.monotonic()+backoff
    while self.mode and time.monotonic()<until:time.sleep(min(1,max(0,until-time.monotonic())))
    backoff=min(900,backoff*2);self.signal.set()
   else:backoff=5
