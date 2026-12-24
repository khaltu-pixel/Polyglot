"""Automatic routing, credential isolation and failover. Uses only synthetic books and provider doubles."""
import io,json,sqlite3,tempfile,time,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
import fitz
import core,workshop as w,updater
from test_quality import engine
from test_bilingual import book

DE,FR=core.OPUS_PAIR
G={'key':'fake-groq-key'}
M={'key':'fake-azure-key','region':'westeurope'}
OPTIONS=dict(kind='nllb',src=DE,dst=FR,beam=1)
def answer(items,reason='stop'):
 return json.dumps(dict(choices=[dict(message=dict(content=json.dumps(dict(items=items))),finish_reason=reason)],usage={'total_tokens':125})).encode()
def response(http,raw=None,status=200):
 res=http.return_value.getresponse.return_value
 res.status=status;res.read.return_value=raw;res.getheader.return_value=''
 return res

class Providers(unittest.TestCase):
 def setUp(self):
  p=patch('http.client.HTTPSConnection');self.https=p.start();self.addCleanup(p.stop)
 def test_groq_contract(self):
  response(self.https,answer([dict(id=2,text='la mer'),dict(id=1,text='la lune')]))
  out,n=w._online_post('groq',G,[dict(id=1,source='der Mond'),dict(id=2,source='das Meer')],DE,FR)
  self.assertEqual((out,n),(['la lune','la mer'],125))
  self.https.assert_called_once_with('api.groq.com',timeout=40)
  req=self.https.return_value.request.call_args
  self.assertEqual(req.args,('POST','/openai/v1/chat/completions'))
  self.assertEqual(req.kwargs['headers']['Authorization'],'Bearer '+G['key'])
  body=json.loads(req.kwargs['body'])
  self.assertTrue(body['response_format']['json_schema']['strict']);self.assertNotIn(G['key'],str(body))
  self.assertEqual(json.loads(body['messages'][1]['content'])['target'],FR)
 def test_azure_contract(self):
  raw=json.dumps([dict(translations=[dict(text='La maison est bleue.',to='fr')])]).encode()
  response(self.https,raw)
  self.assertEqual(w.check_service('azure',M),'')
  self.https.assert_called_once_with('api.cognitive.microsofttranslator.com',timeout=20)
  req=self.https.return_value.request.call_args
  self.assertIn('from=en&to=fr',req.args[1])
  self.assertEqual(req.kwargs['headers']['Ocp-Apim-Subscription-Region'],'westeurope')
  self.assertEqual(json.loads(req.kwargs['body']),[dict(Text='The house is blue.')])
  self.assertEqual(w.check_service('azure',dict(M,region='global')),'')
  self.assertNotIn('Ocp-Apim-Subscription-Region',self.https.return_value.request.call_args.kwargs['headers'])
 def test_test_phrase_and_no_redirects(self):
  response(self.https,answer([dict(id=1,text='La maison est bleue.')]))
  self.assertEqual(w.check_service('groq',G),'')
  self.assertIn('The house is blue.',str(self.https.return_value.request.call_args))
  self.https.reset_mock();response(self.https,b'',307)
  self.assertTrue(w.check_service('groq',G));self.assertEqual(self.https.call_count,1)
  self.https.reset_mock()
  self.assertTrue(w.check_service('azure',dict(M,region='https://invalid.example')))
  self.assertTrue(w.check_service('groq',dict(key='invalid\nkey')))
  self.https.assert_not_called()
 def test_bad_output(self):
  for raw in [b'not-json',answer([dict(id=1,text='a')]*2),answer([dict(id=3,text='a'),dict(id=4,text='b')]),answer([],reason='length')]:
   response(self.https,raw)
   with self.assertRaises(w.ServiceError):
    w._online_post('groq',G,[dict(id=1,source='Hallo'),dict(id=2,source='Tag')],DE,FR)
 def test_limits_and_errors(self):
  for status in (401,403,429,500,503):
   res=response(self.https,b'private',status);res.getheader.return_value='10'
   err=w.check_service('groq',G)
   self.assertTrue(err);self.assertNotIn(G['key'],err);self.assertNotIn('private',err)
  self.https.return_value.request.side_effect=TimeoutError(G['key'])
  self.assertNotIn(G['key'],w.check_service('groq',G))

