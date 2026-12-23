"""Multi-format translation (paragraph level, formatting kept), Calibre conversions and the job queue."""
import io, re, hashlib, zipfile, shutil, subprocess, tempfile, os, copy, json, threading, time, traceback, uuid
from collections import Counter
from pathlib import Path
from lxml import etree
from core import CACHE_VERSION, SPECIALISTS, NLLB13, ocr_backend, process, epub, translate_tree, bilingual_originals, insert_originals, place, new_report, Interrupted, XHTML_VOCAB, _has_letters, _norm, _local, pdf_document, PROTECTED, split_sentences
FORMATS=['epub','pdf','txt','docx','html','htm','xhtml','md','srt','odt','pptx']
CONVERT_INPUT=['epub','pdf','txt','docx','html','htm','xhtml','md','odt','mobi','azw3','rtf','fb2','cbz']
CONVERT_OUTPUT=['epub','pdf','txt','docx','htmlz','mobi','azw3','rtf','fb2']
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
A='http://schemas.openxmlformats.org/drawingml/2006/main'
T='urn:oasis:names:tc:opendocument:xmlns:text:1.0'
XML_SPACE='{http://www.w3.org/XML/1998/namespace}space'

ODT_VOCAB=dict(
 blocked={'automatic-styles','font-face-decls','scripts','forms','tracked-changes','sequence-decls','variable-decls','user-field-decls'},
 fmt={'span'},
 atom={'s','tab','bookmark','bookmark-start','bookmark-end','soft-page-break','reference-mark','reference-mark-start','reference-mark-end','frame'},
 brk={'line-break'},
)

# ---------------------------------------------------------------------------
# OOXML paragraphs (DOCX w:p / PPTX a:p): runs are merged into one sentence unit.
# Word often splits a single word over several runs ("Ener" + "giearbeit");
# translating runs separately produced fragments and nonsense.
# ---------------------------------------------------------------------------
OOXML={
 'docx':dict(ns=W,p='p',r='r',t='t',rpr='rPr',keep={'pPr','bookmarkStart','bookmarkEnd','proofErr','commentRangeStart','commentRangeEnd','permStart','permEnd'},
             run_atoms={'tab','drawing','footnoteReference','endnoteReference','commentReference','sym','object','pict','lastRenderedPageBreak','noBreakHyphen','softHyphen'},
             run_breaks={'br','cr'},legacy={'fldChar','instrText'},p_breaks=set()),
 'pptx':dict(ns=A,p='p',r='r',t='t',rpr='rPr',keep={'pPr','endParaRPr'},run_atoms=set(),run_breaks=set(),legacy=set(),p_breaks={'br'}),
}

def _q(ns,name):return f'{{{ns}}}{name}'

def _ooxml_paragraph(p,cfg,fn,stats):
 """Translate one paragraph as a unit. Returns False (untouched) when the structure is not simple."""
 ns=cfg['ns'];pieces=[];runs=[]
 for child in p:
  name=_local(child)
  if name is None or name in cfg['keep']:continue
  if name in cfg['p_breaks']:pieces.append(('brk',child));runs.append(child);continue
  if name!=cfg['r']:return False                                       # hyperlink, field, revision...
  inner=[_local(c) for c in child if _local(c)!=cfg['rpr']]
  if any(n in cfg['legacy'] for n in inner):return False
  texts=[c for c in child if _local(c)==cfg['t']]
  if texts and len(texts)!=len(inner):return False                     # text mixed with tab/break in one run
  runs.append(child)
  if texts:
   rpr=child.find(_q(ns,cfg['rpr']))
   pieces.append(('t',etree.tostring(rpr) if rpr is not None else b'',child,''.join(t.text or '' for t in texts)))
  elif any(n in cfg['run_breaks'] for n in inner):pieces.append(('brk',child))
  else:pieces.append(('a',child))
 text_pieces=[x for x in pieces if x[0]=='t']
 if not any(_has_letters(x[3]) for x in text_pieces):return False
 if len(text_pieces)==1 and all(x[0]!='brk' for x in pieces):return False   # single run: node mode is identical
 # base style = the style carrying most characters
 weight=Counter()
 for x in text_pieces:weight[x[1]]+=len(x[3])
 base=weight.most_common(1)[0][0]
 templates={}
 for x in text_pieces:templates.setdefault(x[1],x[2])
 lines=[[]]
 for x in pieces:
  if x[0]=='brk':lines.append(x);lines.append([]);continue
  if x[0]=='a':lines[-1].append(('a',x[1]));continue
  style=None if x[1]==base else x[1]
  prev=lines[-1][-1] if lines[-1] else None
  if prev and prev[0]=='t' and prev[1]==style:lines[-1][-1]=('t',style,prev[2]+x[3])   # merge same-style runs
  else:lines[-1].append(('t',style,x[3]))
 index=list(p).index(runs[0])
 for r in runs:p.remove(r)
 def make(style,text):
  r=copy.deepcopy(templates[base if style is None else style])
  for c in list(r):
   if _local(c)!=cfg['rpr']:r.remove(c)
  t=etree.SubElement(r,_q(ns,cfg['t']));t.text=text
  if cfg is OOXML['docx']:t.set(XML_SPACE,'preserve')
  return r
 new=[]
 for line in lines:
  if isinstance(line,tuple):new.append(line[1]);continue
  runs_out=place(line,fn,stats) if any(x[0]=='t' and _has_letters(x[2]) for x in line) else line
  for x in runs_out:
   if x[0]=='a':new.append(x[1])
   elif x[2]:new.append(make(x[1],x[2]))
 for k,el in enumerate(new):p.insert(index+k,el)
 if stats is not None:stats['paragraphes fusionnés']+=1
 return True

