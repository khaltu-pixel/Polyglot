"""Universal glossary, protected literals and terminology report (offline, fake engine)."""
import tempfile, threading, unittest, re
from pathlib import Path
from types import SimpleNamespace
from core import Engine, glossary_rules, term_present, read_glossary, write_glossary, new_report, paragraphs
from workshop import terminology

class Tok:
 eos_token='</s>'
 def encode(self,s):return s.split()
 def convert_ids_to_tokens(self,x):return x
 def convert_tokens_to_ids(self,x):return x
 def decode(self,x,**kw):return ' '.join(t for t in x if t!='</s>')

class Upper:
 """Fake engine: upper-cases words; `rewrite` maps the joined input to another output."""
 def __init__(self,rewrite=None):self.seen=[];self.rewrite=rewrite or (lambda s:s.upper())
 def translate_batch(self,tokens,**kw):
  out=[]
  for i,t in enumerate(tokens):
   s=' '.join(t);self.seen.append(s)
   out.append(SimpleNamespace(hypotheses=[[kw['target_prefix'][i][0]]+self.rewrite(s).split()+['</s>']]))
  return out

def engine(d,tr,glossary=()):
 e=Engine.__new__(Engine);e.cache=Path(d)/'c.sqlite3';e.lock=threading.RLock();e.codes=['deu_Latn','eng_Latn','fra_Latn']
 e.tok=Tok();e.tr=tr;e.glossary=list(glossary);e.fallback=None
 return e

class Rules(unittest.TestCase):
 def test_case_inflection_scope(self):
  r=glossary_rules([{'source':'Wille','cible':'vouloir'},{'source':'self','cible':'Soi','de':'eng_Latn'},{'source':'Weiß','cible':''},
                    {'source':'machine learning','cible':'apprentissage automatique'},{'source':'machine','cible':'machine','vers':'deu_Latn'}],'eng_Latn','fra_Latn')
  terms={x['term']:x for x in r}
  self.assertNotIn('machine',terms)                     # scoped to another target language
  self.assertEqual([x['term'] for x in r][0],'machine learning')                     # longest first
  self.assertTrue(terms['Weiß']['keep']);self.assertFalse(terms['Wille']['keep'])
  w=terms['Wille']['rx']
  self.assertTrue(w.search('den Willen stärken'));self.assertTrue(w.search('des Willens'));self.assertFalse(w.search('die Willenskraft'))
  self.assertFalse(w.search('wille'))                                                # capitalised term: case-sensitive
  self.assertTrue(terms['self']['rx'].search('The Self is aware'))                   # lower-case term: any case
  self.assertEqual(glossary_rules([{'source':'self','cible':'Soi','de':'eng_Latn'}],'deu_Latn','fra_Latn'),[])
  self.assertEqual(glossary_rules([{'source':'Geist','cible':'esprit','de':'de','vers':'fr'}],'deu_Latn','fra_Latn')[0]['target'],'esprit')
 def test_term_present(self):
  self.assertTrue(term_present('Les volontés humaines','volonté'))
  self.assertTrue(term_present('le principe akashique','principe akashique'))
  self.assertFalse(term_present('La volonté humaine','vouloir'))
  self.assertTrue(term_present('Le Moi','moi'));self.assertFalse(term_present('Le moindre','moi'))
  self.assertFalse(term_present('Le moi pense','Moi'));self.assertTrue(term_present('Le Moi pense','Moi'))
 def test_csv_roundtrip(self):
  entries=[{'source':'Wille','cible':'vouloir','de':'deu_Latn','vers':'fra_Latn','note':'a; b'},{'source':'Weiß','cible':'','de':'','vers':'','note':''}]
  self.assertEqual(read_glossary(write_glossary(entries)),entries)
  self.assertEqual(read_glossary(b'Wille,vouloir\nIch,Moi\n')[1]['cible'],'Moi')
  self.assertEqual(read_glossary('source\tcible\nWille\tvouloir\n'.encode())[0]['source'],'Wille')
  self.assertEqual(read_glossary(b'\xef\xbb\xbfWille;vouloir\n\n')[0]['source'],'Wille')

