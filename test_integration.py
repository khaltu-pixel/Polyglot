"""Integration tests with the REAL models (skipped when model/ is not installed). Run: python -m unittest test_integration"""
import tempfile, unittest, re
from pathlib import Path
from core import Engine, new_report, specialist_ready, OPUS_PAIR
ROOT=Path(__file__).resolve().parent
LONG=('Die Formel, die in diesem Kapitel beschrieben wird, verbindet die Konzentration auf das Element mit der Atmung, '
      'der Vorstellung des Lichtes, der Wärme und der Bewegung, und sie wird so lange wiederholt, bis der Schüler ')*12+'sie beherrscht.'
TEXT='„Der Mensch kann allerdings thun, was er will“ – sagt Robert Hamerling (S. 213). Ohne Motiv ist der Wille leer.'

class Real(unittest.TestCase):
 def run_engine(self,kind):
  path=ROOT/'model' if kind=='nllb' else ROOT/'model/opus-de-fr'
  if not (path/'model.bin').is_file() or (kind=='opus' and not specialist_ready(ROOT,OPUS_PAIR)):self.skipTest('modèle absent')
  with tempfile.TemporaryDirectory() as d:
   e=Engine(path,Path(d)/'c.sqlite3',kind,2);rep=new_report()
   out=e.translate_many([TEXT,LONG,'“','III.'],'deu_Latn','fra_Latn',1,report=rep)
  return out,rep
 def check(self,kind):
  (text,long,quote,roman),rep=self.run_engine(kind)
  self.assertIn('213',text);self.assertIn('Hamerling',text)
  self.assertNotIn('□',text);self.assertIn('«',text)
  self.assertEqual((quote,roman),('“','III.'))                        # never sent to the model
  self.assertGreater(len(long),0.6*len(LONG))                          # >512-position input: no loss
  self.assertLess(len(long),2.0*len(LONG))
  self.assertEqual([i for i in rep['issues'] if i['type'] in ('non traduit','tronqué','répétition')],[])
 def test_opus(self):self.check('opus')
 def test_nllb(self):self.check('nllb')

if __name__=='__main__':unittest.main()
