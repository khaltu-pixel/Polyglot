import unittest,io,zipfile
from workshop import transform,translate_document,convert
class Tests(unittest.TestCase):
 def test_packages(self):
  for ext,path,xml in [('docx','word/document.xml','<w:t xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">Hallo</w:t>'),('pptx','ppt/slides/slide1.xml','<a:t xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">Hallo</a:t>'),('odt','content.xml','<text:p xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">Hallo</text:p>')]:
   b=io.BytesIO()
   with zipfile.ZipFile(b,'w') as z:z.writestr(path,xml);z.writestr('image.png',b'unchanged')
   out,suffix=transform(b.getvalue(),ext,str.upper,'fra_Latn')
   with zipfile.ZipFile(io.BytesIO(out)) as z:self.assertIn(b'HALLO',z.read(path));self.assertEqual(z.read('image.png'),b'unchanged')
 def test_html(self):self.assertIn(b'<b>HALLO</b>',transform(b'<p><b>Hallo</b></p>','html',str.upper,'fra_Latn')[0])
 def test_srt(self):self.assertEqual(transform(b'1\n00:00:00,000 --> 00:00:01,000\nHallo\n','srt',str.upper,'fra_Latn')[0],b'1\n00:00:00,000 --> 00:00:01,000\nHALLO\n')
 def test_md(self):self.assertEqual(transform(b'# Hallo\n```\ncode\n```\n','md',str.upper,'fra_Latn')[0],b'# HALLO\n```\ncode\n```\n')
 def test_progress(self):
  class E:
   def translate_many(self,t,s,d,b,p,**kw):p(len(t),len(t));return [x.upper() for x in t]
  events=[];self.assertEqual(translate_document(b'a\nb','txt',E(),'de','fr',1,lambda a,b:events.append((a,b)))[0],b'A\nB');self.assertEqual(events,[(0,1),(1,1)])
 def test_identity(self):self.assertEqual(convert(b'x','epub','epub'),b'x')
