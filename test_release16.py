"""Portable regression tests. All source material and network responses are synthetic."""
from collections import Counter
import io,json,tempfile,time,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
import fitz
import core,workshop as w
from test_quality import engine,Upper
from test_bilingual import book

DE,FR=core.OPUS_PAIR
def progress(*args):pass

def sample(dark=False):
 with fitz.open() as doc:
  page=doc.new_page(width=400,height=600)
  page.insert_text((60,100),'Eine Reise',fontsize=16)
  page=doc.new_page(width=400,height=600)
  page.draw_rect((12,10,27,22),fill=(0,0,1))
  if dark:page.draw_rect((40,90,360,260),fill=(0,0,0))
  boxes=[]
  for i in range(8):
   y=100+18*i
   page.draw_rect((55,y,311,y+3),fill=(0,0,0))
   boxes.append(['Die Kinder spielen im Wald und lesen ein Buch.',.125,y/600,.875,(y+12)/600])
  doc.new_page(width=400,height=600)
  doc.set_toc([[1,'Eine Reise',1]])
  return doc.tobytes(),core._ocr_lines(boxes)

class Reading(unittest.TestCase):
 def test_page_resume(self):
  data,rows=sample();events=[];stats=Counter()
  with tempfile.TemporaryDirectory() as d,patch('core.vision_available',return_value=True),patch('core.ocr_executable',return_value=None),patch('core.vision_ocr',return_value=rows) as ocr:
   def pages(lang=DE,stop=None):
    return core.pdf_pages(data,True,lang,cache=Path(d)/'db',stats=stats,stop=stop,stage=lambda *x:events.append(x))
   with self.assertRaises(core.Interrupted):pages(stop=lambda:bool(events and events[-1][1]==2))
   a,b=pages()
   self.assertEqual(a[1][1].boxes,rows.boxes);self.assertEqual(b[0]['status'],'blank')
   self.assertEqual(stats['pages OCR en cache'],1);self.assertEqual(ocr.call_count,1)
   self.assertIn(('Reconnaissance du texte',2,3),events)
   pages('eng_Latn');self.assertEqual(ocr.call_count,2)

 def test_mixed_pages_and_protected_illustration(self):
  for dark in (True,False):
   data,rows=sample(dark);rep=core.new_report()
   with tempfile.TemporaryDirectory() as d,patch('core.vision_available',return_value=True),patch('core.ocr_executable',return_value=None),patch('core.vision_ocr',return_value=rows):
    out,ext=w.translate_document(data,'pdf',engine(d),DE,FR,1,progress,True,rep,target='pdf')
   with fitz.open(stream=out,filetype='pdf') as doc:
    self.assertEqual(len(doc),3+int(dark));self.assertIn('KINDER',doc[3 if dark else 1].get_text())
    self.assertEqual(doc.get_toc(),[[1,'EINE REISE',1]])
    self.assertEqual(rep['stats']['scans en place'],int(not dark))
    self.assertEqual(doc[1].get_pixmap().pixel(19,15),(0,0,255))
    if dark:self.assertEqual(doc[1].get_pixmap().pixel(160,115),(0,0,0))
 def test_columns_and_unknown_geometry(self):
  self.assertFalse(core._ocr_lines([['abc',1,0,0,1]]).boxes)
  lines=core._ocr_lines([['column left',.1,.3,.4,.35],['column right',.6,.3,.9,.35]])
  self.assertEqual(w._read_rows(lines,500,800),[])
  tsv=b'header\n5\t1\t1\t1\t1\t1\t10\t20\t30\t20\t92\tBanana'
  self.assertEqual(core._tsv_ocr(tsv,100,100).boxes,[['Banana',.1,.2,.4,.4]])
 def test_raccord(self):
  def plan(text,indent=False):
   return ([],dict(head='',title_text='',title=[],paras=[dict(text=text,indent=indent)]))
  stats=Counter();items=[]
  chains=w._flows([plan('They live near the'),plan('river in a quiet village.'),plan('a separate item',True)],items.append,stats)
  self.assertEqual(items,['They live near the river in a quiet village.','a separate item'])
  target='Ils habitent près du fleuve, dans un village paisible.'
  w._repartition(chains,{items[0]:target,items[1]:'Un autre élément'})
  self.assertEqual(' '.join(p['out'] for p in chains[0]),target)
 def test_important_headings_separate_cache(self):
  beams=[]
  class Spy(Upper):
   def translate_batch(self,tokens,**kw):
    beams.append(kw['beam_size']);return super().translate_batch(tokens,**kw)
  with tempfile.TemporaryDirectory() as d:
   e=engine(d,Spy());t=['Roter Wald']
   e.translate_many(t,DE,FR,1,progress)
   for _ in range(2):
    rep=core.new_report();rep['_headings']=t
    e.translate_many(t,DE,FR,1,progress,report=rep)
   self.assertEqual(beams,[1,3]);self.assertEqual(rep['stats']['cache'],1)

 def test_decorated_cover_note_and_hidden_text(self):
  with fitz.open() as pic:
   p=pic.new_page(width=400,height=600)
   p.draw_rect((25,35,105,47),fill=(.2,.7,.5))
   art=p.get_pixmap().tobytes()
  with fitz.open() as doc:
   for i in [0,1]:
    p=doc.new_page(width=400,height=600)
    p.insert_image(p.rect,stream=art)
    if i==0:p.insert_text((37,45),'Ein Theater',fontsize=20)
    else:
     for line in range(8):
      p.insert_text((45,123+line*21),'Die Kinder spielen im Wald und lesen ein Buch.',render_mode=3)
   data=doc.tobytes()
  with tempfile.TemporaryDirectory() as d:
   rep=core.new_report();out,_=w.translate_document(data,'pdf',engine(d),DE,FR,1,progress,report=rep,target='pdf')
  with fitz.open(stream=out,filetype='pdf') as doc:
   self.assertEqual(len(doc),2);p=doc[0]
   self.assertIn('Ein Theater',p.get_text());self.assertIn('EIN THEATER',p.first_annot.info['content'])
   self.assertIn('KINDER',doc[1].get_text());self.assertNotIn('Kinder',doc[1].get_text())
   self.assertEqual(rep['stats']['couvertures annotées'],1)
   self.assertEqual(rep['stats']['scans en place'],1)
 def test_weak_short_passage(self):
  class Choice(Upper):
   def translate_batch(self,tokens,**kw):
    results=super().translate_batch(tokens,**kw)
    for result in results:
     better=kw['beam_size']==3
     result.scores=[-.29 if better else -.82]
     if better:result.hypotheses[0]=[FR,'Un','village','</s>']
    return results
  with tempfile.TemporaryDirectory() as d:
   e=engine(d,Choice());rep=core.new_report()
   self.assertEqual(e.translate_many(['Ein Dorf'],DE,FR,1,progress,report=rep),['Un village'])
   self.assertEqual(rep['stats']['phrases courtes révisées'],1)
   self.assertEqual(e.translate_many(['Ein Dorf'],DE,FR,1,progress),['Un village'])
   self.assertEqual(e.stats['inference_calls'],0)

