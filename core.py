"""POLYGLOT translation core: engines, sentence segmentation, quality guards, cache, EPUB/PDF/TXT."""
import subprocess, platform, tempfile, time, threading, io, re, zipfile, sqlite3, hashlib, json, os, copy, unicodedata
from collections import Counter
from pathlib import Path
from lxml import etree
import fitz

NAMES=dict(zip('deu fra eng lin kon swh spa ita por nld arb jpn zho rus pol ukr ron ell swe dan fin ces hun tur kor vie hin heb zul yor'.split(),'Allemand Français Anglais Lingala Kikongo Swahili Espagnol Italien Portugais Néerlandais Arabe Japonais Chinois Russe Polonais Ukrainien Roumain Grec Suédois Danois Finnois Tchèque Hongrois Turc Coréen Vietnamien Hindi Hébreu Zoulou Yoruba'.split()))
def label(code): return NAMES.get(code[:3],code)+' · '+code
ISO1=dict(zip('deu fra eng lin kon swh spa ita por nld arb jpn zho rus pol ukr ron ell swe dan fin ces hun tur kor vie hin heb zul yor'.split(),'de fr en ln kg sw es it pt nl ar ja zh ru pl uk ro el sv da fi cs hu tr ko vi hi he zu yo'.split()))
def bcp47(code):
 """fra_Latn -> fr (EPUB readers need BCP 47 for hyphenation and text-to-speech)."""
 base=code.split('_')[0]
 return ISO1.get(base[:3],base)

# ---------------------------------------------------------------------------
# Specialised engines (OPUS-MT / MarianMT converted for CTranslate2).
# Only entries downloaded and tested with a real translation are listed.
# 'dir' is relative to model/ ; de-fr keeps its historical folder for compatibility.
# ---------------------------------------------------------------------------
SPECIALISTS={
 ('deu_Latn','fra_Latn'):dict(dir='opus-de-fr',repo='michaelfeil/ct2fast-opus-mt-de-fr',rev='7c082816285d26d7b4a72a8f4b3777115a440499',size=155),
 ('fra_Latn','deu_Latn'):dict(dir='opus-fr-de',repo='michaelfeil/ct2fast-opus-mt-fr-de',rev='d96bf21d46ae169a1e095ae5fc9ec2733b1ba0d8',size=155),
 ('eng_Latn','fra_Latn'):dict(dir='opus-en-fr',repo='michaelfeil/ct2fast-opus-mt-en-fr',rev='55bcef18761227161433d86b81bbbcd9d813b429',size=153),
 ('fra_Latn','eng_Latn'):dict(dir='opus-fr-en',repo='michaelfeil/ct2fast-opus-mt-fr-en',rev='cb3b2d680bf35591a508d8479e2c99c44e281ef3',size=153),
 ('spa_Latn','fra_Latn'):dict(dir='opus-es-fr',repo='ooeoeo/opus-mt-es-fr-ct2-float16',rev='7d5b22e90d6df5cddf7c5e0b90af68630a04eb8d',size=171),
 ('fra_Latn','spa_Latn'):dict(dir='opus-fr-es',repo='ooeoeo/opus-mt-fr-es-ct2-float16',rev='9beae49a1d2785f0f316f2fb28af81d3099678a1',size=171),
 ('ita_Latn','fra_Latn'):dict(dir='opus-it-fr',repo='ooeoeo/opus-mt-it-fr-ct2-float16',rev='16ec9fa02b881c46a1f2db84c23d3ebd4dbd3af2',size=153),
 ('arb_Arab','fra_Latn'):dict(dir='opus-ar-fr',repo='ooeoeo/opus-mt-ar-fr-ct2-float16',rev='374fea10753b51f5f328d12bf3258dd85692df55',size=160),
 ('fra_Latn','arb_Arab'):dict(dir='opus-fr-ar',repo='ooeoeo/opus-mt-fr-ar-ct2-float16',rev='84c44f921026dc69478eac8b6fc55e975425360f',size=158,prefix='>>ara<<'),
}
# Not available as a tested CTranslate2 OPUS-MT model: fra->ita, por<->fra. NLLB handles them.
OPUS_PAIR=('deu_Latn','fra_Latn')
OPUS_REPO=SPECIALISTS[OPUS_PAIR]['repo']
CACHE_VERSION='v3'   # v3: sentence-level cache entries (v2 was paragraph/node level)

def specialist_ready(root,pair):
 spec=SPECIALISTS.get(tuple(pair))
 return bool(spec) and (Path(root)/'model'/spec['dir']/'ready').is_file()

def installed_specialists(root):
 return {pair for pair in SPECIALISTS if specialist_ready(root,pair)}

