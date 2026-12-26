"""Regression cases for selective decoding and document context. No network."""
import json,sqlite3,tempfile,unittest
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
import core, workshop as w, updater
from test_quality import engine
from test_release17 import M,G,FR,DE

EN='eng_Latn'

class Local(unittest.TestCase):
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.p=Path(tmp.name)
  self.report=core.new_report()
 def test_repeated_clause_keeps_coda_and_count(self):
  from test_integration import LONG
  parts=core._repeated_clauses(LONG)
  self.assertEqual(len(parts),12)
  self.assertEqual(' '.join(parts),LONG)
  for other in (LONG+' https://example.org',' '.join('Further text, '+str(i) for i in range(50))):
   self.assertEqual(core._repeated_clauses(other),[other])
  e=engine(self.p)
  self.assertEqual(e.translate_many([LONG],DE,FR,report=self.report),[LONG.upper()])
  self.assertEqual(self.report['stats']['motifs conservés'],11)
 def test_short_negation(self):
  def decode(rows,**options):
   answer='Ne viens pas.' if options['beam_size']==3 else 'Viens.'
   return [SimpleNamespace(hypotheses=[[FR]+answer.split()+['</s>']],scores=[-.23])]
  e=engine(self.p,SimpleNamespace(translate_batch=decode))
  self.assertEqual(e.translate_many(['Komm nicht.'],DE,FR,report=self.report),['Ne viens pas.'])
 def test_prose_second_read_and_cache(self):
  text='Die Kinder dürfen im Winter nicht auf den See gehen.'
  def decode(rows,**options):
   strong=options['beam_size']==2
   first='Les enfants peuvent aller sur le lac en hiver.'
   second='Les enfants ne peuvent pas aller sur le lac en hiver.'
   seq=[FR]+(second if strong else first).split()+['</s>']
   return [SimpleNamespace(hypotheses=[seq],scores=[-.27 if strong else -.28])]
  e=engine(self.p,SimpleNamespace(translate_batch=decode))
  expected=['Les enfants ne peuvent pas aller sur le lac en hiver.']
  for _ in range(2):self.assertEqual(e.translate_many([text],DE,FR,report=self.report),expected)
  self.assertEqual(self.report['stats']['phrases révisées'],1)
  self.assertEqual(e.stats['inference_calls'],0)
 def test_choose_alternative_before_retry(self):
  def decode(tokens,**opts):
   self.assertEqual(opts['num_hypotheses'],2)
   return [SimpleNamespace(hypotheses=[[FR,'Page','50','</s>'],[FR,'Page','59','</s>']],scores=[-.3,-.31])]
  e=engine(self.p,SimpleNamespace(translate_batch=decode))
  self.assertEqual(e.translate_many(['Seite 59'],DE,FR,2,report=self.report),['Page 59'])
  self.assertEqual(e.stats['inference_calls'],1)
  self.assertEqual(self.report['stats']['alternatives retenues'],1)
 def test_cache_migrates_risky_only(self):
  e=engine(self.p);text=['Flasche','Himmel']
  old=e.translate_many(text,DE,FR)
  with sqlite3.connect(e.cache) as db:
   db.execute('delete from checked19')
   db.execute("update translations set v='FLASCHE 777' where v='FLASCHE'")
  self.assertEqual(e.translate_many(text,DE,FR,report=self.report),old)
  self.assertEqual(self.report['stats']['anciennes alertes réexaminées'],1)
  self.assertEqual(e.stats['cache_hits'],1)
  e.translate_many(text,DE,FR)
  self.assertEqual(e.stats['cache_hits'],2)
 def test_guard_does_not_exchange_integrity_for_score(self):
  for a,b,v in [
   ('Never lock the door.','Ne ferme jamais la porte.','Ferme la porte.'),
   ('Please contact UNESCO.','Contactez UNESCO.','Contactez la direction.'),
   ('Read page 12.','Lisez la page 12.','Lisez la page 13.'),
   ('The temperature is -18 degrees.','La température est de -18 degrés.','La température est de 18 degrés.')]:
   self.assertFalse(core._better_translation(a,b,v,EN,FR,.5))
   self.assertFalse(w._valid_revision(a,b,v,None,EN,FR))
 def test_value_representations(self):
  self.assertTrue(w._validate('There are nineteen officers.','Il y a 19 agents.',FR,src=EN)[0])
  self.assertTrue(w._validate('Es waren acht Gäste.','Il y avait 8 invités.',FR,src=DE)[0])
  for a,b in [('There are nineteen officers.','Il y a 9 agents.'),
      ('There are twenty five officers.','Il y a 5 agents.'),
      ('There are twenty-five officers.','Il y a 5 agents.'),
      ('Read file 005.','Lisez le fichier 5.'),('No more than five hundred.','Pas plus de 5.'),
      ('Twelve books','12 livres et 12 notes'),('Page 18','Page dix-huit')]:
   self.assertEqual(w._validate(a,b,FR,src=EN)[1],'nombres')
 def test_signed_and_ranges(self):
  self.assertEqual(w._validate('It is -5 degrees.','Il fait 5 degrés.',FR,src=EN)[1],'signe')
  self.assertFalse(core._negative_changed('Pages 10 - 18','Pages 10–18'))
  self.assertFalse(core._negative_changed('Outside -5','Dehors −5'))
 def test_linguistic_variants(self):
  self.assertFalse(core.lost_negation('Das konnte nicht stimmen.','Cela ne pouvait être vrai.',DE,FR))
  self.assertFalse(core.lost_negation('Not only a gift.','Bien plus qu’un cadeau.',EN,FR))
  self.assertFalse(core.lost_negation('Un pas dans le jardin.','A step in the garden.',FR,EN))
  self.assertTrue(core.lost_negation('Nunca vino.','Il est venu.', 'spa_Latn',FR))
  self.assertFalse(core.lost_negation('He cannot come.','Il lui est impossible de venir.',EN,FR))