def _ooxml_translate(raw,fn,kind,stats=None):
 parser=etree.XMLParser(resolve_entities=False,no_network=True,huge_tree=True)
 tree=etree.fromstring(raw,parser);cfg=OOXML[kind];ns=cfg['ns']
 done=set()
 for p in list(tree.iter(_q(ns,cfg['p']))):
  if _ooxml_paragraph(p,cfg,fn,stats):done.update(id(t) for t in p.iter(_q(ns,cfg['t'])))
 for t in tree.iter(_q(ns,cfg['t'])):          # everything else: run by run, as before
  if id(t) not in done and _has_letters(t.text):
   lead=t.text[:len(t.text)-len(t.text.lstrip())];trail=t.text[len(t.text.rstrip()):]
   t.text=lead+fn(_norm(t.text))+trail
   if (lead or trail) and kind=='docx':t.set(XML_SPACE,'preserve')
 return etree.tostring(tree,encoding='UTF-8',xml_declaration=True,standalone=True)

def xml_translate(raw,fn,kind,stats=None,src=None,bilingual=False):
 if kind=='html':
  tree=etree.HTML(raw)
  pairs=bilingual_originals(tree) if bilingual and src else []
  translate_tree(tree,fn,XHTML_VOCAB,stats)
  if pairs:insert_originals(pairs,src)
  return etree.tostring(tree.getroottree(),method='html',encoding='UTF-8')
 if kind in OOXML:return _ooxml_translate(raw,fn,kind,stats)
 parser=etree.XMLParser(resolve_entities=False,no_network=True,huge_tree=True)
 tree=etree.fromstring(raw,parser)
 translate_tree(tree,fn,ODT_VOCAB,stats)
 return etree.tostring(tree,encoding='UTF-8',xml_declaration=True)

# ---------------------------------------------------------------------------
# Markdown: paragraphs are joined, emphasis/links/code located like XML formatting.
# ---------------------------------------------------------------------------
MD_INLINE=re.compile(r'(?P<img>!\[[^\]]*\]\([^)]*\))|(?P<code>`+[^`]+`+)|(?P<html><[^>]+>)|(?P<link>\[(?P<lt>[^\]]+)\]\((?P<lu>[^)]+)\))|(?P<em>(?P<m>\*\*|__|\*|_)(?=\S)(?P<et>.+?)(?<=\S)(?P=m))')
def _md_inline(text,fn,stats):
 pieces=[];pos=0
 for m in MD_INLINE.finditer(text):
  if m.start()>pos:pieces.append(('t',None,text[pos:m.start()]))
  if m['link']:pieces.append(('t',('[','](%s)'%m['lu']),m['lt']))
  elif m['em']:pieces.append(('t',(m['m'],m['m']),m['et']))
  else:pieces.append(('a',m.group()))
  pos=m.end()
 if pos<len(text):pieces.append(('t',None,text[pos:]))
 if not any(p[0]=='t' and _has_letters(p[2]) for p in pieces):return text
 if len(pieces)==1:return pieces[0][2][:len(text)-len(text.lstrip())]+fn(_norm(text))+text[len(text.rstrip()):]
 out=''
 for x in place(pieces,fn,stats):
  if x[0]=='a':out+=x[1]
  elif x[1] is None:out+=x[2]
  else:out+=x[1][0]+x[2]+x[1][1]
 return out

