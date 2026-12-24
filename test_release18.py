"""Deterministic HTTP, time, interruption, QA, telemetry and private destination tests."""
import json, tempfile, time, sqlite3, threading, email.utils, copy, unittest
from unittest.mock import patch,Mock
from pathlib import Path
from contextlib import ExitStack
from test_quality import engine
from test_release17 import M,G,DE,FR,OPTIONS,response
from bench_services import Clock,compare
import workshop as w, core, updater as u

class Network(unittest.TestCase):
 def setUp(self):
  stack=ExitStack();self.addCleanup(stack.close)
  self.root=Path(stack.enter_context(tempfile.TemporaryDirectory()))
  self.e=engine(self.root);self.report=core.new_report();self.clock=Clock()
  self.c=w.Online({'azure':M,'groq':G},self.e,DE,FR,self.report,None,None)
  for k,fn in [('time',self.clock.now),('monotonic',self.clock.now),('sleep',self.clock.advance)]:
   stack.enter_context(patch.object(w.time,k,fn))
 def test_quota_classification(self):
  for status,code,kind in [(403,403001,'exhausted'),(403,403000,'auth'),(401,0,'auth'),(429,429002,'rate'),(429,429000,'rate'),(503,0,'server'),(408,0,'timeout')]:
   res=Mock(status=status)
   res.read.return_value=json.dumps({'error':{'code':code,'message':'never log this'}})
   res.getheader.return_value='24'
   e=w._failure('azure',res)
   self.assertEqual(e.kind,kind);self.assertEqual(e.wait,24)
   self.assertNotIn('never log this',str(e))
  res.getheader.return_value=email.utils.formatdate(self.clock.now()+34,usegmt=True)
  self.assertEqual(w._retry_after(res),34)
  res.getheader.side_effect=lambda n,*_:'2530' if n.startswith('x-ms') else ''
  self.assertEqual(w._retry_after(res),2.53)
 def test_temporary_limit_then_success(self):
  with patch('http.client.HTTPSConnection') as conn:
   bad=Mock(status=429);bad.read.return_value=b'{"error":{"code":429001}}';bad.getheader.return_value='24'
   good=Mock(status=200);good.read.return_value=b'[{"translations":[{"to":"fr","text":"Le petit chat."}]}]'
   good.getheader.return_value='14'
   conn.return_value.getresponse.side_effect=[bad,good]
   out=self.c.run('azure',['Die kleine Katze.'])
   self.assertEqual(out['Die kleine Katze.'],'Le petit chat.')
   self.assertAlmostEqual(self.clock.now()-1800000000,24,places=2)
   self.assertEqual(self.c.live['month'],14)
   self.assertEqual(self.c.stats['caractères mesurés Microsoft'],14)
   self.assertTrue(self.c.active('azure'));self.assertEqual(self.c.stats['attente ms Microsoft'],24000)
   self.assertIn('includeAlignment=true',conn.return_value.request.call_args.args[1])
 def test_no_retry_403001(self):
  with patch('workshop._online_post',side_effect=w.ServiceError('indisponible',0,403,403001,'exhausted')) as m:
   self.assertFalse(self.c.run('azure',['Ein Haus.']));self.assertEqual(m.call_count,1)
   self.assertFalse(self.c.active('azure'));self.assertEqual(self.c.live['month'],0)
 def test_network_and_503(self):
  with patch('workshop._online_post',side_effect=[w.ServiceError('délai',kind='timeout'),w.ServiceError('réseau',kind='network'),
       w.ServiceError('serveur',5,503,0,'server'),(['Un chat.'],0)]):
   self.assertTrue(self.c.run('azure',['Eine Katze.']))
   self.assertEqual(self.c.stats['nouvelles tentatives Microsoft'],3)
   self.assertEqual(self.c.stats['caractères incertains Microsoft'],3*len('Eine Katze.'))
   self.assertGreaterEqual(self.clock.now()-1800000000,8)
 def test_paid_concurrency(self):
  self.c.tier='S1';barrier=threading.Barrier(2)
  def post(p,settings,rows,*a):
   barrier.wait(timeout=4)
   return [r['source'].replace('Haus','Maison') for r in rows],0
  with patch('workshop._online_post',side_effect=post):
   values=['Haus '+str(i)+' '+('Berg und Tal. '*40) for i in range(120)]
   self.assertEqual(len(self.c.run('azure',values)),120)
   self.assertIsNone(self.c.live['remaining'])
 def test_rolling_window_across_jobs_and_local_limit(self):
  self.c.reserve('azure',33000)
  with patch('workshop._online_post',return_value=(['Un jardin.'],0)):
   c=w.Online({'azure':M},self.e,DE,FR,core.new_report(),None,None)
   c.reserve('azure',900)
   self.assertGreaterEqual(self.clock.now()-1800000000,60)
   with sqlite3.connect(c.cache) as db:db.execute('update assisted_meter set n=1999990')
   self.assertEqual(c.run('azure',['Garten.','Nicht mehr genug Platz.']),{'Garten.':'Un jardin.'})
   self.assertLessEqual(c.live['month'],2000000)
 def test_interrupt_respects_retry_after_across_restart(self):
  start=self.clock.now()
  self.c.stop=lambda:self.clock.now()-start>1
  with patch('workshop._online_post',side_effect=w.ServiceError('limite',36,429,429000,'rate')) as req:
   with self.assertRaises(core.Interrupted):self.c.run('azure',['Der Garten.'])
   self.assertEqual(req.call_count,1)
  c=w.Online({'azure':M},self.e,DE,FR,core.new_report(),None,None)
  with patch('workshop._online_post',return_value=(['Le jardin.'],0)):
   self.assertTrue(c.run('azure',['Der Garten.']))
   self.assertGreaterEqual(self.clock.now()-start,36)
 def test_resume_after_long_outage(self):
  def post(p,conf,rows,*_):return [r['source'].replace('Die','Les') for r in rows],0
  def local(items,*args,**kw):
   self.clock.advance(151)
   return [s.upper() for s in items]
  values=['Die Bäume '+str(i)+'.' for i in range(1200)]
  count=[0]
  def call(*args):
   count[0]+=1
   if count[0]==1:raise w.ServiceError('attendre',150,429,429000,'rate')
   return post(*args)
  with patch.object(self.e,'translate_many',local),patch('workshop._online_post',side_effect=call):
   self.c.services.pop('groq')
   out=self.c.translate(values,self.e,1,lambda *_:None,self.report)
   self.assertEqual(out[0],values[0].upper())
   self.assertEqual(out[-1],'Les Bäume 1199.')
 def test_large_and_429(self):
  out=compare(2483,True)
  self.assertLessEqual(out['peak_60s'],33333)
  self.assertEqual(out['accepted'],2483)
  self.assertLess(out['requests'],27)
 def test_review_coverage_counts_and_rejects(self):
  def post(p,conf,rows,*_):
   vals=[r['source'].replace('Das','Un') for r in rows]
   if p=='groq':
    vals[0]=vals[0].replace('Un','Le')
    vals[1]+=' 777'
   return vals,100
  texts=['Das Zimmer '+str(i)+'.' for i in range(1350)]
  with patch('workshop._online_post',side_effect=post):
   out=self.c.translate(texts,self.e,1,lambda *_:None,self.report)
   self.assertEqual(len(out),1350)
   self.assertGreater(self.c.stats['Relecture Groq'],48)
   self.assertEqual(self.c.stats['corrections Groq'],14)
   self.assertEqual(self.c.stats['passages écartés Groq'],14)
   self.assertTrue(all('777' not in s or '777' in a for a,s in zip(texts,out)))
   self.assertTrue(all(e['reason']=='nombres' for e in self.c.events if e['event']=='reject'))
 def test_malformed_and_size(self):
  with patch('workshop._online_post',side_effect=[w.ServiceError('size',kind='size'),(['La lune.'],1),(['Le ciel.'],1)]):
   self.assertEqual(len(self.c.run('groq',['Der Mond.','Der Himmel.'])),2)
  for v in ['','<b>Jour</b>', 'Le jour 4.', 'Der Tag.', 'Le\njour.','Le jour\x00']:
   self.assertFalse(w._check_online('Der Tag.',v,FR))
 def test_context_projection_cold_and_warm(self):
  src='He will book rooms.';b='Il réservera des chambres.'
  def post(p,s,rows,*_):
   ans=w.Answers([b if r['source']==src else 'livre' for r in rows])
   ans.projections=['8:11-3:11' if r['source']==src else '' for r in rows]
   return ans,0
  raw=b'<p>He will <i>book</i> rooms.</p>'
  with patch('workshop._online_post',side_effect=post) as m:
   for _ in range(2):
    rep=core.new_report()
    out,ext=w.translate_document(raw,'html',self.e,'eng_Latn',FR,1,lambda *_:None,services={'azure':M},report=rep)
    self.assertIn('<i>réservera</i>',out.decode())
    self.assertEqual(rep['stats']['style alignement'],1)
   self.assertEqual(m.call_count,1)
  self.assertIsNone(core.ALIGNMENTS.get())
 def test_ambiguous_offsets_and_french_punctuation(self):
  ctx=core.ALIGNMENTS.set({'A cat sat':('Le chat dort','2:4-3:6 6:8-3:6')})
  try:
   self.assertIsNone(core._project_style('A cat sat',2,'cat','Le chat dort'))
   self.assertIsNone(core._project_style('A cat sat',2,'cat','Le chien dort'))
  finally:core.ALIGNMENTS.reset(ctx)
  self.assertEqual(core._typographic_match("Vue d'ensemble ici","d’ensemble"),(4,14))

 def test_prefetch_and_avoid_duplicate_rejects(self):
  self.c.services.pop('groq')
  self.c.reserve('azure',33332)
  val=['Zimmer 25.', 'Falsch 123.', 'Besuch https://example.org/hier']
  with patch('workshop._online_post',return_value=(['Chambre 25.','Erreur 88.'],0)) as api:
   out=self.c.translate(val,self.e,1,lambda *a:None,self.report)
   self.assertEqual(len(out),3);self.assertEqual(out[0],'Chambre 25.')
   self.assertIn('123',out[1]);self.assertIn('https://example.org/hier',out[2])
   self.assertEqual(self.report['stats']['passages anticipés'],1)
   c=w.Online({'azure':M},self.e,DE,FR,core.new_report(),None,None)
   self.assertEqual(c.run('azure',val[:2]),{val[0]:out[0]})
   self.assertEqual(c.stats['rejets mémorisés Microsoft'],1)
   self.assertEqual(api.call_count,1)
 def test_azure_server_size_responses_and_cooldown(self):
  bad=Mock(status=400);bad.read.return_value=b'{"error":{"code":400072}}'
  bad.getheader.return_value=''
  self.assertEqual(w._failure('azure',bad).kind,'size')
  with patch('workshop._online_post',side_effect=[w.ServiceError('taille',0,400,400072,'size'),(['La lune.'],0),(['Les étoiles.'],0)]):
   self.assertEqual(len(self.c.run('azure',['Der Mond.','Die Sterne.'])),2)
   self.assertEqual(self.c.live['month'],len('Der Mond.Die Sterne.'))
 def test_retry_429_no_header(self):
  with patch('workshop._online_post',side_effect=[w.ServiceError('limite',0,429,429002,'rate'),(['Les étoiles.'],0)]):
   self.assertEqual(self.c.run('azure',['Die Sterne.']),{'Die Sterne.':'Les étoiles.'})
   self.assertGreaterEqual(self.clock.now()-1800000000,4)
   self.assertFalse(self.c.off)

