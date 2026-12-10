import os,base64,time,sys,subprocess,platform,threading,gc,json,shutil,csv,io
os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
from pathlib import Path
import streamlit as st
from core import Engine,label,languages,physical_cores,engine_choice,benchmark,OPUS_PAIR,SPECIALISTS,installed_specialists,hardware
from workshop import FORMATS,CONVERT_INPUT,CONVERT_OUTPUT,convert,calibre,Queue
ROOT=Path(__file__).resolve().parent
st.set_page_config(page_title='POLYGLOT',page_icon='✧',layout='wide')
st.markdown((ROOT/'assets/style.css').read_text().replace('SKY_DATA',base64.b64encode((ROOT/'assets/sky.jpg').read_bytes()).decode()),unsafe_allow_html=True)
st.markdown('<div class="night"><i></i><i></i><i></i></div><div class="mast"><span class="mark">◉</span><span>POLYGLOT</span><small>11 / NIGHT SKY</small></div>',unsafe_allow_html=True)

class Loader:
 """Keeps at most ONE model in memory (8 GB machines): loading another unloads the previous one."""
 def __init__(self):self.lock=threading.Lock();self.key=None;self.engine=None
 def get(self,kind,threads,pair=None):
  pair=tuple(pair) if kind=='opus' else None
  with self.lock:
   if self.key!=(kind,threads,pair):
    self.engine=None;self.key=None;gc.collect()
    path=ROOT/'model' if kind=='nllb' else ROOT/'model'/SPECIALISTS[pair]['dir']
    self.engine=Engine(path,ROOT/'cache.sqlite3',kind,threads,pair=pair);self.key=(kind,threads,pair)
   return self.engine
 def unload(self):
  with self.lock:self.engine=None;self.key=None;gc.collect()

@st.cache_resource
def loader():return Loader()
@st.cache_resource
def queue():return Queue(ROOT,loader().get)
@st.cache_data(ttl=60)
def diagnosis():return hardware()
def busy():return any(j['status'] in ('en cours','en attente') for j in queue().list())
def mb(n):return f'{n:.0f} Mo' if n<1000 else f'{n/1000:.1f} Go'

