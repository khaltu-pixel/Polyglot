"""Regression cases for local inference, layout and restarts, using synthetic documents."""
import io, json, sqlite3, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import fitz
import core
from core import OPUS_PAIR, new_report
from test_quality import engine, Upper, xhtml_book
from workshop import translate_document

class Release(unittest.TestCase):
 def test_broken_spelling_needs_evidence(self):
  raw=['Eine Kar t- offel.','Ein F e- nster.','Ein Hau s- boot.','Ein Ho l- zofen.',
       'Eine Fl a- sche.','Eine Sch u- le.','Ein- und Ausgang.','ISO-9001']
  with tempfile.TemporaryDirectory() as d:
   e=engine(d)
   self.assertEqual(e.translate_many(raw[:1],*OPUS_PAIR),[raw[0].upper()])
   out=e.translate_many(raw,*OPUS_PAIR)
   self.assertEqual(out[:2],['EINE KARTOFFEL.','EIN FENSTER.'])
   self.assertEqual(out[-2:],['EIN- UND AUSGANG.','ISO-9001'])
 def test_toc_reuses_title_and_preserves_numbers(self):
  with tempfile.TemporaryDirectory() as d:
   e=engine(d)
   self.assertEqual(e.translate_many(['Foreword','Foreword ....... 12','Foreword……xiv'],*OPUS_PAIR),
                    ['FOREWORD','FOREWORD ....... 12','FOREWORD……xiv'])
   self.assertEqual(e.stats['model_segments'],1)
 def test_word_agreement(self):
  answers=[('Le mot "été."',True),('Exemple : été.',True),('Sujet : hiver.',False)]
  self.assertEqual(core._word_vote(answers,'Sommer'),'Été')
  self.assertIsNone(core._word_vote(answers[:1],'Sommer'))
 def test_ordinals_and_numbers(self):
  self.assertFalse(core.missing_numbers('am 3. Tag','le troisième jour'))
  self.assertFalse(core.missing_numbers('100.000.000 Nutzer','100 millions de personnes'))
  self.assertTrue(core.missing_numbers('12 Personen','deux personnes'))
 def test_punctuation_is_not_a_translation(self):
  self.assertEqual(core.quality_problem('Festival',')'),'vide')
 def test_warnings_survive_resume_and_retries_are_grouped(self):
  class Lost(Upper):
   def translate_batch(self,tokens,**kw):
    self.calls.append(tokens)
    return [SimpleNamespace(hypotheses=[['fra_Latn','Bonjour','</s>']]) for t in tokens]
  with tempfile.TemporaryDirectory() as d:
   e=engine(d,Lost());a,b=new_report(),new_report()
   inp=['Hello 42','Hello 53']
   e.translate_many(inp,*OPUS_PAIR,report=a)
   self.assertEqual(e.stats['grouped_retries'],2)
   e.translate_many(inp,*OPUS_PAIR,report=b)
   self.assertEqual(e.stats['inference_calls'],0)
   self.assertEqual(a['issues'],b['issues']);self.assertEqual(len(b['issues']),2)
 def test_old_cache_punctuation_recomputed(self):
  with tempfile.TemporaryDirectory() as d:
   e=engine(d);e.translate_many(['Sommer'],*OPUS_PAIR)
   with sqlite3.connect(e.cache) as conn:conn.execute("update translations set v=')'")
   self.assertEqual(e.translate_many(['Sommer'],*OPUS_PAIR),['SOMMER'])
 def test_epub_collection_ignores_media(self):
  buf=io.BytesIO(xhtml_book('<p>Sommer</p><img src="pic.jpg"/>'))
  with zipfile.ZipFile(buf,'a') as z:z.writestr('pic.jpg',b'image')
  read=zipfile.ZipFile.read;seen=[]
  def record(z,p,*a,**kw):
   seen.append(getattr(p,'filename',p));return read(z,p,*a,**kw)
  with patch.object(zipfile.ZipFile,'read',record):
   core.epub(buf.getvalue(),str.upper,'fra_Latn',collect_only=True)
  self.assertNotIn('pic.jpg',seen)
 def test_pdf_layout_and_overflow(self):
  class E:
   def translate_many(self,texts,*a,**kw):return ['Bonjour' if x=='Guten Tag' else 'phrase complète '*50 for x in texts]
  with fitz.open() as d:
   p=d.new_page();p.insert_text((50,85),'Guten Tag')
   p.draw_rect(fitz.Rect(34,30,133,130))
   p.insert_link({'kind':fitz.LINK_URI,'from':fitz.Rect(50,65,123,88),'uri':'https://example.org/'})
   d.new_page().insert_text((50,80),'Test')
   d.new_page()
   d.set_toc([[1,'Page',1]])
   report=new_report()
   data,ext=translate_document(d.tobytes(),'pdf',E(),*OPUS_PAIR,1,lambda *a:None,report=report,target='pdf')
  with fitz.open(stream=data,filetype='pdf') as out:
   self.assertEqual(ext,'.pdf')
   self.assertIn('Bonjour',out[0].get_text());self.assertNotIn('Guten',out[0].get_text())
   self.assertTrue(out[0].get_drawings());self.assertEqual(len(out[0].get_links()),1)
   self.assertEqual(out.get_toc(),[[1,'Page',1]])
   self.assertIn('Test',out[1].get_text());self.assertFalse(out[2].get_text().strip())
   self.assertEqual(sum(p.get_text().count('phrase') for p in out),50)
   self.assertEqual(report['stats']['pages en annexe'],1)
 def test_ocr_keeps_image_page(self):
  class E:
   def translate_many(self,texts,*a,**kw):return ['Translated scan' for x in texts]
  with fitz.open() as d:
   d.new_page().draw_rect(fitz.Rect(30,40,130,140),fill=(0,0,0))
   with patch('core.vision_available',return_value=True),patch('core.ocr_executable',return_value=None),patch('core.vision_ocr',return_value='Scan') as fn:
    data,ext=translate_document(d.tobytes(),'pdf',E(),*OPUS_PAIR,1,lambda *a:None,ocr=True,target='pdf')
    self.assertEqual(fn.call_count,1)
  with fitz.open(stream=data,filetype='pdf') as out:
   self.assertTrue(out[0].get_drawings())
   self.assertIn('Translated scan',out[1].get_text())