class Context(unittest.TestCase):
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.p=Path(tmp.name)
  self.texts=['The lighthouse '+v+'.' for v in ('benefits us','flashes','stops','falls','survives')]
  self.drafts=['Le phare nous aide.','Le phare clignote.','Le phare cesse.','Le phare tombe.','La torche survit.']
  self.rep=core.new_report()
  self.rep['confiance']={self.texts[-1]:-.7}
 def test_keep_review_capacity(self):
  xs=[f'The garden number {i} was still covered in snow when she walked along the narrow path towards the house at the top of the hill.' for i in range(48)]
  table={s:f'Le jardin numéro {i} était encore sous la neige quand elle a pris le sentier qui mène à la maison en haut de la colline.' for i,s in enumerate(xs)}
  c=w.Online({'groq':G},engine(self.p),EN,FR,self.rep,None,None)
  c.context={s:{'check':['négation'],'before':'context '*10,'after':'other '*14} for s in xs}
  def reply(p,cfg,rows,*args):
   self.assertLessEqual(sum(len(r['source'])+len(r['draft'])+(len(json.dumps(r['context'],ensure_ascii=False)) if r.get('context') else 0) for r in rows),4650)
   self.assertTrue(all('check' in r.get('context',{}) for r in rows))
   return [r['draft'] for r in rows],10
  with patch('workshop._online_post',side_effect=reply) as m:
   self.assertEqual(c.run('groq',xs,table),table)
   self.assertEqual(m.call_count,3)
 def test_book_memory(self):
  notes,risks=w._review_context(self.texts,self.texts,dict(zip(self.texts,self.drafts)),self.rep,EN,FR)
  self.assertEqual(risks,{self.texts[-1]:['terminologie']})
  self.assertEqual(notes[self.texts[-1]]['usage'],[('lighthouse','phare')])
  self.assertEqual(notes[self.texts[-1]]['before'],self.texts[-2])
  self.assertEqual(w._book_memory(self.texts[:3],dict(zip(self.texts,self.drafts))),({},{}))
 def test_ambiguity_abstains(self):
  table={s:'Phare marin '+str(i) for i,s in enumerate(self.texts)}
  self.assertEqual(w._book_memory(self.texts,table),({},{}))
 def test_local_recheck_restricts_edits(self):
  for replacement,ok in [('La phare survit.',False),('Le phare marche.',False),('Le phare survit.',True),('Le phare survit 11.',False)]:
   table=dict(zip(self.texts,self.drafts));table[self.texts[-1]]='Le signal survit.'
   def check(lines,src,dst,beam,report,stop):
    self.assertEqual(beam,2);report['confiance']={lines[0]:-.24}
    return [replacement]
   model=SimpleNamespace(translate_many=check,stats={})
   report=core.new_report();report['confiance']={self.texts[-1]:-.7}
   w._audit_book(self.texts,table,report,EN,FR,[],model)
   self.assertEqual(table[self.texts[-1]],replacement if ok else 'Le signal survit.')
   self.assertEqual(report['stats']['termes harmonisés'],int(ok))
 def test_context_never_crosses_protected_passage(self):
  xs=['It was cold.','Contact me at private@example.org.','Please help.','Do it now.']
  hints,_=w._review_context(xs,[xs[0],xs[2],xs[3]],{x:x.upper() for x in xs},{},EN,FR)
  self.assertNotIn('private',str(hints))
  self.assertNotIn('before',hints[xs[2]])
  self.assertNotIn('after',hints.get(xs[0],{}))
 def test_cache_separates_context_and_reuses_primary(self):
  e=engine(self.p);e.codes=[EN,FR]
  seen=[]
  def reply(p,settings,rows,*args):
   seen.append((p,rows))
   if p=='azure':return ['Il attend.' if r['source']=='He waits.' else 'Une histoire.' for r in rows],0
   return [r['draft'] for r in rows],7
  with patch('workshop._online_post',side_effect=reply):
   for first in ['A story.','Another story.','Another story.']:
    w.translate_document((first+'\n\nHe waits.').encode(),'txt',e,EN,FR,1,lambda *_:None,services={'groq':G,'azure':M})
  prim=[r['source'] for p,rows in seen if p=='azure' for r in rows]
  contexts=[r['context']['before'] for p,rows in seen if p=='groq' for r in rows if r['source']=='He waits.']
  self.assertEqual(prim.count('He waits.'),1)
  self.assertEqual(contexts,['A story.','Another story.'])
 def test_telemetry_filters_context(self):
  t=updater.Telemetry(self.p)
  j={'name':'x.txt','options':{'src':EN,'dst':FR}}
  t.begin(j)
  self.rep['stats']['termes observés']=9;self.rep['_near']={'Book secret':'private'}
  self.rep['en_ligne']={'journal':[dict(event='reject',service='groq',reason='négation',context='Book secret')]}
  t.save(j,'terminé',self.rep,updater.RunTrace())
  r=next(updater.history(t.path))
  self.assertNotIn('Book secret',json.dumps(r))
  self.assertEqual(r['stats']['termes observés'],9)
  self.assertEqual(r['events'][0]['reason'],'négation')
 def test_draft_polarity_and_context_leak(self):
  a='Do not open this door.';b='Ne pas ouvrir cette porte.'
  self.assertEqual(w._validate(a,'Ouvrez cette porte.',FR,b,EN)[1],'négation')
  c=w.Online({'groq':G},engine(self.p),EN,FR,self.rep,None,None)
  c.context={a:{'after':'Please return it tomorrow.'}}
  with patch('workshop._online_post',return_value=([b+' Please return it tomorrow.'],1)):
   self.assertFalse(c.run('groq',[a],{a:b}))
   self.assertIn(next(e['reason'] for e in c.events if e['event']=='reject'),('écart','contexte'))

if __name__=='__main__':unittest.main()
