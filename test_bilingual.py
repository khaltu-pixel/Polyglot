"""1.3: bilingual output, URL punctuation, PDF de-hyphenation."""
import io, unittest, zipfile
from lxml import etree
from core import epub, PROTECTED, dehyphenate
from workshop import transform
X='{http://www.w3.org/1999/xhtml}'

def book():
 b=io.BytesIO()
 with zipfile.ZipFile(b,'w') as z:
  z.writestr('mimetype','application/epub+zip')
  z.writestr('a.xhtml','<html xmlns="http://www.w3.org/1999/xhtml"><body><h1 id="c1">Kapitel</h1><div><p id="p1">Hallo <i>schöne</i> Welt.</p><p>123</p></div><pre>code</pre></body></html>')
  z.writestr('nav.xhtml','<html xmlns="http://www.w3.org/1999/xhtml"><body><nav><ol><li><a href="a.xhtml#c1">Kapitel</a></li></ol></nav></body></html>')
  z.writestr('a.opf','<package><metadata><language>de</language></metadata></package>')
 return b.getvalue()

class Bilingual(unittest.TestCase):
 def test_epub(self):
  with zipfile.ZipFile(io.BytesIO(epub(book(),str.upper,'fra_Latn',None,'deu_Latn',True))) as z:
   r=etree.fromstring(z.read('a.xhtml'))
   texts=[(e.get('class'),''.join(e.itertext())) for e in r.iter(X+'h1',X+'p')]
   self.assertEqual(texts,[('polyglot-original','Kapitel'),(None,'KAPITEL'),('polyglot-original','Hallo schöne Welt.'),(None,'HALLO SCHÖNE WELT.'),(None,'123')])
   ids=[e.get('id') for e in r.iter() if e.get('id')];self.assertEqual(sorted(ids),['c1','p1'])     # unique, kept on the translation
   self.assertEqual(r.find('.//'+X+'h1').get('lang'),'de');self.assertEqual(r.find('.//'+X+'pre').text,'code')
   nav=etree.fromstring(z.read('nav.xhtml'));self.assertEqual(len(list(nav.iter(X+'li'))),1)
  with zipfile.ZipFile(io.BytesIO(epub(book(),str.upper,'fra_Latn'))) as z:                       # default: unchanged
   self.assertNotIn(b'polyglot-original',z.read('a.xhtml'))
 def test_html(self):
  out=transform(b'<html><body><p>Hallo</p></body></html>','html',str.upper,'fra_Latn',src='deu_Latn',bilingual=True)[0]
  self.assertLess(out.index(b'Hallo'),out.index(b'HALLO'))

class Literals(unittest.TestCase):
 def test_url_punctuation(self):
  for s,url in [('(siehe https://example.org/a).','https://example.org/a'),('unter https://x.org/?a=1, danach','https://x.org/?a=1'),
                ('https://de.wikipedia.org/wiki/Freiheit_(Philosophie).','https://de.wikipedia.org/wiki/Freiheit_(Philosophie)'),('„https://x.org/“','https://x.org/')]:
   self.assertEqual(PROTECTED.search(s).group(),url)
 def test_dehyphenate(self):
  self.assertEqual(dehyphenate('die Ver-\nbindung, Nord-\nSüd, Ein-\nund Ausgang, 1914-\n1918, eine Ent-\n  wicklung'),
                   'die Verbindung, Nord-\nSüd, Ein-\nund Ausgang, 1914-\n1918, eine Entwicklung')

class Confidence(unittest.TestCase):
 def test_scores_reported_and_cached(self):
  import tempfile,threading
  from pathlib import Path
  from types import SimpleNamespace
  from core import Engine,new_report
  from workshop import translate_document
  class Tok:
   eos_token='</s>'
   def encode(self,s):return s.split()
   def convert_ids_to_tokens(self,x):return x
   def convert_tokens_to_ids(self,x):return x
   def decode(self,x,**kw):return ' '.join(x)
  class Tr:
   def translate_batch(self,toks,**kw):
    assert kw['return_scores']
    return [SimpleNamespace(hypotheses=[[kw['target_prefix'][i][0]]+[w.upper() for w in t]+['</s>']],scores=[-0.1*len(t)]) for i,t in enumerate(toks)]
  with tempfile.TemporaryDirectory() as d:
   e=Engine.__new__(Engine);e.cache=Path(d)/'c.sqlite3';e.lock=threading.RLock();e.codes=['deu_Latn','fra_Latn'];e.tok=Tok();e.tr=Tr();e.glossary=[];e.fallback=None
   text='\n\n'.join(' '.join(['Wort']*(i%7+1)+['x'*(i+1)]) for i in range(40)).encode()
   for run in range(2):                                   # second run: from the cache, same report
    rep=new_report();rep['pairs']=[]
    translate_document(text,'.txt',e,'deu_Latn','fra_Latn',1,lambda a,b:None,report=rep)
    self.assertEqual(len(rep['confiance']),40)
    self.assertEqual([r['confiance'] for r in rep['relire']],[-0.8,-0.8])
    self.assertEqual(rep['pairs'][0][2],-0.2)

if __name__=='__main__':unittest.main()