def md_translate(text,fn,stats=None):
 lines=text.splitlines(keepends=True);out=[];para=[];fenced=False
 def flush():
  if para:
   joined=' '.join(l.strip() for l in para);indent=para[0][:len(para[0])-len(para[0].lstrip())]
   out.append(indent+_md_inline(joined,fn,stats)+('\n' if para[-1].endswith('\n') else ''));para.clear()
 for line in lines:
  body=line.rstrip('\r\n');eol=line[len(body):]
  if body.lstrip().startswith(('```','~~~')):flush();fenced=not fenced;out.append(line);continue
  if fenced or not body.strip() or body.startswith(('    ','\t')) or re.match(r'^\s*\[[^\]]+\]:\s',body) or re.fullmatch(r'\s*([-*_]\s*){3,}',body):
   flush();out.append(line);continue
  if body.lstrip().startswith('|'):
   flush()
   if re.fullmatch(r'[\s|:\-]+',body):out.append(line)
   else:out.append('|'.join(_md_inline(c,fn,stats) if _has_letters(c) else c for c in body.split('|'))+eol)
   continue
  m=re.match(r'^(\s*(?:>\s*)*(?:#{1,6}\s+|[-+*]\s+(?:\[[ xX]\]\s+)?|\d+[.)]\s+)?)(.*)$',body)
  if m[1].strip():flush();out.append(m[1]+_md_inline(m[2],fn,stats)+eol);continue
  if body.lstrip().startswith('<'):flush();out.append(line);continue      # raw HTML block
  para.append(line)
 flush()
 return ''.join(out)

def srt_translate(text,fn):
 """Each cue is translated as one unit, then re-wrapped on the original number of lines."""
 blocks=re.split(r'(\n\s*\n)',text);out=[]
 for i,b in enumerate(blocks):
  if i%2:out.append(b);continue
  lines=b.split('\n');head=[];k=0
  while k<len(lines) and (re.fullmatch(r'\s*\d+\s*',lines[k]) or '-->' in lines[k]):head.append(lines[k]);k+=1
  body=lines[k:];end=[]
  while body and not body[-1].strip():end.insert(0,body.pop())
  if not any(_has_letters(l) for l in body):out.append(b);continue
  if any(l.lstrip().startswith('-') for l in body) or len(body)==1:
   body=[fn(_norm(l)) if _has_letters(l) else l for l in body]
  else:
   words=fn(_norm(' '.join(body))).split();n=len(body);size=sum(map(len,words))+len(words)
   body=[];cur=[]
   for w in words:
    if cur and len(body)<n-1 and len(' '.join(cur+[w]))>size/n:body.append(' '.join(cur));cur=[]
    cur.append(w)
   if cur:body.append(' '.join(cur))
  out.append('\n'.join(head+body+end))
 return ''.join(out)

def transform(data,ext,fn,dst,ocr=False,stats=None,src=None,bilingual=False,collect_only=False):
 ext=ext.lstrip('.')
 if ext in ('docx','odt','pptx'):
  out=io.BytesIO()
  with zipfile.ZipFile(io.BytesIO(data)) as src,zipfile.ZipFile(out,'w') as dest:
   for info in src.infolist():
    p=info.filename
    selected=(ext=='docx' and re.fullmatch(r'word/(document|header\d+|footer\d+|footnotes|endnotes)\.xml',p)) or (ext=='pptx' and re.fullmatch(r'ppt/(slides/slide\d+|notesSlides/notesSlide\d+)\.xml',p)) or (ext=='odt' and p=='content.xml')
    if collect_only and not selected:continue
    raw=src.read(info)
    if selected:raw=xml_translate(raw,fn,ext,stats)
    if not collect_only:dest.writestr(info,raw)
  return out.getvalue(),'.'+ext
 if ext in ('html','htm','xhtml'):return xml_translate(data,fn,'html',stats,src,bilingual),'.html'
 if ext=='srt':return srt_translate(data.decode('utf-8-sig'),fn).encode(),'.srt'
 if ext=='md':return md_translate(data.decode('utf-8-sig'),fn,stats).encode(),'.md'
 return process(data,'.'+ext,fn,dst,ocr,stats,src,bilingual)