class Review(unittest.TestCase):
 def setUp(self):
  self.src='Eine Reise';self.dst='EINE REISE';self.val='Un voyage'
  self.packet=w.review_packet([[self.src,self.dst]],DE,FR)
  self.key=self.packet['passages'][0]['id']
  self.edits={'document':self.packet['document'],'corrections':[dict(id=self.key,texte=self.val)]}
  self.cloud=dict(mode='openai',model='gpt-5.4-mini',key='test-secret',consent=True)
 def test_input_limits(self):
  pairs=[['Wort '+str(i),'mot '+str(i),-i] for i in range(200)]
  p=w.review_packet(pairs,DE,FR,[{'source':'Wort 1'}])
  self.assertEqual(len(p['passages']),12);self.assertEqual(p['passages'][0]['original'],'Wort 1')
  p=w.review_packet([[str(i)+'x'*2000,'y'*2000] for i in range(12)],DE,FR)
  self.assertEqual(len(p['passages']),3)
  for bad in [dict(self.edits,document='wrong'),dict(self.edits,corrections=[dict(id='other',texte='?')]),dict(self.edits,corrections=self.edits['corrections']*2)]:
   with self.assertRaises(ValueError):w.read_edits(json.dumps(bad),self.packet)
 def test_guards(self):
  for a,b,c in [('Zimmer 53','Chambre 53','Chambre 54'),('Hallo','Salut','<b>Salut</b>'),
                ('Web https://one.example','Site https://one.example','Site https://two.example'),
                ('Ein Apfel','Une pomme','Un fruit'),('Hallo','Salut',''),('Zimmer','Chambre','Ligne\x08')]:
   self.assertFalse(w._valid_revision(a,b,c,[dict(source='Apfel',cible='pomme')],DE,FR))
 def test_local_only(self):
  with patch('http.client.HTTPConnection') as http,patch('http.client.HTTPSConnection') as cloud:
   resp=http.return_value.getresponse.return_value;resp.status=200
   resp.read.return_value=json.dumps({'choices':[{'message':{'content':json.dumps(self.edits)}}]}).encode()
   settings=dict(mode='local',model='offline',port=11434)
   self.assertEqual(w._request_review(settings,self.packet),{self.key:self.val})
   http.assert_called_once_with('127.0.0.1',11434,timeout=140)
   self.assertEqual(http.return_value.request.call_args.args[1],'/v1/chat/completions')
   with self.assertRaises(ValueError):w._request_review(dict(settings,model='system:cloud'),self.packet)
   cloud.assert_not_called()
 def test_optional_api(self):
  with patch('http.client.HTTPSConnection') as http:
   with self.assertRaises(ValueError):w._request_review(dict(self.cloud,consent=False),self.packet)
   http.assert_not_called()
   resp=http.return_value.getresponse.return_value;resp.status=200
   output=[dict(type='message',content=[dict(type='output_text',text=json.dumps(self.edits))])]
   resp.read.return_value=json.dumps(dict(status='completed',output=output,usage=dict(input_tokens=4000,output_tokens=2000))).encode()
   for _ in range(2):
    rep=core.new_report();table={self.src:self.dst}
    w._second_read(self.cloud,dict(src=DE,dst=FR),table,{},rep,progress,lambda:False)
    self.assertEqual(table[self.src],self.val)
    self.assertEqual(rep['stats']['estimation USD'],.012)
   self.assertEqual(http.call_count,1);self.assertNotIn('key',self.cloud)
   call=http.return_value.request.call_args
   self.assertEqual(call.args[1],'/v1/responses')
   body=json.loads(call.kwargs['body']);self.assertFalse(body['store']);self.assertNotIn('test-secret',str(body))
 def test_queue_and_unavailable_service(self):
  with tempfile.TemporaryDirectory() as d,patch('http.client.HTTPSConnection') as http:
   http.return_value.getresponse.return_value.status=429
   q=w.Queue(d,lambda *args:engine(d))
   opts=dict(kind='nllb',src=DE,dst=FR,beam=1)
   prev=None
   for mode,expected in [(self.cloud,self.dst),(dict(mode='file',edits={self.key:self.val}),self.val)]:
    jid=q.add('example.txt',self.src.encode(),opts,assistant=mode)
    for i in range(300):
     j=q.list()[-1]
     if j['status'] in ['terminé','erreur']:break
     time.sleep(.01)
    self.assertEqual(j['status'],'terminé',j['error']);self.assertNotIn(jid,q.assist)
    self.assertEqual(Path(j['result']).read_text(),expected);self.assertNotEqual(prev,j['result']);prev=j['result']
    if mode is self.cloud:self.assertEqual(j['report']['stats']['relecture indisponible'],1)
   for f in Path(d,'jobs').iterdir():self.assertNotIn(b'test-secret',f.read_bytes())
 def test_roundtrip_all_formats(self):
  samples={'txt':b'Kapitel','md':b'# Kapitel','srt':b'1\n00:00:00,000 --> 00:00:01,000\nKapitel\n','epub':book()}
  for ext in ['html','htm','xhtml']:samples[ext]=b'<html><body><p>Kapitel</p></body></html>'
  for ext,path,ns,tag in [('docx','word/document.xml',w.W,'t'),('pptx','ppt/slides/slide1.xml',w.A,'t'),('odt','content.xml',w.T,'p')]:
   b=io.BytesIO()
   with zipfile.ZipFile(b,'w') as z:
    z.writestr(path,f'<a:{tag} xmlns:a="{ns}">Kapitel</a:{tag}>');z.writestr('art.png',b'resource')
   samples[ext]=b.getvalue()
  with fitz.open() as doc:
   doc.new_page().insert_text((60,70),'Kapitel');samples['pdf']=doc.tobytes()
  self.assertEqual(set(samples),set(w.FORMATS))
  with tempfile.TemporaryDirectory() as d:
   for ext,data in samples.items():
    with self.subTest(ext=ext):
     def review(table,conf,rep):
      packet=w.review_packet([(a,b) for a,b in table.items()],DE,FR)
      edits={item['id']:'Chapitre' for item in packet['passages'] if item['original']=='Kapitel'}
      w._second_read(dict(mode='file',edits=edits),dict(src=DE,dst=FR),table,conf,rep,progress,lambda:False)
     out,_=w.translate_document(data,ext,engine(d),DE,FR,1,progress,target=ext,review=review)
     if ext in ('epub','docx','pptx','odt'):
      with zipfile.ZipFile(io.BytesIO(out)) as z:
       if ext!='epub':self.assertEqual(z.read('art.png'),b'resource')
       out=b''.join(z.read(f) for f in z.namelist())
     elif ext=='pdf':
      with fitz.open(stream=out,filetype='pdf') as doc:out=doc[0].get_text().encode()
     self.assertIn(b'Chapitre',out)

if __name__=='__main__':unittest.main()