with st.sidebar:
 st.subheader('Centre de contrôle')
 from updater import VERSION,check,install
 st.caption('Version '+VERSION)
 st.write('Moteur universel NLLB : '+('présent' if (ROOT/'model/model.bin').is_file() else 'absent'))
 hw=diagnosis()
 with st.expander('Diagnostic matériel'):
  st.write(f"Processeur : {hw['cpu']}")
  st.write(f"Cœurs : {hw['physical']} physiques · {hw['logical']} logiques")
  st.write('RAM : '+(f"{hw['ram_gb']} Go" if hw['ram_gb'] else 'donnée indisponible')+(f" · {hw['free_gb']} Go disponibles" if hw['free_gb'] is not None else ''))
  st.write('AVX2 : '+({True:'oui',False:'non',None:'donnée indisponible'}[hw['avx2']]))
  st.write(f"Disque libre : {shutil.disk_usage(ROOT).free/2**30:.1f} Go")
  if hw['free_gb'] is not None and hw['free_gb']<1.5:st.warning('Mémoire disponible faible : préférez un moteur spécialisé (~0,45 Go) à NLLB (~1,6 Go).')
 installed=installed_specialists(ROOT)
 with st.expander(f'Bibliothèque de moteurs · {len(installed)}/{len(SPECIALISTS)} installés'):
  st.caption('Moteurs OPUS-MT spécialisés, plus rapides que NLLB sur leur paire. Les autres langues utilisent NLLB.')
  for pair,spec in SPECIALISTS.items():
   name=f"{label(pair[0]).split(' ·')[0]} → {label(pair[1]).split(' ·')[0]}"
   c1,c2=st.columns([3,2])
   c1.write(f"{name} · ~{spec['size']} Mo")
   if pair in installed:
    if c2.button('Supprimer',key='del'+spec['dir'],disabled=busy()):
     loader().unload();shutil.rmtree(ROOT/'model'/spec['dir'],ignore_errors=True);st.rerun()
   elif c2.button('Installer',key='get'+spec['dir']):
    box=st.empty()
    with st.spinner(f'Téléchargement et test de {name}…'):
     p=subprocess.Popen([sys.executable,'-u',str(ROOT/'setup_model.py'),'--specialist',*pair],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace')
     buf=''
     while True:
      ch=p.stdout.read(1)
      if not ch:break
      if ch in '\r\n':
       if buf.strip():box.caption(buf.strip()[-120:])
       buf=''
      else:buf+=ch
     code=p.wait()
    if code:st.error('Installation échouée : '+buf[-300:])
    else:st.rerun()
 st.write('Calibre : '+('détecté' if calibre() else 'absent'))
 if not calibre():
  mac=platform.mac_ver()[0]
  url='https://download.calibre-ebook.com/7.26.0/' if mac.startswith('13.') else 'https://calibre-ebook.com/download'
  st.link_button('Installer Calibre compatible',url)
 st.write('OCR : '+('Tesseract détecté' if shutil.which('tesseract') else 'non détecté'))
 st.link_button('Aide installation OCR','https://tesseract-ocr.github.io/tessdoc/Installation.html')
 if st.button('Rechercher une mise à jour'):
  try:
   st.session_state['update']=check()
   if not st.session_state['update']:st.success('Version à jour')
  except Exception as ex:st.warning('Vérification indisponible : '+str(ex))
 if st.session_state.get('update'):
  st.info('Version disponible : '+st.session_state['update']['version'])
  if st.button('Installer la mise à jour',disabled=busy()):
   try:
    install(st.session_state['update']);st.session_state.pop('update',None)
    st.success('Installée. Relancez depuis le raccourci.')
   except Exception as ex:st.error(str(ex))

@st.cache_data
def codes():return languages(ROOT/'model')
mode=st.radio('Atelier',['Traduction','Conversion'],horizontal=True)
if mode=='Conversion':
 f=st.file_uploader('Document source',type=CONVERT_INPUT)
 target=st.selectbox('Format de sortie',CONVERT_OUTPUT)
 st.caption('Conversion locale via Calibre. La pagination peut changer. '+('Calibre détecté.' if calibre() else 'Calibre à installer séparément.'))
 if st.button('Convertir',disabled=f is None):
  st.session_state.pop('result',None)
  try:
   bar=st.progress(0,text='Conversion…')
   out=convert(f.getvalue(),Path(f.name).suffix,target,lambda n:bar.progress(n/100,text=f'Conversion : {n}%'))
   bar.progress(1.,text='Terminé')
   st.session_state['result']=(out,Path(f.name).stem+'.'+target)
  except Exception as ex:st.error(str(ex))
 if 'result' in st.session_state:
  out,name=st.session_state['result'];st.download_button('Enregistrer',out,file_name=name)
else:
 files=st.file_uploader('Documents source (un ou plusieurs)',type=FORMATS,accept_multiple_files=True)
 try:available=codes()
 except Exception as ex:st.error(f'Moteur indisponible : {ex}');st.stop()
 a,b=st.columns(2);src=a.selectbox('Langue originale',available,index=available.index('deu_Latn'),format_func=label);dst=b.selectbox('Langue cible',available,index=available.index('fra_Latn'),format_func=label)
 quality=st.radio('Mode',['Automatique','Rapide','Équilibré','Approfondi'],horizontal=True)
 st.caption('Automatique / Rapide : 1 hypothèse · Équilibré : 2 · Approfondi : 4. Le cache conserve les traductions entre les sessions.')
 has_specialist=(src,dst) in installed
 choices=['Automatique','NLLB']+(['OPUS-MT'] if has_specialist else [])
 selection=st.selectbox('Moteur',choices)
 threads=st.selectbox('CPU — threads',[min(8,physical_cores()),*sorted(set([1,2,4,8])-{min(8,physical_cores())})])
 kind=engine_choice(src,dst,quality,installed,selection)
 if (src,dst) in SPECIALISTS and not has_specialist:st.caption('Un moteur spécialisé plus rapide existe pour cette paire : installez-le depuis la bibliothèque de moteurs.')
 st.caption('Moteur sélectionné : '+('OPUS-MT spécialisé' if kind=='opus' else 'NLLB universel'))
 if has_specialist and src=='deu_Latn' and st.button('Comparer les moteurs (sans cache)',disabled=busy()):
  samples=['Die Energiearbeit erfordert eine sorgfältige Vorbereitung.','Die Bedeutung der Formel hängt vom Zusammenhang ab.','Der Schüler liest das Buch und schreibt seine Beobachtungen auf.','Es ist wichtig, die einzelnen Schritte zu unterscheiden.','Die Übung wird am nächsten Morgen wiederholt.','Die Konzentration auf das Ziel bleibt während der gesamten Arbeit erhalten.']
  rows=[]
  try:
   for candidate in ('nllb','opus'):
    for count in sorted({min(8,physical_cores()),min(8,os.cpu_count() or 1)}):
     with st.spinner(f'Benchmark {candidate} · {count} threads…'):
      elapsed,speed,translations=benchmark(loader().get(candidate,count,(src,dst)),src,dst,samples)
     rows.append({'Moteur':candidate,'Threads':count,'Secondes':round(elapsed,2),'Segments/s':round(speed,2),'Exemple':translations[0]})
   st.session_state['benchmark']=rows
  except Exception as ex:st.error(str(ex))
 if 'benchmark' in st.session_state and has_specialist:
  rows=st.session_state['benchmark'];st.dataframe(rows)
  winner=max(rows,key=lambda row:row['Segments/s'])
  st.caption(f"Plus rapide sur cet échantillon : {winner['Moteur']} · {winner['Threads']} threads. Vérifiez aussi la qualité.")
 ocr=st.checkbox('OCR PDF (Tesseract externe)')
 target=st.selectbox('Sortie',['Format natif (PDF → TXT)']+CONVERT_OUTPUT)
 st.caption('EPUB, DOCX, ODT, PPTX : ressources et styles conservés, phrases traduites en entier. PDF : extraction texte, pas de conservation de mise en page.')
 if st.button('Ajouter à la file de traduction',disabled=not files):
  for f in files:
   queue().add(f.name,f.getvalue(),dict(kind=kind,threads=threads,pair=[src,dst],src=src,dst=dst,beam={'Automatique':1,'Rapide':1,'Équilibré':2,'Approfondi':4}[quality],ocr=ocr,target=target))
  st.toast(f'{len(files)} document(s) ajouté(s) à la file')

 @st.fragment(run_every=2)
 def jobs_panel():
  jobs=queue().list()
  if not jobs:return
  st.subheader('File de traduction')
  st.caption('Les traductions continuent pendant que vous utilisez l’interface. Résultats enregistrés dans le dossier « traductions ».')
  for j in reversed(jobs[-15:]):
   jid=j['id'];done,total=j['done'],j['total'];el=j['elapsed']
   with st.container(border=True):
    head=f"**{j['name']}** · {j['status']} · {label(j['options']['src']).split(' ·')[0]} → {label(j['options']['dst']).split(' ·')[0]} · {'OPUS-MT' if j['options']['kind']=='opus' else 'NLLB'}"
    st.markdown(head)
    if total:
     st.progress(min(1.0,done/total),text=f'{done}/{total} segments · {100*done/total:.1f} %')
     if j['status']=='en cours' and done:
      st.caption(f'{el/60:.1f} min écoulées · estimation restante {el*(total-done)/done/60:.1f} min · {done/max(el,0.01):.1f} segments/s')
     elif j['status']=='terminé':st.caption(f'Durée : {el/60:.1f} min · {total/max(el,0.01):.1f} segments/s')
    if j['error']:st.error(j['error'])
    c=st.columns(4)
    if j['status'] in ('en cours','en attente') and c[0].button('Pause',key='p'+jid):queue().pause(jid);st.rerun(scope='fragment')
    if j['status'] in ('en pause','interrompu','erreur','annulé') and c[0].button('Reprendre',key='r'+jid):queue().resume(jid);st.rerun(scope='fragment')
    if j['status'] in ('en cours','en attente','en pause','interrompu') and c[1].button('Annuler',key='c'+jid):queue().cancel(jid);st.rerun(scope='fragment')
    if j['status']!='en cours' and c[2].button('Retirer',key='x'+jid):queue().remove(jid);st.rerun(scope='fragment')
    if j['status']=='terminé' and Path(j['result']).is_file():
     c[3].download_button('Enregistrer',Path(j['result']).read_bytes(),file_name=Path(j['result']).name,key='d'+jid)
    rep=j.get('report') or {}
    if rep.get('stats'):
     with st.expander('Rapport de contrôle'):
      s=rep['stats']
      st.write(f"Phrases traduites : {s.get('phrases',0)} · depuis le cache : {s.get('cache',0)} · copiées telles quelles (ponctuation, nombres) : {s.get('copiés',0)}")
      st.write(f"Reprises automatiques : {s.get('reprises',0)} · redécoupages : {s.get('redécoupages',0)} · signalées : {s.get('signalés',0)} · laissées en langue source : {s.get('non traduits',0)}")
      if s.get('paragraphes mixtes') or s.get('paragraphes fusionnés'):
       st.write(f"Mises en forme replacées : {s.get('mises en forme replacées',0)} · non replacées (texte conservé, style perdu) : {s.get('mises en forme non replacées',0)}")
      if rep.get('issues'):
       st.dataframe([{'Type':i['type'],'Source':i['source'],'Sortie':i['sortie']} for i in rep['issues']],use_container_width=True)
       buf=io.StringIO();w=csv.writer(buf);w.writerow(['type','source','sortie']);w.writerows([[i['type'],i['source'],i['sortie']] for i in rep['issues']])
       st.download_button('Exporter les passages signalés (CSV)',buf.getvalue().encode('utf-8-sig'),file_name=Path(j['name']).stem+'_controle.csv',key='csv'+jid)
      else:st.caption('Aucun passage signalé.')
    pairs=ROOT/'jobs'/(jid+'.pairs.json')
    if j['status']=='terminé' and pairs.is_file() and st.toggle('Aperçu bilingue',key='b'+jid):
     data=json.loads(pairs.read_text());q=st.text_input('Rechercher',key='q'+jid)
     rows=[{'Original':a,'Traduction':b} for a,b in data if not q or q.lower() in a.lower() or q.lower() in b.lower()]
     st.dataframe(rows[:400],use_container_width=True,height=320)
  if st.button('Ouvrir le dossier des traductions'):
   folder=str(ROOT/'traductions')
   try:
    if platform.system()=='Darwin':subprocess.Popen(['open',folder])
    elif platform.system()=='Windows':os.startfile(folder)
    else:subprocess.Popen(['xdg-open',folder])
   except Exception as ex:st.caption(f'Dossier : {folder} ({ex})')
 jobs_panel()
