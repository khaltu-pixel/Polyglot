"""Tests of the 1.1 pipeline: sentences, guards, inline formatting, formats, queue. No model needed."""
import io, json, tempfile, threading, time, unittest, zipfile
from pathlib import Path
from types import SimpleNamespace
from lxml import etree
import core
from core import Engine, split_sentences, needs_model, quality_problem, restore_typography, model_input, epub, new_report, Interrupted
from workshop import transform, translate_document, Queue

class Tok:
 eos_token='</s>'
 def encode(self,s):return s.split()
 def convert_ids_to_tokens(self,x):return x
 def convert_tokens_to_ids(self,x):return x
 def decode(self,x,**kw):return ' '.join(t for t in x if t!=self.eos_token)

class Upper:
 """Fake NLLB: upper-cases each sentence; can be told to misbehave on given words."""
 def __init__(self,bad=()):self.calls=[];self.bad=bad
 def translate_batch(self,tokens,**kw):
  self.calls.append(tokens);out=[]
  for i,t in enumerate(tokens):
   if any(b in t for b in self.bad):h=['INVENTED']*(30 if kw.get('beam_size',1)>1 else 25)+['</s>']
   else:h=[x.upper() for x in t]+['</s>']
   out.append(SimpleNamespace(hypotheses=[[kw['target_prefix'][i][0]]+h]))
  return out

def engine(d,tr=None):
 e=Engine.__new__(Engine);e.cache=Path(d)/'c.sqlite3';e.lock=threading.RLock();e.codes=['deu_Latn','fra_Latn'];e.tok=Tok();e.tr=tr or Upper();e.kind='nllb';e.engine_id='test'
 return e

class Sentences(unittest.TestCase):
 def test_lossless_and_abbreviations(self):
  t='  Das ist z. B. wahr. Dr. H. v. Wlislocki schrieb am 5. Mai! „Ja.“ Er kam (II. Band, S. 290). Ende  '
  pieces,tail=split_sentences(t)
  self.assertEqual(''.join(a+b for a,b in pieces)+tail,t)
  self.assertEqual([b for a,b in pieces],['Das ist z. B. wahr.','Dr. H. v. Wlislocki schrieb am 5. Mai!','„Ja.“','Er kam (II. Band, S. 290).','Ende'])
 def test_plain_text_lines(self):
  verse='Zwei Seelen wohnen, ach!\nDie eine will sich trennen;\nDie andre hebt sich'
  self.assertEqual(len(split_sentences(verse)[0]),3)
  wrapped='Dies ist eine sehr lange Zeile eines umbrochenen Absatzes, die\nweitergeht und erst hier endet.'
  self.assertEqual(len(split_sentences(wrapped)[0]),1)
 def test_passthrough(self):
  for s in ['“','.','1885,','— 12 —','III.','https://example.org/a']:self.assertFalse(needs_model(s),s)
  for s in ['Robert Hamerling','S. 213 f.','Ja']:self.assertTrue(needs_model(s),s)

class Guards(unittest.TestCase):
 def test_problems(self):
  self.assertIsNone(quality_problem('Der Mensch ist frei.','L\'homme est libre.'))
  self.assertEqual(quality_problem('Gut.','x',ended=False),'tronqué')
  self.assertEqual(quality_problem('Der Wille ist frei und stark.','la la la la la la la la la la'),'répétition')
  self.assertEqual(quality_problem('betimmten','L\'objectif est de réduire les émissions de CO2 dans le monde'),'ajout')
  self.assertEqual(quality_problem('Er las am Morgen das ganze lange Kapitel des Buches.','Il.'),'omission')
  self.assertEqual(quality_problem('Seite 213 und 214.','Page 213.'),'nombres')
 def test_typography(self):
  self.assertEqual(model_input('„Ja“ – »nein«'),'"Ja" - "nein"')
  self.assertEqual(restore_typography('„Der Mensch“ – sagt er.','"L\'homme" - dit-il.','fra_Latn'),'« L\'homme » – dit-il.')
  self.assertEqual(restore_typography('Ist das so?','Est - ce ainsi?','fra_Latn'),'Est-ce ainsi\xa0?')
  self.assertEqual(restore_typography('A - B','A - ce','fra_Latn'),'A - ce')
  self.assertEqual(restore_typography('nicht „den einzig möglichen“ Weg','vérité "la seule voie possible ," mais','fra_Latn'),'vérité «\xa0la seule voie possible\xa0», mais')   # book, 1.3
  self.assertEqual(restore_typography('„Ja“, sagt er.','"Yes," he said.','eng_Latn'),'“Yes,” he said.')
  self.assertEqual(restore_typography('x','Il a dit: oui. Pourquoi? À 10:30, voir https://a.fr/b:c','fra_Latn'),'Il a dit\xa0: oui. Pourquoi\xa0? À 10:30, voir https://a.fr/b:c')
  self.assertEqual(restore_typography('x','He said: yes?','eng_Latn'),'He said: yes?')
  from core import quote_comma
  self.assertEqual(quote_comma('possible ,\xa0» mais','fra_Latn'),'possible\xa0», mais')   # 1.2 cache entries