def benchmark_sample(data,ext,limit=48):
 """Texts spread over the whole document, for the automatic CPU calibration."""
 segments=[]
 def collect(t):
  for line in t.splitlines():
   if len(line.strip())>=12 and any(c.isalpha() for c in line):segments.append(line.strip())
  return t
 if ext.lower().lstrip('.')=='epub':epub(data,collect,'eng_Latn',collect_only=True)
 else:transform(data,ext,collect,'eng_Latn',False)
 unique=list(dict.fromkeys(segments))
 if not unique:raise ValueError('Aucun texte disponible pour le benchmark.')
 if len(unique)<=limit:return unique
 return [unique[round(i*(len(unique)-1)/(limit-1))] for i in range(limit)]

# PDF -> PDF. Plan the text before inference, without rasterising the original.
# Only commit a new page body after a complete, readable rendering succeeds.
def pdf_plan(data,ocr,src,collect,report,stop):
 import fitz
 from core import pdf_pages,dehyphenate
 scans=set()
 pages,notices=pdf_pages(data,ocr,src,scans,stop)
 report['pdf']=notices
 plans=[]
 with fitz.open(stream=data,filetype='pdf') as doc:
  for number,text in pages:
   if stop and stop():raise Interrupted('Traduction suspendue')
   page=doc[number-1];runs=[]
   if text and number not in scans and not page.rotation:
    blocks=page.get_text('dict',sort=True,flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)['blocks']
    for block in blocks:
     lines=block.get('lines',[])
     if not lines:continue
     if any(tuple(l['dir'])!=(1.,0.) for l in lines):runs=[];break
     # Treat side-by-side cells as separate regions.
     cells=[];group=[]
     for line in lines:
      if group and line['bbox'][1]<group[-1]['bbox'][1]+group[-1]['spans'][0]['size']*.4:
       cells.append(group);group=[]
      group.append(line)
     if group:cells.append(group)
     for cell in cells:
      spans=[s for line in cell for s in line['spans']]
      raw='\n'.join(''.join(s['text'] for s in line['spans']) for line in cell)
      val=_norm(dehyphenate(raw))
      if not val:continue
      rect=fitz.Rect(cell[0]['bbox'])
      for line in cell[1:]:rect|=fitz.Rect(line['bbox'])
      style=max(spans,key=lambda s:len(s['text']))
      runs.append((val,rect,style['size'],style['flags'],style['color'],[l['bbox'] for l in cell]))
   if runs:
    for t,*_ in runs:
     if _has_letters(t):collect(t)
   elif text:collect(dehyphenate(text))
   plans.append((runs,dehyphenate(text) if text and not runs else ''))
 return plans

def _pdf_html(text,dst):
 from html import escape
 rtl=dst.endswith(('_Arab','_Hebr','_Thaa','_Syrc'))
 return '<div'+(' dir="rtl"' if rtl else '')+'>'+escape(text).replace('\n','<br>')+'</div>'

def _pdf_overlay(doc,index,runs,table,dst):
 import fitz
 page=doc[index]
 if not runs or len(runs)>160 or page.first_widget or page.first_annot:return False
 changed=[r for r in runs if table.get(r[0],r[0])!=r[0]]
 if not changed:return True
 if any(r[1].is_empty or not page.rect.contains(r[1]) for r in runs):return False
 # Geometrically overlapping text may be a complicated table, shadow or graphic.
 for _,box,*_ in changed:
  for other in runs:
   if box is other[1]:continue
   cross=box & other[1]
   if cross.height>1 and cross.width>1:return False
 with fitz.open() as trial:
  trial.insert_pdf(doc,from_page=index,to_page=index,links=False,annots=False)
  q=trial[0]
  for t,box,size,flags,color,lines in changed:
   for bounds in lines:
    strip=fitz.Rect(bounds);inset=strip.height*.35
    strip.y0+=inset;strip.y1-=inset
    q.add_redact_annot(strip,fill=False,cross_out=False)
  if not q.apply_redactions(images=0,graphics=0,text=0):return False
  for t,box,size,flags,color,_ in changed:
   family='monospace' if flags&8 else 'serif' if flags&4 else 'sans-serif'
   weight='bold' if flags&16 else 'normal'
   italic='italic' if flags&2 else 'normal'
   align='center' if abs(box.x0+box.x1-page.rect.width)<4 else 'left'
   if dst.endswith(('_Arab','_Hebr')):align='right'
   css=(f'* {{margin:0;padding:0;line-height:1.04;font-size:{size:.2f}pt;'
        f'font-family:{family};font-weight:{weight};font-style:{italic};'
        f'color:#{color&0xffffff:06x};text-align:{align}}}')
   spare,scale=q.insert_htmlbox(box,_pdf_html(table[t],dst),css=css,scale_low=.70)
   if spare<0 or scale<.70:return False
  # The original page object, links and destinations remain in place.
  page.clean_contents()
  xref=doc.get_new_xref();doc.update_object(xref,'<<>>');doc.update_stream(xref,b' ')
  page.set_contents(xref)
  page.show_pdf_page(page.rect,trial,0)
 return True