class Enforcement(unittest.TestCase):
 def test_keep_term_never_sent_and_restored(self):
  with tempfile.TemporaryDirectory() as d:
   tr=Upper();e=engine(d,tr,[{'source':'Weiß','cible':''}])
   out=e.translate_many(['Herr Weiß sagt, Herr Weiß kommt.'],'deu_Latn','fra_Latn')[0]
   self.assertEqual(out,'HERR Weiß SAGT, HERR Weiß KOMMT.')
   self.assertFalse(any('Weiß' in s or 'WEISS' in s for s in tr.seen))
 def test_imposed_term_reapplied(self):
  with tempfile.TemporaryDirectory() as d:
   # the engine translates "Wille" as "volonté" unless the source already contains the imposed term
   tr=Upper(lambda s:re.sub(r'\bWILLEN?\b','volonté',s.upper()));e=engine(d,tr,[{'source':'Wille','cible':'vouloir'}])
   rep=new_report()
   out=e.translate_many(['Der Wille ist frei.','Ohne Willen nichts.','Kein Thema hier.'],'deu_Latn','fra_Latn',report=rep)
   self.assertEqual(out,['DER VOULOIR IST FREI.','OHNE VOULOIR NICHTS.','KEIN THEMA HIER.'])
   self.assertEqual(rep['stats']['termes du glossaire réimposés'],2);self.assertEqual(rep['issues'],[])
 def test_placeholder_when_rewriting_fails_and_report_when_impossible(self):
  with tempfile.TemporaryDirectory() as d:
   tr=Upper(lambda s:s.upper().replace('VOULOIR','volonté'));e=engine(d,tr,[{'source':'Wille','cible':'vouloir'}])
   self.assertEqual(e.translate_many(['Der Wille ist frei.'],'deu_Latn','fra_Latn')[0],'DER vouloir IST FREI.')
  with tempfile.TemporaryDirectory() as d:
   tr=Upper(lambda s:re.sub(r'VOULOIR|ZX\d+|WILLE','volonté',s.upper()));e=engine(d,tr,[{'source':'Wille','cible':'vouloir'}])
   rep=new_report();out=e.translate_many(['Der Wille ist frei.'],'deu_Latn','fra_Latn',report=rep)[0]
   self.assertEqual(out,'DER volonté IST FREI.')                                    # translation kept, never lost
   self.assertEqual([(i['type'],i['terme']) for i in rep['issues']],[('glossaire','Wille → vouloir')])
   rep=new_report();e.translate_many(['Der Wille ist frei.'],'deu_Latn','fra_Latn',report=rep)     # from the cache: still reported
   self.assertEqual((rep['stats']['cache'],len(rep['issues'])),(1,1))
 def test_french_elision_before_inserted_term(self):
  with tempfile.TemporaryDirectory() as d:
   tr=Upper(lambda s:{'Das Gemüt ist da.':'Le esprit est là.','Das âme ist da.':'Le âme est là.'}.get(s,s));e=engine(d,tr,[{'source':'Gemüt','cible':'âme'}])
   self.assertEqual(e.translate_many(['Das Gemüt ist da.'],'deu_Latn','fra_Latn')[0],"L'âme est là.")
 def test_ambiguous_capitalised_term_at_sentence_start(self):
  with tempfile.TemporaryDirectory() as d:
   tr=Upper(lambda s:s.upper().replace('ICH','je'));e=engine(d,tr,[{'source':'Ich','cible':'Moi'}])
   texts=['Ich glaube das.','Das Ich denkt.','Er sagte: Ich komme.','„Ich nenne das frei.“','Dann sage ich es.']
   self.assertEqual(e.translate_many(texts,'deu_Latn','fra_Latn')[:4],['je GLAUBE DAS.','DAS MOI DENKT.','ER SAGTE\u00a0: je KOMME.','«\u00a0je NENNE DAS FREI.\u00a0»'])
   # never written in lower case in the document: the capital is not ambiguous
   e.glossary=[{'source':'Wille','cible':'vouloir'}]
   self.assertEqual(e.translate_many(['Wille ist frei.'],'deu_Latn','fra_Latn')[0],'VOULOIR IST FREI.')
 def test_cache_depends_on_glossary(self):
  with tempfile.TemporaryDirectory() as d:
   e=engine(d,Upper())
   self.assertEqual(e.translate_many(['Herr Weiß kommt.'],'deu_Latn','fra_Latn')[0],'HERR WEISS KOMMT.')
   e.glossary=[{'source':'Weiß','cible':''}]
   self.assertEqual(e.translate_many(['Herr Weiß kommt.'],'deu_Latn','fra_Latn')[0],'HERR Weiß KOMMT.')
 def test_letter_sequences_and_lost_codes(self):
  with tempfile.TemporaryDirectory() as d:
   tr=Upper();e=engine(d,tr)
   self.assertEqual(e.translate_many(['Die Laute I-A-O werden gesungen.'],'deu_Latn','fra_Latn')[0],'DIE LAUTE I-A-O WERDEN GESUNGEN.')
   self.assertFalse(any('I-A-O' in s for s in tr.seen))
   self.assertEqual(e.translate_many(['I-A-O.'],'deu_Latn','fra_Latn')[0],'I-A-O.')    # nothing to translate
  with tempfile.TemporaryDirectory() as d:
   tr=Upper(lambda s:re.sub(r'ZX\d+','',s.upper()));e=engine(d,tr)                   # engine drops the code
   rep=new_report()
   out=e.translate_many(['Siehe https://example.org/x für alle Details hier'],'deu_Latn','fra_Latn',report=rep)[0]
   self.assertEqual(out,'SIEHE https://example.org/x FÜR ALLE DETAILS HIER')
   self.assertEqual(rep['stats']['fragments autour des éléments protégés'],1)
 def test_pdf_page_marker_copied(self):
  self.assertEqual(paragraphs('Hallo\n\n[PAGE 2 — OCR NON DISPONIBLE / TEXTE NON EXTRAIT]\n\nWelt',str.upper),'HALLO\n\n[PAGE 2 — OCR NON DISPONIBLE / TEXTE NON EXTRAIT]\n\nWELT')

class Terminology(unittest.TestCase):
 def test_report(self):
  src=['Then Baker said that Baker was tired.','The road to Baker Street.','Mr. Smith left. Later Smith came back.','It was green.']
  out=['Puis Baker dit que Baker était fatigué.','La route de Boulanger Street.','M. Smith est parti. Plus tard Smith revint.','C’était vert.']
  rows=terminology(src,out,'eng_Latn',[{'source':'green','cible':'vert'}],'fra_Latn')
  by={r['terme']:r for r in rows}
  self.assertEqual((by['green']['segments'],by['green']['respecté']),(1,1))
  self.assertEqual((by['Baker']['segments'],by['Baker']['respecté']),(2,1))
  self.assertIn('Smith',by);self.assertNotIn('Then',by);self.assertNotIn('Later',by)
  self.assertEqual([r['terme'] for r in terminology(['Der Wille und der Wille.'],['x'],'deu_Latn')],[])   # German: no name guessing

if __name__=='__main__':unittest.main()
