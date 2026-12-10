import os,base64,time
os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
from pathlib import Path
import streamlit as st
from core import Engine,label
from workshop import FORMATS,CONVERT_INPUT,CONVERT_OUTPUT,translate_document,convert,calibre
ROOT=Path(__file__).resolve().parent
st.set_page_config(page_title='POLYGLOT',page_icon='✧',layout='wide')
st.markdown((ROOT/'assets/style.css').read_text().replace('SKY_DATA',base64.b64encode((ROOT/'assets/sky.jpg').read_bytes()).decode()),unsafe_allow_html=True)
st.markdown('<div class="night"><i></i><i></i><i></i></div><div class="mast"><span class="mark">◉</span><span>POLYGLOT</span><small>08 / NIGHT SKY</small></div>',unsafe_allow_html=True)
with st.sidebar:
 st.subheader('Centre de contrôle')
 from updater import VERSION,check,install
 import shutil
 st.caption('Version '+VERSION)
 st.write('Moteur : '+('présent' if (ROOT/'model/model.bin').is_file() else 'absent'))
 st.write('Calibre : '+('détecté' if calibre() else 'absent'))
 if not calibre():st.link_button('Installer Calibre','https://calibre-ebook.com/download')
 st.write('OCR : '+('Tesseract détecté' if shutil.which('tesseract') else 'non détecté'))
 st.link_button('Aide installation OCR','https://tesseract-ocr.github.io/tessdoc/Installation.html')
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
@st.cache_resource
def engine():return Engine(ROOT/'model',ROOT/'cache.sqlite3')
mode=st.radio('Atelier',['Traduction','Conversion'],horizontal=True)
f=st.file_uploader('Document source',type=FORMATS if mode=='Traduction' else CONVERT_INPUT)
if mode=='Conversion':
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
else:
 try:e=engine()
 except Exception as ex:st.error(f'Moteur indisponible : {ex}');st.stop()
 a,b=st.columns(2);src=a.selectbox('Langue originale',e.codes,index=e.codes.index('deu_Latn'),format_func=label);dst=b.selectbox('Langue cible',e.codes,index=e.codes.index('fra_Latn'),format_func=label)
 quality=st.radio('Mode',['Automatique','Rapide','Équilibré','Approfondi'],horizontal=True)
 ocr=st.checkbox('OCR PDF (Tesseract externe)')
 target=st.selectbox('Sortie',['Format natif (PDF → TXT)']+CONVERT_OUTPUT)
 st.caption('Les fichiers EPUB, DOCX, ODT et PPTX gardent leurs ressources et styles. PDF : extraction texte, pas de conservation de mise en page. Markdown complexe : lignes protégées non traduites.')
 if st.button('Traduire',disabled=f is None):
  st.session_state.pop('result',None);bar=st.progress(0,text='Analyse du document…');status=st.empty();start=time.monotonic()
  def progress(done,total):
   bar.progress(done/max(total,1),text=f'{done}/{total} segments · {100*done/max(total,1):.1f} %');elapsed=time.monotonic()-start
   if done:status.caption(f'{elapsed:.0f} s écoulées · estimation restante {elapsed*(total-done)/done:.0f} s')
  try:
   out,ext=translate_document(f.getvalue(),Path(f.name).suffix,e,src,dst,{'Automatique':2,'Rapide':1,'Équilibré':4,'Approfondi':6}[quality],progress,ocr)
   if target in CONVERT_OUTPUT and target!=ext.lstrip('.'):
    status.info('Conversion du résultat…');out=convert(out,ext,target);ext='.'+target
   st.session_state['result']=(out,Path(f.name).stem+'_'+dst+ext);bar.progress(1.,text='Terminé');status.success('Document prêt')
  except Exception as ex:status.error(str(ex))
if 'result' in st.session_state:
 out,name=st.session_state['result'];st.download_button('Enregistrer',out,file_name=name)
 if st.checkbox('Aperçu du résultat'):
  if name.endswith('.pdf'):
   import fitz
   with fitz.open(stream=out,filetype='pdf') as doc:
    st.image(doc[0].get_pixmap(matrix=fitz.Matrix(1,1)).tobytes('png'))
  elif name.endswith('.txt'):st.text(out.decode('utf-8',errors='replace')[:6000])
  else:st.caption('Aperçu graphique disponible pour PDF et TXT.')