class Routing(unittest.TestCase):
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
  self.root=Path(tmp.name);self.e=engine(tmp.name)
  self.e.glossary=[]
  p=patch('workshop._online_post');self.post=p.start();self.addCleanup(p.stop)
 def translate(self,raw,services=None,ext='txt',**kw):
  self.report=core.new_report();self.report['pairs']=[]
  return w.translate_document(raw,ext,self.e,DE,FR,1,lambda *a:None,report=self.report,
                              target=ext,services=services,**kw)[0]
 def test_local_is_default(self):
  self.assertEqual(self.translate(b'Das Haus.'),b'DAS HAUS.');self.post.assert_not_called()
 def test_cache_isolation(self):
  self.post.return_value=(['La maison.'],130)
  for _ in range(2):self.assertEqual(self.translate(b'Das Haus.',{'groq':G}),b'La maison.')
  self.assertEqual(self.report['stats']['cache Groq'],1);self.assertEqual(self.post.call_count,1)
  self.assertEqual(self.translate(b'Das Haus.'),b'DAS HAUS.')
  self.post.return_value=(['Une maison.'],0)
  self.assertEqual(self.translate(b'Das Haus.',{'azure':M}),b'Une maison.')
  self.assertEqual(self.post.call_count,2);self.assertEqual(self.e.stats['inference_calls'],0)
 def test_time_literal(self):
  self.e.codes=['eng_Latn',FR]
  out=self.e.translate_many(['The party starts at 12 minutes past seven.'],'eng_Latn',FR)
  self.assertIn('7 h 12',out[0])
  self.assertFalse(w._check_online('It is 1 minute past three.','Il est 1h60.',FR))
  self.assertTrue(w._check_online('It is 1 minute past three.','Il est 3 h 01.',FR))
 def test_partial_refusal(self):
  self.post.return_value=(['La bonne phrase.','Une perte 33.','<b>texte</b>',''],111)
  raw=b'Der gute Satz.\n\nZimmer 32.\n\nAndere Worte.\n\nIm Park.'
  result=self.translate(raw,{'groq':G}).decode()
  self.assertEqual(result,'La bonne phrase.\n\nZIMMER 32.\n\nANDERE WORTE.\n\nIM PARK.')
  self.assertEqual(self.report['stats']['passages écartés Groq'],3)
 def test_azure_then_groq(self):
  self.post.side_effect=[(['La voiture.'],0),(['Une voiture.'],99)]
  out=self.translate(b'Das Auto.',{'groq':G,'azure':M})
  self.assertEqual(out,b'Une voiture.')
  self.assertEqual([x.args[0] for x in self.post.call_args_list],['azure','groq'])
  self.assertEqual(self.post.call_args.args[2][0]['draft'],'La voiture.')
  self.assertEqual(self.report['stats']['corrections Groq'],1)
 def test_large_document_is_selective(self):
  def verify(p,settings,rows,*_):
   self.assertEqual(p,'groq');self.assertTrue(all('draft' in x for x in rows))
   return [x['draft'] for x in rows],100
  self.post.side_effect=verify
  lines=['Ein kleiner Garten im Dorf Nummer %d.'%i for i in range(230)]
  out=self.translate(('\n\n'.join(lines)).encode(),{'groq':G})
  self.assertEqual(out,('\n\n'.join(lines)).upper().encode())
  self.assertGreater(self.post.call_count,0);self.assertLessEqual(self.post.call_count,3)
  self.assertLessEqual(self.report['stats']['Relecture Groq'],48)
 def test_glossary_and_protected_content_stay_local(self):
  self.e.glossary=[{'source':'Apfel','cible':'pomme'}]
  self.post.return_value=(['Un jardin.'],50)
  raw=b'Der Apfel.\n\nEin Garten.\n\nWeb https://example.org/a'
  result=self.translate(raw,{'groq':G})
  self.assertIn(b'Un jardin.',result)
  self.assertEqual(self.post.call_args.args[2],[{'id':1,'source':'Ein Garten.'}])
 def test_long_blocks(self):
  raw=('Das ist ein langer Satz. '*330).strip().encode()
  self.post.side_effect=w.ServiceError('quota atteint')
  result=self.translate(raw,{'groq':G})
  self.assertEqual(result,raw.upper());self.assertEqual(self.post.call_count,1)
  self.assertIn('quota',str(self.report['en_ligne']))
 def test_automatic_retry_then_local(self):
  self.post.side_effect=[w.ServiceError('quota atteint',.01),w.ServiceError('connexion indisponible')]
  self.assertEqual(self.translate(b'Eine Frage.',{'groq':G}),b'EINE FRAGE.')
  self.assertEqual(self.post.call_count,2)
  self.assertIn('connexion',str(self.report['en_ligne']))
 def test_resume_from_completed_remote_batch(self):
  def mock(p,s,rows,*_):return [r['source'].replace('Zimmer','Chambre') for r in rows],80
  self.post.side_effect=mock
  data='\n\n'.join('Zimmer '+str(i) for i in range(24)).encode()
  with self.assertRaises(core.Interrupted):self.translate(data,{'groq':G},stop=lambda:self.post.call_count==1)
  self.assertEqual(self.translate(data,{'groq':G}),data.replace(b'Zimmer',b'Chambre'))
  self.assertEqual(self.post.call_count,2);self.assertEqual(self.report['stats']['cache Groq'],16)
 def test_local_limit(self):
  c=w.Online({'azure':M},self.e,DE,FR,core.new_report(),None,None)
  c.reserve('azure',1)
  with sqlite3.connect(c.cache) as db:db.execute('update assisted_meter set n=2000000')
  self.assertEqual(self.translate(b'Das Brot.',{'azure':M}),b'DAS BROT.')
  self.assertIn('plafond',str(self.report['en_ligne']));self.post.assert_not_called()
 def test_all_formats(self):
  samples={'txt':b'Kapitel','md':b'# Kapitel','srt':b'1\n00:00:00,000 --> 00:00:01,000\nKapitel\n','epub':book()}
  for ext in ['html','htm','xhtml']:samples[ext]=b'<html><body><p>Kapitel</p></body></html>'
  for ext,path,ns,tag in [('docx','word/document.xml',w.W,'t'),('pptx','ppt/slides/slide1.xml',w.A,'t'),('odt','content.xml',w.T,'p')]:
   b=io.BytesIO()
   with zipfile.ZipFile(b,'w') as z:
    z.writestr(path,f'<a:{tag} xmlns:a="{ns}">Kapitel</a:{tag}>');z.writestr('art.png',b'resource')
   samples[ext]=b.getvalue()
  with fitz.open() as doc:
   doc.new_page().insert_text((60,70),'Kapitel');samples['pdf']=doc.tobytes()
  self.assertEqual(set(samples),set(w.FORMATS))
  def reply(p,s,rows,*_):return ['Chapitre' if r['source']=='Kapitel' else 'Bonjour tout le monde.' for r in rows],10
  self.post.side_effect=reply
  for provider,cfg in [('groq',G),('azure',M)]:
   for ext,data in samples.items():
    with self.subTest(ext=ext,provider=provider):
     out=self.translate(data,{provider:cfg},ext)
     if ext in ('epub','docx','pptx','odt'):
      with zipfile.ZipFile(io.BytesIO(out)) as z:
       if ext!='epub':self.assertEqual(z.read('art.png'),b'resource')
       out=b''.join(z.read(f) for f in z.namelist())
     elif ext=='pdf':
      with fitz.open(stream=out,filetype='pdf') as doc:out=doc[0].get_text().encode()
     self.assertIn(b'Chapitre',out)
 def test_queue_and_secrets(self):
  self.post.return_value=(['Le village.'],87)
  q=w.Queue(self.root,lambda *a:self.e)
  jid=q.add('private-name.txt',b'Das Dorf.',OPTIONS,services={'groq':G})
  for _ in range(400):
   j=q.list()[0]
   if j['status'] in ['terminé','erreur']:break
   time.sleep(.01)
  self.assertEqual(j['status'],'terminé',j['error']);self.assertNotIn(jid,q.services)
  self.assertEqual(Path(j['result']).read_text(),'Le village.')
  self.assertNotIn('private-name',repr(self.post.call_args))
  self.assertEqual(j['report']['stats']['jetons Groq'],87)
  for f in self.root.rglob('*'):
   if f.is_file():self.assertNotIn(G['key'].encode(),f.read_bytes())

