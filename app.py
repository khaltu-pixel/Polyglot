import os,base64,time,sys,subprocess,platform,json
os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
from pathlib import Path
import streamlit as st
from core import Engine,label,languages,physical_cores,engine_choice,benchmark,OPUS_PAIR,ocr_backend
from workshop import FORMATS,CONVERT_INPUT,CONVERT_OUTPUT,translate_document,convert,calibre,benchmark_sample
ROOT=Path(__file__).resolve().parent
st.set_page_config(page_title='POLYGLOT',page_icon='✧',layout='wide')
st.markdown((ROOT/'assets/style.css').read_text().replace('SKY_DATA',base64.b64encode((ROOT/'assets/sky.jpg').read_bytes()).decode()),unsafe_allow_html=True)
st.markdown('<div class="night"><i></i><i></i><i></i></div><div class="mast"><span class="mark">◉</span><span>POLYGLOT</span><small>10 / NIGHT SKY</small></div>',unsafe_allow_html=True)
with st.sidebar:
 st.subheader('Centre de contrôle')
 from updater import VERSION,check,install
 import shutil
 st.caption('Version '+VERSION)
 st.write('Moteur : '+('présent' if (ROOT/'model/model.bin').is_file() else 'absent'))
 st.write('Calibre : '+('détecté' if calibre() else 'absent'))
 if not calibre():
  mac=platform.mac_ver()[0]
  url='https://download.calibre-ebook.com/7.26.0/' if mac.startswith('13.') else 'https://calibre-ebook.com/download'
  st.link_button('Installer Calibre compatible',url)
 st.caption(f'CPU : {physical_cores()} cœurs physiques estimés · INT8')
 opus_ready=(ROOT/'model/opus-de-fr/ready').is_file()
 st.write('OPUS-MT allemand → français : '+('installé' if opus_ready else 'optionnel · téléchargement ~155 Mo'))
 if not opus_ready and st.button('Installer OPUS-MT'):
  try:
   with st.spinner('Téléchargement et test du moteur spécialisé…'):
    subprocess.run([sys.executable,str(ROOT/'setup_model.py'),'--opus'],check=True)
   st.rerun()
  except Exception as ex:st.error(str(ex))
 st.write('OCR : '+(ocr_backend() or 'non détecté'))
 if not ocr_backend():st.link_button('Aide installation OCR','https://tesseract-ocr.github.io/tessdoc/Installation.html')
 if st.button('Rechercher une mise à jour'):
  try:
   st.session_state['update']=check()
   if not st.session_state['update']:st.success('Version à jour')
  except Exception as ex:st.warning('Vérification indisponible : '+str(ex))
 if st.session_state.get('update'):
  st.info('Version disponible : '+st.session_state['update']['version'])
  if st.button('Installer la mise à jour'):
   try:
    install(st.session_state['update']);st.session_state.pop('update',None)
    st.success('Installée. Relancez depuis le raccourci.')
   except Exception as ex:st.error(str(ex))
@st.cache_data
def codes():return languages(ROOT/'model')
@st.cache_resource(max_entries=1)
def engine(kind,threads,parallel=True):return Engine(ROOT/'model' if kind=='nllb' else ROOT/'model/opus-de-fr',ROOT/'cache.sqlite3',kind,threads,parallel)
mode=st.radio('Atelier',['Traduction','Conversion'],horizontal=True)
f=st.file_uploader('Document source',type=FORMATS if mode=='Traduction' else CONVERT_INPUT)
if mode=='Conversion':
 target=st.selectbox('Format de sortie',CONVERT_OUTPUT)
 st.caption('Conversion locale via Calibre. La pagination peut changer. '+('Calibre détecté.' if calibre() else 'Calibre à installer séparément.'))
 if st.button('Convertir',disabled=f is None):
  st.session_state.pop('result',None);st.session_state.pop('translation_report',None)
  try:
   bar=st.progress(0,text='Conversion…')
   out=convert(f.getvalue(),Path(f.name).suffix,target,lambda n:bar.progress(n/100,text=f'Conversion : {n}%'))
   bar.progress(1.,text='Terminé')
   st.session_state['result']=(out,Path(f.name).stem+'.'+target)
  except Exception as ex:st.error(str(ex))
