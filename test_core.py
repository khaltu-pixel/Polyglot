import unittest,io,zipfile,fitz
from core import process,epub,pdf_text
from lxml import etree
class Tests(unittest.TestCase):
 def test_txt(self):self.assertEqual(process(b'abc\n\ndef','.txt',str.upper,'fra_Latn'),(b'ABC\n\nDEF','.txt'))
 def test_unicode(self):self.assertEqual(process('é 日本語'.encode(),'.txt',lambda x:x,'fra_Latn')[0].decode(),'é 日本語')
 def test_bom(self):self.assertEqual(process(b'\xef\xbb\xbfabc','.txt',str.upper,'fra_Latn')[0],b'ABC')
 def test_bad_format(self):
  with self.assertRaises(ValueError):process(b'', '.doc',str.upper,'fra_Latn')
 def book(self,encrypted=False):
  b=io.BytesIO()
  with zipfile.ZipFile(b,'w') as z:
   z.writestr('mimetype','application/epub+zip');z.writestr('a.xhtml','<html xmlns="http://www.w3.org/1999/xhtml"><body><p>Hallo <b>Welt</b> heute</p><code>x</code><img src="a.png"/></body></html>');z.writestr('a.png',b'IMAGE');z.writestr('a.opf','<package><metadata><language>de</language><title>Hallo</title></metadata></package>')
   if encrypted:z.writestr('META-INF/encryption.xml','x')
  return b.getvalue()
 def test_epub(self):
  with zipfile.ZipFile(io.BytesIO(epub(self.book(),str.upper,'fra_Latn'))) as z:
   self.assertEqual(z.read('a.png'),b'IMAGE');self.assertEqual(z.namelist()[0],'mimetype');r=etree.fromstring(z.read('a.xhtml'));self.assertIn('HALLO WELT HEUTE',''.join(r.itertext()));self.assertIn('x',''.join(r.itertext()));self.assertIn(b'>fr<',z.read('a.opf'))
 def test_encrypted(self):
  with self.assertRaises(ValueError):epub(self.book(True),str.upper,'fra_Latn')
 def test_pdf(self):
  with fitz.open() as d:
   for s in ['Hallo','Welt']:d.new_page().insert_text((50,50),s)
   self.assertEqual(list(pdf_text(d.tobytes())),['Hallo','Welt'])
 def test_blank_pdf(self):
  with fitz.open() as d:
   d.new_page()
   with self.assertRaises(ValueError):list(pdf_text(d.tobytes()))
 def test_invalid_epub(self):
  with self.assertRaises(zipfile.BadZipFile):epub(b'bad',str.upper,'fra_Latn')
 def test_pdf_mixed_blank_and_nonextractable(self):
  from core import pdf_pages
  from workshop import translate_document
  class Fake:
   def translate_many(self,texts,*args,**kw):return [t.upper() for t in texts]
  with fitz.open() as d:
   d.new_page()
   d.new_page().draw_rect(fitz.Rect(20,20,400,400),fill=(0,0,0))
   d.new_page().insert_text((50,50),'Hallo')
   raw=d.tobytes()
  pages,notices=pdf_pages(raw)
  self.assertEqual(pages,[(1,''),(2,''),(3,'Hallo')])
  self.assertEqual([n['status'] for n in notices],['blank','unread'])
  e=Fake()
  out,ext=translate_document(raw,'.pdf',e,'deu_Latn','fra_Latn',1,lambda a,b:None)
  self.assertIn('PAGE 2',out.decode());self.assertIn('HALLO',out.decode())
  self.assertEqual(e.pdf_notices,notices)
 def test_pdf_scanned_only(self):
  with fitz.open() as d:
   d.new_page().draw_rect(fitz.Rect(20,20,400,400),fill=(0,0,0))
   with self.assertRaisesRegex(ValueError,'OCR'):list(pdf_text(d.tobytes()))
 def test_pdf_native_ocr_without_tesseract(self):
  from unittest.mock import patch
  from core import pdf_pages
  with fitz.open() as d:
   d.new_page().draw_rect(fitz.Rect(20,20,400,400),fill=(0,0,0))
   d.new_page().insert_text((50,50),'Original')
   raw=d.tobytes()
  with patch('core.vision_available',return_value=True), patch('core.ocr_executable',return_value=None), patch('core.vision_ocr',return_value='Scan erkannt') as ocr:
   pages,notices=pdf_pages(raw,True,'deu_Latn')
  self.assertEqual(pages,[(1,'Scan erkannt'),(2,'Original')])
  self.assertEqual(notices,[])
  self.assertEqual(ocr.call_count,1)
  self.assertEqual(ocr.call_args.args[1],'deu_Latn')
 def test_vision_adapter(self):
  from unittest.mock import patch
  from types import SimpleNamespace
  from core import vision_ocr
  with patch('core.subprocess.run',return_value=SimpleNamespace(stdout=b'["Hallo","Welt"]')) as run:
   self.assertEqual(vision_ocr(b'PNG','deu_Latn'),'Hallo\nWelt')
   self.assertEqual(run.call_args.args[0][-1],'de')
if __name__=='__main__':unittest.main()
