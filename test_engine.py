import tempfile, unittest, threading
from pathlib import Path
from types import SimpleNamespace
from core import Engine

class Tokenizer:
 eos_token="</s>"
 def encode(self,s):return list(s.strip())
 def convert_ids_to_tokens(self,x):return x
 def convert_tokens_to_ids(self,x):return x
 def decode(self,x,**kw):return ''.join(t for t in x if t!=self.eos_token)

class Translator:
 def __init__(self):self.calls=[]
 def translate_batch(self,tokens,**kw):
  self.calls.append(tokens)
  return [SimpleNamespace(hypotheses=[[kw['target_prefix'][i][0]]+list(''.join(t).upper())+['</s>']]) for i,t in enumerate(tokens)]

class Tests(unittest.TestCase):
 def test_batches_cache_order_and_long_segments(self):
  with tempfile.TemporaryDirectory() as d:
   e=Engine.__new__(Engine);e.cache=Path(d)/'cache.sqlite3';e.lock=threading.RLock();e.codes=['deu_Latn','fra_Latn'];e.tok=Tokenizer();e.tr=Translator()
   texts=['longer example','a','a','  ',' longer example ','word '*200]+['x'+str(i) for i in range(90)]
   events=[]
   self.assertEqual(e.translate_many(texts,*e.codes,2,lambda a,b:events.append((a,b))),[x.upper() for x in texts])
   self.assertEqual(events[-1],(len(texts),len(texts)))
   self.assertEqual(sum(t==['a'] for batch in e.tr.calls for t in batch),1)
   calls=len(e.tr.calls)
   self.assertEqual(e.translate_many(texts,*e.codes,2),[x.upper() for x in texts])
   self.assertEqual(len(e.tr.calls),calls)

 def test_specialized_routing_and_cache_isolation(self):
  from core import engine_choice,benchmark
  self.assertEqual(engine_choice('deu_Latn','fra_Latn','Rapide',True),'opus')
  self.assertEqual(engine_choice('deu_Latn','fra_Latn','Approfondi',True),'nllb')
  self.assertEqual(engine_choice('fra_Latn','deu_Latn','Rapide',True),'nllb')
  self.assertEqual(engine_choice('deu_Latn','fra_Latn','Rapide',False),'nllb')
  self.assertEqual(engine_choice('deu_Latn','fra_Latn','Rapide',True,'NLLB'),'nllb')
  class OpusTranslator:
   def translate_batch(self,tokens,**kw):
    assert 'target_prefix' not in kw
    return [SimpleNamespace(hypotheses=[list(''.join(t).lower())+['</s>']]) for t in tokens]
  with tempfile.TemporaryDirectory() as d:
   e=Engine.__new__(Engine);e.cache=Path(d)/'cache.sqlite3';e.lock=threading.RLock();e.codes=['deu_Latn','fra_Latn'];e.tok=Tokenizer();e.tr=Translator()
   self.assertEqual(e.translate_many(['HALLO'],*e.codes),['HALLO'])
   e.kind='opus';e.tr=OpusTranslator()
   self.assertEqual(e.translate_many(['HALLO'],*e.codes),['hallo'])
   with self.assertRaises(ValueError):e.translate_many(['bonjour'],*reversed(e.codes))
   original=e.cache
   elapsed,speed,out=benchmark(e,*e.codes,['HALLO','WELT'])
   self.assertEqual(out,['hallo','welt']);self.assertGreater(speed,0);self.assertEqual(e.cache,original)

 def test_opus_decoder_limit_and_recovery(self):
  class Limited:
   def translate_batch(self,tokens,**kw):
    assert kw['max_decoding_length']<=480
    assert kw['max_input_length']>=480
    assert kw['return_end_token']
    assert all(len(t)<=240 for t in tokens)
    return [SimpleNamespace(hypotheses=[list(''.join(t).lower())+(['</s>'] if len(t)<80 else [])]) for t in tokens]
  with tempfile.TemporaryDirectory() as d:
   e=Engine.__new__(Engine);e.cache=Path(d)/'cache.sqlite3';e.lock=threading.RLock();e.codes=['deu_Latn','fra_Latn'];e.tok=Tokenizer();e.tr=Limited();e.kind='opus'
   sample='HALLO WELT '*80
   self.assertEqual(e.translate_many([sample],*e.codes),[sample.lower()])

 def test_empty_output_continues_and_never_caches_untranslated_text(self):
  class Empty:
   def translate_batch(self,tokens,**kw):
    return [SimpleNamespace(hypotheses=[(['</s>'] if ''.join(t) in ('FAIL','42','RESCUE') else list(''.join(t).lower())+['</s>'])]) for t in tokens]
  with tempfile.TemporaryDirectory() as d:
   e=Engine.__new__(Engine);e.cache=Path(d)/'cache.sqlite3';e.lock=threading.RLock();e.codes=['deu_Latn','fra_Latn'];e.tok=Tokenizer();e.tr=Empty();e.kind='opus'
   e.fallback=lambda t,s,d:'sauvé' if t=='RESCUE' else ''
   progress=[]
   self.assertEqual(e.translate_many(['HALL','FAIL','42','RESCUE','WELT'],*e.codes,progress=lambda a,b:progress.append((a,b))),['hall','FAIL','42','sauvé','welt'])
   self.assertEqual(e.untranslated,['FAIL']);self.assertEqual(e.recovered,['RESCUE']);self.assertEqual(progress[-1],(5,5))
   e.fallback=lambda t,s,d:'corrigé'
   self.assertEqual(e.translate_many(['FAIL'],*e.codes),['corrigé'])
   self.assertEqual(e.untranslated,[])

 def test_protected_literals_and_safe_cleanup(self):
  with tempfile.TemporaryDirectory() as d:
   e=Engine.__new__(Engine);e.cache=Path(d)/'cache.sqlite3';e.lock=threading.RLock();e.codes=['deu_Latn','fra_Latn'];e.tok=Tokenizer();e.tr=Translator()
   source='Text AbC+DeF und ISO-9001 sowie test@example.org und https://example.org/a. Soft\u00adhyphen.'
   out=e.translate_many([source],*e.codes)[0]
   self.assertEqual(out,'TEXT AbC+DeF UND ISO-9001 SOWIE test@example.org UND https://example.org/a. SOFTHYPHEN.')
   self.assertTrue(all('AbC+DeF' not in ''.join(t) for batch in e.tr.calls for t in batch))

 def test_omission_recovery_splits_only_problematic_segments(self):
  class Short(Translator):
   def translate_batch(self,tokens,**kw):
    results=super().translate_batch(tokens,**kw)
    for i,t in enumerate(tokens):
     if len(t)>75:results[i].hypotheses=[['fra_Latn','x']]
    return results
  with tempfile.TemporaryDirectory() as d:
   e=Engine.__new__(Engine);e.cache=Path(d)/'cache.sqlite3';e.lock=threading.RLock();e.codes=['deu_Latn','fra_Latn'];e.tok=Tokenizer();e.tr=Short()
   source='a long sentence with many words repeated here. another long sentence with important information.'
   self.assertEqual(e.translate_many([source],*e.codes),[source.upper()])
   self.assertEqual(e.untranslated,[])

 def test_parallel_batch_budget_and_cache_stats(self):
  with tempfile.TemporaryDirectory() as d:
   e=Engine.__new__(Engine);e.cache=Path(d)/'cache.sqlite3';e.lock=threading.RLock();e.codes=['deu_Latn','fra_Latn'];e.tok=Tokenizer();e.tr=Translator();e.workers=2
   texts=['example '+str(i) for i in range(150)]
   self.assertEqual(e.translate_many(texts,*e.codes),[s.upper() for s in texts])
   self.assertEqual(e.stats['model_segments'],150)
   self.assertEqual(e.stats['inference_calls'],2)
   self.assertEqual(e.translate_many(texts,*e.codes),[s.upper() for s in texts])
   self.assertEqual(e.stats['cache_hits'],150)
   self.assertEqual(e.stats['inference_calls'],0)

 def test_document_sample_covers_whole_document(self):
  from workshop import benchmark_sample
  data='\n'.join('Paragraph number '+str(i) for i in range(200)).encode()
  sample=benchmark_sample(data,'.txt',48)
  self.assertEqual(len(sample),48)
  self.assertEqual(sample[0],'Paragraph number 0')
  self.assertEqual(sample[-1],'Paragraph number 199')

 def test_automatic_profile_persistence_and_quality(self):
  from core import automatic_profile
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'profile.json';calls=[]
   def measure(parallel,samples):
    calls.append(parallel)
    return (1,1) if parallel else (2,0)
   self.assertFalse(automatic_profile(path,'test',['sample']*24,measure,2))
   self.assertEqual(calls,[False,True])
   self.assertFalse(automatic_profile(path,'test',lambda: self.fail('unexpected extraction'),measure,2))
   self.assertEqual(calls,[False,True])
   self.assertTrue(automatic_profile(path,'small',['sample'],measure,2))
   self.assertFalse(automatic_profile(path,'single',['sample']*24,measure,1))