class Migration(unittest.TestCase):
 def test_shortcut(self):
  with tempfile.TemporaryDirectory() as d,patch('sys.platform','darwin'),patch('pathlib.Path.home',return_value=Path(d)):
   desktop=Path(d)/'Desktop';desktop.mkdir()
   old=desktop/'POLYGLOT.command';new=desktop/'PolyGLT.command'
   old.write_text('other');updater.migrate_shortcut(d);self.assertTrue(old.exists())
   old.write_text('#!/bin/bash\nexec '+d+'/launch_mac.command\n')
   updater.migrate_shortcut(d);self.assertTrue(new.is_file());self.assertFalse(old.exists())
   old.write_text('other');updater.migrate_shortcut(d);self.assertEqual(old.read_text(),'other')
 def test_vault_routing(self):
  for osname,backend in [('darwin','_mac_secret'),('win32','_win_secret')]:
   with patch('sys.platform',osname),patch.object(updater,backend) as api:
    api.return_value=json.dumps(G).encode()
    self.assertEqual(updater.service_secret('groq'),G)
    updater.service_secret('groq','save',G)
    self.assertEqual(json.loads(api.call_args.args[2]),G)
    updater.service_secret('groq','forget')
    self.assertEqual(api.call_args.args[1],'forget')

if __name__=='__main__':unittest.main()
