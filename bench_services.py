"""Offline repeatable comparisons. Does not use any credential or network.
For cross-version runs, copy this file outside both project directories
and set PYTHONPATH to the target version.
"""
import json, tempfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import workshop as w
from core import new_report

class Clock:
 def __init__(self):self.t=1800000000.
 def advance(self,seconds):self.t+=seconds
 def now(self):return self.t

def compare(n,incident=False,latency=.35):
 # Natural boundaries, distinctive strings, identical length for each row.
 text=['Room %05d. '%i+'The reader follows the main argument of this chapter through an example of a long paragraph in a published book and its notes.' for i in range(n)]
 clock=Clock();calls=[];r=new_report();max_min=0;ok=[]
 def post(p,settings,rows,src,dst):
  nonlocal max_min
  size=sum(len(row['source']) for row in rows)
  calls.append((clock.now(),size))
  clock.advance(latency)
  if incident and len(calls)==7:
   err=w.ServiceError('quota atteint',24)
   err.status=429;err.code=429000;err.kind='rate'
   raise err
  ok.append(calls[-1])
  max_min=max(max_min,sum(c for t,c in ok if clock.now()-latency-t<60))
  return [r['source'].replace('Room','Chambre') for r in rows],0
 with tempfile.TemporaryDirectory() as d,patch.object(w,'_online_post',post),patch.object(w.time,'time',clock.now),patch.object(w.time,'sleep',clock.advance),patch.object(w.time,'monotonic',clock.now):
  def run():
   client=w.Online({'azure':{'key':'unused'}},SimpleNamespace(cache=str(Path(d)/'cache.db')),'eng_Latn','fra_Latn',r,None,None)
   return client.run('azure',text)
  ans=run();delay=clock.t-1800000000.;count=len(calls)
  if len(ans)==n:
   assert list(ans)==text
   run();assert count==len(calls)
  return dict(items=n,chars=sum(map(len,text)),http429=incident and count>=7,accepted=len(ans),requests=count,seconds=round(delay,2),
              peak_60s=max_min,waiting=round(delay-count*latency,2))
if __name__=='__main__':
 for n in (548,2483,10000):
  for error in ((False,True) if n>548 else (False,)):print(json.dumps(compare(n,error)))