class Selection(unittest.TestCase):
 def test_measured_choice(self):
  from core import engine_choice
  every=set(core.SPECIALISTS)
  self.assertEqual(engine_choice('deu_Latn','fra_Latn','Approfondi',every),'nllb')
  self.assertEqual(engine_choice('fra_Latn','deu_Latn','Approfondi',every),'opus')     # better AND faster
  self.assertEqual(engine_choice('arb_Arab','fra_Latn','Équilibré',every),'nllb')
  self.assertEqual(engine_choice('fra_Latn','spa_Latn','Équilibré',every),'opus')
  self.assertEqual(engine_choice('por_Latn','fra_Latn','Rapide',every),'nllb')
  self.assertEqual(engine_choice('deu_Latn','fra_Latn','Rapide',set()),'nllb')
  # optional NLLB 1.3B: Approfondi only, and only where measured >= 0.5 chrF better than the specialist
  self.assertEqual(engine_choice('deu_Latn','fra_Latn','Approfondi',every,'Automatique',True),'nllb13')
  self.assertEqual(engine_choice('eng_Latn','fra_Latn','Approfondi',every,'Automatique',True),'opus')   # tc-big 72.2 vs 70.6
  self.assertEqual(engine_choice('fra_Latn','deu_Latn','Approfondi',every,'Automatique',True),'opus')   # +0.2 only
  self.assertEqual(engine_choice('fra_Latn','lin_Latn','Approfondi',every,'Automatique',True),'nllb13')
  self.assertEqual(engine_choice('fra_Latn','lin_Latn','Équilibré',every,'Automatique',True),'nllb')
  self.assertEqual(engine_choice('deu_Latn','fra_Latn','Rapide',every,'NLLB 1.3B',True),'nllb13')
  self.assertEqual(engine_choice('deu_Latn','fra_Latn','Approfondi',every,'OPUS-MT',True),'opus')

class EngineBehaviour(unittest.TestCase):
 def test_hallucination_keeps_source(self):
  with tempfile.TemporaryDirectory() as d:
   e=engine(d,Upper(bad=('betimmten',)));rep=new_report()
   out=e.translate_many(['Das ist gut. Ein betimmten Fall. Ende.'],'deu_Latn','fra_Latn',1,report=rep)[0]
   self.assertEqual(out,'DAS IST GUT. EIN betimmten FALL. ENDE.')   # only the culprit stays untranslated
   self.assertEqual(rep['issues'][0]['type'],'non traduit')
 def test_punctuation_is_never_sent(self):
  with tempfile.TemporaryDirectory() as d:
   e=engine(d);self.assertEqual(e.translate_many(['“','.',' 1885, '],'deu_Latn','fra_Latn'),['“','.',' 1885, ']);self.assertEqual(e.tr.calls,[])
 def test_interrupt_and_resume(self):
  with tempfile.TemporaryDirectory() as d:
   e=engine(d);texts=[f'Satz nummer {i} hier.' for i in range(400)]
   calls=[0]
   def stop():calls[0]+=1;return calls[0]>2
   with self.assertRaises(Interrupted):e.translate_many(texts,'deu_Latn','fra_Latn',1,stop=stop)
   first=sum(len(b) for b in e.tr.calls)
   out=e.translate_many(texts,'deu_Latn','fra_Latn',1)
   self.assertEqual(out,[t.upper() for t in texts])
   self.assertEqual(sum(len(b) for b in e.tr.calls),400)       # resumed: nothing translated twice
   self.assertGreater(first,0)

def xhtml_book(body):
 b=io.BytesIO()
 with zipfile.ZipFile(b,'w') as z:
  z.writestr('mimetype','application/epub+zip')
  z.writestr('META-INF/container.xml','<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="a.opf"/></rootfiles></container>')
  z.writestr('a.opf','<package xmlns="http://www.idpf.org/2007/opf"><metadata><language>de</language></metadata><manifest><item href="a.xhtml" media-type="application/xhtml+xml"/></manifest></package>',compress_type=zipfile.ZIP_DEFLATED)
  z.writestr('a.xhtml','<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml"><head><title>T</title></head><body>'+body+'</body></html>',compress_type=zipfile.ZIP_DEFLATED)
 return b.getvalue()

DICT={'Was heißt es, ein Wissen von den Gründen haben?':'Que signifie avoir une connaissance des raisons ?','Wissen':'Connaissance',
      'Er sprach von Fichte heute.':'Il parlait de Fichte aujourd\'hui.','Fichte':'Épinard','ein untrennbares Ganzes ist.':'un tout indissociable.','Ganzes':'Total général',
      'Hallo Welt':'Bonjour monde','Text danach':'Texte après'}
def lookup(t):return DICT.get(t,t.upper())

