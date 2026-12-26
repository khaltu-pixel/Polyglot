"""PolyGLT translation core: engines, sentence segmentation, quality guards, cache, EPUB/PDF/TXT."""
import shutil, subprocess, platform, tempfile, time, threading, io, re, zipfile, sqlite3, hashlib, json, os, copy, unicodedata
from collections import Counter, deque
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
 # English<->French: OPUS-MT "tc-big" (larger, newer). FLORES chrF en->fr 72.2 vs 68.4 for the 1.1 model.
 ('eng_Latn','fra_Latn'):dict(dir='opus-tcbig-en-fr',repo='craftwise/ct2-opus-mt-tc-big-en-fr-int8',rev='5a4bdbbc160d8e18c10e69109e990817f1177e33',size=227),
 ('fra_Latn','eng_Latn'):dict(dir='opus-tcbig-fr-en',repo='craftwise/ct2-opus-mt-tc-big-fr-en-int8',rev='dacec816e21bc762da8191f38e6b185d167e3722',size=227),
 ('spa_Latn','fra_Latn'):dict(dir='opus-es-fr',repo='ooeoeo/opus-mt-es-fr-ct2-float16',rev='7d5b22e90d6df5cddf7c5e0b90af68630a04eb8d',size=171),
 ('fra_Latn','spa_Latn'):dict(dir='opus-fr-es',repo='ooeoeo/opus-mt-fr-es-ct2-float16',rev='9beae49a1d2785f0f316f2fb28af81d3099678a1',size=171),
 ('ita_Latn','fra_Latn'):dict(dir='opus-it-fr',repo='ooeoeo/opus-mt-it-fr-ct2-float16',rev='16ec9fa02b881c46a1f2db84c23d3ebd4dbd3af2',size=153),
 ('arb_Arab','fra_Latn'):dict(dir='opus-ar-fr',repo='ooeoeo/opus-mt-ar-fr-ct2-float16',rev='374fea10753b51f5f328d12bf3258dd85692df55',size=160),
 ('fra_Latn','arb_Arab'):dict(dir='opus-fr-ar',repo='ooeoeo/opus-mt-fr-ar-ct2-float16',rev='84c44f921026dc69478eac8b6fc55e975425360f',size=158,prefix='>>ara<<'),
}
# Not available as a tested CTranslate2 OPUS-MT model: fra->ita, por<->fra. NLLB handles them.
# Measured and rejected (FLORES chrF far below NLLB): OPUS-MT fr<->ln, fr<->kg, fr<->swc (JW300 data).
LEGACY_SPECIALISTS=['opus-en-fr','opus-fr-en']      # replaced in 1.3; the user may delete them
OPUS_PAIR=('deu_Latn','fra_Latn')
OPUS_REPO=SPECIALISTS[OPUS_PAIR]['repo']
CACHE_VERSION='v4'   # v4: protected literals and glossary (v3 sentence level, v2 paragraph level)

def specialist_ready(root,pair):
 spec=SPECIALISTS.get(tuple(pair))
 return bool(spec) and (Path(root)/'model'/spec['dir']/'ready').is_file()

def installed_specialists(root):
 return {pair for pair in SPECIALISTS if specialist_ready(root,pair)}

# Optional high-quality universal engine (NLLB-200 distilled 1.3B, same 200 languages and licence as the
# 600M model). Measured +0.7 to +2.5 chrF over the 600M model on the 12 pairs tested, but ~1.5-2.5x slower and ~3.6 GB of RAM.
NLLB13={'dir':'nllb-1.3b','repo':'OpenNMT/nllb-200-distilled-1.3B-ct2-int8','rev':'70f572adafa4794890ce7826156a4209717855af','size':1380}
def nllb13_ready(root):return (Path(root)/'model'/NLLB13['dir']/'ready').is_file()

