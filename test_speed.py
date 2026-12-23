"""Offline regression tests for useful calibration, whole-document reuse and fast imports."""
import io, json, os, tempfile, time, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
import fitz
import core, workshop
from test_quality import engine

PAIR=('deu_Latn','fra_Latn')
OPTS=dict(pair=list(PAIR),src=PAIR[0],dst=PAIR[1],kind='nllb',threads=2,beam=1)
BOOK=b'Das ist ein Test.\n\nNoch ein Absatz.'

class Profiles(unittest.TestCase):
 def test_layouts_share_real_work(self):
  with tempfile.TemporaryDirectory() as d:
   e=engine(d);changes=[]
   e.profile_path=Path(d)/'profile.json';e.threads=2;e.workers=1;e.runtime='test'
   def change(n):changes.append(n);e.workers=n
   e._layout=change
   texts=[f'Example number {i} with a reasonable length and enough different words to check the processing of a large document' for i in range(600)]
   inputs=texts+texts[:15]+[' ']
   log=[]
   self.assertEqual(e.translate_many(inputs,*PAIR,progress=lambda i,n:log.append(i)),[t.upper() for t in inputs])
   self.assertIn(2,changes);self.assertEqual(e.stats['model_segments'],600)
   self.assertEqual(e.stats['calibration_batches'],2)
   self.assertEqual(log[-1],len(inputs));self.assertEqual(log,sorted(log))
   self.assertEqual(len(json.loads(e.profile_path.read_text())),1)
   self.assertNotIn('Example',e.profile_path.read_text())
   changes.clear()
   e.profile_path.unlink()
   self.assertEqual(e.translate_many(inputs,*PAIR),[t.upper() for t in inputs])
   self.assertEqual(e.stats['inference_calls'],0)
   self.assertEqual(changes,[]);self.assertFalse(e.profile_path.exists())
 def test_small_input_does_not_calibrate(self):
  with tempfile.TemporaryDirectory() as d:
   e=engine(d);e.profile_path=Path(d)/'cpu.json';e.threads=4;e.workers=1;e.runtime='test'
   e.profile_path.write_text('broken')
   self.assertEqual(e.translate_many(['Text example'],*PAIR),['TEXT EXAMPLE'])
   self.assertEqual(e.stats['inference_calls'],1)
   self.assertEqual(e.profile_path.read_text(),'broken')
 def test_parallel_failure_uses_safe_layout(self):
  with tempfile.TemporaryDirectory() as d:
   e=engine(d);e.workers=2
   tr=e.tr.translate_batch
   def decode(batch,**kw):
    if e.workers==2:raise RuntimeError('worker error')
    return tr(batch,**kw)
   e.tr.translate_batch=decode;e._layout=lambda n:setattr(e,'workers',n)
   self.assertEqual(e.translate_many(['Text example'],*PAIR),['TEXT EXAMPLE'])
   self.assertTrue(e.stats['layout_fallback']);self.assertEqual(e.workers,1)
 def test_windows_topology(self):
  import ctypes
  from types import SimpleNamespace
  def query(relation,buffer,size):
   size._obj.value=48
   if buffer is None:return 0
   for pos in (4,20,36):ctypes.c_uint32.from_buffer(buffer,pos).value=16
   return 1
  kernel=SimpleNamespace(GetLogicalProcessorInformationEx=query)
  with patch.object(ctypes,'windll',SimpleNamespace(kernel32=kernel),create=True),patch('platform.system',return_value='Windows'):
   self.assertEqual(core.physical_cores(),3)
 def test_mac_and_linux(self):
  with patch('platform.system',return_value='Darwin'),patch('subprocess.check_output',return_value='2'):
   self.assertEqual(core.physical_cores(),2)
  with patch('platform.system',return_value='Linux'),patch.object(os,'sched_getaffinity',return_value={1,2,3},create=True),patch('pathlib.Path.read_text',side_effect=['1,2','1,2','3,4']):
   self.assertEqual(core.physical_cores(),2)