class Formatting(unittest.TestCase):
 def read(self,data):
  with zipfile.ZipFile(io.BytesIO(data)) as z:return z.read('a.xhtml').decode(),z.infolist()[0]
 def test_paragraph_translated_as_one_unit(self):
  seen=[]
  out,first=self.read(epub(xhtml_book('<p>Was heißt es, ein <span class="ex">Wissen</span>\nvon den Gründen haben?</p>'),lambda t:(seen.append(t),lookup(t))[1],'fra_Latn'))
  self.assertIn('Was heißt es, ein Wissen von den Gründen haben?',seen)
  self.assertIn('Que signifie avoir une <span class="ex">connaissance</span> des raisons ?',out)
 def test_proper_name_falls_back_to_source(self):
  out,_=self.read(epub(xhtml_book('<p>Er sprach von <i>Fichte</i> heute.</p>'),lookup,'fra_Latn'))
  self.assertIn('Il parlait de <i>Fichte</i> aujourd\'hui.',out)
 def test_unplaced_id_survives_and_doctype_kept(self):
  out,first=self.read(epub(xhtml_book('<p>ein untrennbares <span class="corr" id="x1">Ganzes</span> ist.<a id="pb17"/></p>'),lookup,'fra_Latn'))
  self.assertIn('id="x1"',out);self.assertIn('id="pb17"',out);self.assertIn('un tout indissociable',out);self.assertIn('lang="fr"',out)
  self.assertIn('<!DOCTYPE html>',out)
  self.assertEqual((first.filename,first.compress_type),('mimetype',zipfile.ZIP_STORED))
 def test_comment_tail_and_br(self):
  out,_=self.read(epub(xhtml_book('<p>Hallo Welt<!-- c --> Text danach</p><p>eins<br/>zwei <b>drei</b> vier</p>'),lookup,'fra_Latn'))
  self.assertIn('Bonjour monde<!-- c --> Texte après',out)
  self.assertIn('EINS<br/>ZWEI <b>DREI</b> VIER',out)

class Formats(unittest.TestCase):
 def test_docx_runs_merged(self):
  W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
  xml=f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>Die Ener</w:t></w:r><w:r><w:t>giearbeit ist </w:t></w:r><w:r><w:rPr><w:i/></w:rPr><w:t>wichtig</w:t></w:r><w:r><w:t>.</w:t></w:r></w:p></w:body></w:document>'
  b=io.BytesIO()
  with zipfile.ZipFile(b,'w') as z:z.writestr('word/document.xml',xml)
  seen=[];out,_=transform(b.getvalue(),'docx',lambda t:(seen.append(t),t.upper())[1],'fra_Latn')
  self.assertIn('Die Energiearbeit ist wichtig.',seen)
  doc=zipfile.ZipFile(io.BytesIO(out)).read('word/document.xml').decode()
  self.assertIn('DIE ENERGIEARBEIT IST </w:t>',doc.replace(' xml:space="preserve"',''));self.assertIn('<w:i/></w:rPr><w:t xml:space="preserve">WICHTIG</w:t>',doc)
 def test_markdown(self):
  src='# Titel\n\nEin *wichtiges* Wort und [Link](http://x.y)\nzweite Zeile.\n\n```\ncode\n```\n'
  out=transform(src.encode(),'md',str.upper,'fra_Latn')[0].decode()
  self.assertEqual(out,'# TITEL\n\nEIN *WICHTIGES* WORT UND [LINK](http://x.y) ZWEITE ZEILE.\n\n```\ncode\n```\n')
 def test_srt_cue_rewrapped(self):
  src='1\n00:00:01,000 --> 00:00:02,000\nDas ist ein Satz\nauf zwei Zeilen.\n'
  out=transform(src.encode(),'srt',str.upper,'fra_Latn')[0].decode()
  self.assertEqual(out,'1\n00:00:01,000 --> 00:00:02,000\nDAS IST EIN SATZ\nAUF ZWEI ZEILEN.\n')

class Jobs(unittest.TestCase):
 def test_queue_runs_saves_and_reloads(self):
  with tempfile.TemporaryDirectory() as d:
   q=Queue(d,lambda options,samples:engine(d))
   jid=q.add('buch.txt','Das ist gut.\n\nZweiter Absatz.'.encode(),dict(kind='nllb',threads=1,pair=['deu_Latn','fra_Latn'],src='deu_Latn',dst='fra_Latn',beam=1))
   for _ in range(100):
    if q.list()[0]['status'] in ('terminé','erreur'):break
    time.sleep(0.05)
   job=q.list()[0];self.assertEqual(job['status'],'terminé',job['error'])
   self.assertEqual(Path(job['result']).read_text(),'DAS IST GUT.\n\nZWEITER ABSATZ.')
   self.assertEqual(Path(job['result']).name,'buch_fra_Latn.txt')
   self.assertEqual(json.loads((Path(d)/'jobs'/(jid+'.pairs.json')).read_text())[0][:2],['Das ist gut.','DAS IST GUT.'])
   q2=Queue(d,None);self.assertEqual(q2.list()[0]['status'],'terminé')    # persisted on disk

if __name__=='__main__':unittest.main()