def _pdf_supplement(doc,number,body,dst):
 """Text that cannot fit goes to numbered continuation pages. Never crop it."""
 import fitz
 page_size=(595,842)
 area=fitz.Rect(43,65,552,797)
 story=fitz.Story(html=_pdf_html(body,dst),user_css='body {font:12pt serif; line-height:1.35}')
 buf=io.BytesIO();writer=fitz.DocumentWriter(buf)
 more=True
 for _ in range(10+len(body)//100):
  device=writer.begin_page(fitz.Rect(0,0,*page_size))
  more,used=story.place(area);story.draw(device);writer.end_page()
  if not more:break
 writer.close()
 if more:raise ValueError(f'Page {number} : impossible de disposer le texte complet.')
 with fitz.open(stream=buf.getvalue(),filetype='pdf') as extra:
  for page in extra:page.insert_text((43,40),f'POLYGLOT   /   p. {number}',fontsize=10,color=(.25,.33,.51))
  doc.insert_pdf(extra)

def pdf_render(data,plans,table,dst,report,stop):
 import fitz
 with fitz.open(stream=data,filetype='pdf') as doc:
  for i,(runs,scan) in enumerate(plans):
   if stop and stop():raise Interrupted('Traduction suspendue')
   if not runs and not scan:continue
   if runs and _pdf_overlay(doc,i,runs,table,dst):
    report['stats']['pages en place']+=1;continue
   translated=table[scan] if scan else '\n\n'.join(table.get(r[0],r[0]) for r in runs)
   first=len(doc)+1
   _pdf_supplement(doc,i+1,translated,dst)
   report['pdf'].append({'page':i+1,'status':'appendix','reason':f'Page originale conservée. Traduction à partir de la page {first}.'})
   report['stats']['pages en annexe']+=1
  return doc.tobytes(garbage=4,deflate=True),'.pdf'


def translate_document(data,ext,engine,src,dst,beam,progress,ocr=False,report=None,stop=None,bilingual=False,target=None):
 """Two passes over the document: collect unique texts, translate them, write them back by lookup."""
 report=report if report is not None else new_report()
 ext=ext.lower().lstrip('.')
 engine.pdf_notices=[]
 keep_layout=ext=='pdf' and target=='pdf'
 if ext=='pdf' and not keep_layout:
  # OCR once: the extracted text (with markers for unreadable pages) is then handled as TXT.
  text,notices=pdf_document(data,ocr,src)
  engine.pdf_notices=report['pdf']=notices
  data,ext=text.encode(),'txt'
 segments=[];seen=set()
 def collect(t):
  if t not in seen:seen.add(t);segments.append(t)
  return t
 if keep_layout:
  plans=pdf_plan(data,ocr,src,collect,report,stop)
  engine.pdf_notices=report['pdf']
 elif ext=='epub':epub(data,collect,dst,collect_only=True)
 else:transform(data,ext,collect,dst,ocr,collect_only=True)
 outs=engine.translate_many(segments,src,dst,beam,progress,report=report,stop=stop)
 if len(outs)!=len(segments):raise ValueError('Traduction incomplète')
 table=dict(zip(segments,outs))
 conf=report.get('confiance',{})
 if 'pairs' in report:report['pairs']=[(a,b,conf.get(a)) for a,b in zip(segments,outs)]     # bilingual preview
 scored=sorted((c,a,b) for a,b in zip(segments,outs) if (c:=conf.get(a)) is not None)
 report['relire']=[{'source':a,'sortie':b,'confiance':c} for c,a,b in scored[:max(1,len(scored)//20)]] if len(scored)>=20 else []
 report['terminologie']=terminology(segments,outs,src,getattr(engine,'glossary',None),dst)
 if keep_layout:return pdf_render(data,plans,table,dst,report,stop)
 return transform(data,ext,table.__getitem__,dst,ocr,report['stats'],src,bilingual)

_CAPITALISED_NOUNS={'deu','ltz'}         # every noun is capitalised: names cannot be told apart
def terminology(sources,targets,src,glossary=None,dst=None):
 """Consistency report over the whole document.
 - every glossary term found: occurrences, and how many translations contain the imposed term;
 - name candidates (capitalised words never written in lower case, seen at least twice, not only at
   the start of a sentence): occurrences and how often they were kept unchanged in the translation.
 Nothing is changed here: the list helps the user complete the glossary."""
 from core import glossary_rules,term_present,glossary_hits,lower_words
 rows=[]
 pairs=[(s,t) for s,t in zip(sources,targets) if s and t]
 rules=glossary_rules(glossary,src,dst or src,lower_words(sources)) if glossary else []
 if rules:
  counts=Counter();matches=Counter()
  for s,t in pairs:
   # Split once per passage even with a large glossary.
   sentences=split_sentences(s)[0]
   for i,r in enumerate(rules):
    if any(glossary_hits(r,x) for _,x in sentences):
     counts[i]+=1;matches[i]+=bool(r['rx'].search(t)) if r['keep'] else term_present(t,r['target'])
  for i,r in enumerate(rules):
   if counts[i]:rows.append({'terme':r['term'],'traduction imposée':'(inchangé)' if r['keep'] else r['target'],'origine':'glossaire','segments':counts[i],'respecté':matches[i]})
 if src[:3] in _CAPITALISED_NOUNS:return rows
 known={r['terme'] for r in rows};text=' '.join(sources)
 lower=set(w for w in re.findall(r'\b[^\W\d_]+\b',text) if w[:1].islower())
 inside=Counter();total=Counter()
 for s in sources:
  for _,sent in split_sentences(PROTECTED.sub(' ',s))[0]:
   for k,m in enumerate(re.finditer(r'\b[^\W\d_][^\W\d_\'’-]*\b',sent)):
    w=m.group()
    if not w[:1].isupper() or w.lower() in lower or len(w)<3 or w.isupper():continue
    total[w]+=1
    if k:inside[w]+=1
 candidates=[w for w,n in total.most_common() if n>=2 and inside[w] and w not in known][:max(0,200-len(rows))]
 if candidates:
  # Candidates are single words. Count distinct matches once per segment.
  words=set(candidates);rx=re.compile(r'\b\w+\b')
  occurrences=Counter();kept=Counter()
  for s,t in pairs:
   present=words.intersection(rx.findall(s))
   if not present:continue
   occurrences.update(present)
   kept.update(present.intersection(rx.findall(t)))
  for w in candidates:
   rows.append({'terme':w,'traduction imposée':'','origine':'nom propre probable','segments':occurrences[w],'respecté':kept[w]})
 return rows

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

# ---------------------------------------------------------------------------
# Job queue. Translations run in one background thread so that Streamlit reruns
# (any click) no longer interrupt them. Jobs, sources and results live on disk:
# after closing the app, unfinished jobs are listed again and resume from the cache.
# ---------------------------------------------------------------------------
def read_local_json(path):
 # Older Windows installations wrote history using the local code page.
 try:return json.loads(path.read_text(encoding='utf-8'))
 except UnicodeDecodeError:return json.loads(path.read_text())

def _digest(data):
 return hashlib.sha256(data).hexdigest()

def _stamp(path):
 try:
  st=Path(path).stat()
  return st.st_size,st.st_mtime_ns
 except OSError:return None

def _document_key(root,data,suffix,o):
 """Only share a finished translation across equivalent document pipelines."""
 from updater import VERSION
 suffix=suffix.lower()
 model=root/'model';kind=o.get('kind','nllb')
 paths=[model/'model.bin']
 if kind=='opus':
  spec=SPECIALISTS.get((o['src'],o['dst']))
  if spec:paths.append(model/spec['dir']/'model.bin')
 elif kind=='nllb13':paths=[model/NLLB13['dir']/'model.bin']
 pdf=suffix=='.pdf';ocr=pdf and bool(o.get('ocr'))
 config=[VERSION,CACHE_VERSION,suffix,kind,o['src'],o['dst'],o['beam'],o.get('glossary') or [],
         bool(o.get('bilingual')),pdf and o.get('target')=='pdf',ocr,ocr_backend() if ocr else None,
         [_stamp(p) for p in paths]]
 h=hashlib.sha256(json.dumps(config,sort_keys=True,ensure_ascii=False).encode())
 h.update(data)
 return h.hexdigest()

def _reusable(report):
 stats=report.get('stats',{})
 return (not report.get('issues') and not stats.get('non traduits') and not stats.get('signalés')
         and not stats.get('termes du glossaire non appliqués')
         and all(p.get('status') in ('blank','appendix') for p in report.get('pdf',[])))

def _converter_id():
 exe=calibre()
 return _digest(json.dumps([str(exe),_stamp(exe)]).encode()) if exe else None

class Queue:
 def __init__(self,root,engine_factory):
  self.root=Path(root);self.dir=self.root/'jobs';self.out=self.root/'traductions'
  self.dir.mkdir(exist_ok=True);self.out.mkdir(exist_ok=True)
  self.engine_factory=engine_factory;self.lock=threading.RLock();self.wake=threading.Event()
  self.jobs={};self.live={}
  for f in sorted(self.dir.glob('*.json')):
   if f.name.endswith('.pairs.json'):continue
   try:job=read_local_json(f)
   except (OSError,ValueError):continue
   if job.get('status') in ('en cours','en attente'):job['status']='interrompu'   # app was closed
   self.jobs[job['id']]=job
  self.thread=threading.Thread(target=self._loop,daemon=True,name='polyglot-queue');self.thread.start()
 def _save(self,job):
  tmp=self.dir/(job['id']+'.json.tmp');tmp.write_text(json.dumps(job,ensure_ascii=False,indent=1),encoding='utf-8');os.replace(tmp,self.dir/(job['id']+'.json'))
 def add(self,name,data,options):
  job=dict(id=time.strftime('%Y%m%d-%H%M%S-')+uuid.uuid4().hex[:6],name=name,status='en attente',options=options,
           created=time.time(),done=0,total=0,elapsed=0.0,error='',result='',report=None)
  (self.dir/(job['id']+Path(name).suffix.lower())).write_bytes(data)
  with self.lock:self.jobs[job['id']]=job;self._save(job)
  self.wake.set();return job['id']
 def list(self):
  with self.lock:return [dict(j) for j in sorted(self.jobs.values(),key=lambda j:j['created'])]
 def pause(self,jid):
  with self.lock:
   j=self.jobs[jid]
   if j['status']=='en attente':j['status']='en pause';self._save(j)
   elif j['status']=='en cours':self.live[jid]='en pause'
 def cancel(self,jid):
  with self.lock:
   j=self.jobs[jid]
   if j['status']=='en cours':self.live[jid]='annulé'
   elif j['status'] not in ('terminé',):j['status']='annulé';self._save(j)
 def resume(self,jid):
  with self.lock:
   j=self.jobs[jid]
   if j['status'] in ('en pause','interrompu','erreur','annulé'):j['status']='en attente';j['error']='';self._save(j);self.wake.set()
 def again(self,jid,**changes):
  """New job on the same source file (e.g. with an updated glossary). Unchanged sentences come from the cache."""
  with self.lock:j=dict(self.jobs[jid])
  data=(self.dir/(jid+Path(j['name']).suffix.lower())).read_bytes()
  return self.add(j['name'],data,dict(j['options'],**changes))
 def remove(self,jid):
  with self.lock:
   j=self.jobs.get(jid)
   if not j or j['status']=='en cours':return
   for f in self.dir.glob(jid+'*'):f.unlink()
   del self.jobs[jid]
 def _next(self):
  with self.lock:
   for j in sorted(self.jobs.values(),key=lambda j:j['created']):
    if j['status']=='en attente':j['status']='en cours';self._save(j);return j
 def _loop(self):
  while True:
   job=self._next()
   if not job:self.wake.wait(2);self.wake.clear();continue
   self._run(job)
 def _reuse(self,key,target):
  # Prefer the exact export. A native output can feed another export, never chain conversions.
  with self.lock:
   candidates=[j for j in self.jobs.values() if j['status']=='terminé' and j.get('document_key')==key]
  for j in sorted(candidates,key=lambda x:(x.get('export')==target,x['created']),reverse=True):
   if not j.get('report') or not _reusable(j['report']):continue
   if j.get('export') and (j['export']!=target or not j.get('converter') or j['converter']!=_converter_id()):continue
   try:
    path=Path(j['result']);preview=self.dir/(j['id']+'.pairs.json')
    if path.resolve().parent!=self.out.resolve() or preview.resolve().parent!=self.dir.resolve():continue
    if path.suffix!=j.get('extension') or not path.is_file() or not preview.is_file():continue
    data=path.read_bytes()
    if not data or _digest(data)!=j.get('result_hash'):continue
    pairs=preview.read_bytes()
    if _digest(pairs)!=j.get('pairs_hash'):continue
    return j,data,path.suffix,pairs
   except (KeyError,OSError,RuntimeError,ValueError):continue
  return None
 def _run(self,job):
  o=job['options'];jid=job['id'];start=time.monotonic();base=job.get('elapsed',0.0);report=new_report();report['pairs']=[];engine=None
  reused=None
  src_file=self.dir/(jid+Path(job['name']).suffix.lower())
  def phase(label):
   with self.lock:job['phase']=label
  def progress(done,total):
   frac=engine.stats.get('fraction',done/max(1,total)) if hasattr(engine,'stats') else done/max(1,total)
   elapsed=time.monotonic()-translation_start
   with self.lock:
    job.update(done=done,total=total,elapsed=base+time.monotonic()-start,
               fraction=frac,phase='Mise en page…' if done==total else '',
               eta=elapsed*(1-frac)/frac if .05<frac<1 and elapsed>2 else None)
  def stop():return jid in self.live
  try:
   with self.lock:job.update(done=0,total=0,fraction=0.,eta=None,phase='Préparation du moteur local…')
   data=src_file.read_bytes();suffix=Path(job['name']).suffix
   target=o.get('target') if o.get('target') in CONVERT_OUTPUT else None
   key=_document_key(self.root,data,suffix,o)
   reused=self._reuse(key,target)
   if stop():raise Interrupted('Traduction suspendue')
   if reused:
    previous,out,ext,pairs=reused
    report=previous['report']
    with self.lock:job.update(done=previous['total'],total=previous['total'],fraction=1.,phase='Traduction locale vérifiée…')
    export=previous.get('export')
   else:
    # Old two-argument factories can still request samples. The app never calls this.
    engine=self.engine_factory(o,lambda:benchmark_sample(data,suffix,24))
    if stop():raise Interrupted('Traduction suspendue')
    phase('Lecture du PDF…' if suffix.lower()=='.pdf' else 'Analyse du livre…')
    translation_start=time.monotonic()
    engine.glossary=o.get('glossary') or []
    try:out,ext=translate_document(data,suffix,engine,o['src'],o['dst'],o['beam'],progress,o.get('ocr',False),report,stop,o.get('bilingual',False),target)
    finally:engine.glossary=[];engine.fallback=None
    pairs=json.dumps(report['pairs'],ensure_ascii=False).encode('utf-8')
    export=None
   del data
   if stop():raise Interrupted('Traduction suspendue')
   if target and target!=ext.lstrip('.'):
    phase('Conversion…')
    out=convert(out,ext,target);ext='.'+target;export=target
   if stop():raise Interrupted('Traduction suspendue')
   phase('Enregistrement…')
   name=f"{Path(job['name']).stem}_{o['dst']}{ext}";dest=self.out/name;n=1
   while dest.exists():dest=self.out/f"{Path(job['name']).stem}_{o['dst']}-{n}{ext}";n+=1
   dest.write_bytes(out)
   (self.dir/(jid+'.pairs.json')).write_bytes(pairs)
   if _reusable(report):
    job.update(document_key=key,extension=ext,export=export,converter=_converter_id() if export else None,
               result_hash=_digest(out),pairs_hash=_digest(pairs))
   status,job['result'],job['error']='terminé',str(dest),''
  except Interrupted:status=self.live.get(jid,'en pause')
  except Exception as ex:status='erreur';job['error']=f'{type(ex).__name__}: {ex}';traceback.print_exc()
  with self.lock:
   self.live.pop(jid,None)
   job['status']=status;job['elapsed']=base+time.monotonic()-start
   job['report']={'stats':dict(report['stats']),'issues':report['issues'][:500],'terminologie':report.get('terminologie',[]),'relire':report.get('relire',[])[:300],'pdf':report.get('pdf',[]),'performance':{'document_reused':True,'inference_calls':0,'model_segments':0} if reused else dict(getattr(engine,'stats',{}) or {})}
   self._save(job)