class VocabularyMap(unittest.TestCase):
 def engine(self,d,fail):
  class T(Translator):
   def translate_batch(self,tokens,**kw):
    self.vm.append(kw.get('use_vmap'))
    if kw.get('use_vmap') and fail:raise IndexError('vector::_M_range_check')
    return Translator.translate_batch(self,tokens,**kw)
  e=Engine.__new__(Engine);e.cache=Path(d)/'cache.sqlite3';e.lock=threading.RLock();e.codes=['deu_Latn','fra_Latn','arb_Arab','rus_Cyrl'];e.tok=Tokenizer();e.tr=T();e.tr.vm=[];e.vmap=True
  return e
 def test_latin_pairs_only_and_fallback(self):
  with tempfile.TemporaryDirectory() as d:
   e=self.engine(d,False)
   self.assertEqual(e.translate_many(['Hallo Welt.'],'deu_Latn','fra_Latn',1),['HALLO WELT.']);self.assertEqual(e.tr.vm,[True])
   e.translate_many(['Hallo.'],'arb_Arab','fra_Latn',1);e.translate_many(['Hallo zusammen.'],'deu_Latn','rus_Cyrl',1)
   self.assertEqual(e.tr.vm,[True,False,False])
   e=self.engine(d,True)                       # CTranslate2 failure with the map: same text, full vocabulary
   self.assertEqual(e.translate_many(['Guten Tag.','Gute Nacht.'],'deu_Latn','fra_Latn',1),['GUTEN TAG.','GUTE NACHT.'])
   self.assertEqual(e.tr.vm,[True,False]);self.assertEqual(e.stats['vmap_off'],1)

class Chunks(unittest.TestCase):
 def test_every_chunk_size_returns_every_text(self):
  import core
  old=core.CHUNK
  try:
   for size in (7,256,1024):
    core.CHUNK=size
    with tempfile.TemporaryDirectory() as d:
     e=Engine.__new__(Engine);e.cache=Path(d)/'c.sqlite3';e.lock=threading.RLock();e.codes=['deu_Latn','fra_Latn'];e.tok=Tokenizer();e.tr=Translator()
     texts=[f'Satz {i%300} hier. Noch einer {i%7}.' for i in range(1500)]
     self.assertEqual(e.translate_many(texts,'deu_Latn','fra_Latn',1),[t.upper() for t in texts],size)
  finally:core.CHUNK=old

if __name__=='__main__':unittest.main()
