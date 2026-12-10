"""OCR of scanned pages is cached (1.3.3): resuming or retranslating a scan does not read it again."""
import os,stat,tempfile,unittest
from pathlib import Path
import fitz
import core

class OcrCache(unittest.TestCase):
 def setUp(self):
  self.dir=Path(tempfile.mkdtemp());self.calls=self.dir/'calls'
  fake=self.dir/'tesseract'
  fake.write_text(f'#!/bin/sh\nif [ "$1" = "--list-langs" ]; then echo "List"; echo eng; exit 0; fi\necho x >> {self.calls}\necho "Scanned text of a page."\n')
  fake.chmod(fake.stat().st_mode|stat.S_IEXEC)
  self.saved=(core.ocr_executable,core.vision_available,core.OCR_CACHE)
  core.ocr_executable=lambda:str(fake);core.vision_available=lambda:False
  doc=fitz.open()
  for k in range(3):
   page=doc.new_page();pix=fitz.Pixmap(fitz.csRGB,fitz.IRect(0,0,60,20),False);pix.set_rect(pix.irect,(255,255,255));pix.set_rect(fitz.IRect(5,5,20+k*10,15),(0,0,0))
   page.insert_image(fitz.Rect(50,50,350,150),pixmap=pix)
  self.pdf=doc.tobytes()
 def tearDown(self):core.ocr_executable,core.vision_available,core.OCR_CACHE=self.saved
 def count(self):return len(self.calls.read_text().split()) if self.calls.exists() else 0
 def test_second_reading_uses_the_cache(self):
  core.OCR_CACHE=self.dir/'ocr-cache'
  pages,_=core.pdf_pages(self.pdf,True,'eng_Latn');self.assertEqual(self.count(),3)
  self.assertEqual([t for _,t in pages],['Scanned text of a page.']*3)
  again,_=core.pdf_pages(self.pdf,True,'eng_Latn');self.assertEqual(self.count(),3)     # nothing read again
  self.assertEqual(again,pages)
 def test_without_cache_folder_every_page_is_read(self):
  core.OCR_CACHE=None
  core.pdf_pages(self.pdf,True,'eng_Latn');core.pdf_pages(self.pdf,True,'eng_Latn')
  self.assertEqual(self.count(),6)

if __name__=='__main__':unittest.main()