class Reuse(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
  self.root=Path(t.name);self.loads=0
  self.queue=workshop.Queue(self.root,self.load)
 def load(self,options,samples):
  self.loads+=1
  return engine(self.root)
 def submit(self,name='a.txt',data=BOOK,**opts):
  jid=self.queue.add(name,data,dict(OPTS,**opts))
  until=time.monotonic()+5
  while time.monotonic()<until:
   job=next(j for j in self.queue.list() if j['id']==jid)
   if job['status'] in ('terminé','erreur'):break
   time.sleep(.01)
  self.assertEqual(job['status'],'terminé',job['error'])
  return job
 def test_renamed_document_after_restart(self):
  first=self.submit()
  self.queue=workshop.Queue(self.root,self.load)
  second=self.submit(name='other.txt',threads=4,target='txt')
  self.assertEqual(self.loads,1)
  self.assertEqual(second['done'],second['total'])
  self.assertTrue(second['report']['performance']['document_reused'])
  self.assertEqual(second['report']['performance']['inference_calls'],0)
  self.assertNotEqual(first['result'],second['result'])
  self.assertEqual(Path(first['result']).read_bytes(),Path(second['result']).read_bytes())
  pairs=[(self.root/'jobs'/(j['id']+'.pairs.json')).read_bytes() for j in (first,second)]
  self.assertEqual(pairs[0],pairs[1])
 def test_corruption_and_user_edits_are_never_reused(self):
  a=self.submit();Path(a['result']).write_bytes(b'User edit')
  b=self.submit()
  (self.root/'jobs'/(b['id']+'.pairs.json')).write_bytes(b'[]')
  c=self.submit();self.assertEqual(self.loads,3)
  self.assertEqual(Path(a['result']).read_bytes(),b'User edit')
  self.assertEqual(Path(c['result']).read_bytes(),BOOK.upper())
 def test_glossary_quality_source_and_layout_are_distinct(self):
  self.submit();self.submit(data=b'Noch ein Buch.')
  self.submit(beam=2);self.submit(bilingual=True)
  self.submit(glossary=[{'source':'Test','cible':'','de':'','vers':''}])
  self.assertEqual(self.loads,5)
  a=workshop._document_key(self.root,b'x','.pdf',dict(OPTS,target='pdf'))
  b=workshop._document_key(self.root,b'x','.pdf',dict(OPTS,target='txt'))
  self.assertNotEqual(a,b)
  model=self.root/'model';model.mkdir();(model/'model.bin').write_bytes(b'v2')
  self.submit();self.assertEqual(self.loads,6)
 def test_reports_prevent_reuse(self):
  for rep in [{'issues':[{'type':'vide'}]},{'pdf':[{'status':'unread'}]},{'stats':{'non traduits':1}},{'stats':{'signalés':1}}]:
   self.assertFalse(workshop._reusable(rep))
 def test_only_native_outputs_can_feed_a_conversion(self):
  with patch('workshop.convert',side_effect=lambda data,ext,target:target.encode()+data) as convert,patch('workshop._converter_id',return_value='test'):
   a=self.submit()
   b=self.submit(target='pdf')
   self.submit(target='pdf')
   c=self.submit(target='epub')
   self.assertEqual(convert.call_count,2);self.assertEqual(self.loads,1)
   self.assertEqual(Path(c['result']).read_bytes(),b'epub'+Path(a['result']).read_bytes())
   self.queue.remove(a['id']);self.queue.remove(c['id'])
   self.submit(target='docx')
   self.assertEqual(self.loads,2)
   self.assertEqual(Path(b['result']).read_bytes(),b'pdf'+BOOK.upper())

class Import(unittest.TestCase):
 def test_office_collect_ignores_media(self):
  for ext,member in [('docx','word/document.xml'),('pptx','ppt/slides/slide4.xml'),('odt','content.xml')]:
   f=io.BytesIO()
   with zipfile.ZipFile(f,'w') as archive:
    archive.writestr(member,b'<test/>');archive.writestr('image.png',b'media')
   original=zipfile.ZipFile.read;reads=[]
   def read(z,entry):
    reads.append(entry.filename)
    return original(z,entry)
   with patch.object(zipfile.ZipFile,'read',read):
    workshop.transform(f.getvalue(),ext,str.upper,'fra_Latn',collect_only=True)
   self.assertEqual(reads,[member])
 def test_text_pdf_never_launches_ocr(self):
  with fitz.open() as doc:
   doc.new_page().insert_text((50,50),'Texte accessible')
   data=doc.tobytes()
  with patch('core.ocr_executable',return_value='ocr'),patch('subprocess.run',side_effect=AssertionError):
   pages,_=core.pdf_pages(data,True)
   self.assertIn('Texte accessible',pages[0][1])
 def test_names_and_compounds_count_once_per_segment(self):
  s=['Meet Anne-Marie and Anne in Paris.','Ask Anne-Marie and Anne in Paris.']
  rep=workshop.terminology(s,['Anne-Marie came.','Anne in Paris.'],'eng_Latn')
  rows={row['terme']:(row['segments'],row['respecté']) for row in rep}
  self.assertEqual(rows['Marie'],(2,1));self.assertEqual(rows['Anne'],(2,2))
  self.assertEqual(rows['Paris'],(2,1))

class Accelerators(unittest.TestCase):
 def test_layouts_respect_core_budget(self):
  for kind in ('opus','nllb'):
   for n in range(1,9):
    for workers in core._cpu_layouts(n,kind):
     self.assertEqual(n%workers,0)
     self.assertLessEqual(workers,4 if kind=='opus' else 2)
  self.assertEqual(core._cpu_layouts(8,'opus')[0],4)

 def test_gpu_process_and_crash_recovery(self):
  # Run the real IPC with a synthetic decoder. This does not require NVIDIA hardware.
  fake="""from types import SimpleNamespace
def get_supported_compute_types(device):return {'int8_float16'}
class Translator:
 def __init__(self,model,**kw):
  assert kw['device']=='cuda'
  assert kw['compute_type']=='int8_float16'
  if model=='broken':raise RuntimeError('no driver')
 def translate_batch(self,tokens,**kw):
  return [SimpleNamespace(hypotheses=[p+[w.upper() for w in t]+['</s>']],scores=[-.25]) for p,t in zip(kw['target_prefix'],tokens)]
"""
  for broken in (False,True):
   with self.subTest(broken=broken),tempfile.TemporaryDirectory() as d:
    (Path(d)/'ctranslate2.py').write_text(fake)
    e=engine(d);e.workers=1;e.threads=2;e.auto_device=True
    cpu=e.tr;e.model_dir='broken' if broken else 'supported'
    def cpu_layout(n):e.tr=cpu;e.workers=n
    e._layout=cpu_layout
    texts=[f'Word number {i} and a little more text for the model' for i in range(64)]
    path=d+os.pathsep+os.environ.get('PYTHONPATH','')
    try:
     with patch.dict(os.environ,{'PYTHONPATH':path}),patch('core._cuda_available',return_value=True):
      self.assertEqual(e.translate_many(texts,*PAIR),[x.upper() for x in texts])
     self.assertEqual(e.stats['device'],'cpu' if broken else 'cuda')
     self.assertEqual(bool(e.stats.get('device_fallback')),broken)
     self.assertEqual(len(cpu.calls),int(broken))
    finally:
     if isinstance(e.tr,core._CudaDecoder):e.tr.close()

 def test_warm_cache_never_starts_a_decoder(self):
  with tempfile.TemporaryDirectory() as d:
   e=engine(d);inputs=['This is a sentence.']
   outputs=e.translate_many(inputs,*PAIR)
   e.tr=None;e.auto_device=True
   with patch('core._cuda_available',side_effect=AssertionError):
    self.assertEqual(e.translate_many(inputs,*PAIR),outputs)
   self.assertIsNone(e.tr)

if __name__=='__main__':unittest.main()
