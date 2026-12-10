import shutil, subprocess, platform, tempfile, time, threading, io, re, zipfile, sqlite3, hashlib, json, os
from pathlib import Path
from lxml import etree
import fitz
NAMES=dict(zip('deu fra eng lin kon swh spa ita por nld arb jpn zho rus pol ukr ron ell swe dan fin ces hun tur kor vie hin heb zul yor'.split(),'Allemand Français Anglais Lingala Kikongo Swahili Espagnol Italien Portugais Néerlandais Arabe Japonais Chinois Russe Polonais Ukrainien Roumain Grec Suédois Danois Finnois Tchèque Hongrois Turc Coréen Vietnamien Hindi Hébreu Zoulou Yoruba'.split()))
def label(code): return NAMES.get(code[:3],code)+' · '+code
OPUS_PAIR=('deu_Latn','fra_Latn')
OPUS_REPO='michaelfeil/ct2fast-opus-mt-de-fr'
def physical_cores():
 if platform.system()=='Darwin':
  try:return max(1,int(subprocess.check_output(['sysctl','-n','hw.physicalcpu'],text=True,timeout=2)))
  except (OSError,ValueError,subprocess.SubprocessError):pass
 return max(1,(os.cpu_count() or 2)//2)
def engine_choice(src,dst,quality,installed,selection='Automatique'):
 if selection=='NLLB':return 'nllb'
 if installed and (src,dst)==OPUS_PAIR and (selection=='OPUS-MT' or quality in ('Automatique','Rapide')):return 'opus'
 return 'nllb'
def automatic_profile(cache_path,key,samples,measure,threads):
 """Calibrate once, with a safe default if a profile cannot be measured."""
 path=Path(cache_path)
 try:
  profiles=json.loads(path.read_text(encoding='utf-8'))
  if not isinstance(profiles,dict):profiles={}
 except (OSError,ValueError):profiles={}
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
 if len(results)==2:
  profiles[key]=winner
  try:
   with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as f:
    json.dump(profiles,f);tmp=Path(f.name)
   os.replace(tmp,path)
  except OSError:pass
 return winner

def languages(model):
 from transformers import AutoTokenizer
 tok=AutoTokenizer.from_pretrained(str(model),local_files_only=True)
 return sorted(x for x in tok.get_vocab() if re.fullmatch(r'[a-z]{3}_[A-Z][a-z]{3}',x))
class Engine:
 def __init__(self,model,cache,kind="nllb",threads=None,parallel=True):
  import ctranslate2
  from transformers import AutoTokenizer
  self.kind=kind
  if kind=='opus':
   from transformers import MarianTokenizer
   self.tok=MarianTokenizer.from_pretrained(str(model),local_files_only=True)
   self.codes=list(OPUS_PAIR)
  else:
   self.tok=AutoTokenizer.from_pretrained(str(model),local_files_only=True)
   self.codes=sorted(x for x in self.tok.get_vocab() if re.fullmatch(r'[a-z]{3}_[A-Z][a-z]{3}',x))
  self.threads=threads or min(8,physical_cores())
  self.workers=min(2,self.threads) if parallel and self.threads%2==0 else 1
  self.intra_threads=self.threads//self.workers
  self.tr=ctranslate2.Translator(str(model),device='cpu',compute_type='int8',intra_threads=self.intra_threads,inter_threads=self.workers)
  self.cache=cache
  self.lock=threading.RLock()
 def translate(self,text,src,dst,beam=4):
  return self.translate_many([text],src,dst,beam)[0]
 def translate_many(self,texts,src,dst,beam=1,progress=lambda a,b:None):
  # Tokenizer source language is mutable; serialize jobs sharing the engine.
  with self.lock:
   return _translate_many(self,texts,src,dst,beam,progress)
def epub(data,fn,dst):
 out=io.BytesIO(); parser=etree.XMLParser(resolve_entities=False,no_network=True)
 with zipfile.ZipFile(io.BytesIO(data)) as src,zipfile.ZipFile(out,'w') as dest:
  if src.read('mimetype')!=b'application/epub+zip':raise ValueError('EPUB invalide')
  if 'META-INF/encryption.xml' in src.namelist():raise ValueError('EPUB avec ressources chiffrées : non pris en charge')
  for info in src.infolist():
   raw=src.read(info)
   if info.filename.lower().endswith(('.xhtml','.html','.htm','.ncx','.opf')):
    tree=etree.fromstring(raw,parser)
    for node in tree.iter():
     if not isinstance(node.tag,str):continue
     tag=etree.QName(node).localname
     blocked=any(isinstance(a.tag,str) and etree.QName(a).localname in ('script','style','code','pre','math','svg') for a in [node,*node.iterancestors()])
     if not blocked and node.text and node.text.strip() and (not info.filename.endswith('.opf') or tag in ('title','description')):node.text=fn(node.text)
     if node.tail and node.tail.strip() and not info.filename.endswith('.opf') and not any(isinstance(a.tag,str) and etree.QName(a).localname in ('script','style','code','pre','math','svg') for a in node.iterancestors()):node.tail=fn(node.tail)
     if tag=='language' and info.filename.endswith('.opf'):node.text=dst.split('_')[0]
     if tag=='html':node.set('{http://www.w3.org/XML/1998/namespace}lang',dst.split('_')[0]);node.set('lang',dst.split('_')[0])
    raw=etree.tostring(tree,encoding='UTF-8',xml_declaration=True)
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
        if (candidates.count) lines.push(ObjC.unwrap(candidates.objectAtIndex(0).string));
    }
    return JSON.stringify(lines);
}
"""
VISION_LANGS=dict(zip('eng deu fra spa ita por nld rus ukr jpn kor ara arb heb tur swe dan fin nor nob pol ces ron ell hin vie tha ind msa'.split(),'en de fr es it pt nl ru uk ja ko ar ar he tr sv da fi no nb pl cs ro el hi vi th id ms'.split()))

def vision_available():
 return platform.system()=='Darwin' and Path('/usr/bin/osascript').is_file() and Path('/System/Library/Frameworks/Vision.framework').exists()

def ocr_backend():
 return 'Apple Vision (macOS, sans installation)' if vision_available() else 'Tesseract' if ocr_executable() else None

def vision_ocr(bitmap,src_lang):
 code=src_lang.split('_')[0]
 lang=('zh-Hans' if src_lang.endswith('Hans') else 'zh-Hant') if code=='zho' else VISION_LANGS.get(code)
 if not lang:raise ValueError('Langue non prise en charge par Apple Vision : '+code)
 with tempfile.TemporaryDirectory() as d:
  image=Path(d)/'page.png';image.write_bytes(bitmap)
  script=Path(d)/'ocr.js';script.write_text(VISION_SCRIPT,encoding='utf-8')
  result=subprocess.run(['/usr/bin/osascript','-l','JavaScript',str(script),str(image),lang],capture_output=True,timeout=120,check=True)
  lines=json.loads(result.stdout.decode('utf-8'))
  if not isinstance(lines,list) or not all(isinstance(line,str) for line in lines):raise ValueError('Résultat OCR invalide')
  return '\n'.join(lines).strip()

def pdf_pages(data,ocr=False,src_lang='eng_Latn'):
 """Return page text and explicit notices, without discarding scanned pages silently."""
 pages=[]; notices=[]
 native=ocr and vision_available()
 exe=ocr_executable() if ocr else None
 lang=src_lang.split('_')[0]
 lang={'zho':'chi_sim' if src_lang.endswith('Hans') else 'chi_tra','nld':'nld','ces':'ces','ron':'ron','ell':'ell','heb':'heb','swh':'swa'}.get(lang,lang)
 installed=set()
 if exe:
  try:
   result=subprocess.run([exe,'--list-langs'],capture_output=True,text=True,timeout=15,check=True)
   installed=set(result.stdout.splitlines())
  except (OSError,subprocess.SubprocessError):exe=None
 with fitz.open(stream=data,filetype='pdf') as doc:
  if doc.needs_pass:raise ValueError('PDF protégé')
  for i,p in enumerate(doc,1):
   t=p.get_text(sort=True).strip()
   if t:
    pages.append((i,t));continue
   # A truly blank page needs no OCR. Images and vector outlines may contain text.
   pix=p.get_pixmap(matrix=fitz.Matrix(.5,.5),colorspace=fitz.csGRAY,alpha=False)
   blank=all(v>=250 for v in pix.samples)
   if blank:
    notices.append({'page':i,'reason':'Page blanche','status':'blank'});pages.append((i,''));continue
   reason='Page sans texte extractible : OCR nécessaire'
   if ocr:
    bitmap=p.get_pixmap(dpi=200,alpha=False).tobytes('png')
    if native:
     try:
      t=vision_ocr(bitmap,src_lang)
      if t:pages.append((i,t));continue
      reason='Apple Vision : aucun texte détecté'
     except (OSError,ValueError,subprocess.SubprocessError) as ex:
      detail=getattr(ex,'stderr',None)
      reason='Apple Vision : '+(detail.decode('utf-8',errors='replace').strip()[:250] if isinstance(detail,bytes) else str(ex))
    if exe and lang in installed:
     try:
      result=subprocess.run([exe,'stdin','stdout','-l',lang],input=bitmap,capture_output=True,timeout=120,check=True)
      t=result.stdout.decode('utf-8',errors='replace').strip()
      if t:pages.append((i,t));continue
      reason='OCR sans texte détecté (image ou scan illisible)'
     except (OSError,subprocess.SubprocessError):reason='Échec OCR sur cette page'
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

def process(data,ext,fn,dst,ocr=False):
 if ext=='.epub':return epub(data,fn,dst),'.epub'
 if ext=='.pdf':
  pages,notices=pdf_pages(data,ocr)
  unread={n['page'] for n in notices if n['status']=='unread'}
  return '\n\n'.join(fn(t) if t else f'[PAGE {i} — OCR NON DISPONIBLE / TEXTE NON EXTRAIT]' if i in unread else '' for i,t in pages).encode(),'.txt'
 if ext=='.txt':return '\n'.join(fn(t) if t.strip() else t for t in data.decode('utf-8-sig').split('\n')).encode(),'.txt'
 raise ValueError('Format non pris en charge')

# Literal identifiers, URLs, email addresses and symbolic expressions are never
# sent to the model. Preserve case, punctuation and order exactly.
PROTECTED = re.compile(r'https?://[^\s<>]+|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|(?<![\w+])[A-Za-zÀ-ÖØ-öø-ÿ]{2,}(?:\+[A-Za-zÀ-ÖØ-öø-ÿ]{2,})+(?![\w+])|\b[A-Z]{1,6}[-_]\d+[A-Za-z0-9_-]*\b|\b(?:ISBN|DOI)\s*[: ]\s*[\w./-]+',re.UNICODE)

def clean_source(s):
 # Only unambiguous soft hyphens and explicit line-wrap hyphenation.
 return re.sub(r'(?<=\w)\u00ad\s*(?=\w)', '', s)

def suspicious(source,target,src,dst):
 a=sum(c.isalpha() for c in source); b=sum(c.isalpha() for c in target)
 if not target.strip():return 'vide'
 if a>=45 and b<a*.38 and dst.split('_')[-1]==src.split('_')[-1]:return 'omission probable'
 if a>=65 and source.strip()==target.strip():return 'texte inchangé'
 return None

def _translate_many(self,texts,src,dst,beam,progress):
 self.untranslated=[]; self.recovered=[]; self.quality_warnings=[]
 self.stats={"inference_calls":0,"model_segments":0,"cache_hits":0,"inference_seconds":0.0,"retries":0}
 if src==dst:
  progress(len(texts),len(texts));return list(texts)
 if src not in self.codes or dst not in self.codes:raise ValueError('Langue non disponible')
 kind=getattr(self,"kind","nllb")
 if kind=="opus" and (src,dst)!=OPUS_PAIR:raise ValueError("OPUS-MT : allemand → français uniquement")
 if kind=="nllb":self.tok.src_lang=src
 outputs=[None]*len(texts); done=0
 failed=set()
 from functools import lru_cache
 @lru_cache(maxsize=8192)
 def key(s):
  return hashlib.sha256(json.dumps(['qa-v3-nllb' if kind=='nllb' else 'qa-v3-opus-de-fr-7c08281',src,dst,beam,s],ensure_ascii=False).encode()).hexdigest()
 def bisect(s):
  mid=len(s)//2
  boundaries=[m.end() for m in re.finditer(r'[.!?。！？]\s+',s) if len(s)*.2<m.end()<len(s)*.8]
  cut=min(boundaries,key=lambda n:abs(n-mid)) if boundaries else max(s.rfind(' ',0,mid),s.rfind('\n',0,mid))
  cut=cut if cut>0 and s[:cut].strip() and s[cut:].strip() else mid
  if cut<=0 or not s[:cut].strip() or not s[cut:].strip():
   raise ValueError('Segment impossible à découper sans perte. Essayez NLLB.')
  return s[:cut],s[cut:]
 def split(s):
  ids=self.tok.encode(s)
  if len(ids)<=(240 if kind=='opus' else 400):return [(s,ids)]
  a,b=bisect(s)
  return split(a)+split(b)
 def protected_parts(s):
  pos=0; result=[]
  for m in PROTECTED.finditer(s):
   if m.start()>pos:result.extend(split(s[pos:m.start()]))
   result.append((m.group(),None));pos=m.end()
  if pos<len(s):result.extend(split(s[pos:]))
  return result
 def infer(tokens,retry_beam=None):
  opts={'target_prefix':[[dst]]*len(tokens)} if kind=='nllb' else {'return_end_token':True,'max_input_length':480}
  self.stats['inference_calls']+=1;self.stats['model_segments']+=len(tokens)
  start=time.perf_counter()
  try:return self.tr.translate_batch(tokens,beam_size=retry_beam or beam,return_scores=False,max_decoding_length=480 if kind=='opus' else 768,max_batch_size=512 if getattr(self,'workers',1)>1 else 2048,batch_type='tokens',**opts)
  finally:self.stats['inference_seconds']+=time.perf_counter()-start
 def render(piece,h):
  if kind=='opus' and (not h or h[-1]!=self.tok.eos_token):
   # Never accept output cut off by the decoder budget: split and retry.
   a,b=bisect(piece)
   return retry(a)+retry(b)
  if kind=='nllb' and h and h[0]==dst:h=h[1:]
  out=self.tok.decode(self.tok.convert_tokens_to_ids(h),skip_special_tokens=True).strip()
  if not out:raise ValueError('Traduction vide')
  reason=suspicious(piece,out,src,dst)
  if reason:raise ValueError(reason)
  return re.match(r'^\s*',piece).group()+out+re.search(r'\s*$',piece).group()
 def retry(piece):
  self.stats['retries']+=1
  try:
   result=infer([self.tok.convert_ids_to_tokens(self.tok.encode(piece))])[0]
  except RuntimeError as ex:
   if kind!='opus' or 'position' not in str(ex).lower():raise
   a,b=bisect(piece)
   return retry(a)+retry(b)
  return render(piece,result.hypotheses[0])
 def recover(piece):
  # Non-linguistic symbols, numbers and punctuation do not require translation.
  if not any(c.isalpha() for c in piece):return piece,True
  try:
   self.stats['retries']+=1
   result=infer([self.tok.convert_ids_to_tokens(self.tok.encode(piece))],retry_beam=max(2,beam))[0]
   return render(piece,result.hypotheses[0]),True
  except (RuntimeError,ValueError):
   # Retry shorter clauses only for anomalous output, not every paragraph.
   if len(piece)>70:
    try:
     a,b=bisect(piece)
     return retry(a)+retry(b),True
    except (RuntimeError,ValueError):pass
   fallback=getattr(self,'fallback',None)
   if fallback is not None:
    try:
     out=fallback(piece,src,dst)
     if out.strip() and not suspicious(piece,out,src,dst):
      self.recovered.append(piece)
      return out,False
    except Exception:pass
  self.quality_warnings.append({'source':piece,'reason':'Traduction vide, incomplète ou inchangée après récupération'})
  self.untranslated.append(piece)
  return piece,False
 with sqlite3.connect(self.cache,timeout=30) as db:
  db.execute('create table if not exists translations(k text primary key,v text)')
  for start in range(0,len(texts),256):
   chunk=texts[start:start+256]; pending={}; parts={}; values={}
   for i,s in enumerate(chunk):
    if not s.strip() or not any(c.isalpha() for c in s):outputs[start+i]=s;done+=1;continue
    k=key(s);hit=db.execute('select v from translations where k=?',(k,)).fetchone()
    if hit:outputs[start+i]=hit[0];done+=1;self.stats['cache_hits']+=1;continue
    if k not in parts:
     items=[]
     for piece,ids in protected_parts(clean_source(s)):
      pk=key(piece);items.append(pk)
      if pk in values or pk in pending:continue
      if ids is None or not any(c.isalpha() for c in piece):values[pk]=piece;continue
      hit=db.execute('select v from translations where k=?',(pk,)).fetchone()
      if hit:values[pk]=hit[0]
      else:pending[pk]=(piece,self.tok.convert_ids_to_tokens(ids))
     parts[k]=items
   # Similar lengths reduce padding and decoding waste. Preserve original order on reconstruction.
   ordered=sorted(pending,key=lambda k:len(pending[k][1]))
   budget=4096 if getattr(self,'workers',1)>1 else 2048
   capacity=128 if getattr(self,'workers',1)>1 else 64
   while ordered:
    batch=[];size=0
    while ordered and len(batch)<capacity:
     k=ordered[0];n=len(pending[k][1])
     if batch and size+n>budget:break
     batch.append(ordered.pop(0));size+=n
    tokens=[pending[k][1] for k in batch]
    try:
     results=infer(tokens)
    except RuntimeError as ex:
     if kind!='opus' or 'position' not in str(ex).lower():raise
     results=None
    if results is not None and len(results)!=len(batch):raise ValueError('Lot incomplet')
    for i,k in enumerate(batch):
     piece=pending[k][0]
     try:
      values[k]=retry(piece) if results is None else render(piece,results[i].hypotheses[0])
     except (ValueError,RuntimeError) as ex:
      if not any(word in str(ex).lower() for word in ('vide','découper','position','omission','inchangé')):raise
      values[k],cacheable=recover(piece)
      if not cacheable:failed.add(k)
    db.executemany('insert or replace into translations values (?,?)',[(k,values[k]) for k in batch if k not in failed]);db.commit()
    for i,s in enumerate(chunk):
     if outputs[start+i] is not None:continue
     k=key(s);items=parts[k]
     if all(p in values for p in items):
      out=''.join(values[p] for p in items);outputs[start+i]=out;done+=1
      if not any(p in failed for p in items):db.execute('insert or replace into translations values (?,?)',(k,out))
    db.commit();progress(done,len(texts))
   for i,s in enumerate(chunk):
    if outputs[start+i] is None:
     k=key(s);outputs[start+i]=''.join(values[p] for p in parts[k]);done+=1
     if not any(p in failed for p in parts[k]):db.execute('insert or replace into translations values (?,?)',(k,outputs[start+i]))
   db.commit();progress(done,len(texts))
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