else:
 try:available=codes()
 except Exception as ex:st.error(f'Moteur indisponible : {ex}');st.stop()
 a,b=st.columns(2);src=a.selectbox('Langue originale',available,index=available.index('deu_Latn'),format_func=label);dst=b.selectbox('Langue cible',available,index=available.index('fra_Latn'),format_func=label)
 quality=st.radio('Mode',['Automatique','Rapide','Équilibré','Approfondi'],horizontal=True)
 st.caption('Automatique / Rapide : 1 hypothèse · Équilibré : 2 · Approfondi : 4. Le cache conserve les traductions entre les sessions.')
 choices=['Automatique','NLLB']+(['OPUS-MT'] if opus_ready and (src,dst)==OPUS_PAIR else [])
 selection=st.selectbox('Moteur',choices)
 threads=st.selectbox('CPU — threads',[min(8,physical_cores()),*sorted(set([1,2,4,8])-{min(8,physical_cores())})])
 kind=engine_choice(src,dst,quality,opus_ready,selection)
 beam={'Automatique':1,'Rapide':1,'Équilibré':2,'Approfondi':4}[quality]
 profile_key=f'{kind}:{src}:{dst}:{beam}:{threads}'
 saved=st.session_state.get('cpu_profiles',{}).get(profile_key,True)
 profile=st.selectbox('Architecture CPU',['Automatique','Parallèle (2 lots)','Classique (1 lot)'])
 parallel=saved if profile=='Automatique' else profile=='Parallèle (2 lots)'
 st.caption('Moteur : '+('OPUS-MT spécialisé' if kind=='opus' else 'NLLB universel')+f' · {2 if parallel and threads%2==0 else 1} lot(s) simultané(s)')
 if st.button('Calibrer la vitesse sur ce document (sans cache)',disabled=f is None):
  try:
   samples=benchmark_sample(f.getvalue(),Path(f.name).suffix)
   rows=[]
   for candidate in (False,True) if threads%2==0 else (False,):
    engine.clear()
    with st.spinner('Mesure CPU : '+('parallèle' if candidate else 'classique')+'…'):
     active=engine(kind,threads,candidate)
     elapsed,speed,translations=benchmark(active,src,dst,samples,beam)
     rows.append({'Profil':'Parallèle' if candidate else 'Classique','Secondes':round(elapsed,2),'Segments/s':round(speed,2),'Non résolus':len(active.untranslated),'Exemple':translations[0]})
   best=min(rows,key=lambda row:(row['Non résolus'],row['Secondes']))
   st.session_state.setdefault('cpu_profiles',{})[profile_key]=best['Profil']=='Parallèle'
   st.session_state['perf_benchmark']=(profile_key,rows,best['Profil'])
   st.rerun()
  except Exception as ex:st.error(str(ex))
 if st.session_state.get('perf_benchmark',('',))[0]==profile_key:
  _,rows,winner=st.session_state['perf_benchmark'];st.dataframe(rows)
  st.caption(f'Profil automatique retenu : {winner}. Comparez aussi les exemples de traduction.')
 ocr=st.checkbox('OCR automatique des PDF scannés',value=bool(ocr_backend()),help='Reconnaît les pages sans texte extractible. Les pages illisibles sont signalées dans le résultat.')
 target=st.selectbox('Sortie',['Format natif (PDF → TXT)']+CONVERT_OUTPUT)
 st.caption('Les fichiers EPUB, DOCX, ODT et PPTX gardent leurs ressources et styles. PDF : extraction texte, pas de conservation de mise en page. Markdown complexe : lignes protégées non traduites.')
 if st.button('Traduire',disabled=f is None):
  st.session_state.pop('result',None);st.session_state.pop('translation_report',None);bar=st.progress(0,text='Analyse du document…');status=st.empty();start=time.monotonic()
  def progress(done,total):
   bar.progress(done/max(total,1),text=f'{done}/{total} segments · {100*done/max(total,1):.1f} %');elapsed=time.monotonic()-start
   if done:
    remaining=elapsed*(total-done)/done
    status.caption(f'{elapsed/60:.1f} min écoulées · estimation restante {remaining/60:.1f} min · {done/max(elapsed,0.01):.1f} segments/s')
  try:
   active=engine(kind,threads,parallel)
   backup=[None]
   def fallback(piece,source,destination):
    if backup[0] is None:backup[0]=Engine(ROOT/'model',ROOT/'cache.sqlite3','nllb',threads)
    result=backup[0].translate(piece,source,destination,2)
    if getattr(backup[0],'untranslated',[]):return ''
    return result
   active.fallback=fallback if kind=='opus' else None
   try:
    out,ext=translate_document(f.getvalue(),Path(f.name).suffix,active,src,dst,{'Automatique':1,'Rapide':1,'Équilibré':2,'Approfondi':4}[quality],progress,ocr)
   finally:
    active.fallback=None;backup.clear()
   unresolved=getattr(active,'untranslated',[])
   pdf_notices=getattr(active,'pdf_notices',[])
   unread=[n for n in pdf_notices if n['status']=='unread']
   recovered=getattr(active,'recovered',[])
   st.session_state['translation_report']={'non_traduits':unresolved,'secours_nllb':recovered,'alertes_qualite':getattr(active,'quality_warnings',[]),'pages_pdf':pdf_notices,'performance':getattr(active,'stats',{})}
   if target in CONVERT_OUTPUT and target!=ext.lstrip('.'):
    status.info('Conversion du résultat…');out=convert(out,ext,target);ext='.'+target
   st.session_state['result']=(out,Path(f.name).stem+'_'+dst+ext);bar.progress(1.,text='Terminé');status.success('Document prêt') if not unresolved and not unread else status.warning(f'Document partiel : {len(unresolved)} passage(s) en langue originale, {len(unread)} page(s) PDF non extraites. Rapport disponible.')
  except Exception as ex:status.error(str(ex))
if 'result' in st.session_state:
 report=st.session_state.get('translation_report',{})
 if report.get('non_traduits') or report.get('secours_nllb') or report.get('pages_pdf'):
  st.warning(f"{len(report.get('non_traduits',[]))} passage(s) non traduit(s) · {len(report.get('secours_nllb',[]))} récupéré(s) via NLLB.")
  if report.get('pages_pdf'):
   st.dataframe(report['pages_pdf'])
  st.download_button('Télécharger le rapport de traduction',json.dumps(report,ensure_ascii=False,indent=2),file_name='rapport_traduction.json')
 if report.get('performance'):st.caption('Performance : '+str(report['performance']))
 out,name=st.session_state['result'];st.download_button('Enregistrer',out,file_name=name)
 if st.checkbox('Aperçu du résultat'):
  if name.endswith('.pdf'):
   import fitz
   with fitz.open(stream=out,filetype='pdf') as doc:
    st.image(doc[0].get_pixmap(matrix=fitz.Matrix(1,1)).tobytes('png'))
  elif name.endswith('.txt'):st.text(out.decode('utf-8',errors='replace')[:6000])
  else:st.caption('Aperçu graphique disponible pour PDF et TXT.')
