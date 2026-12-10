import io, re, zipfile, shutil, subprocess, tempfile, os
from pathlib import Path
from lxml import etree
from core import process,pdf_pages
FORMATS=['epub','pdf','txt','docx','html','htm','xhtml','md','srt','odt','pptx']
CONVERT_INPUT=['epub','pdf','txt','docx','html','htm','xhtml','md','odt','mobi','azw3','rtf','fb2','cbz']
CONVERT_OUTPUT=['epub','pdf','txt','docx','htmlz','mobi','azw3','rtf','fb2']
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
A='http://schemas.openxmlformats.org/drawingml/2006/main'
T='urn:oasis:names:tc:opendocument:xmlns:text:1.0'
def xml_translate(raw,fn,kind):
 parser=etree.XMLParser(resolve_entities=False,no_network=True)
 if kind=='html':
  tree=etree.HTML(raw); blocked={'script','style','code','pre','svg','math','head'}
  for n in tree.iter():
   if not isinstance(n.tag,str):continue
   if n.text and n.text.strip() and not any(a.tag in blocked for a in [n,*n.iterancestors()]):n.text=fn(n.text)
   if n.tail and n.tail.strip() and not any(a.tag in blocked for a in n.iterancestors()):n.tail=fn(n.tail)
  return etree.tostring(tree,method='html',encoding='UTF-8')
 tree=etree.fromstring(raw,parser)
 for n in tree.iter():
  if not isinstance(n.tag,str):continue
  if kind=='docx' and n.tag==f'{{{W}}}t' or kind=='pptx' and n.tag==f'{{{A}}}t':
   if n.text and n.text.strip():n.text=fn(n.text)
  elif kind=='odt':
   allowed={f'{{{T}}}{x}' for x in ('p','h','span','a')}
   if n.tag in allowed and n.text and n.text.strip():n.text=fn(n.text)
   if n.tail and n.tail.strip() and n.getparent() is not None and n.getparent().tag in allowed:n.tail=fn(n.tail)
 return etree.tostring(tree,encoding='UTF-8',xml_declaration=True)
def transform(data,ext,fn,dst,ocr=False):
 ext=ext.lstrip('.')
 if ext in ('docx','odt','pptx'):
  out=io.BytesIO()
  with zipfile.ZipFile(io.BytesIO(data)) as src,zipfile.ZipFile(out,'w') as dest:
   for info in src.infolist():
    p=info.filename; raw=src.read(info)
    selected=(ext=='docx' and re.fullmatch(r'word/(document|header\d+|footer\d+|footnotes|endnotes)\.xml',p)) or (ext=='pptx' and re.fullmatch(r'ppt/(slides/slide\d+|notesSlides/notesSlide\d+)\.xml',p)) or (ext=='odt' and p=='content.xml')
    dest.writestr(info,xml_translate(raw,fn,ext) if selected else raw)
  return out.getvalue(),'.'+ext
 if ext in ('html','htm','xhtml'):return xml_translate(data,fn,'html'),'.html'
 if ext=='srt':
  return re.sub(r'(?m)^(?!\s*$|\d+\s*$|.*-->)(.+)$',lambda m:fn(m.group()),data.decode('utf-8-sig')).encode(),'.srt'
 if ext=='md':
  # preserve markdown delimiters and fenced code; translate plain lines only
  lines=[]; fenced=False
  for line in data.decode('utf-8-sig').splitlines(keepends=True):
   if line.lstrip().startswith(('```','~~~')):fenced=not fenced;lines.append(line);continue
   if fenced or not line.strip() or re.search(r'[\[\]`*_<>|]',line):lines.append(line);continue
   m=re.match(r'^(\s*(?:#{1,6}\s+|[-+]\s+|\d+\.\s+)?)(.*?)(\r?\n)?$',line);lines.append(m[1]+fn(m[2])+(m[3] or ''))
  return ''.join(lines).encode(),'.md'
 return process(data,'.'+ext,fn,dst,ocr)
def benchmark_sample(data,ext,limit=48):
 segments=[]
 def collect(t):
  if len(t.strip())>=12 and any(c.isalpha() for c in t):segments.append(t)
  return t
 transform(data,ext,collect,'eng_Latn',False)
 unique=list(dict.fromkeys(segments))
 if not unique:raise ValueError('Aucun texte disponible pour le benchmark.')
 if len(unique)<=limit:return unique
 return [unique[round(i*(len(unique)-1)/(limit-1))] for i in range(limit)]
def translate_document(data,ext,engine,src,dst,beam,progress,ocr=False):
 engine.pdf_notices=[]
 if ext.lower().lstrip('.')=='pdf':
  pages,notices=pdf_pages(data,ocr,src)
  engine.pdf_notices=notices
  # OCR once, not again during reconstruction.
  translated=iter(engine.translate_many([t for _,t in pages if t],src,dst,beam,progress))
  unread={n['page'] for n in notices if n['status']=='unread'}
  return '\n\n'.join(next(translated) if t else f'[PAGE {i} — OCR NON DISPONIBLE / TEXTE NON EXTRAIT]' if i in unread else '' for i,t in pages).encode(),'.txt'
 segments=[]
 def collect(t):segments.append(t);return t
 transform(data,ext,collect,dst,ocr)
 translated=iter(engine.translate_many(segments,src,dst,beam,progress))
 return transform(data,ext,lambda t:next(translated),dst,ocr)
def calibre():
 for p in [shutil.which('ebook-convert'),'/Applications/calibre.app/Contents/MacOS/ebook-convert',os.path.join(os.environ.get('ProgramFiles','C:/Program Files'),'Calibre2','ebook-convert.exe')]:
  if p and Path(p).is_file():return p
 return None
def convert(data,source,target,progress=lambda n:None):
 source=source.lstrip('.');target=target.lstrip('.')
 if source==target:return data
 if source not in CONVERT_INPUT or target not in CONVERT_OUTPUT:raise ValueError('Conversion non prise en charge')
 exe=calibre()
 if not exe:raise RuntimeError('Installer Calibre (calibre-ebook.com) pour les conversions.')
 with tempfile.TemporaryDirectory() as d:
  a=Path(d)/('source.'+source);b=Path(d)/('result.'+target);a.write_bytes(data)
  with subprocess.Popen([exe,str(a),str(b)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace') as p:
   logs=[]
   for line in p.stdout:
    logs.append(line)
    m=re.match(r'^\s*(\d{1,3})%',line)
    if m:progress(min(99,int(m[1])))
   if p.wait() or not b.is_file():raise RuntimeError(''.join(logs)[-2000:] or 'Conversion échouée')
  progress(100)
  return b.read_bytes()