class Reports(unittest.TestCase):
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.p=Path(tmp.name)
  self.t=u.Telemetry(self.p)
  self.j=dict(name='/Users/private/confidentiel.txt',options=dict(OPTIONS,key='secret'),services=['azure'])
  self.t.begin(self.j)
  self.rep=dict(_document={'characters':1700},stats={'cache':1,'secret':4,'phrases':'api-key'},
       issues=[dict(type='texte secret',source='prose privée',sortie='Private Book')],
       en_ligne=dict(alertes=['secret'],journal=[dict(service='azure',event='reject',reason='nombres',name='user',token='secret',chars=3)]))
 def save(self):
  self.t.save(self.j,'terminé',self.rep,u.RunTrace())
  return list(u.history(self.t.path))[0]
 def test_clean_and_disable(self):
  a=self.save();b=json.dumps(a,ensure_ascii=False)
  for raw in ('secret','private','Users','Private Book','api-key','confidentiel','prose privée'):self.assertNotIn(raw,b)
  self.assertEqual(a,u.clean_report(a));self.assertEqual(a['stats'],{'cache':1})
  self.t.disable(False);t=u.Telemetry(self.p)
  self.assertFalse(t.enabled)
  self.t.begin(self.j);self.t.save(self.j,'erreur',{})
  self.assertEqual(len(list(t.pending())),1)
  t.remove(a);self.assertFalse(list(t.pending()))
 def test_tampered(self):
  a=self.save();p=next(self.t.pending())
  a['text']='private';p.write_text(json.dumps(a))
  self.t.mode='gh';self.t.pin=42
  with patch('updater._github') as call:
   with self.assertRaises(ValueError):self.t.send(p)
   call.assert_not_called()
 def test_never_public_or_other_owner(self):
  for change in (dict(private=False),dict(visibility='public'),dict(id=13),dict(owner={'id':5})):
   with patch('updater._github',side_effect=[(200,dict(login='reader',id=2)),(200,dict(self.repo(),**change))]) as m:
    with self.assertRaises(u.SyncError):u._transfer('fake',42,self.save())
    self.assertEqual(m.call_count,2)
 def repo(self):return dict(private=True,visibility='private',full_name='reader/PolyGLT-Telemetry',owner=dict(id=2),id=42)
 def test_offline_restart_duplicate_and_remove(self):
  a=self.save();p=next(self.t.pending())
  self.t.mode='vault';self.t.pin=42
  base=[(200,dict(login='reader',id=2)),(200,self.repo())]
  with patch.object(u,'service_secret',return_value=dict(key='testing-token')):
   with patch('updater._github',side_effect=base+[(404,{}),OSError('lost')]) as m:
    with self.assertRaises(OSError):self.t.send(p)
    payload=m.call_args.args[3]['content']
   self.assertIn(p,list(self.t.pending()))
   with patch('updater._github',side_effect=base+[(200,dict(content=payload,type='file',sha='a'))]) as m:
    self.assertTrue(self.t.send(p));self.assertEqual(m.call_count,3)
   self.assertFalse(list(self.t.pending()))
   with patch('updater._github',side_effect=base+[(200,dict(content=payload,type='file',sha='a')),(200,{})]) as m:
    self.t.remove(a,True)
    self.assertEqual(m.call_args.args[1],'DELETE')
   self.assertFalse(p.exists())
 def test_large_report_without_inline_content(self):
  a=self.save();a['events']*=18000
  raw=json.dumps(a,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
  self.assertGreater(len(raw),1048576)
  oid=u.hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw,usedforsecurity=False).hexdigest()
  obj=dict(type='file',encoding='none',sha=oid,size=len(raw))
  with patch('updater._repo',return_value=('/repos/account/PolyGLT-Telemetry',42)),patch('updater._github',return_value=(200,obj)) as gh:
   u._transfer('fake',42,a)
   self.assertEqual(gh.call_count,1)
   obj['size']+=1
   with self.assertRaises(u.SyncError):u._transfer('fake',42,a)
 def test_no_redirect(self):
  with patch('http.client.HTTPSConnection') as h:
   response(h,b'private',307)
   self.assertEqual(u._github('fake_token_1234','GET','/user'),(307,{}))
   self.assertEqual(h.call_count,1)
   self.assertNotIn('fake_token_1234',str(h.return_value.request.call_args.args))
 def test_background_sync(self):
  a=self.save();event=threading.Event()
  with patch.object(u,'service_secret',return_value=dict(key='fake_token_1234')),patch('updater._repo',return_value=('/repos/account/PolyGLT-Telemetry',42)),patch('updater._transfer',side_effect=lambda *a:event.set()):
   self.t.connect('fake_token_1234')
   self.assertTrue(event.wait(3))
   for _ in range(100):
    if not list(self.t.pending()):break
    time.sleep(.01)
   self.assertFalse(list(self.t.pending()));self.t.disable()
   self.assertNotIn('fake_token_1234',self.t.cfg.read_text())
 def test_crash_and_multiple_statuses(self):
  (self.p/'jobs').mkdir()
  j=dict(self.j,id='abc',name='test.txt',status='en cours',created=time.time(),elapsed=3)
  p=self.p/'jobs/abc.json';p.write_text(json.dumps(j))
  q=w.Queue(self.p,lambda *_:engine(self.p))
  self.assertEqual(next(u.history(self.t.path))['status'],'interrompu')
  self.assertEqual(json.loads(p.read_bytes())['status'],'interrompu')
  for status in ('en pause','annulé','erreur','terminé'):
   self.t.begin(self.j);self.t.save(self.j,status,{},u.RunTrace())
  self.assertEqual(len(list(u.history(self.t.path))),5)
 def test_detect_regression(self):
  a=self.save();a['stats']={};a['metrics']['cpm']=500;a['version']='1.8.0'
  b=copy.deepcopy(a);b['version']='1.9.0';b['metrics']['cpm']=300
  results=u.analyse([a]*3+[b]*3)
  self.assertEqual(results['profils'][-1]['évolution %'],-40)
  self.assertTrue(results['rejets']);self.assertIn('ralentissement',str(results))

 def test_real_queue_pause_resume_cancel_failure(self):
  ready=threading.Event();release=threading.Event()
  def factory(*args):
   ready.set();release.wait(3)
   return engine(self.p)
  q=w.Queue(self.p,factory)
  def finish(jid,status):
   for i in range(500):
    if any(x['id']==jid and x['status']==status for x in q.list()):return
    time.sleep(.01)
   self.fail('unexpected queue state')
  a=q.add('hidden.txt',b'Mein Haus.',OPTIONS);self.assertTrue(ready.wait(3))
  b=q.add('private.txt',b'Mein Dorf.',OPTIONS);q.cancel(b)
  q.pause(a);release.set();finish(a,'en pause')
  q.resume(a);finish(a,'terminé')
  c=q.add('broken.pdf',b'not a PDF',OPTIONS);finish(c,'erreur')
  rows=list(u.history(self.t.path))
  self.assertEqual({x['status'] for x in rows},{'terminé','en pause','annulé','erreur'})
  self.assertEqual(len({x['id'] for x in rows}),4)
  self.assertNotIn('private',str(rows))
  self.assertNotIn('Mein',str(rows))
  self.assertTrue(any(x['flags']['resumed'] for x in rows))
 def test_unavailable_disk_does_not_break_translation(self):
  q=w.Queue(self.p,lambda *_:engine(self.p))
  with patch('updater._atomic',side_effect=OSError('full')):
   jid=q.add('book.txt',b'Mein Dorf.',OPTIONS)
   for i in range(200):
    if q.list()[0]['status']=='terminé':break
    time.sleep(.01)
   self.assertEqual(q.list()[0]['status'],'terminé')
   self.assertIn('disque',q.telemetry.message)
 def test_private_creation_and_vaults(self):
  with patch('updater._github',side_effect=[(200,dict(login='reader',id=2)),(404,{}),(201,self.repo())]) as gh:
   self.assertEqual(u._repo('fake',create=True)[1],42)
   self.assertIs(gh.call_args.args[-1]['private'],True)
  for osname,backend in [('darwin','_mac_secret'),('win32','_win_secret')]:
   with patch('sys.platform',osname),patch.object(u,backend) as api:
    api.return_value=b'{"key":"sample"}'
    u.service_secret('telemetry','save',{'key':'sample'})
    self.assertEqual(api.call_args.args[0],b'telemetry')
    self.assertEqual(u.service_secret('telemetry')['key'],'sample')

if __name__=='__main__':unittest.main()
