"""PDF text rebuilt before translation (scanned book, 1.3.3): headers, page numbers, sentences cut by a page break."""
import unittest
from core import pdf_reflow

W='x'*60
def page(n,body,header='IN THE WATERY SIGNS AND HOUSES'):
 return (n,f'{header} {n}\n'+body+f'\n{n}')

class Reflow(unittest.TestCase):
 def test_book_pages(self):
  pages=[page(16,'The feeling nature is largely unconscious, and until something is "done" the individual\nwill convince himself that he'),
         page(17,'has no desire to do it; therefore the power of the\nfeelings increases.\nIt is the eighth house.',header='IN THE WATRY SIGNS AND HOUSS'),
         page(18,'Saturn in the eighth house is a house of crisis and refers to these points\nof emotional depen-\ndence or freedom.'),
         page(19,'CHAPTER TWO\nThe second house is about values and possessions of every kind and\nmore.')]
  out=pdf_reflow(pages)
  self.assertNotIn('WATERY',out);self.assertNotIn('WATRY',out)                        # running header with OCR noise
  self.assertNotIn('\n16\n',out);self.assertFalse(out.rstrip().endswith('19'))
  self.assertIn('convince himself that he has no desire to do it; therefore the power of the feelings increases.',out)   # page break joined
  self.assertIn('emotional dependence or freedom.',out)                                  # line-end hyphenation
  self.assertIn('\n\nCHAPTER TWO\n\n',out)                                              # title kept alone
 def test_unread_marker_and_short_documents(self):
  out=pdf_reflow([(1,'One short page.'),(2,''),(3,'Another page.')],{2})
  self.assertEqual(out,'One short page.\n\n[PAGE 2 — OCR NON DISPONIBLE / TEXTE NON EXTRAIT]\n\nAnother page.')
  self.assertEqual(pdf_reflow([(1,'')]),'')
 def test_text_is_never_lost(self):
  body='\n'.join(f'Line {k} of the text with words and more words' for k in range(30))
  out=pdf_reflow([(1,body)])
  for k in range(30):self.assertIn(f'Line {k} of the text',out)

 def test_titles_after_full_line_and_ocr_blocks(self):
  full='he must first realise that he has a choice; if he does not, it is his own doing.'
  body=('An opening paragraph which runs over many lines of the page, until the very\n'+full+
        '\n\nSaturn in Aquarius and\n\nthe eleventh house\n\nIt has been said of Aquarius that everything may be seen in\nthe shop window.')
  out=pdf_reflow([(1,body)])
  self.assertIn(full+'\n\nSaturn in Aquarius and the eleventh house\n\nIt has been said',out)   # title alone, its two OCR lines joined
 def test_ocr_block_gap_inside_a_sentence_is_joined(self):
  out=pdf_reflow([(1,'If the individual identifies with this area, he is likely to see his\n\n* accomplishment as a means of control.')])
  self.assertEqual(out.count('\n\n'),0)

 def test_chapter_titles_and_numbers_are_not_page_furniture(self):
  body='A full sentence of body text that fills the line from one side to the other.\nIt ends here.'
  pages=[(n,(f'Chapter {c}\n' if c else '')+body+f'\n{n}') for n,c in [(4,1),(5,0),(9,2),(10,0),(15,3),(16,0),(22,4)]]
  out=pdf_reflow(pages)
  for c in (1,2,3,4):self.assertIn(f'Chapter {c}',out)                 # chapter numbers do not follow the pages
  self.assertNotIn('\n\n4\n\n',out);self.assertFalse(out.endswith('22'))   # page numbers do
  out=pdf_reflow([(n,f'{t}\n'+body) for n,t in [(1,'1'),(2,'Civil'),(3,'Mix'),(4,'2')]])
  for t in ('Civil','Mix'):self.assertIn(t,out)                         # words made of roman-numeral letters
 def test_non_latin_running_header(self):
  body='Это обычный текст страницы, достаточно длинный, чтобы заполнить строку.\nКонец {}.'
  out=pdf_reflow([(n,f'Война и мир — {n}\nСтраница {n}: '+body.format('абвгд'[n-1])) for n in range(1,6)])
  self.assertNotIn('Война',out);self.assertIn('Конец а.',out)

 def test_header_seen_once_but_matching_the_page_numbering(self):
  body='Body text that runs over the whole width of the printed page, line after line.\nIt ends.'
  pages=[(n,f'{n-3}\n'+body.replace('ends','ends {}'.format(n))) for n in range(10,16)]+[(16,'CONCLUSION 13\nabout Saturn and the rest of the closing words of the book.')]
  out=pdf_reflow(pages)
  self.assertNotIn('CONCLUSION',out);self.assertIn('about Saturn',out)
  out=pdf_reflow(pages[:-1]+[(16,'CONCLUSION 2\nabout Saturn.')])          # number unrelated to the pages: kept
  self.assertIn('CONCLUSION 2',out)

 def test_line_end_hyphens_and_justified_spaces(self):
  out=pdf_reflow([(1,'Er sagte, dass er eine WLAN-\nTürklingel mit seinem M16-\nGewehr und  viel   Platz für Ein-\nund Ausgang emotional depen-\ndence baute.')])
  self.assertEqual(out,'Er sagte, dass er eine WLAN-Türklingel mit seinem M16-Gewehr und viel Platz für Ein- und Ausgang emotional dependence baute.')

if __name__=='__main__':unittest.main()