def physical_cores():
 if platform.system()=='Darwin':
  try:return max(1,int(subprocess.check_output(['sysctl','-n','hw.physicalcpu'],text=True,timeout=2)))
  except (OSError,ValueError,subprocess.SubprocessError):pass
 if platform.system()=='Windows':
  # Count RelationProcessorCore records, including machines with SMT disabled.
  try:
   import ctypes as ct
   query=ct.windll.kernel32.GetLogicalProcessorInformationEx
   size=ct.c_uint32()
   query(0,None,ct.byref(size))
   if 8<=size.value<=16*1024*1024:
    buf=ct.create_string_buffer(size.value)
    if query(0,buf,ct.byref(size)):
     count=pos=0
     while pos+8<=size.value:
      length=ct.c_uint32.from_buffer(buf,pos+4).value
      if length<8 or pos+length>size.value:break
      count+=1;pos+=length
     if count and pos==size.value:return count
  except (AttributeError,OSError,ValueError):pass
 if hasattr(os,'sched_getaffinity'):
  allowed=None
  try:
   allowed=os.sched_getaffinity(0)
   if allowed:
    topology=Path('/sys/devices/system/cpu')
    return len({(topology/f'cpu{n}/topology/thread_siblings_list').read_text().strip() for n in allowed})
  except OSError:
   if allowed:return min(len(allowed),max(1,(os.cpu_count() or 2)//2))
 return max(1,(os.cpu_count() or 2)//2)

def _profiles(path):
 try:
  profiles=json.loads(path.read_text(encoding='utf-8'))
  if not isinstance(profiles,dict):profiles={}
 except (OSError,ValueError):profiles={}
 return profiles

def _save_profile(path,key,parallel):
 profiles=_profiles(path)
 profiles[key]=parallel
 tmp=None
 try:
  with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as f:
   tmp=Path(f.name);json.dump(profiles,f)
  os.replace(tmp,path)
 except OSError:
  if tmp:
   try:tmp.unlink(missing_ok=True)
   except OSError:pass

def automatic_profile(cache_path,key,samples,measure,threads):
 """Compatibility for callers supplying a separate benchmark."""
 path=Path(cache_path);profiles=_profiles(path)
 if isinstance(profiles.get(key),bool):return profiles[key]
 default=threads>=2 and threads%2==0
 if not default:return default
 if callable(samples):
  try:samples=samples()
  except Exception:return default
 if len(samples)<24:return default
 results=[]
 for parallel in (False,True):
  try:
   elapsed,unresolved=measure(parallel,samples)
   if elapsed>0:results.append((unresolved,elapsed,parallel))
  except Exception:continue
 if not results:return default
 winner=min(results)[2]
 # Only store a comparison when both configurations were evaluated.
 if len(results)==2:_save_profile(path,key,winner)
 return winner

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
CHRF={('deu_Latn','fra_Latn'):(59.7,60.5),('fra_Latn','deu_Latn'):(55.9,54.5),('eng_Latn','fra_Latn'):(72.2,69.0),
      ('fra_Latn','eng_Latn'):(67.7,66.4),('spa_Latn','fra_Latn'):(55.9,56.5),('fra_Latn','spa_Latn'):(52.0,52.1),
      ('ita_Latn','fra_Latn'):(59.4,59.4),('arb_Arab','fra_Latn'):(53.6,55.8),('fra_Latn','arb_Arab'):(47.8,46.2)}
# English<->French since 1.3: OPUS-MT tc-big, 200 sentences (POLYGLOT 1.3 pipeline, beam 1).
# (specialist, NLLB 1.3B), FLORES-200 devtest, 200 sentences, POLYGLOT 1.3 pipeline, beam 1. The 1.3B engine
# is chosen in Approfondi only when it is at least 0.5 chrF better (the specialists are 5 to 15x faster).
CHRF13={('deu_Latn','fra_Latn'):(59.0,62.5),('fra_Latn','deu_Latn'):(55.4,55.6),('eng_Latn','fra_Latn'):(72.2,70.6),
        ('fra_Latn','eng_Latn'):(67.7,68.3),('spa_Latn','fra_Latn'):(55.6,59.0),('fra_Latn','spa_Latn'):(52.3,53.4),
        ('ita_Latn','fra_Latn'):(59.5,60.7),('arb_Arab','fra_Latn'):(53.7,59.2),('fra_Latn','arb_Arab'):(48.2,49.9)}

def engine_choice(src,dst,quality,installed,selection='Automatique',big=False):
 """Return 'nllb', 'opus' or 'nllb13'. `installed` is a set of installed pairs (a bool means de→fr only);
 `big` tells whether the optional NLLB 1.3B engine is installed.
 Automatique/Rapide: the specialist. Équilibré: the specialist unless NLLB measured >0.5 chrF better.
 Approfondi: the best measured quality (tie -> the faster engine)."""
 if selection=='NLLB 1.3B' and big:return 'nllb13'
 if selection=='NLLB':return 'nllb'
 pairs=({OPUS_PAIR} if installed else set()) if isinstance(installed,bool) else set(installed)
 specialist=(src,dst) in pairs
 if selection=='OPUS-MT' and specialist:return 'opus'
 if quality=='Approfondi' and big:
  # NLLB 1.3B beat NLLB 600M on every pair measured; against a specialist, the measured winner
  return 'opus' if specialist and (src,dst) in CHRF13 and CHRF13[(src,dst)][0]>CHRF13[(src,dst)][1]-0.5 else 'nllb13'
 if not specialist:return 'nllb'
 if quality in ('Automatique','Rapide'):return 'opus'
 opus,nllb=CHRF.get((src,dst),(0,1))
 if quality=='Équilibré':return 'opus' if opus>=nllb-0.5 else 'nllb'
 return 'opus' if opus>=nllb else 'nllb'

def languages(model):
 # NLLB ships the language list separately. Reading a few KB avoids loading
 # its full tokenizer on startup when OPUS will do the translation.
 try:
  special=json.loads((Path(model)/'special_tokens_map.json').read_text(encoding='utf-8'))
  codes=sorted({x for x in special['additional_special_tokens'] if isinstance(x,str) and re.fullmatch(r'[a-z]{3}_[A-Z][a-z]{3}',x)})
  if set(OPUS_PAIR).issubset(codes) and len(codes)>=190:return codes
 except (OSError,ValueError,TypeError,KeyError):pass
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
def french_spacing(out):
 """French typography: no-break space before : ; ! ? ('Il a dit : « … »'). Not inside times (10:30), URLs or ratios."""
 return re.sub(r'(?<=[^\W\d_]|[»)\]])[ \u202f]?([:;!?]+)(?=\s|$|[»")\]])',lambda m:'\u00a0'+m.group(1),out)

def quote_comma(out,dst):
 """'possible ,\xa0» mais' (stored by 1.2 in the cache) -> 'possible\xa0», mais'."""
 if dst[:3] in _QUOTES and dst[:3]!='eng' and ',' in out:      # English keeps “yes,” (comma inside)
  c=_QUOTES[dst[:3]][1]
  out=re.sub(r'(?<=[\w.)])\s*,\s*'+re.escape(c.strip())+r'(?=\s|$)',c+',',out)
 if dst[:3]=='fra':out=french_spacing(out)
 return out

def restore_typography(src,out,dst):
 lang=dst[:3]
 if lang=='fra' and not re.search(r'[-–—‐‑]',src):
  out=re.sub(r'(?<=\w) - (?='+_CLITIC+r'\b)','-',out)         # "Est - ce" -> "Est-ce"
 if re.search(r'[–—]',src):out=re.sub(r'(?<=\S) - (?=\S)',' – ',out)
 if re.search(r'[„“”«»]',src) and lang in _QUOTES:
  o,c=_QUOTES[lang]
  if lang!='eng':out=re.sub(r'(?<=[\w.)])\s*,\s*"(?=\s|$)','",',out)     # 'possible ," mais' -> 'possible », mais'
  out=re.sub(r'(^|(?<=[\s(\[]))"\s*',lambda m:m.group(1)+o,out)    # opening: start or after space
  out=re.sub(r'\s*"',c,out)                                          # remaining: closing
 if lang=='fra':out=french_spacing(out)
 return out

_CJK=re.compile(r'[぀-ヿ㐀-鿿가-힯฀-๿]')
def quality_problem(src,out,ended=True):
 """Return a problem code or None. Detects gross failures only (never style)."""
 if not ended:return 'tronqué'
 if not out.strip() or (_has_letters(src) and not any(c.isalnum() for c in out)):return 'vide'
 if len(src)>=65 and src.strip()==out.strip():return 'inchangé'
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
 if missing_numbers(src,out):return 'nombres'
 return None

def _numbers(t):return Counter(re.sub(r'[\s\u00a0\u202f.,\']','',n) for n in re.findall(r"\d{1,3}(?:[\s\u00a0\u202f.,']\d{3})+(?!\d)|\d+",t))
# Numbers a correct translation may legitimately write in words (« une vingtaine », « a dozen », « Dutzend »).
_NUMBER_WORDS={'2':'deux two zwei dos due dois','3':'trois three drei tres tre três','4':'quatre four vier cuatro quattro quatro',
 '5':'cinq five fünf cinco cinque','6':'six sechs seis sei','7':'sept seven sieben siete sette','8':'huit eight acht ocho otto oito',
 '9':'neuf nine neun nueve nove','10':'dix dizaine ten zehn diez dieci dez','12':'douze douzaine dozen twelve zwölf dutzend docena dozzina dúzia',
 '15':'quinze quinzaine fifteen','20':'vingt vingtaine twenty zwanzig veinte venti vinte','30':'trente trentaine thirty dreißig',
 '40':'quarante quarantaine forty vierzig','50':'cinquante cinquantaine fifty fünfzig','60':'soixante soixantaine sixty sechzig',
 '100':'cent centaine hundred hundert cien cento','1000':'mille millier thousand tausend mil'}
_ORDINALS=['','premier','deuxième','troisième','quatrième','cinquième','sixième','septième','huitième','neuvième','dixième']
# Spoken English clock times with an explicit hour. Keep the time literal across decoding.
_HOURS='one two three four five six seven eight nine ten eleven twelve'.split()
_SPOKEN_TIME=re.compile(r'(?<![\w.,:])([1-9]|[1-5]\d)\s+minutes?\s+past\s+('+'|'.join(_HOURS)+r'|1[0-2]|[1-9])\b(?![-–:]|\s*(?:[ap]\.?m\b|hundred|thousand|million|billion|\d))',re.I)
def _spoken_time(m):
 hour=m[2].casefold()
 return f"{int(hour) if hour.isdigit() else _HOURS.index(hour)+1} h {int(m[1]):02d}"

def _clock(t):
 """'11:35 pm' -> '23:35', '10:00-11:00 pm' -> '22:00-23:00' (French, German... write the 24-hour clock)."""
 def conv(m):
  pm=m.group('ap').lower().startswith('p')
  def h(x):x=int(x);return str((x%12)+(12 if pm else 0))
  first=(h(m.group('h1'))+':'+m.group('m1')+m.group('sep')) if m.group('h1') else ''
  return first+h(m.group('h2'))+':'+m.group('m2')+' '
 return re.sub(r'(?:(?P<h1>\d{1,2}):(?P<m1>\d\d)(?P<sep>\s*[-–]\s*))?(?P<h2>\d{1,2}):(?P<m2>\d\d)\s*(?P<ap>[ap]\.?m\b\.?)',conv,t,flags=re.I)
def missing_numbers(src,out):
 """Numbers of the source absent from the translation, once legitimate rewritings are accepted:
 12-hour clock -> 24-hour clock, '1200 GMT' -> '12h00', round numbers written in words."""
 missing=_numbers(src)-_numbers(out)
 if not missing:return missing
 missing=_numbers(_clock(src))-_numbers(out)
 have=_numbers(out);low=out.lower()
 for n in list(missing):
  if missing[n]==1 and n in {str(i) for i in range(1,len(_ORDINALS))} and re.search(r'(?<!\d)'+n+r'\.\s',src) and re.search(r'\b'+_ORDINALS[int(n)]+r's?\b',low):del missing[n];continue
  if missing[n]==1 and n.endswith('000000') and len(n)>6 and re.search(r'(?<!\d)'+n[:-6]+r'\s+millions?\b',low):del missing[n];continue
  if len(n)==4 and n[:2] in have and n[2:] in have and int(n[:2])<24 and int(n[2:])<60:del missing[n];continue
  if any(re.search(r'\b'+w+r's?\b',low) for w in _NUMBER_WORDS.get(n.lstrip('0') or '0','').split()):del missing[n]
 return missing

# Conservative signals for choosing between competing translations. A missing
# surface marker is not a semantic verdict (e.g. "not possible" -> "impossible").
_NEGATION={
 'eng':r"\b(?:not|never|neither|cannot|nobody|nothing|without|nowhere|none)\b|n['’]t\b",
 'deu':r'\b(?:nicht|nie|niemals|kein(?:e|em|en|er|es)?|niemand|nichts|ohne|weder)\b',
 'fra':r"\b(?:pas|aucun[es]*|jamais|sans|ni|rien|nullement|nul[les]*|non|impossible|interdit[es]*|personne)\b|\b(?:ne\b|n['’]).{0,70}\b(?:plus|guère|point)\b",
 'spa':r'\b(?:no|nunca|jamás|nadie|sin|ni|nada|ningún|ninguna|ninguno)\b',
 'ita':r'\b(?:non|mai|nessun[oa]?|senza|nessuno|niente|né)\b',
 'por':r'\b(?:não|nunca|ninguém|sem|nenhum[a]?|nada|nem)\b',
 'nld':r'\b(?:niet|geen|nooit|niemand|zonder|niets)\b'}
_NEGATION={lang:re.compile(expr,re.I) for lang,expr in _NEGATION.items()}
def lost_negation(a,b,src,dst):
 left=_NEGATION.get(src[:3]);right=_NEGATION.get(dst[:3])
 if not left or not right or not left.search(a) or right.search(b):return False
 # Avoid common traps (negation used for emphasis, restrictions and noun senses).
 if dst[:3]=='fra' and re.search(r"\bne\s+(?:pouv\w+|peu\w+|peut|puisse\w*|saurai\w+|cess\w+)\b(?![^.!?]+\bque\b)",b,re.I):return False
 if src[:3]=='fra' and not re.search(r"\b(?:ne\b|n['’]|aucun[es]*\b|jamais\b|sans\b|ni\b|rien\b)",a,re.I):return False
 return not re.search(r"\b(?:not only|nicht nur|pas seulement|no solo|non solo|não só|niet alleen)\b",a,re.I)

# Allow only unambiguous single number names. Do not equate "twenty five"
# with "5", "five hundred" with "5" or a serial number with prose.
_NUM_NAMES={
 'eng':'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty',
 'deu':'null eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn fünfzehn sechzehn siebzehn achtzehn neunzehn zwanzig',
 'fra':'zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize dix-sept dix-huit dix-neuf vingt',
 'spa':'cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete dieciocho diecinueve veinte',
 'ita':'zero uno due tre quattro cinque sei sette otto nove dieci undici dodici tredici quattordici quindici sedici diciassette diciotto diciannove venti',
 'por':'zero um dois três quatro cinco seis sete oito nove dez onze doze treze quatorze quinze dezesseis dezessete dezoito dezenove vinte'}
_NUM_NAMES={k:{w:str(i) for i,w in enumerate(v.split())} for k,v in _NUM_NAMES.items()}
_MAGNITUDE=set('hundred thousand million billion trillion cent cents mille millions milliard milliards hundert tausend millionen milliarden mil cien cientos milión millones cento mille mila milhões'.split())
def _written_digits(t,language):
 names=_NUM_NAMES.get(language[:3],{})
 words=re.findall(r"\w+(?:[-‑]\w+)*|[^\s]",t.casefold().replace('‑','-'))
 other=set('thirty forty fifty sixty seventy eighty ninety trente quarante cinquante soixante septante huitante nonante'.split())
 numbers=Counter()
 for i,w in enumerate(words):
  if w not in names or names[w]=='1':continue
  if any(k in names or k.isdigit() or k in _MAGNITUDE or k in other for k in words[max(0,i-1):i]+words[i+1:i+2]):continue
  numbers[names[w]]+=1
 return numbers

def _equivalent_digits(a,b,src,dst):
 left,right=_numbers(a),_numbers(b)
 if left==right:return True
 # Do not silently accept spelt-out replacements of source identifiers,
 # decimals, years, negative signs, percentages, page numbers or currency.
 if left-right or not right-left:return False
 diff=right-left
 if re.search(r'(?:[.,:/+\-€£$%]\s*\d|\d\s*(?:[.,:/]\d|[%€£$]))',b):return False
 spelled=_written_digits(a,src)-_written_digits(b,dst)
 return not (diff-spelled)

def _signed_values(t):
 return Counter(re.findall(r'(?<![\w\d])[\u2212-]\s*(\d+)(?!\d)',t))

def _negative_changed(a,b):
 # Avoid interpreting range separators as negative signs.
 if not re.search(r'[−-]\s*\d',a+b):return False
 clean=lambda t:re.sub(r'(?<=\d)\s*[-−]\s*(?=\d)',' ',t)
 return _signed_values(clean(a))!=_signed_values(clean(b))

def fidelity_flags(a,b,src,dst):
 flags=set()
 if lost_negation(a,b,src,dst):flags.add('négation')
 if _negative_changed(a,b):flags.add('signe')
 if any(c.isdigit() for c in b) and _numbers(b)-_numbers(_clock(a)) and not _equivalent_digits(a,b,src,dst):
  # A translated clock or a number spelled out in the original is not necessarily new.
  if not re.search(r"\d\s*(?:[h:]|a\.?m|p\.?m)",a+' '+b,re.I) and not _SPOKEN_TIME.search(a):
   flags.add('chiffres ajoutés')
 if '\ufffd' in b and '\ufffd' not in a:flags.add('caractère illisible')
 return flags

def _better_translation(source,first,second,src,dst,gain):
 """Never trade an intact fact for a better decoder score."""
 if second==first or quality_problem(source,second) or PROTECTED.findall(first)!=PROTECTED.findall(second):return False
 if _numbers(first)!=_numbers(second) and _numbers(source)!=_numbers(second):return False
 if len(first)>24 and not .72<=len(second)/len(first)<=1.44:return False
 old=fidelity_flags(source,first,src,dst);new=fidelity_flags(source,second,src,dst)
 if new-old:return False
 if any(w in first and w not in second for w in re.findall(r'(?<!\w)[A-Z]{3,}(?!\w)',source)):return False
 return gain>=.085 or (bool(old-new) and gain>=-.035)


def new_report():
 return {'stats':Counter(),'issues':[]}

class Interrupted(Exception):
 """Raised between batches on pause/cancel. Finished batches are already in the cache."""

# ---------------------------------------------------------------------------
# Protected literals: URLs, e-mail addresses, symbolic expressions (AbC+DeF),
# identifiers (ISO-9001), ISBN/DOI and letter sequences (I-A-O, A-U-M) are never
# translated. They are replaced by short codes the engines copy unchanged
# (measured with OPUS-MT and NLLB: 16/16), then put back verbatim. If a code is
# lost, the sentence is translated in fragments around the literal instead.
# ---------------------------------------------------------------------------
PROTECTED=re.compile(r'https?://(?:[^\s<>()]|\([^\s<>()]*\))*(?:[^\s<>().,;:!?\]}»“”„"\'’]|\([^\s<>()]*\))|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|(?<![\w+])[A-Za-zÀ-ÖØ-öø-ÿ]{2,}(?:\+[A-Za-zÀ-ÖØ-öø-ÿ]{2,})+(?![\w+])|\b[A-Z]{1,6}[-_]\d+[A-Za-z0-9_-]*\b|\b(?:ISBN|DOI)\s*[: ]\s*[\w./-]+|(?<![\w-])[A-ZÀ-ÖØ-Þ](?:[-–][A-ZÀ-ÖØ-Þ])+(?![\w-])',re.UNICODE)
PAGE_MARK=re.compile(r'\[PAGE \d+ — [^\]\n]*\]')

def clean_source(s):
 # Only unambiguous soft hyphens.
 return re.sub(r'(?<=\w)­\s*(?=\w)','',s)

# Badly converted books may spell a word like "Fen s- ter". Require a repeated
# document-wide pattern or independent evidence within this document. Do not
# treat ordinary hyphenated words, initials or numeric codes as broken text.
_LATIN_LOW='a-zà-öø-ÿß'
_FRACTURE=re.compile(r'(?<![\w/+.@-])([A-Za-zÀ-ÖØ-öø-ÿ]+)[ \t](['+_LATIN_LOW+r'])[-‐][ \t]+(['+_LATIN_LOW+r']{2,})(?![\w@/+-])')
_LEADER=re.compile(r'[ \t]*(?:[.·․]{4,}|…{2,})[ \t]*(?:\d{1,6}|[ivxlcdmIVXLCDM]{1,10})[ \t]*$')
_SEPARATED=re.compile(r'(?<![\w/+.@-])([A-Za-zÀ-ÖØ-öø-ÿ]+) ([a-zà-öø-ÿ]+)(?![\w/@+-])')
def source_repairs(texts,src):
 if not src.endswith('_Latn'):return {}
 hits={m.group():''.join(m.groups()) for text in texts if '-' in text or '‐' in text for m in _FRACTURE.finditer(text)}
 if not hits:return {}
 words={m.group().casefold() for text in texts for m in re.finditer(r'[^\W\d_]{4,}',text)}
 repeated=len(hits)>=6 and len({s.split()[1] for s in hits})>=3
 fixed={s:t for s,t in hits.items() if t.casefold() in words or
         (repeated and len(t)>=4 and not s.endswith((' und',' oder',' bzw',' and',' or',' et',' ou')))}

 # Plain spaces are ambiguous. Only consider them in heavily damaged German
 # books. Require an intact spelling elsewhere and a rare half. Leave ordinary
 # compounds, URLs, dashes and ambiguous overlaps alone.
 if src=='deu_Latn' and repeated and len(hits)>=20:
  counts=Counter(m.group() for t in texts for m in re.finditer(r'\b[A-Za-zÀ-ÖØ-öø-ÿ]+\b',t))
  for text in texts:
   for m in re.finditer('(?='+_SEPARATED.pattern+')',text):
    a,b=m.groups();word=a+b
    if len(word)>=4 and counts[word] and min(counts[a],counts[b])<=2 and not a.isupper() and b not in ('und','oder','ist','mit','für','ein','eine'):
     fixed[a+' '+b]=word
 return fixed

def repair_source(text,repairs,stats):
 if not repairs:return text
 def join(m):
  if m.group() not in repairs:return m.group()
  stats['mots reconstitués']+=1
  return repairs[m.group()]
 text=_FRACTURE.sub(join,text)
 # Try each word as a potential start (also the second word of a non-match).
 out=[];pos=0
 for m in re.finditer(r'\b(?=[A-Za-zÀ-ÖØ-öø-ÿ])',text):
  if m.start()<pos:continue
  hit=_SEPARATED.match(text,m.start())
  if hit and hit.group() in repairs:
   out.extend((text[pos:hit.start()],join(hit)));pos=hit.end()
 return ''.join(out)+text[pos:] if out else text

def _codes(text):
 return (c for c in (f'ZX{17+11*i}' for i in range(10000)) if c not in text)
def _code_rx(code):return re.compile(r'(?<![A-Za-z0-9])'+code+r'(?!\d)')

def _unmask(out,table):
 """Put literals back. None if a code was lost or duplicated by the engine."""
 for code,_ in table:
  if len(_code_rx(code).findall(out))!=1:return None
 for code,orig in table:out=_code_rx(code).sub(lambda m:orig,out)
 return out

# ---------------------------------------------------------------------------
# Universal glossary. Entries come from the user ("source -> imposed translation",
# or an empty translation = never translate). Nothing is bundled for any author.
# A term written with a capital letter is matched case-sensitively (names, German
# nouns); otherwise case is ignored. Translated terms of 5+ letters also match
# inflected forms (Wille, Willen, Willens). Every imposed term is checked in the
# translation; when missing it is re-applied, and if that fails it is reported.
# ---------------------------------------------------------------------------
GLOSSARY_FIELDS=['source','cible','de','vers','note']

def lower_words(texts):
 """Words written in lower case somewhere in the document."""
 return {w for t in texts for w in re.findall(r'\b[^\W\d_]+\b',t) if w[:1].islower()}

_INITIAL=re.compile(r'(?:^|[:;.!?])[\s"„“”«»‚‘’\'(\[—–-]*$')
def glossary_hits(rule,text):
 """Matches of a rule. A capitalised term whose lower-case form is also used in the document
 (German "Ich" = I / "das Ich" = the self, English "Black" = name / colour) is ambiguous at the
 start of a sentence, where every word has a capital: those occurrences are left to the engine."""
 return [m for m in rule['rx'].finditer(text) if not (rule.get('ambiguous') and _INITIAL.search(text[:m.start()]))]

def glossary_rules(entries,src,dst,lower=None):
 rules=[]
 for e in entries or []:
  term=' '.join(str(e.get('source') or '').split())
  if not term or not re.search(r'[^\W\d_]',term):continue
  if str(e.get('de') or '*').strip() not in ('*','',src,bcp47(src)):continue
  if str(e.get('vers') or '*').strip() not in ('*','',dst,bcp47(dst)):continue
  target=' '.join(str(e.get('cible') or '').split())
  keep=not target or target==term
  words=term.split(' ');last=words[-1]
  suffix=r"(?:s|'s|’s)?" if keep else (r'\w{0,3}' if len(last)>=5 and last[-1].isalpha() else '')
  flags=0 if any(c.isupper() for c in term) else re.I
  rx=re.compile(r'(?<!\w)'+r'\s+'.join(re.escape(w) for w in words)+suffix+r'(?!\w)',flags)
  rules.append(dict(term=term,target=target or term,keep=keep,rx=rx,ambiguous=flags==0 and lower is not None and words[0].lower() in lower))
 rules.sort(key=lambda r:-len(r['term']))         # longest first: "machine learning model" before "machine learning"
 return rules

def term_present(out,target):
 """Is the imposed translation in the output? Accent-insensitive and inflection-tolerant;
 a capitalised imposed term (Moi, Soi) must keep its capital letter."""
 words=re.findall(r'\w+',_fold(target))
 if not words:return True
 parts=[re.escape(w) if len(w)<5 else re.escape(w[:-2])+r'\w{0,4}' for w in words]
 cap=target.strip()[:1].isupper()
 return any(not cap or out[m.start()].isupper() for m in re.finditer(r'(?<!\w)'+r'\W+'.join(parts)+r'(?!\w)',_fold(out)))

def read_glossary(raw):
 """CSV/TSV bytes -> entries. Columns: source, cible[, de, vers, note]; a header row is optional."""
 import csv
 text=raw.decode('utf-8-sig') if isinstance(raw,bytes) else raw
 sample=text[:4096]
 delim='\t' if '\t' in sample else ';' if sample.count(';')>sample.count(',') else ','
 rows=[r for r in csv.reader(io.StringIO(text),delimiter=delim) if any(c.strip() for c in r)]
 if rows and [c.strip().lower() for c in rows[0][:2]]==['source','cible']:rows=rows[1:]
 out=[]
 for r in rows:
  r=(r+['']*5)[:5]
  if r[0].strip():out.append(dict(zip(GLOSSARY_FIELDS,[c.strip() for c in r])))
 return out

def write_glossary(entries):
 import csv
 b=io.StringIO();w=csv.writer(b,delimiter=';')
 w.writerow(GLOSSARY_FIELDS)
 for e in entries:w.writerow([e.get(k,'') or '' for k in GLOSSARY_FIELDS])
 return b.getvalue().encode('utf-8')

def ensure_vmap(model):
 """NLLB output restricted to Latin-script tokens when the target language is written in Latin script
 (CTranslate2 vocabulary map). The output layer has 256 000 entries; 143 000 remain. Non-Latin tokens
 present in the source stay allowed (Greek or Cyrillic quotations are kept). Measured: 19-20 % faster,
 same chrF on FLORES. Built locally from the installed vocabulary; nothing is downloaded."""
 path=Path(model)/'vmap.txt'
 if path.is_file():return True
 try:
  voc=json.loads((Path(model)/'shared_vocabulary.json').read_text(encoding='utf-8'))
  def latin(t):
   return all(c.isascii() or not c.isalpha() or 'LATIN' in unicodedata.name(c,'') for c in t.replace('▁',''))
  lang=re.compile(r'[a-z]{3}_[A-Z][a-z]{3}')
  keep=[t for t in voc if latin(t) and not lang.fullmatch(t)]
  other=[t for t in voc if not latin(t) and not lang.fullmatch(t) and '\t' not in t and t.strip()]
  tmp=path.with_suffix('.tmp')
  with open(tmp,'w',encoding='utf-8') as f:
   f.write('\t'+' '.join(keep)+'\n')
   for t in other:f.write(t+'\t'+t+'\n')
  os.replace(tmp,path);return True
 except (OSError,ValueError):return False

def opus_vmap(model):
 """Marian uses a joint vocabulary. Keep every target piece, individual characters
 and pieces copied from this batch. Never replace a custom vocabulary map."""
 root=Path(model);path=root/'vmap.txt'
 try:
  if path.exists():
   with path.open('rb') as f:return f.read(16).startswith(b'\t</s> <unk> ') and (root/'polyglot-map-v1').is_file()
  import sentencepiece as spm
  sp=spm.SentencePieceProcessor(model_file=str(root/'target.spm'))
  target={sp.id_to_piece(i) for i in range(len(sp))}
  vocab=(root/'shared_vocabulary.txt').read_text(encoding='utf-8').splitlines()
  if not (vocab[:2]==['</s>','<unk>'] and len(target-set(vocab))<10 and len(vocab)>1.3*len(target)):return False
  keep=[t for t in vocab if t in target or len(t)==1 or t in ('<pad>','<s>','</s>','<unk>')]
  if any(not t or any(c.isspace() for c in t) for t in keep):return False
  allowed=set(keep)
  with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=root,delete=False) as f:
   f.write('\t'+' '.join(keep)+'\n')
   for t in vocab:
    if t not in allowed and t and not any(c.isspace() for c in t):f.write(t+'\t'+t+'\n')
   tmp=Path(f.name)
  os.replace(tmp,path)
  (root/'polyglot-map-v1').write_text('1')
  return True
 except (ImportError,OSError,RuntimeError,ValueError):return False

def _cuda_available():
 # Only probe the GPU backend on supported desktop systems. Never install a driver.
 if platform.system() not in ('Windows','Linux'):return False
 try:
  import ctranslate2
  return ctranslate2.get_cuda_device_count()>0
 except (AttributeError,RuntimeError,OSError,ValueError):return False

def _cuda_main(model):
 """Isolate CUDA libraries from the app. A driver failure cannot kill the queue."""
 import ctranslate2,sys
 supported=ctranslate2.get_supported_compute_types('cuda')
 precision=next((x for x in ('int8_float16','float16') if x in supported),None)
 if not precision:return
 decoder=ctranslate2.Translator(model,device='cuda',compute_type=precision,inter_threads=1)
 for line in sys.stdin.buffer:
  tokens,options=json.loads(line)
  result=decoder.translate_batch(tokens,**options)
  rows=[[r.hypotheses,r.scores] for r in result]
  sys.stdout.buffer.write(b'PG1 '+json.dumps(rows,allow_nan=False).encode()+b'\n')
  sys.stdout.buffer.flush()

class _CudaDecoder:
 """One local child per loaded GPU engine. No text files, network or background server."""
 def __init__(self,model):
  import sys
  self.process=subprocess.Popen([sys.executable,'-u',str(Path(__file__).resolve()),'--cuda-worker',str(model)],
     stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
     creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 def close(self):
  p=getattr(self,'process',None)
  if p is None:return
  self.process=None
  try:
   if p.poll() is None:p.kill()
   p.wait(timeout=3)
  except (OSError,subprocess.TimeoutExpired):pass
  for pipe in (p.stdin,p.stdout):
   try:pipe.close()
   except OSError:pass
 def __del__(self):self.close()
 def translate_batch(self,tokens,**options):
  from types import SimpleNamespace
  p=self.process
  def expire():
   try:p.kill()
   except OSError:pass
  watchdog=threading.Timer(180,expire);watchdog.daemon=True;watchdog.start()
  try:
   p.stdin.write(json.dumps([tokens,options]).encode()+b'\n');p.stdin.flush()
   for line in p.stdout:
    if line.startswith(b'PG1 '):
     rows=json.loads(line[4:])
     if len(rows)!=len(tokens):break
     return [SimpleNamespace(hypotheses=hyps,scores=[float(x) for x in scores]) for hyps,scores in rows]
   raise RuntimeError('Calcul GPU interrompu')
  finally:watchdog.cancel()

def _cpu_layouts(threads,kind):
 # Limit concurrent decoding workspaces on the larger multilingual models.
 if kind=='opus':
  return {2:(1,2),3:(1,3),4:(2,4),6:(3,2),8:(4,2)}.get(threads,(1,1))
 return (1,2) if threads%2==0 else (1,1)

class Engine:
 def __init__(self,model,cache,kind="nllb",threads=None,pair=None,parallel=False,defer=False):
  import ctranslate2
  from transformers import AutoTokenizer
  self.kind=kind
  if kind=='opus':
   from transformers import MarianTokenizer
   self.tok=MarianTokenizer.from_pretrained(str(model),local_files_only=True)
   self.codes=list(pair or OPUS_PAIR)
   self.opus_map=tuple(self.codes)==OPUS_PAIR and opus_vmap(model)
   spec=SPECIALISTS.get(tuple(self.codes),{})
   self.prefix=spec.get('prefix','')             # multi-target Marian models need >>lang<<
   self.engine_id='opus-de-fr-7c08281' if tuple(self.codes)==OPUS_PAIR else f"{spec.get('dir','opus')}-{spec.get('rev','?')[:7]}"
  else:
   self.tok=AutoTokenizer.from_pretrained(str(model),local_files_only=True)
   self.codes=sorted(x for x in self.tok.get_vocab() if re.fullmatch(r'[a-z]{3}_[A-Z][a-z]{3}',x))
   # 'model' is the 600M engine (cache ids unchanged since 1.0); any other folder (nllb-1.3b) gets its own id
   self.engine_id='nllb' if Path(model).name=='model' else 'nllb-'+re.sub(r'^nllb-','',Path(model).name)
   self.vmap=ensure_vmap(model)
  self.threads=threads or min(8,physical_cores())
  self.model_dir=str(model);self.runtime=ctranslate2.__version__
  self.profile_path=None
  self.tr=None;self.workers=2 if parallel and self.threads%2==0 else 1
  self.auto_device=defer
  if not defer:self._layout(self.workers)
  self.cache=cache
  self.lock=threading.RLock()
  self.glossary=[];self.fallback=None
 def _layout(self,workers):
  """Swap the decoder without retaining two sets of model weights."""
  import ctranslate2
  if self.threads%workers:raise ValueError('Répartition CPU incompatible')
  if getattr(self,'workers',None)==workers and self.tr is not None:return
  self.tr=None
  self.intra_threads=self.threads//workers
  self.tr=ctranslate2.Translator(self.model_dir,device='cpu',compute_type='int8',
                                intra_threads=self.intra_threads,inter_threads=workers)
  self.workers=workers
 def translate(self,text,src,dst,beam=4):
  return self.translate_many([text],src,dst,beam)[0]
 def translate_many(self,texts,src,dst,beam=1,progress=lambda a,b:None,report=None,stop=None):
  # Tokenizer source language is mutable; serialize jobs sharing the engine.
  with self.lock:
   return _translate_many(self,texts,src,dst,beam,progress,report,stop)

BATCH={False:(128,4096),True:(128,4096)}  # (sentences, source tokens) per model call; 1.3.1: 64/2048 -> 128/4096 (-5 to -12 %)
CHUNK=1024                                # texts per pass (sorted by length inside); 1.3.1: 256 -> 1024, book -4 %
def _probe_batches(ordered,pending,capacity,budget):
 """Interleave adjacent lengths to compare two layouts on disjoint, useful work."""
 n=min(capacity,len(ordered)//4)
 center=len(ordered)//2
 while n>=32:
  group=ordered[center-n:center+n]
  if len(pending[group[-1]])*n<=budget:
   first,second=group[::2],group[1::2]
   if sum(len(pending[u]) for u in first)<budget//5:return []
   del ordered[center-n:center+n]
   return [first,second]
  n//=2
 return []

def _word_vote(candidates,source):
 """Accept an alternative only when independent short contexts agree."""
 patterns=(r'Le mot\s+[«"]\s*(.+?)[.]?\s*[»"]\.?',r'Exemple\s*:\s*(.+?)\.?',r'(?:Thème|Sujet)\s*:\s*(.+?)\.?',r'(?:Mots?[- ]clés?|Tag)\s*:\s*(.+?)\.?',r'Un(?:e)?\s+(.+?)\.?')
 choices=[]
 for (out,ended),pat in zip(candidates,patterns):
  m=re.fullmatch(pat,out.strip(),re.I) if ended else None
  if not m:continue
  v=m.group(1).strip(' .«»"')
  if not re.fullmatch(r"[^\W\d_]+(?:[ '’-][^\W\d_]+){0,2}",v) or v.casefold()==source.casefold():continue
  choices.append(v.casefold())
 if not choices:return None
 ranked=Counter(choices).most_common()
 if ranked[0][1]<2 or (len(ranked)>1 and ranked[1][1]==ranked[0][1]):return None
 val=ranked[0][0]
 return val.capitalize() if source[0].isupper() else val

def _repeated_clauses(text):
 """A long exact refrain can make MT delete occurrences or loop. Decode
 repeated units once but preserve all occurrences, including the final coda.
 Only consider normalised prose and exact word boundaries, never partial matches."""
 if len(text)<480 or PROTECTED.search(text):return [text]
 words=text.split(' ')
 if len(words)<24 or ' '.join(words)!=text:return [text]
 for size in range(8,min(len(words)//3,160)+1):
  if words[size]!=words[0] or words[size*2]!=words[0]:continue
  prefix=words[:size]
  if prefix!=words[size:2*size] or prefix!=words[2*size:3*size]:continue
  if not any(w.endswith((',',':',';','!','?','—','–')) for w in prefix):continue
  count=3
  while words[count*size:(count+1)*size]==prefix:count+=1
  if count*size<len(words):count-=1
  unit=' '.join(prefix)
  chunks=[unit]*count
  if count*size<len(words):chunks.append(' '.join(words[count*size:]))
  if ' '.join(chunks)==text:return chunks
 return [text]


def _translate_many(self,texts,src,dst,beam,progress,report=None,stop=None):
 report=report if report is not None else new_report()
 stats=report['stats'];first_issue=len(report['issues'])
 headings=set(report.pop('_headings',())) if beam<3 else set()
 self.untranslated=[];self.recovered=[];self.quality_warnings=[]
 self.stats=perf={'inference_calls':0,'model_segments':0,'cache_hits':0,'inference_seconds':0.0,'retries':0}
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
 # Latin-script source and target only: CTranslate2 4.x fails (IndexError) when many non-Latin source
 # tokens enlarge the map (measured on Arabic). A failure still falls back to the full vocabulary below.
 opus_map=kind=='opus' and beam==1 and bool(getattr(self,'opus_map',False))
 vmap=[opus_map or bool(getattr(self,'vmap',False)) and dst.endswith('_Latn') and src.endswith('_Latn')]
 workers=getattr(self,'workers',1)
 profile=getattr(self,'profile_path',None)
 profile_key=None
 if profile and self.threads>=2:
  layouts=_cpu_layouts(self.threads,kind)
  profile=Path(profile)
  profile_key=f'v4:{platform.system()}:{platform.machine()}:{platform.processor()}:{self.runtime}:{engine_id}:{src}:{dst}:{self.threads}:{beam}'
 def layout(n):
  nonlocal workers
  if n!=workers or self.tr is None:
   try:self._layout(n)
   except (RuntimeError,ValueError,MemoryError):
    self._layout(1)
    perf['layout_fallback']=True
   workers=self.workers
  perf['workers']=workers
 entries=getattr(self,'glossary',None)
 repairs=source_repairs(texts,src)
 rules=glossary_rules(entries,src,dst,lower_words(texts) if entries else None)
 fallback=getattr(self,'fallback',None)
 state=Counter()                             # 'lost': kept in the source language; 'nocache': do not cache
 prefix=getattr(self,'prefix','')
 special=set(getattr(self.tok,'all_special_tokens',None) or ())
 # The DE-FR tokenizer is a joint Marian vocabulary. Match its canonical
 # source pieces including unknowns and EOS. Use the regular tokenizer for
 # inline special tokens, custom vocabularies and multilingual prefixes.
 fast_spm=(opus_map and not prefix and getattr(self.tok,'spm_source',None)
           and hasattr(self.tok,'spm_target') and hasattr(self.tok,'encoder') and hasattr(self.tok,'decoder'))
 def detok(h):
  if fast_spm:
   return self.tok.spm_target.decode_pieces([t for t in h if t not in special]).replace('▁',' ').strip()
  # same text as tok.decode(ids, skip_special_tokens=True) (checked on 600 FLORES outputs), 4-15x faster
  if special and hasattr(self.tok,'convert_tokens_to_string'):return self.tok.convert_tokens_to_string([t for t in h if t not in special]).strip()
  return self.tok.decode(self.tok.convert_tokens_to_ids(h),skip_special_tokens=True).strip()
 token_cache={}
 def tokens(s):
  # memoised: plan() measures each sentence, then the same text (or its masked form) is sent to the model
  t=token_cache.get(s)
  if t is None:
   if len(token_cache)>20000:token_cache.clear()
   v=model_input(s)
   if fast_spm and '<' not in v and '>>' not in v:
    vocab=self.tok.encoder
    t=[piece if piece in vocab else self.tok.unk_token for piece in self.tok.spm_source.encode(v,out_type=str)]+[eos]
   else:t=self.tok.convert_ids_to_tokens(self.tok.encode((prefix+' ' if prefix else '')+v))
   token_cache[s]=t
  return list(t)
 def halves(s):
  """Cut near the middle, preferring punctuation, never inside a word. None if impossible."""
  ends=[m.end() for m in re.finditer(r'\S+\s+',s)]
  if not ends:return None
  mid=len(s)/2
  punct=[e for e in ends if re.search(r'[,;:—–)]\s+$',s[:e]) and abs(e-mid)<=len(s)*0.3]
  cut=min(punct or ends,key=lambda e:abs(e-mid))
  a,b=s[:cut].strip(),s[cut:].strip()
  return (a,b) if a and b else None
 def infer(toks,b=None,max_len=None,sources=None,**extra):
  opts={'target_prefix':[[dst]]*len(toks),'use_vmap':vmap[0]} if kind=='nllb' else {}
  # A retry always has the entire OPUS vocabulary available.
  if opus_map and vmap[0] and b is None:opts['use_vmap']=True
  # Output budget follows the input: a degenerate loop stops early instead of running to the limit.
  max_len=max_len or min(hard,3*max(len(t) for t in toks)+20)
  perf['inference_calls']+=1;perf['model_segments']+=len(toks);t0=time.perf_counter()
  # Split short lots evenly. A fixed token threshold often left the second worker idle.
  max_batch=4096 if fast_spm and b is None and not isinstance(self.tr,_CudaDecoder) else 2048
  batch_type='tokens'
  if sources and (b or beam)>1 and max(map(len,toks))<=96:opts['num_hypotheses']=min(b or beam,3)
  if workers>1:
   batch_type='examples'
   max_batch=max(1,min((len(toks)+workers-1)//workers,2048//max(1,max(map(len,toks)))))
  def call():
   options=dict(beam_size=b or beam,max_decoding_length=max_len,max_input_length=hard+32,
                return_end_token=True,return_scores=True,max_batch_size=max_batch,batch_type=batch_type,**opts,**extra)
   if self.tr is None:layout(workers)
   if isinstance(self.tr,_CudaDecoder):
    try:
     out=self.tr.translate_batch(toks,**options)
     perf['device']='cuda'
     return out
    except (OSError,RuntimeError,ValueError,TypeError,MemoryError):
     self.tr.close();self.tr=None;self.auto_device=False
     perf['device_fallback']=True
     layout(_cpu_layouts(self.threads,kind)[0])
   perf['device']='cpu'
   return self.tr.translate_batch(toks,**options)
  try:
   try:res=call()
   except MemoryError:
    if max_batch<=2048:raise
    max_batch=2048;perf['batch_fallback']=True;res=call()
   except (IndexError,RuntimeError) as ex:
    if not opts.get('use_vmap') or 'position' in str(ex).lower():raise
    vmap[0]=opts['use_vmap']=False;perf['vmap_off']=perf.get('vmap_off',0)+1;res=call()
  finally:perf['inference_seconds']+=time.perf_counter()-t0
  perf['generated_tokens']=perf.get('generated_tokens',0)+sum(len(r.hypotheses[0]) for r in res)
  outs=[];last_scores[:]=[(getattr(r,'scores',None) or [None])[0] for r in res]
  def decode(seq):
   h=list(seq)
   if kind=='nllb' and h and h[0]==dst:h=h[1:]
   ended=bool(h) and h[-1]==eos
   if ended:h=h[:-1]
   return detok(h),ended
  for i,r in enumerate(res):
   initial=decode(r.hypotheses[0])
   # Beam search already computed these hypotheses. Only decode lower-ranked
   # alternatives if the leading one shows observable evidence of a fault.
   if sources and len(r.hypotheses)>1:
    source=sources[i];fault=quality_problem(source,*initial)
    if fault in ('nombres','vide','inchangé') or (not fault and fidelity_flags(source,initial[0],src,dst)):
     stats['choix multiples']+=1
     for rank,h in enumerate(r.hypotheses[1:],1):
      other,ended=decode(h)
      if not ended or quality_problem(source,other) or fidelity_flags(source,other,src,dst):continue
      if PROTECTED.findall(source)!=PROTECTED.findall(other):continue
      if re.findall(r'ZX[0-9]+',source)!=re.findall(r'ZX[0-9]+',other):continue
      if not fault and not _better_translation(source,initial[0],other,src,dst,r.scores[rank]-r.scores[0]):continue
      initial=(other,True);last_scores[i]=r.scores[rank];stats['alternatives retenues']+=1;break
   outs.append(initial)
  return outs
 def safe_infer(toks,**kw):
  try:return infer(toks,**kw)
  except RuntimeError as ex:
   if 'position' not in str(ex).lower():raise
   if len(toks)==1:return [('',False)]
   sources=kw.pop('sources',None)
   single=[safe_infer([t],sources=[sources[i]] if sources else None,**kw)[0] for i,t in enumerate(toks)]
   last_scores[:]=[None]*len(single)
   return single
 def repair(s,out,problem,depth=0,retried=None):
  """Second chance for a suspicious sentence: wider beam, then split, then the NLLB fallback
  if one is set; else keep the best usable output and flag it, or the source text."""
  if problem=='inchangé':out2,p2=out,problem       # copied unchanged (often another language): a wider beam copies it again
  else:
   stats['reprises']+=1;perf['retries']+=1
   # full output budget only when the first answer was cut off; otherwise a looping retry stops early
   out2,ended2=retried if retried is not None else safe_infer([tokens(s)],sources=[s],b=max(beam,4),max_len=hard if problem=='tronqué' else None,repetition_penalty=1.15)[0]
   p2=quality_problem(s,out2,ended2)
   if p2 is None:return out2
  if p2 not in ('nombres','inchangé') and depth<3:          # unchanged text (another language?): splitting does not help
   h=halves(s)
   if h:
    stats['redécoupages']+=1
    return ' '.join(translate_piece(x,depth+1) for x in h)
  if fallback is not None:
   try:
    fb=fallback(s,src,dst)
    if fb and fb.strip() and quality_problem(s,fb) is None:
     stats['secours NLLB']+=1;state['nocache']+=1;state['fallback']+=1
     return fb
   except Exception:pass
  for o,p in ((out2,p2),(out,problem)):
   if p not in ('tronqué','vide','répétition','ajout') and o.strip():   # never keep invented text
    report['issues'].append({'type':p,'source':s,'sortie':o});stats['signalés']+=1
    return o
  # Nothing usable: keep the original text rather than lose or invent content.
  report['issues'].append({'type':'non traduit','source':s,'sortie':s});stats['non traduits']+=1
  state['lost']+=1;state['nocache']+=1
  return s
 def grouped_retries(batch,problems):
  # Recompute only failing sentences, bounded in both length and memory.
  groups={};ret={}
  for i,(u,p) in enumerate(zip(batch,problems)):
   if p is None or p=='inchangé':continue
   tok=tokens(meta[u][0])
   groups.setdefault('cut' if p=='tronqué' else len(tok)//16,[]).append((i,tok))
  for group,items in groups.items():
   for ix in range(0,len(items),8):
    part=items[ix:ix+8]
    if len(part)<2:continue
    if stop and stop():raise Interrupted('Traduction suspendue')
    vals=safe_infer([v for i,v in part],sources=[meta[batch[i]][0] for i,v in part],b=max(beam,4),max_len=hard if group=='cut' else None,repetition_penalty=1.15)
    if len(vals)!=len(part):raise ValueError('Lot de reprise incomplet')
    ret.update((i,v) for (i,_),v in zip(part,vals))
    perf['grouped_retries']=perf.get('grouped_retries',0)+len(part)
  return ret
 def translate_piece(s,depth=0):
  if not needs_model(s):return s
  if len(tokens(s))>limit:
   h=halves(s)
   if h:return ' '.join(translate_piece(x,depth) for x in h)
  out,ended=safe_infer([tokens(s)])[0]
  p=quality_problem(s,out,ended)
  return out if p is None else repair(s,out,p,depth)
 meta={};last_scores=[];conf={}
 def prepare(u):
  """Masked model input, literal table, translated glossary rules and cache signature of a unit."""
  spans=[(m.start(),m.end()) for m in PROTECTED.finditer(u)]
  clock={}
  if src=='eng_Latn' and dst=='fra_Latn' and 'past' in u.lower():
   for match in _SPOKEN_TIME.finditer(u):
    if any(a<match.end() and match.start()<b for a,b in spans):continue
    clock[match.span()]=_spoken_time(match);spans.append(match.span())
  hits=[]
  for r in rules:
   found=False
   for m in glossary_hits(r,u):
    if any(a<m.end() and m.start()<b for a,b in spans):continue
    found=True
    if not r['keep']:break
    spans.append(m.span())                       # every occurrence of a never-translate term
   if found:hits.append(r)
  spans.sort();codes=_codes(u);table=[];parts=[];pos=0
  for a,b in spans:
   c=next(codes);parts.append(u[pos:a]+c);table.append((c,clock.get((a,b),u[a:b])));pos=b
  parts.append(u[pos:])
  sig=[(r['term'],r['target'],r['keep']) for r in hits]
  if clock:sig.append(('clock',1))
  meta[u]=(''.join(parts),table,[r for r in hits if not r['keep']],sig)
  return meta[u]
 def short_phrase(u):
  return beam==1 and len(u)<=90 and 2<=len(u.split())<=6
 def key(u):
  sig=meta[u][3] if u in meta else []
  cache_id=engine_id+'-isolated1' if opus_map and re.fullmatch(r'[A-Za-zÄÖÜäöüß][a-zäöüß]{4,29}',u) else engine_id
  if u in headings:cache_id+='-title3'
  elif short_phrase(u):cache_id+='-short3'
  return hashlib.sha256(json.dumps([CACHE_VERSION,cache_id,src,dst,beam,u]+([sig] if sig else []),ensure_ascii=False).encode()).hexdigest()
 def fragments(u,table):
  """Fallback when the engine lost a code: translate the text around each literal separately."""
  stats['fragments autour des éléments protégés']+=1
  rx=re.compile('('+'|'.join(re.escape(c) for c,_ in table)+')');orig=dict(table);out=[]
  for piece in rx.split(meta[u][0]):
   if piece in orig:out.append(orig[piece]);continue
   lead=piece[:len(piece)-len(piece.lstrip())];trail=piece[len(piece.rstrip()):]
   out.append(lead+(translate_piece(piece.strip()) if piece.strip() else '')+trail)
  return ''.join(out)
 def attempt(masked,table,trules):
  out,ended=safe_infer([tokens(masked)])[0]
  if quality_problem(masked,out,ended):return None
  out=_unmask(out,table)
  return out if out is not None and all(term_present(out,r['target']) for r in trules) else None
 def enforce(u,out,trules):
  """Imposed glossary translations: verify, re-apply, else report (never silently)."""
  missing=[r for r in trules if not term_present(out,r['target'])]
  if not missing:
   stats['termes du glossaire respectés']+=len(trules);return out
  masked,table,_,_=meta[u]
  # 1. the imposed term written into the source sentence (keeps the engine's grammar)
  def replace(text,r,fn):
   out=[];pos=0
   for m in glossary_hits(r,text):out.append(text[pos:m.start()]+fn(m));pos=m.end()
   return ''.join(out)+text[pos:]
  m2=masked
  for r in missing:m2=replace(m2,r,lambda m,t=r['target']:t)
  cand=attempt(m2,table,trules)
  if cand is None:
   # 2. the term replaced by a code, the code replaced by the imposed term
   t2=list(table);m3=masked;codes=_codes(masked+' '.join(c for c,_ in table))
   for r in missing:
    def sub(m,r=r):
     c=next(codes);t2.append((c,r['target']));return c
    m3=replace(m3,r,sub)
   cand=attempt(m3,t2,trules)
  if cand is not None:
   stats['termes du glossaire respectés']+=len(trules);stats['termes du glossaire réimposés']+=len(missing)
   if dst[:3]=='fra':                          # "le âme" -> "l'âme" in front of an inserted term
    for r in missing:
     if re.match(r'[aeiouyàâäéèêëîïôöûüœæ]',r['target'],re.I):
      cand=re.sub(r"(?<!\w)([Ll]e|[Ll]a|[Dd]e|[Qq]ue|[Jj]e|[Mm]e|[Tt]e|[Ss]e|[Nn]e)\s+(?="+re.escape(r['target'])+r")",lambda m:m.group(1)[:-1]+"'",cand)
   return cand
  for r in missing:
   report['issues'].append({'type':'glossaire','source':u,'sortie':out,'terme':r['term']+' → '+r['target']});stats['termes du glossaire non appliqués']+=1
  stats['termes du glossaire respectés']+=len(trules)-len(missing)
  return out
 def revisit_short(batch,results,scores):
  # Focus the extra decoding budget on uncertain short sentences, in any document type.
  nonlocal review_budget
  if beam!=1 or not review_budget:return
  ranked=[]
  for i,(u,sc) in enumerate(zip(batch,scores)):
   if sc is None or u in headings or not short_phrase(u) or meta[u][1] or meta[u][3]:continue
   flags=fidelity_flags(u,results[i][0],src,dst)
   if (flags or sc<-.63) and not quality_problem(u,*results[i]):
    ranked.append((not bool(flags),sc,i))
  if not ranked:return
  cand=[i for _,_,i in sorted(ranked)[:review_budget]]
  if stop and stop():raise Interrupted('Traduction suspendue')
  review_budget-=len(cand)
  try:alts=safe_infer([pending[batch[i]] for i in cand],sources=[batch[i] for i in cand],b=3)
  except (RuntimeError,MemoryError):return
  if len(alts)!=len(cand) or len(last_scores)!=len(cand):return
  stats['phrases courtes revérifiées']+=len(cand)
  for i,alt,sc in zip(cand,alts,last_scores):
   if sc is None or alt==results[i] or not alt[1]:continue
   if quality_problem(batch[i],*alt) is not None or not _better_translation(batch[i],results[i][0],alt[0],src,dst,sc-scores[i]):continue
   results[i]=alt;scores[i]=sc;stats['phrases courtes révisées']+=1
 def revisit_prose(batch,results,scores):
  nonlocal prose_budget
  if beam!=1 or not prose_budget:return
  cand=[]
  for i,(u,sc) in enumerate(zip(batch,scores)):
   if sc is None or u in headings or meta[u][1] or meta[u][3] or short_phrase(u):continue
   v,ended=results[i]
   if not ended or len(pending[u])>96 or len(u)<30:continue
   flags=fidelity_flags(u,v,src,dst)
   if not flags and (sc>-.75 or (kind=='nllb' and len(pending)<128)):continue
   if quality_problem(u,v):continue
   cand.append((not bool(flags),sc,i))
  ranked=[i for _,_,i in sorted(cand)[:prose_budget]]
  if not ranked:return
  if stop and stop():raise Interrupted('Traduction suspendue')
  prose_budget-=len(ranked)
  units=[batch[i] for i in ranked]
  try:alts=safe_infer([pending[u] for u in units],sources=units,b=2)
  except (RuntimeError,MemoryError):return
  if len(alts)!=len(ranked) or len(last_scores)!=len(ranked):return
  stats['phrases approfondies']+=len(ranked)
  for i,(other,ended),sc in zip(ranked,alts,last_scores):
   if not ended or sc is None:continue
   if _better_translation(batch[i],results[i][0],other,src,dst,sc-scores[i]):
    results[i]=(other,True);scores[i]=sc;stats['phrases révisées']+=1
 def second_opinion(batch,results,scores):
  if not opus_map:return
  samples=[];indices=[]
  for i,(u,(out,ended),score) in enumerate(zip(batch,results,scores)):
   if not ended or score is None or meta[u][3] or meta[u][1]:continue
   if score> -1.60 and not (len(out.split())>=4 and score< -0.9):continue
   if re.fullmatch(r'[A-Za-zÄÖÜäöüß][a-zäöüß]{4,29}',u):
    indices.append(i)
    for frame in ('Das Wort "{}".','Beispiel: {}.','Thema: {}.','Stichwort: {}.','Ein {}.'):
     samples.append(tokens(frame.format(u)))
  if not samples:return
  guesses=[]
  for pos in range(0,len(samples),80):
   if stop and stop():raise Interrupted('Traduction suspendue')
   guesses.extend(safe_infer(samples[pos:pos+80],max_len=32))
  if len(guesses)!=len(samples):return
  for j,i in enumerate(indices):
   u=batch[i];choice=_word_vote(guesses[5*j:5*j+5],u)
   stats['mots revérifiés']+=1
   if choice and quality_problem(u,choice) is None and choice.casefold()!=results[i][0].casefold():
    results[i]=(choice,True);stats['mots révisés']+=1
 def finish_unit(u,raw):
  masked,table,trules,_=meta[u]
  out=_unmask(raw,table) if table else raw
  if out is None:out=fragments(u,table)
  if trules:out=enforce(u,out,trules)
  return restore_typography(u,out,dst)
 def plan(s):
  """[('copy', text) | ('model', [units])] for one text; units are normalised sentences."""
  # Only test the tail of plausible TOC entries (many dots can be expensive).
  toc=_LEADER.search(s) if len(s)<1024 and ('....' in s or '··' in s or '……' in s or '․․' in s) else None
  if toc and toc.start() and '\n' not in s and _has_letters(s[:toc.start()]):
   stats['renvois de sommaire']+=1
   return plan(s[:toc.start()])+[('copy',toc.group())]
  pieces,tail=split_sentences(repair_source(s,repairs,stats))
  out=[]
  for sep,sent in pieces:
   out.append(('copy',sep))
   norm=' '.join(clean_source(sent).split())
   if PAGE_MARK.fullmatch(norm) or not needs_model(PROTECTED.sub(' ',norm)):out.append(('copy',sent));stats['copiés']+=1;continue
   # Keep list markers out of the model, including their original separator.
   marker=re.match(r'^(?:\d{1,4}\)|\d{1,4}\.)([ \t]+)(?=[^\W\d_])',sent)
   if marker and (')' in marker.group() or re.match(r'[^:]{1,36}:',sent[marker.end():])):
    out.append(('copy',marker.group()))
    norm=' '.join(clean_source(sent[marker.end():]).split())
    if not needs_model(PROTECTED.sub(' ',norm)):out.append(('copy',sent[marker.end():]));continue
   repeated=_repeated_clauses(norm) if not rules else [norm]
   if len(repeated)>1:stats['motifs conservés']+=len(repeated)-1
   stack=list(reversed(repeated));units=[]
   while stack:
    u=stack.pop()
    if len(tokens(u))>limit:
     h=halves(u)
     if h:stack.extend(reversed(h));continue
    units.append(u)
   out.append(('model',units))
  out.append(('copy',tail))
  return out
 outputs=[None]*len(texts);done=0;plans_all={}
 total_chars=sum(map(len,texts)) or 1;past_chars=0
 capacity,budget=BATCH[workers>1]
 with sqlite3.connect(self.cache,timeout=30) as db:
  db.execute('create table if not exists translations(k text primary key,v text)')
  db.execute('create table if not exists confidence(k text primary key,s real)')
  db.execute('create table if not exists warnings(k text primary key, v text)')
  db.execute('create table if not exists checked19(k text primary key) without rowid')
  for start in range(0,len(texts),CHUNK):
   if stop and stop():raise Interrupted('Traduction suspendue')
   keys={}
   chunk=texts[start:start+CHUNK];plans={};values={};pending={}
   for i,s in enumerate(chunk):
    if not s.strip():outputs[start+i]=s;done+=1;continue
    if s in plans:continue
    plans[s]=plans_all[s]=plan(s)
    for kind_,item in plans[s]:
     if kind_!='model':continue
     for u in item:
      if u in values or u in keys:continue
      masked=prepare(u)[0]
      if not needs_model(re.sub(r'ZX\d+',' ',masked)):
       values[u]=finish_unit(u,masked);continue                      # only literals / kept terms
      keys[u]=key(u)
   rows={};hashes=list(keys.values())
   for j in range(0,len(hashes),500):
    ks=hashes[j:j+500]
    query='select t.k,t.v,c.s,w.v,q.k from translations t left join checked19 q on q.k=t.k left join confidence c on c.k=t.k left join warnings w on w.k=t.k where t.k in ('+','.join('?'*len(ks))+')'
    rows.update((k,(v,sc,warn,checked)) for k,v,sc,warn,checked in db.execute(query,ks))
   for u,k in keys.items():
    if k not in rows:
     pending[u]=tokens(meta[u][0]);continue
    v,sc,warn,checked=rows[k]
    # Migrate selectively. Keep ordinary cached translations from previous
    # versions, and give old warnings and measurable risks one more chance.
    if not checked and ((warn and warn!='[]') or (sc is not None and sc<-.75 and len(u)>30) or fidelity_flags(u,v,src,dst)):
     stats['anciennes alertes réexaminées']+=1
     pending[u]=tokens(meta[u][0]);continue
    if not v.strip() or (_has_letters(u) and not any(c.isalnum() for c in v)):
     pending[u]=tokens(meta[u][0]);continue
    values[u]=quote_comma(v,dst);stats['cache']+=1;perf['cache_hits']+=1
    if sc is not None:conf[u]=sc
    if warn:
     flags=json.loads(warn)
     report['issues'].extend(flags);stats['signalés']+=len(flags)
    elif sc is None:
     # A 1.3 cache has no warnings table. Recheck old, unscored results.
     problem=quality_problem(u,v)
     if problem:
      report['issues'].append({'type':problem,'source':u,'sortie':v});stats['signalés']+=1
    trules=meta[u][2]
    if trules:
     missing=[r for r in trules if not term_present(v,r['target'])]
     stats['termes du glossaire respectés']+=len(trules)-len(missing)
     for r in missing:
      report['issues'].append({'type':'glossaire','source':u,'sortie':v,'terme':r['term']+' → '+r['target']});stats['termes du glossaire non appliqués']+=1
   # Similar lengths reduce padding; the original order is rebuilt from the plans.
   ordered=sorted(pending,key=lambda u:len(pending[u]))
   prose_budget=min(16,max(1,len(pending)//55))
   review_budget=min(24,max(2,len(pending)//40))
   chunk_chars=sum(map(len,chunk))
   token_count=sum(len(t) for t in pending.values()) or 1
   completed=0
   # Only revisit a passage when one of the sentences it needs becomes available.
   waiting={};missing={}
   def finish(i):
    nonlocal done
    outputs[start+i]=''.join(item if k=='copy' else ' '.join(values[u] for u in item)
                             for k,item in plans[chunk[i]])
    done+=1
   for i,s in enumerate(chunk):
    if outputs[start+i] is not None:continue
    needed={u for k,item in plans[s] if k=='model' for u in item if u in pending}
    if not needed:finish(i)
    else:
     missing[i]=len(needed)
     for u in needed:waiting.setdefault(u,[]).append(i)
   probes=[];timings=[]
   if ordered and getattr(self,'auto_device',False) and not isinstance(self.tr,_CudaDecoder) and token_count>=512:
    if _cuda_available():
     try:
      self.tr=_CudaDecoder(self.model_dir)
      self.workers=workers=1
     except OSError:self.auto_device=False;perf['device_fallback']=True
    else:self.auto_device=False
   if isinstance(self.tr,_CudaDecoder):profile_key=None
   # Spend extra search only on short titles reused in the outline and headers.
   titles=deque(u for u in ordered if u in headings)
   if titles:ordered=[u for u in ordered if u not in headings]
   if ordered and profile_key:
    saved=_profiles(profile).get(profile_key)
    if isinstance(saved,bool):
     layout(layouts[int(saved)]);profile_key=None
    else:
     layout(layouts[0])
     if layouts[0]!=layouts[1] and len(ordered)>=512 and token_count>=10000:
      probes=_probe_batches(ordered,pending,capacity,budget)
   ordered=deque(ordered)
   if fast_spm and workers==1 and not isinstance(self.tr,_CudaDecoder):capacity,budget=160,5200
   while ordered or probes or titles:
    if stop and stop():raise Interrupted('Traduction suspendue')
    params={};testing=bool(probes)
    if testing:
     layout(layouts[2-len(probes)])
     batch=probes.pop(0)
     size=sum(len(pending[u]) for u in batch)
     seconds=perf['inference_seconds'];generated=perf.get('generated_tokens',0)
    elif titles:
     batch=[titles.popleft() for _ in range(min(8,len(titles)))]
     size=sum(len(pending[u]) for u in batch)
     params={'b':3};stats['titres approfondis']+=len(batch)
    else:
     batch=[];size=0
     while ordered and len(batch)<capacity:
      n=len(pending[ordered[0]])
      if batch and size+n>budget:break
      batch.append(ordered.popleft());size+=n
    try:results=safe_infer([pending[u] for u in batch],sources=[meta[u][0] for u in batch],**params)
    except (RuntimeError,MemoryError):
     if workers==1:raise
     layout(1);perf['layout_fallback']=True
     results=safe_infer([pending[u] for u in batch],sources=[meta[u][0] for u in batch],**params)
    if testing:
     # Time just the decoder. Account for different target lengths on the paired lots.
     cost=(perf['inference_seconds']-seconds)/max(1,perf.get('generated_tokens',0)-generated+size*.25)
     timings.append(cost)
     if len(timings)==2:
      if not perf.get('layout_fallback'):
       alternate=timings[1]<timings[0]*.93
       layout(layouts[int(alternate)])
       if not perf.get('layout_fallback'):_save_profile(profile,profile_key,alternate)
      perf['calibration_batches']=2;profile_key=None
    if len(results)!=len(batch):raise ValueError('Lot incomplet')
    scores=list(last_scores) if len(last_scores)==len(batch) else [None]*len(batch)
    revisit_short(batch,results,scores)
    revisit_prose(batch,results,scores)
    second_opinion(batch,results,scores)
    problems=[quality_problem(meta[u][0],out,ended) for u,(out,ended) in zip(batch,results)]
    retries=grouped_retries(batch,problems)
    store=[];store_conf=[];alerts=[]
    for i,(u,(out,ended),score) in enumerate(zip(batch,results,scores)):
     stats['phrases']+=1
     before=state.copy();masked=meta[u][0]
     p=problems[i];mark=len(report['issues'])
     if p is None and score is not None:conf[u]=score
     values[u]=finish_unit(u,out if p is None else repair(masked,out,p,retried=retries.get(i)))
     if state['lost']>before['lost']:self.untranslated.append(u)
     if state['fallback']>before['fallback']:self.recovered.append(u)
     if state['nocache']==before['nocache']:
      k=keys[u];store.append((k,values[u]))
      if u in conf:store_conf.append((k,conf[u]))
      # Glossary checks are already repeated on read. Other warnings must survive a resume.
      flags=[x for x in report['issues'][mark:] if x['type']!='glossaire']
      if flags or u not in conf:alerts.append((k,json.dumps(flags,ensure_ascii=False)))
    if store:
     replaced=[(k,) for k,v in store if k in rows]
     if replaced:
      db.executemany('delete from warnings where k=?',replaced)
      db.executemany('delete from confidence where k=?',replaced)
     db.executemany('insert or ignore into checked19 values (?)',[(k,) for k,v in store])
    db.executemany('insert or replace into translations values (?,?)',store)
    db.executemany('insert or replace into confidence values (?,?)',store_conf)
    db.executemany('insert or replace into warnings values (?,?)',alerts)
    db.commit()
    completed+=size
    perf['fraction']=(past_chars+chunk_chars*completed/token_count)/total_chars
    for u in batch:
     for i in waiting.get(u,()):
      missing[i]-=1
      if not missing[i]:finish(i)
    progress(done,len(texts))
   past_chars+=chunk_chars;perf['fraction']=past_chars/total_chars
   progress(done,len(texts))
 stats['segments']+=len(texts)
 # Model confidence (mean log-probability per sentence; lowest of the segment's sentences). Measured on
 # FLORES: Spearman 0.42-0.49 with sentence chrF; the 10 % least confident score ~11 chrF lower.
 seg=report.setdefault('confiance',{})
 for s_,p_ in plans_all.items():
  cs=[conf[u] for k,item in p_ if k=='model' for u in item if u in conf]
  if cs:seg[s_]=round(min(cs),3)
 self.quality_warnings=[{'source':i['source'],'reason':i['type']} for i in report['issues'][first_issue:]]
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

from contextvars import ContextVar
ALIGNMENTS=ContextVar('style_alignment',default=None)

def _project_style(src,start,fragment,total):
 """Azure offsets are inclusive. Ignore ambiguous, stale or partial mappings."""
 mappings=ALIGNMENTS.get()
 if not mappings:return
 whole=_norm(src);saved=mappings.get(whole)
 if not saved or saved[0]!=total:return
 fragment=_norm(fragment)
 left=len(_norm(src[:start]))
 if whole[left:left+1]==' ':left+=1
 right=left+len(fragment)
 if not fragment or whole[left:right]!=fragment:return
 if any(ord(c)>65535 for c in whole+total):return
 if not isinstance(saved[1],str) or len(saved[1])>100000:return
 links=[];other=[]
 for token in saved[1].split():
  m=re.fullmatch(r'(\d{1,6}):(\d{1,6})[-–](\d{1,6}):(\d{1,6})',token)
  if not m:return
  a,b,x,y=map(int,m.groups())
  if not (a<=b<len(whole) and x<=y<len(total)):return
  if left<=a and b<right:links.append((a,b+1,x,y+1))
  elif a<right and b>=left:return
  else:other.append((x,y+1))
 if not links:return
 lo=min(v[2] for v in links);hi=max(v[3] for v in links)
 if any(a<hi and b>lo for a,b in other):return
 if not _has_letters(total[lo:hi]) or hi-lo>max(32,len(fragment)*3):return
 for text,i,j,index in ((whole,left,right,0),(total,lo,hi,2)):
  if (i and text[i-1].isalnum() and text[i].isalnum()) or (j<len(text) and text[j].isalnum() and text[j-1].isalnum()):return
  # Gaps may contain punctuation/spaces only. Never absorb neighbouring prose.
  for row in sorted(links,key=lambda x:x[index]):
   if _has_letters(text[i:row[index]]):return
   i=max(i,row[index+1])
  if _has_letters(text[i:j]):return
 return lo,hi

def _typographic_match(total,needle):
 # A standalone phrase can differ from its inline occurrence by apostrophes,
 # hyphenation, punctuation and nonbreaking spaces. Require a unique word sequence.
 words=re.findall(r'\w+',_fold(needle))
 if not words or len(words)>28:return
 if len(words)==1 and len(words[0])<3:return
 pattern=r'(?<!\w)'+r"[\s’'‐‑–—«»“”.,:;!?()-]+".join(map(re.escape,words))+r'(?!\w)'
 found=list(re.finditer(pattern,_fold(total)))
 if len(found)==1:return found[0].span()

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
   fragment=getattr(translate,'style_fragment',None)
   if not callable(fragment):fragment=translate
   t=fragment(_norm(text)) if _has_letters(text) else _norm(text)
   found=None;method='';collision=False
   for mode,match in [('alignement',lambda:_project_style(src,pos,text,total)),
                      ('texte',lambda:_find(total,t,cursor)),('original',lambda:_find(total,_norm(text),cursor)),
                      ('typographie',lambda:_typographic_match(total,t))]:
    hit=match()
    if not hit:continue
    if any(hit[0]<e and s<hit[1] for s,e,_ in spans):collision=True;continue
    found,method=hit,mode;break
   if found:
    if stats is not None:stats['style '+method]+=1
    spans.append((found[0],found[1],style));cursor=found[1]
    if stats is not None:stats['mises en forme replacées']+=1
   else:
    if stats is not None:
     stats['mises en forme non replacées']+=1
     stats['style chevauchement' if collision else 'style sans correspondance']+=1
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

BLOCKS={'p','h1','h2','h3','h4','h5','h6','li','dt','dd','blockquote','figcaption','caption','td','th','div','pre'}
def bilingual_originals(root,vocab=XHTML_VOCAB):
 """Leaf text blocks (no block inside) to show in both languages, with a copy of the original.
 Navigation (table of contents) and non-translated parts are left single."""
 out=[]
 for el in root.iter():
  name=_local(el)
  if name not in BLOCKS or name=='pre' or _blocked(el,vocab):continue
  if any(_local(a)=='nav' for a in el.iterancestors()):continue
  if any(_local(d) in BLOCKS for d in el.iterdescendants()):continue
  if not _has_letters(''.join(el.itertext())):continue
  out.append((el,copy.deepcopy(el)))
 return out

def insert_originals(pairs,src):
 """Original first, then the translation. Copies lose their ids (ids must stay unique)."""
 for el,orig in pairs:
  for x in orig.iter():
   if isinstance(x.tag,str):
    for a in ('id','{http://www.w3.org/XML/1998/namespace}id'):x.attrib.pop(a,None)
  orig.set('class',(orig.get('class','')+' polyglot-original').strip())
  orig.set('{http://www.w3.org/XML/1998/namespace}lang',bcp47(src))
  orig.set('lang',bcp47(src))
  orig.set('style',(orig.get('style','').rstrip('; ')+'; ' if orig.get('style') else '')+'opacity:0.62')
  orig.tail=None
  el.addprevious(orig)

def epub(data,fn,dst,stats=None,src_lang=None,bilingual=False,collect_only=False):
 out=io.BytesIO(); parser=etree.XMLParser(resolve_entities=False,no_network=True)
 with zipfile.ZipFile(io.BytesIO(data)) as src,zipfile.ZipFile(out,'w') as dest:
  if src.read('mimetype').strip()!=b'application/epub+zip':raise ValueError('EPUB invalide')
  if 'META-INF/encryption.xml' in src.namelist():raise ValueError('EPUB avec ressources chiffrées : non pris en charge')
  lang=bcp47(dst)
  # OCF: mimetype first, uncompressed, whatever the source did
  dest.writestr(zipfile.ZipInfo('mimetype'),b'application/epub+zip',compress_type=zipfile.ZIP_STORED)
  for info in src.infolist():
   if info.filename=='mimetype':continue
   name=info.filename.lower()
   xml=name.endswith(('.xhtml','.html','.htm','.ncx','.opf'))
   if collect_only and not xml:continue
   raw=src.read(info)
   if xml:
    try:tree=etree.fromstring(raw,parser)
    except etree.XMLSyntaxError as ex:raise ValueError(f'EPUB : fichier XML invalide {info.filename} ({ex})') from ex
    if name.endswith('.opf'):
     for node in tree.iter():
      tag=_local(node)
      if tag in ('title','description') and _has_letters(node.text):node.text=_wrap(node.text,fn)
      if tag=='language':node.text=lang
    else:
     pairs=bilingual_originals(tree) if bilingual and src_lang and _local(tree)=='html' else []
     translate_tree(tree,fn,stats=stats)
     if pairs:insert_originals(pairs,src_lang)
     if _local(tree)=='html':tree.set('{http://www.w3.org/XML/1998/namespace}lang',lang);tree.set('lang',lang)
    if collect_only:continue
    raw=_serialize(tree)
   dest.writestr(info,raw)
 return out.getvalue()

def ocr_executable():
 for path in (shutil.which('tesseract'),'/usr/local/bin/tesseract','/opt/homebrew/bin/tesseract'):
  if path and Path(path).is_file():return path
 return None

# Apple Vision runs locally through macOS's built-in scripting bridge.
VISION_SCRIPT = r"""
ObjC.import('Foundation');
ObjC.import('Vision');
function run(argv) {
    var request = $.VNRecognizeTextRequest.alloc.init;
    request.recognitionLevel = 0;
    request.usesLanguageCorrection = true;
    var err = Ref();
    var supported = ObjC.deepUnwrap(request.supportedRecognitionLanguagesAndReturnError(err));
    if (!supported || !supported.length) throw Error('Vision: languages unavailable');
    var wanted = argv[1];
    var match = supported.filter(function(s) { return s === wanted; })[0];
    if (!match) match = supported.filter(function(s) {
        return s.split('-')[0] === wanted.split('-')[0] && wanted.indexOf('zh-') !== 0;
    })[0];
    if (!match) throw Error('Vision: unsupported OCR language ' + wanted);
    request.recognitionLanguages = $([match]);
    var url = $.NSURL.fileURLWithPath(argv[0]);
    var handler = $.VNImageRequestHandler.alloc.initWithURLOptions(url, $.NSDictionary.dictionary);
    if (!handler.performRequestsError($([request]), err)) throw Error('Vision: recognition failed');
    var observations = request.results;
    var lines = [];
    for (var i = 0; i < observations.count; i++) {
        var candidates = observations.objectAtIndex(i).topCandidates(1);
        if (!candidates.count) continue;
        var text = ObjC.unwrap(candidates.objectAtIndex(0).string);
        try {
            var b = observations.objectAtIndex(i).boundingBox;
            var x = b.origin.x, y = 1 - b.origin.y - b.size.height;
            if (!isFinite(x) || !isFinite(y)) throw Error('box');
            lines.push([text, x, y, x + b.size.width, y + b.size.height]);
        } catch (e) { lines.push(text); }
    }
    return JSON.stringify(lines);
}
"""
VISION_LANGS=dict(zip('eng deu fra spa ita por nld rus ukr jpn kor ara arb heb tur swe dan fin nor nob pol ces ron ell hin vie tha ind msa'.split(),'en de fr es it pt nl ru uk ja ko ar ar he tr sv da fi no nb pl cs ro el hi vi th id ms'.split()))

def vision_available():
 return platform.system()=='Darwin' and Path('/usr/bin/osascript').is_file() and Path('/System/Library/Frameworks/Vision.framework').exists()

def ocr_backend():
 return 'Apple Vision (macOS, sans installation)' if vision_available() else 'Tesseract' if ocr_executable() else None

class PageText(str):
 """A string for existing callers, plus line boxes normalized to the visible page."""
 def __new__(cls,text,boxes=()):
  obj=super().__new__(cls,text)
  obj.boxes=list(boxes)
  return obj

def _ocr_lines(items):
 import math
 rows=[];lines=[];complete=True
 for entry in items:
  if isinstance(entry,str):text=entry;coords=[]
  elif isinstance(entry,list) and len(entry)==5:text,*coords=entry
  else:raise ValueError('Résultat OCR invalide')
  if not isinstance(text,str):raise ValueError('Ligne OCR invalide')
  text=text.strip()
  if not text:continue
  lines.append(text)
  if (len(coords)==4 and all(isinstance(v,(float,int)) and math.isfinite(v) and -.01<=v<=1.01 for v in coords)
      and coords[0]<coords[2] and coords[1]<coords[3]):
   rows.append([text]+[round(max(0,min(1,v)),6) for v in coords])
  else:complete=False
 return PageText('\n'.join(lines),rows if complete else [])

def _tsv_ocr(raw,width,height):
 """Recover line geometry from the local Tesseract TSV output."""
 lines={}
 for row in raw.decode('utf-8',errors='replace').splitlines()[1:]:
  a=row.split('\t',11)
  if len(a)!=12 or a[0]!='5' or not a[11].strip():continue
  x,y,w,h=map(int,a[6:10])
  words,rect=lines.setdefault(tuple(a[1:5]),([],fitz.Rect()))
  words.append(a[11].strip());rect.include_rect(fitz.Rect(x,y,x+w,y+h))
 return _ocr_lines([[' '.join(words),r.x0/width,r.y0/height,r.x1/width,r.y1/height] for words,r in lines.values()])

def _ocr_memo(cache,key,result=None):
 """Never persist failed reads. One transaction per successful page survives a pause."""
 if not cache:return
 try:
  with sqlite3.connect(cache,timeout=1) as db:
   db.execute('create table if not exists pdf_ocr(k text primary key, v text)')
   if result is None:
    row=db.execute('select v from pdf_ocr where k=?',(key,)).fetchone()
    if row:
     items=json.loads(row[0])
     if isinstance(items,list):return _ocr_lines(items)
   else:
    payload=getattr(result,'boxes',None) or result.splitlines()
    db.execute('insert or replace into pdf_ocr values (?,?)',(key,json.dumps(payload,ensure_ascii=False)))
 except (OSError,ValueError,TypeError,sqlite3.Error):pass

def vision_ocr(bitmap,src_lang):
 code=src_lang.split('_')[0]
 lang=('zh-Hans' if src_lang.endswith('Hans') else 'zh-Hant') if code=='zho' else VISION_LANGS.get(code)
 if not lang:raise ValueError('Langue non prise en charge par Apple Vision : '+code)
 with tempfile.TemporaryDirectory() as d:
  image=Path(d)/'page.png';image.write_bytes(bitmap)
  script=Path(d)/'ocr.js';script.write_text(VISION_SCRIPT,encoding='utf-8')
  result=subprocess.run(['/usr/bin/osascript','-l','JavaScript',str(script),str(image),lang],capture_output=True,timeout=120,check=True)
  lines=json.loads(result.stdout.decode('utf-8'))
  if not isinstance(lines,list):raise ValueError('Résultat OCR invalide')
  return _ocr_lines(lines)

def pdf_pages(data,ocr=False,src_lang='eng_Latn',scans=None,stop=None,stage=None,cache=None,stats=None):
 """Return page text and explicit notices, without discarding scanned pages silently."""
 pages=[]; notices=[]
 native=ocr and vision_available()
 exe=ocr_executable() if ocr else None
 lang=src_lang.split('_')[0]
 lang={'zho':'chi_sim' if src_lang.endswith('Hans') else 'chi_tra','nld':'nld','ces':'ces','ron':'ron','ell':'ell','heb':'heb','swh':'swa'}.get(lang,lang)
 installed=None
 stats=stats if stats is not None else Counter()
 digest=None
 def notice(label,n):
  if stage:stage(label,n,len(doc))
 def accept(n,text,old=False):
  pages.append((n,text))
  stats['pages OCR en cache' if old else 'pages OCR']+=1
  if scans is not None:scans.add(n)
  if not old:_ocr_memo(cache,key,text)
 with fitz.open(stream=data,filetype='pdf') as doc:
  if doc.needs_pass:raise ValueError('PDF protégé')
  for i,p in enumerate(doc,1):
   if stop and stop():raise Interrupted('Traduction suspendue')
   notice('Lecture du PDF',i)
   t=p.get_text(sort=True).strip()
   if t:
    pages.append((i,t));continue
   # A truly blank page needs no OCR. Images and vector outlines may contain text.
   pix=p.get_pixmap(matrix=fitz.Matrix(.5,.5),colorspace=fitz.csGRAY,alpha=False)
   samples=pix.samples
   blank=all(v>=250 for v in samples)
   # Pale printer's hairlines confined to the crop edge of an otherwise empty leaf.
   if not blank and min(samples)>170 and min(pix.width,pix.height)>20:
    blank=all(min(samples[y*pix.width+2:(y+1)*pix.width-2])>=250 for y in range(2,pix.height-2))
   if blank:
    notices.append({'page':i,'reason':'Page blanche','status':'blank'});pages.append((i,''));continue
   reason='Page sans texte extractible : OCR nécessaire'
   if ocr:
    if digest is None:digest=hashlib.sha256(data).hexdigest()
    key=f'ocr3:{digest}:{i}:{src_lang}:{native}:{bool(exe)}'
    prior=_ocr_memo(cache,key)
    if prior:accept(i,prior,True);continue
    notice('Reconnaissance du texte',i)
    # Bound memory on oversized scans. Coordinates are always relative to the visible page.
    dpi=min(220,max(1,int(3600*72/max(p.rect.width,p.rect.height))))
    raster=p.get_pixmap(dpi=dpi,colorspace=fitz.csGRAY,alpha=False)
    width,height=raster.width,raster.height
    bitmap=raster.tobytes('png')
    del raster
    if native:
     try:
      t=vision_ocr(bitmap,src_lang)
      if t:accept(i,t);continue
      reason='Apple Vision : aucun texte détecté'
     except (OSError,ValueError,subprocess.SubprocessError) as ex:
      detail=getattr(ex,'stderr',None)
      reason='Apple Vision : '+(detail.decode('utf-8',errors='replace').strip()[:250] if isinstance(detail,bytes) else str(ex))
    # Only start the optional external OCR when a page actually needs it.
    if exe and installed is None:
     try:
      result=subprocess.run([exe,'--list-langs'],capture_output=True,text=True,timeout=15,check=True)
      installed=set(result.stdout.splitlines())
     except (OSError,subprocess.SubprocessError):exe=None
    if exe and lang in installed:
     try:
      result=subprocess.run([exe,'stdin','stdout','-l',lang,'tsv'],input=bitmap,capture_output=True,timeout=120,check=True)
      t=_tsv_ocr(result.stdout,width,height)
      if t:accept(i,t);continue
      reason='OCR sans texte détecté (image ou scan illisible)'
     except (OSError,ValueError,subprocess.SubprocessError):reason='Échec OCR sur cette page'
    elif not native:reason=f'Langue OCR manquante : {lang}' if exe else 'Aucun moteur OCR détecté'
   notices.append({'page':i,'reason':reason,'status':'unread'});pages.append((i,''))
 if not any(t for _,t in pages):
  if any(n['status']=='unread' for n in notices):
   raise ValueError('Aucun texte extractible dans ce PDF. '+next(n['reason'] for n in notices if n['status']=='unread')+'. Vérifiez que l’OCR est activé et que le moteur prend en charge la langue source.')
  raise ValueError('PDF entièrement blanc : aucun texte à traduire.')
 return pages,notices

def pdf_text(data,ocr=False):
 pages,_=pdf_pages(data,ocr)
 yield from (t for _,t in pages if t)

def paragraphs(text,fn):
 """Translate blank-line separated paragraphs; the engine then splits sentences and lines.
 PDF page markers ([PAGE n — ...]) are copied, never translated."""
 parts=re.split(r'(\n[ \t]*\n\s*)',text)
 return ''.join(p if i%2 or not p.strip() or PAGE_MARK.fullmatch(p.strip()) else fn(p) for i,p in enumerate(parts))

def dehyphenate(text):
 """PDF line-end hyphenation: "Ver-\nbindung" -> "Verbindung". A hyphen followed by a capital
 (Nord-\nSüd, Goethe-\nHaus) or by "und"/"oder"/"and" (Ein- und Ausgang) is a real hyphen and is kept."""
 return re.sub(r'(?<=[^\W\d_])-[ \t]*\n[ \t]*(?=[^\W\d_A-ZÀ-ÖØ-Þ])(?!(?:und|oder|and|or|et|ou|y|e)\b)','',text)

def pdf_document(data,ocr=False,src_lang='eng_Latn',**kwargs):
 """PDF -> plain text, one block per page; pages that could not be read are marked, never dropped."""
 pages,notices=pdf_pages(data,ocr,src_lang,**kwargs)
 unread={n['page'] for n in notices if n['status']=='unread'}
 text='\n\n'.join(dehyphenate(t) if t else f'[PAGE {i} — OCR NON DISPONIBLE / TEXTE NON EXTRAIT]' if i in unread else '' for i,t in pages)
 return text,notices

def process(data,ext,fn,dst,ocr=False,stats=None,src=None,bilingual=False):
 if ext=='.epub':return epub(data,fn,dst,stats,src,bilingual),'.epub'
 if ext=='.pdf':return paragraphs(pdf_document(data,ocr)[0],fn).encode(),'.txt'
 if ext=='.txt':return paragraphs(data.decode('utf-8-sig'),fn).encode(),'.txt'
 raise ValueError('Format non pris en charge')

if __name__=='__main__':
 import sys
 if len(sys.argv)==3 and sys.argv[1]=='--cuda-worker':_cuda_main(sys.argv[2])