def physical_cores():
 if platform.system()=='Darwin':
  try:return max(1,int(subprocess.check_output(['sysctl','-n','hw.physicalcpu'],text=True,timeout=2)))
  except (OSError,ValueError,subprocess.SubprocessError):pass
 return max(1,(os.cpu_count() or 2)//2)

def _sysctl(name):
 try:return subprocess.check_output(['sysctl','-n',name],text=True,timeout=2).strip()
 except (OSError,subprocess.SubprocessError):return ''

def hardware():
 """Best-effort hardware diagnosis (no dependency). Missing values are None, never guessed."""
 info={'cpu':platform.processor() or platform.machine(),'physical':physical_cores(),'logical':os.cpu_count(),'ram_gb':None,'free_gb':None,'avx2':None}
 if platform.system()=='Darwin':
  info['cpu']=_sysctl('machdep.cpu.brand_string') or info['cpu']
  mem=_sysctl('hw.memsize');info['ram_gb']=round(int(mem)/2**30,1) if mem.isdigit() else None
  feats=(_sysctl('machdep.cpu.leaf7_features')+' '+_sysctl('machdep.cpu.features')).upper()
  info['avx2']=('AVX2' in feats) if feats.strip() else (platform.machine()=='arm64' and None)
  try:
   vm=subprocess.check_output(['vm_stat'],text=True,timeout=2)
   page=int(re.search(r'page size of (\d+)',vm).group(1))
   pages=sum(int(re.search(rf'{k}:\s+(\d+)',vm).group(1)) for k in ('Pages free','Pages inactive','Pages speculative'))
   info['free_gb']=round(pages*page/2**30,1)
  except (OSError,subprocess.SubprocessError,AttributeError,ValueError):pass
 elif Path('/proc/meminfo').is_file():
  m=dict(re.findall(r'(\w+):\s+(\d+)',Path('/proc/meminfo').read_text()))
  info['ram_gb']=round(int(m.get('MemTotal',0))/2**20,1);info['free_gb']=round(int(m.get('MemAvailable',0))/2**20,1)
  try:
   cpu=Path('/proc/cpuinfo').read_text();info['avx2']=' avx2' in cpu
   info['cpu']=re.search(r'model name\s*:\s*(.*)',cpu).group(1)
  except (OSError,AttributeError):pass
 return info

# Measured quality, chrF on FLORES-200 devtest (300 sentences, beam 1, POLYGLOT 1.1 pipeline): (OPUS-MT, NLLB-600M).
# Speed on the same text: OPUS-MT is 4.6x to 7.9x faster and needs ~0.45 GB of RAM instead of ~1.7 GB.
CHRF={('deu_Latn','fra_Latn'):(59.7,60.5),('fra_Latn','deu_Latn'):(55.9,54.5),('eng_Latn','fra_Latn'):(68.1,68.6),
      ('fra_Latn','eng_Latn'):(66.1,67.2),('spa_Latn','fra_Latn'):(55.9,56.5),('fra_Latn','spa_Latn'):(52.0,52.1),
      ('ita_Latn','fra_Latn'):(59.4,59.4),('arb_Arab','fra_Latn'):(53.6,55.8),('fra_Latn','arb_Arab'):(47.8,46.2)}

def engine_choice(src,dst,quality,installed,selection='Automatique'):
 """Return 'nllb' or 'opus'. `installed` is a set of installed pairs (a bool means de→fr only).
 Automatique/Rapide: the specialist. Équilibré: the specialist unless NLLB measured >0.5 chrF better.
 Approfondi: the best measured quality (tie -> specialist, much faster)."""
 if selection=='NLLB':return 'nllb'
 pairs=({OPUS_PAIR} if installed else set()) if isinstance(installed,bool) else set(installed)
 if (src,dst) not in pairs:return 'nllb'
 if selection=='OPUS-MT' or quality in ('Automatique','Rapide'):return 'opus'
 opus,nllb=CHRF.get((src,dst),(0,1))
 if quality=='Équilibré':return 'opus' if opus>=nllb-0.5 else 'nllb'
 return 'opus' if opus>=nllb else 'nllb'

def languages(model):
 from transformers import AutoTokenizer
 tok=AutoTokenizer.from_pretrained(str(model),local_files_only=True)
 return sorted(x for x in tok.get_vocab() if re.fullmatch(r'[a-z]{3}_[A-Z][a-z]{3}',x))

# ---------------------------------------------------------------------------
# Sentence segmentation. Both engines are trained on sentences: whole paragraphs
# make NLLB drop sentences, and fragments make both engines hallucinate.
# ---------------------------------------------------------------------------
ABBREVIATIONS=set('''z.b d.h u.a usw bzw vgl ca etc evtl ggf sog s.o s.u u.ä o.ä z.t bspw insb nr bd bde hrsg jh jhd jhdt
dr prof hr hrn fr frl st kap abs anm abb aufl ausg bearb ders ebd ff geb gest hl lat griech mio mrd n.chr v.chr
resp sp tab u.v.m vol vs zit mr mrs ms mme mlle mgr cf pp éd env ibid op cit art no nos sr sra srta ud uds av
e.g i.e approx dept fig figs jr sen sig ss tel'''.split())
_CLOSERS='"\'»«“”’‘)]'
_OPENERS='"\'„“«»‚‘(['
_ENDERS='.!?…'

def _boundary(text,a,b,lines):
 """Is the whitespace run text[a:b] a sentence boundary?"""
 if a==0 or b>=len(text):return False
 run=text[a:b]
 if lines and '\n' in run:
  # plain text: blank line, short line (heading, verse) or line ending a sentence
  if run.count('\n')>=2:return True
  line=text[:a].rsplit('\n',1)[-1]
  if len(line.strip())<40 or text[a-1] in _ENDERS+':;'+_CLOSERS:return True
 i=a
 while i>0 and text[i-1] in _CLOSERS:i-=1
 if i==0 or text[i-1] not in _ENDERS:return False
 nxt=text[b]
 if not (nxt.isupper() or nxt in _OPENERS or nxt in '¿¡'):return False
 if text[i-1]=='.' and (i<2 or text[i-2]!='.'):
  words=text[:i-1].split()
  word=words[-1].lstrip(_OPENERS).lower() if words else ''
  if not word or len(word)==1 or word.isdigit() or word in ABBREVIATIONS:return False   # initials, ordinals, z. B.
  if re.fullmatch(r'[ivxlcdm]{1,5}',word):return False                                   # II. Band, Ludwig XIV. Er
  if re.fullmatch(r'(\w\.)+\w',word):return False                                        # z.B / d.h
 return True

def split_sentences(text,lines=True):
 """Lossless split: returns ([(separator, sentence)], tail) with ''.join(sep+s)+tail == text."""
 lead=len(text)-len(text.lstrip());end=len(text.rstrip())
 if end<=lead:return [],text
 pieces=[];start=lead;sep=text[:lead]
 for m in re.finditer(r'\s+',text[:end]):
  a,b=m.span()
  if a<=lead:continue
  if _boundary(text,a,b,lines):
   pieces.append((sep,text[start:a]));sep=text[a:b];start=b
 for part in re.split(r'(?<=[。！？])(?=\S)',text[start:end]):   # CJK full stops use no space
  if part:pieces.append((sep,part));sep=''
 return pieces,text[end:]

def needs_model(s):
 """Only text with letters goes to the model; punctuation, numbers, URLs and roman numerals are copied."""
 t=s.strip()
 if not re.search(r'[^\W\d_]',t):return False
 if re.fullmatch(r'[IVXLCDM]+\.?|[ivxlcdm]+\.',t):return False
 if re.fullmatch(r'(https?://|www\.)\S+|[\w.+-]+@[\w-]+\.[\w.]+',t):return False
 return True

# The tokenizers of both engines (OPUS-MT and NLLB) map „ “ ” ‚ ‘ ’ « » – — to <unk>:
# their training data was punctuation-normalised. Feed them the same normalisation,
# then restore the target language's typography.
_PUNCT_IN=str.maketrans({'„':'"','“':'"','”':'"','‟':'"','«':'"','»':'"','‹':"'",'›':"'",'‚':"'",'‘':"'",'’':"'",'‛':"'",'–':'-','—':'-','―':'-','‐':'-','‑':'-','−':'-'})
def model_input(s):return s.translate(_PUNCT_IN)
_QUOTES={'fra':('«\u00a0','\u00a0»'),'spa':('«','»'),'ita':('«','»'),'por':('«','»'),'deu':('„','“'),'eng':('“','”'),'nld':('“','”')}
_CLITIC=r'(?:ce|ci|là|il|ils|elle|elles|on|je|tu|nous|vous|le|la|les|lui|leur|moi|toi|y|en|t|même|mêmes|être|à|dire|vis|delà|dessus|dessous|bas|haut|uns|unes)'
def restore_typography(src,out,dst):
 lang=dst[:3]
 if lang=='fra' and not re.search(r'[-–—‐‑]',src):
  out=re.sub(r'(?<=\w) - (?='+_CLITIC+r'\b)','-',out)         # "Est - ce" -> "Est-ce"
 if re.search(r'[–—]',src):out=re.sub(r'(?<=\S) - (?=\S)',' – ',out)
 if re.search(r'[„“”«»]',src) and lang in _QUOTES:
  o,c=_QUOTES[lang]
  out=re.sub(r'(^|(?<=[\s(\[]))"\s*',lambda m:m.group(1)+o,out)    # opening: start or after space
  out=re.sub(r'\s*"',c,out)                                          # remaining: closing
 return out

_CJK=re.compile(r'[぀-ヿ㐀-鿿가-힯฀-๿]')
def quality_problem(src,out,ended=True):
 """Return a problem code or None. Detects gross failures only (never style)."""
 if not ended:return 'tronqué'
 if not out.strip():return 'vide'
 w=out.lower().split()
 if len(w)>=8:
  g,n=Counter(zip(w,w[1:],w[2:])).most_common(1)[0]
  sw=src.lower().split()
  if n>=3 and n>Counter(zip(sw,sw[1:],sw[2:])).get(g,0)+1:return 'répétition'
 m=re.search(r'(.{2,40}?)\1{4,}',out.lower())
 if m and m.group(1)*5 not in src.lower() and not re.fullmatch(r'[\W_]+',m.group(1)):return 'répétition'
 if not _CJK.search(src) and not _CJK.search(out):
  r=len(out)/max(1,len(src))
  if len(src)>=25 and r<0.4:return 'omission'
  if (len(src)>=8 and r>2.8) or (len(src)<8 and len(out)>40):return 'ajout'
 def numbers(t):return Counter(re.sub(r'[\s\u00a0\u202f.,\']','',n) for n in re.findall(r"\d{1,3}(?:[\s\u00a0\u202f.,']\d{3})+(?!\d)|\d+",t))
 if numbers(src)-numbers(out):return 'nombres'
 return None

def new_report():
 return {'stats':Counter(),'issues':[]}

class Interrupted(Exception):
 """Raised between batches on pause/cancel. Finished batches are already in the cache."""

class Engine:
 def __init__(self,model,cache,kind="nllb",threads=None,pair=None):
  import ctranslate2
  from transformers import AutoTokenizer
  self.kind=kind
  if kind=='opus':
   from transformers import MarianTokenizer
   self.tok=MarianTokenizer.from_pretrained(str(model),local_files_only=True)
   self.codes=list(pair or OPUS_PAIR)
   spec=SPECIALISTS.get(tuple(self.codes),{})
   self.prefix=spec.get('prefix','')             # multi-target Marian models need >>lang<<
   self.engine_id='opus-de-fr-7c08281' if tuple(self.codes)==OPUS_PAIR else f"{spec.get('dir','opus')}-{spec.get('rev','?')[:7]}"
  else:
   self.tok=AutoTokenizer.from_pretrained(str(model),local_files_only=True)
   self.codes=sorted(x for x in self.tok.get_vocab() if re.fullmatch(r'[a-z]{3}_[A-Z][a-z]{3}',x))
   self.engine_id='nllb'
  self.threads=threads or min(8,physical_cores())
  self.tr=ctranslate2.Translator(str(model),device='cpu',compute_type='int8',intra_threads=self.threads)
  self.cache=cache
  self.lock=threading.RLock()
 def translate(self,text,src,dst,beam=4):
  return self.translate_many([text],src,dst,beam)[0]
 def translate_many(self,texts,src,dst,beam=1,progress=lambda a,b:None,report=None,stop=None):
  # Tokenizer source language is mutable; serialize jobs sharing the engine.
  with self.lock:
   return _translate_many(self,texts,src,dst,beam,progress,report,stop)

def _translate_many(self,texts,src,dst,beam,progress,report=None,stop=None):
 report=report if report is not None else new_report()
 stats=report['stats']
 if src==dst:
  progress(len(texts),len(texts));return list(texts)
 if src not in self.codes or dst not in self.codes:raise ValueError('Langue non disponible')
 kind=getattr(self,"kind","nllb")
 if kind=="opus" and [src,dst]!=list(self.codes):raise ValueError("OPUS-MT : paire de langues non couverte par ce moteur")
 if kind=="nllb":self.tok.src_lang=src
 engine_id=getattr(self,'engine_id','nllb' if kind=='nllb' else 'opus-de-fr-7c08281')
 limit=240 if kind=='opus' else 400          # source tokens per model call
 hard=480 if kind=='opus' else 768           # Marian: 512 positions; NLLB: 1024
 eos=getattr(self.tok,'eos_token','</s>')
 def key(s):
  return hashlib.sha256(json.dumps([CACHE_VERSION,engine_id,src,dst,beam,s],ensure_ascii=False).encode()).hexdigest()
 prefix=getattr(self,'prefix','')
 def tokens(s):return self.tok.convert_ids_to_tokens(self.tok.encode((prefix+' ' if prefix else '')+model_input(s)))
 def halves(s):
  """Cut near the middle, preferring punctuation, never inside a word. None if impossible."""
  ends=[m.end() for m in re.finditer(r'\S+\s+',s)]
  if not ends:return None
  mid=len(s)/2
  punct=[e for e in ends if re.search(r'[,;:—–)]\s+$',s[:e]) and abs(e-mid)<=len(s)*0.3]
  cut=min(punct or ends,key=lambda e:abs(e-mid))
  a,b=s[:cut].strip(),s[cut:].strip()
  return (a,b) if a and b else None
 def infer(toks,b=None,max_len=None,**extra):
  opts={'target_prefix':[[dst]]*len(toks)} if kind=='nllb' else {}
  # Output budget follows the input: a degenerate loop stops early instead of running to the limit.
  max_len=max_len or min(hard,3*max(len(t) for t in toks)+20)
  res=self.tr.translate_batch(toks,beam_size=b or beam,max_decoding_length=max_len,max_input_length=hard+32,return_end_token=True,max_batch_size=2048,batch_type='tokens',**opts,**extra)
  outs=[]
  for r in res:
   h=list(r.hypotheses[0])
   if kind=='nllb' and h and h[0]==dst:h=h[1:]
   ended=bool(h) and h[-1]==eos
   if ended:h=h[:-1]
   outs.append((self.tok.decode(self.tok.convert_tokens_to_ids(h),skip_special_tokens=True).strip(),ended))
  return outs
 def safe_infer(toks,**kw):
  try:return infer(toks,**kw)
  except RuntimeError as ex:
   if 'position' not in str(ex).lower():raise
   if len(toks)==1:return [('',False)]
   return [safe_infer([t],**kw)[0] for t in toks]
 def repair(s,out,problem,depth=0):
  """Second chance for a suspicious sentence: wider beam, then split; else keep the best and flag it."""
  stats['reprises']+=1
  out2,ended2=safe_infer([tokens(s)],b=max(beam,4),max_len=hard,repetition_penalty=1.15)[0]
  p2=quality_problem(s,out2,ended2)
  if p2 is None:return out2
  if p2!='nombres' and depth<3:
   h=halves(s)
   if h:
    stats['redécoupages']+=1
    return ' '.join(translate_piece(x,depth+1) for x in h)
  for o,p in ((out2,p2),(out,problem)):
   if p not in ('tronqué','vide','répétition','ajout') and o.strip():   # never keep invented text
    report['issues'].append({'type':p,'source':s,'sortie':o});stats['signalés']+=1
    return o
  # Nothing usable: keep the original text rather than lose or invent content.
  report['issues'].append({'type':'non traduit','source':s,'sortie':s});stats['non traduits']+=1
  return s
 def translate_piece(s,depth=0):
  if not needs_model(s):return s
  if len(tokens(s))>limit:
   h=halves(s)
   if h:return ' '.join(translate_piece(x,depth) for x in h)
  out,ended=safe_infer([tokens(s)])[0]
  p=quality_problem(s,out,ended)
  return out if p is None else repair(s,out,p,depth)
 def plan(s):
  """[('copy', text) | ('model', [units])] for one text; units are normalised sentences."""
  pieces,tail=split_sentences(s)
  out=[]
  for sep,sent in pieces:
   out.append(('copy',sep))
   norm=' '.join(sent.split())
   if not needs_model(norm):out.append(('copy',sent));stats['copiés']+=1;continue
   stack=[norm];units=[]
   while stack:
    u=stack.pop(0)
    if len(tokens(u))>limit:
     h=halves(u)
     if h:stack[0:0]=list(h);continue
    units.append(u)
   out.append(('model',units))
  out.append(('copy',tail))
  return out
 outputs=[None]*len(texts);done=0
 with sqlite3.connect(self.cache,timeout=30) as db:
  db.execute('create table if not exists translations(k text primary key,v text)')
  for start in range(0,len(texts),256):
   chunk=texts[start:start+256];plans={};values={};pending={}
   for i,s in enumerate(chunk):
    if not s.strip():outputs[start+i]=s;done+=1;continue
    if s in plans:continue
    plans[s]=plan(s)
    for kind_,item in plans[s]:
     if kind_!='model':continue
     for u in item:
      if u in values or u in pending:continue
      hit=db.execute('select v from translations where k=?',(key(u),)).fetchone()
      if hit:values[u]=hit[0];stats['cache']+=1
      else:pending[u]=tokens(u)
   # Similar lengths reduce padding; the original order is rebuilt from the plans.
   ordered=sorted(pending,key=lambda u:len(pending[u]))
   def finish():
    nonlocal done
    for i,s in enumerate(chunk):
     if outputs[start+i] is not None:continue
     p=plans[s]
     if all(k=='copy' or all(u in values for u in item) for k,item in p):
      outputs[start+i]=''.join(item if k=='copy' else ' '.join(values[u] for u in item) for k,item in p);done+=1
   while ordered:
    if stop and stop():raise Interrupted('Traduction suspendue')
    batch=[];size=0
    while ordered and len(batch)<64:
     n=len(pending[ordered[0]])
     if batch and size+n>2048:break
     batch.append(ordered.pop(0));size+=n
    results=safe_infer([pending[u] for u in batch])
    if len(results)!=len(batch):raise ValueError('Lot incomplet')
    for u,(out,ended) in zip(batch,results):
     stats['phrases']+=1
     p=quality_problem(u,out,ended)
     values[u]=restore_typography(u,out if p is None else repair(u,out,p),dst)
    db.executemany('insert or replace into translations values (?,?)',[(key(u),values[u]) for u in batch]);db.commit()
    finish();progress(done,len(texts))
   finish();progress(done,len(texts))
 stats['segments']+=len(texts)
 return outputs

def benchmark(engine,src,dst,texts,beam=1):
 # Separate temporary cache makes every measured sample a fresh inference.
 with engine.lock,tempfile.TemporaryDirectory() as d:
  previous=engine.cache
  try:
   engine.cache=Path(d)/'benchmark.sqlite3'
   engine.translate_many(['Guten Tag.' if src=='deu_Latn' else texts[0]],src,dst,beam)
   engine.cache=Path(d)/'measurement.sqlite3'
   start=time.perf_counter()
   outputs=engine.translate_many(texts,src,dst,beam)
   elapsed=max(time.perf_counter()-start,0.000001)
   return elapsed,len(texts)/elapsed,outputs
  finally:engine.cache=previous

# ---------------------------------------------------------------------------
# XML / XHTML translation with inline formatting.
# <p>ein untrennbares <span>Ganzes</span> ist</p> is translated as ONE sentence;
# the formatted words are then located in the translation and wrapped again.
# Tag placeholders were measured as unreliable with the real models
# (OPUS-MT 40/62 paragraphs intact, NLLB 33/62), so they are not used.
# ---------------------------------------------------------------------------
XHTML_VOCAB=dict(
 blocked={'script','style','code','pre','math','svg','kbd','samp','head','var','tt'},
 fmt={'span','em','i','b','strong','u','small','big','cite','dfn','mark','q','s','strike','font','abbr','acronym','bdi','bdo','ins','del','label','time','sup','sub','a'},
 atom={'img','wbr','input','image','object','embed','audio','video','iframe'},
 brk={'br'},
)
def _local(n):return etree.QName(n).localname if isinstance(n.tag,str) else None
def _norm(s):return ' '.join(s.split())
def _has_letters(s):return bool(re.search(r'[^\W\d_]',s or ''))

def _fold(s):
 """Lower-case, accent-free copy of s with the same length (positions stay valid)."""
 out=[]
 for c in s:
  d=unicodedata.normalize('NFD',c.lower()[:1] or c)[:1]
  out.append(d if len(d)==1 else c)
 return ''.join(out)

_ARTICLES=re.compile(r"^(?:(?:le|la|les|un|une|des|du|de|l'|d'|der|die|das|the|a|an|el|los|las|il|lo|gli|o|os|as)\s+|l'|d')",re.I)
def _find(hay,needle,cursor):
 """Locate a translated fragment in the translated sentence. (start,end) or None.
 Exact (case/accent-insensitive) first, then without article/punctuation, then by word stems."""
 needle=needle.strip()
 if not needle:return None
 fh=_fold(hay)
 def search(pattern):
  pat=re.compile(pattern)
  m=pat.search(fh,cursor) or pat.search(fh)
  return m.span() if m else None
 bare=_ARTICLES.sub('',needle.strip(' .,;:!?«»"\'“”„()'))
 for cand in dict.fromkeys([needle,needle.strip(' .,;:!?'),bare]):
  if cand and _has_letters(cand):
   hit=search(r'(?<!\w)'+re.escape(_fold(cand))+r'(?!\w)')
   if hit:return hit
 words=re.findall(r'\w+',_fold(bare))
 if 0<len(words)<=3 and all(len(w)>=4 for w in words):
  stems=[w[:max(4,-(-len(w)*6//10))] for w in words]
  return search(r'(?<!\w)'+r'\w*\W+'.join(re.escape(x) for x in stems)+r'\w*')
 return None

def place(pieces,translate,stats=None,anchor=None):
 """Inline-formatting placement for one line of a paragraph.
 pieces: [('t', None|style, text) | ('a', obj)]  ->  same shape, translated as one unit.
 A formatted run whose translation cannot be located stays in the text with the base
 style: formatting may be lost, content never is."""
 src=''.join(p[2] for p in pieces if p[0]=='t')
 lead=src[:len(src)-len(src.lstrip())];trail=src[len(src.rstrip()):]
 total=translate(_norm(src)) if _has_letters(src) else _norm(src)
 spans=[];cursor=0;pos=0;atoms=[]
 for p in pieces:
  if p[0]=='a':atoms.append((pos,p[1]));continue
  _,style,text=p
  if style is not None and text.strip():
   t=translate(_norm(text)) if _has_letters(text) else _norm(text)
   found=_find(total,t,cursor) or _find(total,_norm(text),cursor)
   if found and not any(found[0]<e and s<found[1] for s,e,_ in spans):
    spans.append((found[0],found[1],style));cursor=found[1]
    if stats is not None:stats['mises en forme replacées']+=1
   else:
    if stats is not None:stats['mises en forme non replacées']+=1
    keep=anchor(style) if anchor else None          # e.g. an element carrying an id (link target)
    if keep is not None:atoms.append((pos,keep))
  pos+=len(text)
 spans.sort(key=lambda x:x[0])
 out=[];i=0
 for s,e,style in spans:
  if s>i:out.append(['t',None,total[i:s]])
  out.append(['t',style,total[s:e]]);i=e
 if i<len(total) or not out:out.append(['t',None,total[i:]])
 # atoms (images, anchors, footnote numbers): start/end positions stay exact, middle is proportional
 for at,obj in sorted(atoms,key=lambda a:a[0],reverse=True):
  if not src[:at].strip():target=0
  elif not src[at:].strip():target=len(total)
  else:
   m=re.compile(r'[\s,.;:!?]').search(total,int(at/max(1,len(src))*len(total)))
   target=m.start() if m else len(total)
  acc=0
  for k,run in enumerate(out):
   if run[0]!='t':continue
   if acc+len(run[2])>=target:
    cut=target-acc
    if cut<=0:out.insert(k,['a',obj])
    elif cut>=len(run[2]):out.insert(k+1,['a',obj])
    else:out[k:k+1]=[['t',run[1],run[2][:cut]],['a',obj],['t',run[1],run[2][cut:]]]
    break
   acc+=len(run[2])
  else:out.append(['a',obj])
 return [('t',None,lead)]+[tuple(r) for r in out]+[('t',None,trail)]

def _blocked(node,vocab):
 return any(_local(a) in vocab['blocked'] for a in [node,*node.iterancestors()] if isinstance(a.tag,str))

def _simple_block(node,vocab):
 """Mixed paragraph (text + formatted words) whose children are leaf formatting elements or atoms."""
 kids=list(node)
 if not kids:return False
 has_fmt=False
 for k in kids:
  name=_local(k)
  if name is None:continue                                  # comment / PI / entity: kept as atom
  if name in vocab['blocked']:return False
  if not _has_letters(''.join(k.itertext())) and name not in vocab['brk']:continue   # anchors, page numbers, note calls
  if name in vocab['atom'] or name in vocab['brk']:
   if len(k) or (k.text or '').strip():return False
   continue
  if name not in vocab['fmt'] or len(k):return False        # unknown or nested markup: node mode
  if _has_letters(k.text):
   if name=='a' and k.get('href') is not None:return False   # hyperlinks keep node mode (link never lost)
   has_fmt=True
 return has_fmt and (_has_letters(node.text) or any(_has_letters(k.tail) for k in kids))

def translate_tree(root,fn,vocab=XHTML_VOCAB,stats=None):
 """Translate an lxml tree in place. fn(text)->translation receives normalised source texts."""
 def node_mode(node):
  if _local(node) is None or _blocked(node,vocab):return
  if _simple_block(node,vocab):return block_mode(node)
  if _has_letters(node.text):node.text=_wrap(node.text,fn)
  for k in node:
   node_mode(k)
   if _has_letters(k.tail):k.tail=_wrap(k.tail,fn)       # also tails of comments / PIs
 def block_mode(node):
  if stats is not None:stats['paragraphes mixtes']+=1
  kids=list(node);lines=[[]]
  if node.text:lines[-1].append(('t',None,node.text))
  for k in kids:
   name=_local(k)
   if name in vocab['brk']:lines.append(('brk',k));lines.append([])
   elif name is None or name in vocab['atom'] or not _has_letters(''.join(k.itertext())):lines[-1].append(('a',k))
   else:lines[-1].append(('t',k,k.text or ''))
   if k.tail:lines[-1].append(('t',None,k.tail))
  for k in kids:
   tail=k.tail;node.remove(k);k.tail=tail
  node.text=None;last=[None]
  def emit_text(s):
   if last[0] is None:node.text=(node.text or '')+s
   else:last[0].tail=(last[0].tail or '')+s
  def emit(el):
   el.tail=None;node.append(el);last[0]=el
  for line in lines:
   if isinstance(line,tuple):emit(line[1]);continue
   if not any(p[0]=='t' and _has_letters(p[2]) for p in line):
    runs=[p if p[0]=='a' else ('t',p[1],p[2]) for p in line]
   else:runs=place(line,fn,stats,_id_anchor)
   for run in runs:
    if run[0]=='a':emit(run[1])
    elif run[1] is None:emit_text(run[2])
    else:
     el=copy.deepcopy(run[1]);el.text=run[2];emit(el)
 node_mode(root)
 return root

def _id_anchor(el):
 """An unplaced formatted element that is a link target survives as an empty anchor."""
 if el.get('id') is None and el.get('{http://www.w3.org/XML/1998/namespace}id') is None:return None
 a=copy.deepcopy(el);a.text=None
 return a

def _wrap(text,fn):
 """Translate a text node, keeping its outer whitespace; inner whitespace is normalised (XML)."""
 lead=text[:len(text)-len(text.lstrip())];trail=text[len(text.rstrip()):]
 return lead+fn(_norm(text))+trail

def _serialize(tree):
 """Serialize the whole document, keeping the XML declaration and the DOCTYPE."""
 return etree.tostring(tree.getroottree(),encoding='UTF-8',xml_declaration=True)

def epub(data,fn,dst,stats=None):
 out=io.BytesIO(); parser=etree.XMLParser(resolve_entities=False,no_network=True)
 with zipfile.ZipFile(io.BytesIO(data)) as src,zipfile.ZipFile(out,'w') as dest:
  if src.read('mimetype').strip()!=b'application/epub+zip':raise ValueError('EPUB invalide')
  if 'META-INF/encryption.xml' in src.namelist():raise ValueError('EPUB avec ressources chiffrées : non pris en charge')
  lang=bcp47(dst)
  # OCF: mimetype first, uncompressed, whatever the source did
  dest.writestr(zipfile.ZipInfo('mimetype'),b'application/epub+zip',compress_type=zipfile.ZIP_STORED)
  for info in src.infolist():
   if info.filename=='mimetype':continue
   raw=src.read(info);name=info.filename.lower()
   if name.endswith(('.xhtml','.html','.htm','.ncx','.opf')):
    try:tree=etree.fromstring(raw,parser)
    except etree.XMLSyntaxError as ex:raise ValueError(f'EPUB : fichier XML invalide {info.filename} ({ex})') from ex
    if name.endswith('.opf'):
     for node in tree.iter():
      tag=_local(node)
      if tag in ('title','description') and _has_letters(node.text):node.text=_wrap(node.text,fn)
      if tag=='language':node.text=lang
    else:
     translate_tree(tree,fn,stats=stats)
     if _local(tree)=='html':tree.set('{http://www.w3.org/XML/1998/namespace}lang',lang);tree.set('lang',lang)
    raw=_serialize(tree)
   dest.writestr(info,raw)
 return out.getvalue()

def pdf_text(data,ocr=False):
 with fitz.open(stream=data,filetype='pdf') as doc:
  if doc.needs_pass:raise ValueError('PDF protégé')
  for i,p in enumerate(doc):
   t=p.get_text(sort=True).strip()
   if not t and ocr:
    try:t=p.get_text(textpage=p.get_textpage_ocr(language='deu+eng+fra',dpi=200,full=True)).strip()
    except Exception as e:raise ValueError(f'OCR page {i+1} : installer Tesseract et les langues deu, eng, fra') from e
   if not t:raise ValueError(f'Page {i+1} sans texte : OCR nécessaire ou page blanche')
   yield t

def paragraphs(text,fn):
 """Translate blank-line separated paragraphs; the engine then splits sentences and lines."""
 parts=re.split(r'(\n[ \t]*\n\s*)',text)
 return ''.join(p if i%2 or not p.strip() else fn(p) for i,p in enumerate(parts))

def process(data,ext,fn,dst,ocr=False,stats=None):
 if ext=='.epub':return epub(data,fn,dst,stats),'.epub'
 if ext=='.pdf':return '\n\n'.join(paragraphs(t,fn) for t in pdf_text(data,ocr)).encode(),'.txt'
 if ext=='.txt':return paragraphs(data.decode('utf-8-sig'),fn).encode(),'.txt'
 raise ValueError('Format non pris en charge')
