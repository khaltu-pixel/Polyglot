import io, re, zipfile, sqlite3, hashlib, json, os
from pathlib import Path
from lxml import etree
import fitz
NAMES=dict(zip('deu fra eng lin kon swh spa ita por nld arb jpn zho rus pol ukr ron ell swe dan fin ces hun tur kor vie hin heb zul yor'.split(),'Allemand Français Anglais Lingala Kikongo Swahili Espagnol Italien Portugais Néerlandais Arabe Japonais Chinois Russe Polonais Ukrainien Roumain Grec Suédois Danois Finnois Tchèque Hongrois Turc Coréen Vietnamien Hindi Hébreu Zoulou Yoruba'.split()))
def label(code): return NAMES.get(code[:3],code)+' · '+code
class Engine:
 def __init__(self,model,cache):
  import ctranslate2
  from transformers import AutoTokenizer
  self.tok=AutoTokenizer.from_pretrained(str(model),local_files_only=True)
  self.tr=ctranslate2.Translator(str(model),device='cpu',compute_type='int8',intra_threads=min(8,os.cpu_count() or 1))
  self.codes=sorted(x for x in self.tok.get_vocab() if re.fullmatch(r'[a-z]{3}_[A-Z][a-z]{3}',x))
  self.cache=cache
 def translate(self,text,src,dst,beam=4):
  if src==dst or not text.strip():return text
  if src not in self.codes or dst not in self.codes:raise ValueError('Langue non disponible')
  self.tok.src_lang=src
  def one(s):
   if not s.strip():return s
   ids=self.tok.encode(s)
   if len(ids)>400:
    mid=len(s)//2; cut=max(s.rfind(' ',0,mid),s.rfind('\n',0,mid));cut=cut if cut>0 else mid
    if cut<=0:raise ValueError('Segment impossible à découper')
    return one(s[:cut]) + (' ' if not s[cut:cut+1].isspace() else '') + one(s[cut:])
   key=hashlib.sha256(json.dumps(['v2',src,dst,beam,s],ensure_ascii=False).encode()).hexdigest()
   hit=db.execute('select v from translations where k=?',(key,)).fetchone()
   if hit:return hit[0]
   tokens=self.tok.convert_ids_to_tokens(ids)
   result=self.tr.translate_batch([tokens],target_prefix=[[dst]],beam_size=beam,max_decoding_length=768)[0].hypotheses[0]
   if result and result[0]==dst:result=result[1:]
   out=self.tok.decode(self.tok.convert_tokens_to_ids(result),skip_special_tokens=True).strip()
   if not out:raise ValueError('Traduction vide')
   out=re.match(r'^\s*',s).group()+out+re.search(r'\s*$',s).group()
   db.execute('insert or replace into translations values (?,?)',(key,out));db.commit();return out
  with sqlite3.connect(self.cache) as db:
   db.execute('create table if not exists translations(k text primary key,v text)')
   return one(text)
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
def process(data,ext,fn,dst,ocr=False):
 if ext=='.epub':return epub(data,fn,dst),'.epub'
 if ext=='.pdf':return '\n\n'.join(fn(t) for t in pdf_text(data,ocr)).encode(),'.txt'
 if ext=='.txt':return '\n'.join(fn(t) if t.strip() else t for t in data.decode('utf-8-sig').split('\n')).encode(),'.txt'
 raise ValueError('Format non pris en charge')

def _translate_many(self,texts,src,dst,beam=1,progress=lambda a,b:None):
 if src==dst:
  progress(len(texts),len(texts));return texts
 if src not in self.codes or dst not in self.codes:raise ValueError('Langue non disponible')
 self.tok.src_lang=src
 outputs=[]
 with sqlite3.connect(self.cache) as db:
  db.execute('create table if not exists translations(k text primary key,v text)')
  for start in range(0,len(texts),32):
   chunk=texts[start:start+32]; vals=[None]*len(chunk); pending=[]; tokens=[]
   for i,s in enumerate(chunk):
    if not s.strip():vals[i]=s;continue
    ids=self.tok.encode(s)
    if len(ids)>400:vals[i]=self.translate(s,src,dst,beam);continue
    key=hashlib.sha256(json.dumps(['v2',src,dst,beam,s],ensure_ascii=False).encode()).hexdigest()
    hit=db.execute('select v from translations where k=?',(key,)).fetchone()
    if hit:vals[i]=hit[0];continue
    pending.append((i,s,key));tokens.append(self.tok.convert_ids_to_tokens(ids))
   if tokens:
    results=self.tr.translate_batch(tokens,target_prefix=[[dst]]*len(tokens),beam_size=beam,max_decoding_length=768,max_batch_size=2048,batch_type='tokens')
    for (i,s,key),r in zip(pending,results):
     h=r.hypotheses[0];h=h[1:] if h and h[0]==dst else h
     out=self.tok.decode(self.tok.convert_tokens_to_ids(h),skip_special_tokens=True).strip()
     if not out:raise ValueError('Traduction vide')
     vals[i]=re.match(r'^\s*',s).group()+out+re.search(r'\s*$',s).group();db.execute('insert or replace into translations values (?,?)',(key,vals[i]))
   db.commit();outputs.extend(vals);progress(len(outputs),len(texts))
 return outputs
Engine.translate_many=_translate_many
