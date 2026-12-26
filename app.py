import os,base64,time,sys,subprocess,platform,threading,gc,json,shutil,csv,io
os.environ['TOKENIZERS_PARALLELISM']='false'
os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
from pathlib import Path
import streamlit as st
from core import Engine,label,languages,physical_cores,engine_choice,benchmark,OPUS_PAIR,SPECIALISTS,LEGACY_SPECIALISTS,NLLB13,nllb13_ready,installed_specialists,hardware,ocr_backend,read_glossary,write_glossary,GLOSSARY_FIELDS
from workshop import FORMATS,CONVERT_INPUT,CONVERT_OUTPUT,convert,calibre,Queue,read_local_json,review_packet,read_edits
ROOT=Path(__file__).resolve().parent
st.set_page_config(page_title='PolyGLT',page_icon='✧',layout='wide',initial_sidebar_state='collapsed')
st.markdown((ROOT/'assets/style.css').read_text(encoding='utf-8').replace('SKY_DATA',base64.b64encode((ROOT/'assets/sky.jpg').read_bytes()).decode()),unsafe_allow_html=True)
st.markdown('<div class="night"><i></i><i></i><i></i></div><div class="mast"><span class="mark">◉</span><span>PolyGLT</span><small>1.9  ·  LIVRES</small></div>',unsafe_allow_html=True)

class Loader:
 """Keeps at most ONE model in memory (8 GB machines): loading another unloads the previous one."""
 def __init__(self):self.lock=threading.Lock();self.key=None;self.engine=None
 def get(self,kind,threads,pair=None,parallel=False):
  pair=tuple(pair) if kind=='opus' else None
  with self.lock:
   if self.key!=(kind,threads,pair,parallel):
    self.engine=None;self.key=None;gc.collect()
    path={'nllb':ROOT/'model','nllb13':ROOT/'model'/NLLB13['dir']}.get(kind) or ROOT/'model'/SPECIALISTS[pair]['dir']
    self.engine=Engine(path,ROOT/'cache.sqlite3','opus' if kind=='opus' else 'nllb',threads,pair=pair,parallel=parallel,defer=True);self.key=(kind,threads,pair,parallel)
   return self.engine
 def unload(self):
  with self.lock:self.engine=None;self.key=None;gc.collect()

def make_engine(o,samples=None):
 # Layout selection happens on useful batches after the sentence cache lookup.
 kind,threads,pair=o['kind'],o['threads'],tuple(o['pair'])
 engine=loader().get(kind,threads,pair)
 engine.profile_path=ROOT/'cpu-profiles.json'
 if kind=='opus' and (ROOT/'model/model.bin').is_file():
  backup=[]
  def fallback(piece,source,destination):
   if not backup:backup.append(Engine(ROOT/'model',ROOT/'cache.sqlite3','nllb',min(threads,2),defer=True))
   out=backup[0].translate(piece,source,destination,2)
   return '' if backup[0].untranslated else out
  engine.fallback=fallback
 return engine

@st.cache_resource
def loader():return Loader()
@st.cache_resource
def queue():return Queue(ROOT,make_engine)
GLOSSARIES=ROOT/'glossaires'
def glossary_names():return sorted(p.stem for p in GLOSSARIES.glob('*.csv')) if GLOSSARIES.is_dir() else []
def glossary_load(name):
 try:return read_glossary((GLOSSARIES/(name+'.csv')).read_bytes())
 except OSError:return []
def glossary_save(name,entries):
 GLOSSARIES.mkdir(exist_ok=True);tmp=GLOSSARIES/(name+'.csv.tmp');tmp.write_bytes(write_glossary(entries));os.replace(tmp,GLOSSARIES/(name+'.csv'))
def safe_name(n):return ''.join(c for c in n.strip() if c.isalnum() or c in ' -_').strip()[:60]
@st.cache_data(ttl=60)
def diagnosis():return hardware()
def busy():return any(j['status'] in ('en cours','en attente') for j in queue().list())
ENGINE_NAMES={'opus':'OPUS-MT','nllb':'NLLB','nllb13':'NLLB 1.3B'}
def setup(args,name):
 """Run setup_model.py in a subprocess, showing its last progress line; True when the test translation passed."""
 box=st.empty()
 with st.spinner(f'Téléchargement et test de {name}…'):
  p=subprocess.Popen([sys.executable,'-u',str(ROOT/'setup_model.py'),*args],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace')
  buf=last=''
  while True:
   ch=p.stdout.read(1)
   if not ch:break
   if ch in '\r\n':
    if buf.strip():last=buf.strip();box.caption(last[-120:])
    buf=''
   else:buf+=ch
  code=p.wait()
 if code:st.error('Installation échouée : '+(buf or last)[-300:])
 return not code
def mb(n):return f'{n:.0f} Mo' if n<1000 else f'{n/1000:.1f} Go'.replace('.',',')

from updater import service_secret,migrate_shortcut
from workshop import check_service

@st.cache_resource
def desktop():
 migrate_shortcut(ROOT)
 return True
desktop()

PROVIDERS={'groq':'Groq','azure':'Microsoft'}
secure=sys.platform in ('darwin','win32')
if 'connections' not in st.session_state:
 links={}
 if secure:
  for tag in PROVIDERS:
   try:stored=service_secret(tag)
   except Exception:
    st.session_state['vault_warning']=True
    continue
   if stored:links[tag]=stored
 st.session_state['connections']=links
connections=st.session_state['connections']

# A deliberate offline choice survives service changes, reruns and restarts.
PREFERENCE=ROOT/'.polyGLT-route'
ROUTES=('Automatique','Hors ligne','Groq uniquement','Microsoft uniquement')
if 'choice_route' not in st.session_state:
 try:
  pref=PREFERENCE.read_text(encoding='utf-8').strip()
  st.session_state['choice_route']=pref if pref in ROUTES else 'Hors ligne'
 except FileNotFoundError:st.session_state['choice_route']='Automatique'
 except (OSError,ValueError):st.session_state['choice_route']='Hors ligne'
def remember_route():
 route=st.session_state['route_widget']
 st.session_state['choice_route']=route
 try:
  temp=PREFERENCE.with_suffix('.tmp')
  temp.write_text(route,encoding='utf-8');os.replace(temp,PREFERENCE)
 except OSError:st.session_state['save_route_error']=True

def configure(tag):
 name=PROVIDERS[tag]
 if tag in connections:
  st.success(name+' activé')
  if tag=='azure':st.caption('Région · '+(connections[tag].get('region') or 'globale')+' · '+connections[tag].get('tier','F0'))
  if st.button('Déconnecter '+name,key='forget_'+tag):
   st.session_state.pop('session_only_'+tag,None)
   if secure:
    try:service_secret(tag,'forget')
    except Exception:st.session_state['vault_warning']=True
   connections.pop(tag,None);queue().disconnect(tag)
   st.rerun()
  return
 if tag=='groq':
  st.caption('Groq traduit les textes courts ou relit une sélection de passages pour les livres. Utilisez votre clé du forfait gratuit.')
  st.link_button('Mes clés Groq','https://console.groq.com/keys')
 else:
  st.caption('Facultatif. Microsoft Translator reçoit le texte à traduire par lots. Utilisez une ressource Translator au niveau gratuit F0. Un forfait payant peut être facturé.')
  st.link_button('Portail Microsoft Azure','https://portal.azure.com/')
 with st.form('setup_'+tag,clear_on_submit=True):
  token=st.text_input('Clé '+name,type='password',max_chars=512,key='secret_'+tag)
  region='';tier='F0'
  if tag=='azure':
   region=st.text_input('Région de la ressource',placeholder='global, westeurope…',max_chars=48,help='Laissez vide pour une ressource globale.').strip().lower()
   tier=st.selectbox('Abonnement Microsoft',['F0','S1','S2','S3','S4'],help='Conservez F0 pour le niveau gratuit. Ce choix règle uniquement la cadence de PolyGLT et ne modifie pas votre abonnement.')
   if tier!='F0':st.warning('Forfait payant · la limite mensuelle gratuite locale sera désactivée. Le compte Microsoft peut être facturé.')
  remember=secure and st.checkbox('Mémoriser sur cet ordinateur',value=True,key='save_'+tag,help='La clé sera confiée au Trousseau macOS ou au Gestionnaire d’identifiants Windows.')
  st.caption('Le test envoie une phrase fictive. Activer autorise le service pour les prochaines traductions en mode automatique. Les tarifs de votre compte s’appliquent.')
  submit=st.form_submit_button('Tester et activer '+name)
 if submit:
  config={'key':token.strip()}
  if tag=='azure':config.update(region=region,tier=tier)
  with st.spinner('Test de traduction…'):error=check_service(tag,config)
  if error:
   st.error('Connexion impossible · '+error+'. Le mode local reste disponible.')
  else:
   st.session_state.pop('session_only_'+tag,None)
   if remember:
    try:service_secret(tag,'save',config)
    except Exception:st.session_state['session_only_'+tag]=True
   else:st.session_state['session_only_'+tag]=True
   connections[tag]=config
   st.session_state['connected']=name
   st.rerun()

if 'connected' in st.session_state:
 st.success(st.session_state.pop('connected')+' · test réussi. Connexion activée.')
with st.sidebar:
 st.subheader('Centre de contrôle')
 from updater import VERSION,check,install
 st.caption('Version '+VERSION)
 with st.expander('Connexions · Groq et Microsoft'):
  if st.session_state.get('vault_warning'):st.warning('Accès au coffre du système refusé. Vérifiez les autorisations du système et les clés enregistrées.')
  tabs=st.tabs(list(PROVIDERS.values()))
  for tab,tag in zip(tabs,PROVIDERS):
   with tab:
    configure(tag)
    if tag in connections and st.session_state.get('session_only_'+tag):
     st.info('Clé conservée en mémoire pour cette session seulement.')
  st.caption('Les clés restent séparées des fichiers de travail. Vous pouvez revenir au mode hors ligne dans les options avancées.')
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
  for old in LEGACY_SPECIALISTS:
   if (ROOT/'model'/old/'ready').is_file():
    c1,c2=st.columns([3,2]);c1.caption(f'Ancien moteur {old} (remplacé par une version plus précise)')
    if c2.button('Supprimer',key='old'+old,disabled=busy()):loader().unload();shutil.rmtree(ROOT/'model'/old,ignore_errors=True);st.rerun()
  for pair,spec in SPECIALISTS.items():
   name=f"{label(pair[0]).split(' ·')[0]} → {label(pair[1]).split(' ·')[0]}"
   c1,c2=st.columns([3,2])
   c1.write(f"{name} · ~{spec['size']} Mo")
   if pair in installed:
    if c2.button('Supprimer',key='del'+spec['dir'],disabled=busy()):
     loader().unload();shutil.rmtree(ROOT/'model'/spec['dir'],ignore_errors=True);st.rerun()
   elif c2.button('Installer',key='get'+spec['dir']) and setup(['--specialist',*pair],name):st.rerun()
 big=nllb13_ready(ROOT)
 with st.expander('Moteur haute qualité · NLLB 1.3B · '+('installé' if big else 'non installé')):
  st.caption('Mêmes 200 langues que NLLB, traductions plus précises (+0,7 à +2,5 chrF mesurés, langues africaines comprises), '
             'mais 1,5 à 2,5 fois plus lent et ~3,6 Go de RAM. Utilisé en mode « Approfondi » quand il fait mieux que le moteur spécialisé.')
  st.write(f"~{mb(NLLB13['size'])} sur le disque")
  if big:
   if st.button('Supprimer',key='del-nllb13',disabled=busy()):loader().unload();shutil.rmtree(ROOT/'model'/NLLB13['dir'],ignore_errors=True);st.rerun()
  elif hw['ram_gb'] and hw['ram_gb']<7.5:st.warning('Moins de 8 Go de RAM : ce moteur n’est pas recommandé sur cette machine.')
  elif st.button('Installer',key='get-nllb13') and setup(['--nllb13'],'NLLB 1.3B'):st.rerun()
 st.write('Calibre : '+('détecté' if calibre() else 'absent'))
 if not calibre():
  mac=platform.mac_ver()[0]
  url='https://download.calibre-ebook.com/7.26.0/' if mac.startswith('13.') else 'https://calibre-ebook.com/download'
  st.link_button('Installer Calibre compatible',url)
 st.write('OCR : '+(ocr_backend() or 'non détecté'))
 if not ocr_backend():st.link_button('Aide installation OCR','https://tesseract-ocr.github.io/tessdoc/Installation.html')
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
def dashboard():
 from updater import history,analyse,SyncError,_rel
 t=queue().telemetry
 st.header('Historique technique')
 st.caption('Chaque tentative produit un rapport local, même en cas d’échec ou de pause. Les textes, noms de fichiers, clés et chemins sont exclus de ces rapports. Le rapport de contrôle du livre reste distinct et peut contenir du texte.')
 if t.message:st.info(t.message)
 with st.expander('Confidentialité et synchronisation privée'):
  on=st.checkbox('Enregistrer les rapports techniques sur cet ordinateur',value=t.enabled)
  if on!=t.enabled:
   try:t.disable(local=on);st.rerun()
   except Exception:st.warning('Vérifiez les droits du dossier et du coffre système.')
  if t.enabled:
   st.caption('La synchronisation est indépendante des moteurs de traduction. Elle transmet aussi les rapports existants, y compris les statistiques des travaux hors ligne. GitHub associe les commits à votre compte et conserve leur historique.')
   if t.mode:
    st.success('Dépôt privé lié · '+str(sum(1 for _ in t.pending()))+' rapport(s) en attente')
    if st.button('Réessayer la synchronisation'):t.signal.set();st.rerun()
    if st.button('Désactiver les envois et oublier le jeton enregistré'):
     try:t.disable();st.rerun()
     except Exception:st.warning('Vérifiez le coffre système et révoquez au besoin le jeton sur GitHub.')
   else:
    st.write('Dépôt personnel requis · PolyGLT-Telemetry · privé')
    if shutil.which('gh'):
     st.caption('Avec GitHub CLI déjà connecté, PolyGLT utilisera le compte actif et créera le dépôt privé si nécessaire.')
     if st.button('Créer ou relier le dépôt privé et synchroniser via GitHub CLI'):
      try:t.connect();st.rerun()
      except SyncError as ex:st.warning(str(ex))
      except Exception:st.warning('Impossible d’activer la synchronisation.')
    if secure:
     st.markdown('1. [Créer PolyGLT-Telemetry](https://github.com/new?name=PolyGLT-Telemetry&visibility=private) en choisissant **Private** avec un README.\n2. [Créer un jeton finement limité](https://github.com/settings/personal-access-tokens/new) à ce seul dépôt. Choisir **Contents → Read and write**. Conserver les autres permissions par défaut.')
     with st.form('link_telemetry',clear_on_submit=True):
      token=st.text_input('Jeton GitHub limité au dépôt privé',type='password',max_chars=512)
      st.caption('Le jeton est conservé dans le coffre système. Autorisez ce dépôt dans le connecteur GitHub de ChatGPT pour les analyses futures.')
      if st.form_submit_button('Vérifier et synchroniser les rapports'):
       try:t.connect(token.strip());st.rerun()
       except SyncError as ex:st.warning(str(ex))
       except Exception:st.warning('Vérifiez l’accès au coffre système et les droits locaux.')
  st.caption('Désactiver la collecte arrête aussi les futurs envois. Un envoi en cours peut se terminer.')
 rows=sorted(history(t.path),key=lambda d:d['date'],reverse=True)
 if not rows:
  st.info('Les statistiques apparaîtront après une première traduction avec la collecte activée.')
  return
 st.caption('Les indicateurs mesurent l’activité des moteurs et des contrôles automatiques. Une proposition acceptée ne prouve pas sa fidélité linguistique.')
 summary=analyse(rows)
 st.dataframe(summary['versions'],hide_index=True,use_container_width=True)
 if summary['moteurs']:st.dataframe(summary['moteurs'],hide_index=True,use_container_width=True)
 for idea in summary['recommandations']:st.write('• '+idea)
 with st.expander('Évolution à froid, incidents et contrôles'):
  st.caption('Médianes par format, langue, ordre de grandeur du volume et réglages. Les évolutions nécessitent au moins trois essais sans cache dans chacune des versions comparées.')
  for key in ('profils','incidents','rejets'):
   if summary[key]:
    st.write(key.capitalize());st.dataframe(summary[key],hide_index=True,use_container_width=True)
  st.download_button('Exporter la synthèse',json.dumps(summary,ensure_ascii=False,indent=2).encode(),'statistiques.json',mime='application/json')
 st.subheader('Consulter un rapport')
 data={d['id']:d for d in rows}
 def title(i):
  d=data.get(i,{})
  return ' · '.join(str(d.get(x,'')) for x in ('date','version','format','src','dst','status'))+' · '+i[:6]
 uid=st.selectbox('Tentative (UTC)',list(data),format_func=title)
 d=data[uid]
 st.json(d,expanded=False)
 st.download_button('Télécharger le rapport technique',json.dumps(d,ensure_ascii=False,indent=1).encode(),uid+'.json',mime='application/json')
 with st.expander('Supprimer ce rapport'):
  remote=bool(t.mode and (t.path/_rel(d)).with_suffix('.sent').exists())
  also=remote and st.checkbox('Retirer aussi le fichier de la branche GitHub actuelle',key='remote'+uid)
  st.caption('Le fichier local sera retiré de la file. Les anciens commits GitHub restent dans l’historique. Le livre et sa traduction sont conservés.')
  if st.button('Confirmer la suppression',key='delete'+uid):
   try:t.remove(d,also);st.rerun()
   except SyncError as ex:st.warning(str(ex))
   except Exception:st.warning('Suppression impossible. Vérifiez la connexion et les droits.')

mode=st.sidebar.radio('Atelier',['Traduction','Glossaires','Conversion','Historique'])
if mode=='Historique':dashboard()
elif mode=='Conversion':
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
elif mode=='Glossaires':
 st.caption('Un glossaire impose une traduction pour un terme, ou interdit de le traduire (colonne « cible » vide) : noms propres, termes techniques, vocabulaire d’un auteur ou d’un domaine. '
  'Un terme écrit avec une majuscule est cherché en respectant la casse, une traduction imposée écrite avec une majuscule (Moi, Soi) la garde ; les formes fléchies des termes de 5 lettres ou plus sont reconnues (Wille, Willen). '
  'Chaque terme imposé est vérifié dans la traduction ; s’il manque, il est réimposé, sinon il est signalé dans le rapport. Colonnes « de » / « vers » : code de langue (deu_Latn, fr…) ou vide pour toutes.')
 names=glossary_names()
 c1,c2=st.columns([2,1])
 if st.session_state.get('gl_created') in names:st.session_state['gl_choice']=st.session_state.pop('gl_created')
 choice=c1.selectbox('Glossaire',['Nouveau glossaire…']+names,key='gl_choice')
 if choice=='Nouveau glossaire…':
  new_name=safe_name(c2.text_input('Nom',placeholder='ex. Philosophie, Médical, Projet X'))
  upload=st.file_uploader('Importer un fichier CSV / TSV (optionnel) : source ; cible ; de ; vers ; note',type=['csv','tsv','txt'])
  if st.button('Créer',disabled=not new_name or new_name in names):
   try:glossary_save(new_name,read_glossary(upload.getvalue()) if upload else []);st.session_state['gl_created']=new_name;st.rerun()
   except (ValueError,UnicodeDecodeError) as ex:st.error(f'Fichier illisible : {ex}')
 else:
  entries=glossary_load(choice)
  edited=st.data_editor([{k:e.get(k,'') for k in GLOSSARY_FIELDS} for e in entries] or [{k:'' for k in GLOSSARY_FIELDS}],num_rows='dynamic',use_container_width=True,key='ged'+choice,
   column_config={'source':st.column_config.TextColumn('source',help='Terme dans la langue originale'),'cible':st.column_config.TextColumn('cible',help='Traduction imposée ; vide = ne jamais traduire'),
                  'de':st.column_config.TextColumn('de',help='Langue source (vide = toutes)'),'vers':st.column_config.TextColumn('vers',help='Langue cible (vide = toutes)')})
  b1,b2,b3=st.columns(3)
  if b1.button('Enregistrer',type='primary'):
   glossary_save(choice,[{k:str(r.get(k) or '').strip() for k in GLOSSARY_FIELDS} for r in edited if str(r.get('source') or '').strip()]);st.toast('Glossaire enregistré')
  b2.download_button('Exporter (CSV)',write_glossary(entries),file_name=choice+'.csv')
  if b3.button('Supprimer ce glossaire'):(GLOSSARIES/(choice+'.csv')).unlink(missing_ok=True);st.rerun()
else:
 files=st.file_uploader('Documents source (un ou plusieurs)',type=FORMATS,accept_multiple_files=True)
 try:available=codes()
 except Exception as ex:st.error(f'Moteur indisponible : {ex}');st.stop()
 a,b=st.columns(2);src=a.selectbox('Langue originale',available,index=available.index('deu_Latn'),format_func=label);dst=b.selectbox('Langue cible',available,index=available.index('fra_Latn'),format_func=label)
 target=st.selectbox('Format de sortie',['Même format que le livre']+CONVERT_OUTPUT)
 has_specialist=(src,dst) in installed
 with st.expander('Options avancées'):
  gloss=st.selectbox('Glossaire',['Aucun']+glossary_names(),help='Termes imposés ou à ne jamais traduire. Gérez-les dans l’atelier « Glossaires ».')
  quality=st.radio('Mode',['Automatique','Rapide','Équilibré','Approfondi'],horizontal=True)
  st.caption('Automatique / Rapide : 1 hypothèse · Équilibré : 2 · Approfondi : 4'+(' (NLLB 1.3B si plus précis)' if big else '')+'. Le cache conserve les traductions entre les sessions.')
  choices=['Automatique','NLLB']+(['NLLB 1.3B'] if big else [])+(['OPUS-MT'] if has_specialist else [])
  selection=st.selectbox('Moteur',choices)
  auto=min(8,hw['physical'])
  threads=st.selectbox('CPU — threads',[auto,*sorted(set([1,2,4,8])-{auto})],help='Valeur proposée : cœurs physiques. PolyGLT mesure la répartition des calculs pendant une traduction assez longue.')
  bilingual=st.checkbox('Version bilingue (EPUB, HTML) : chaque paragraphe original suivi de sa traduction',help='Pour étudier ou relire. L’original est affiché en plus pâle ; la table des matières reste dans la langue cible.')
  ocr=st.checkbox('OCR des pages PDF numérisées',value=bool(ocr_backend()),disabled=not ocr_backend(),help=ocr_backend() or 'Aucun moteur OCR détecté')
  selected=dict(connections)
  if connections:
   if 'route_widget' not in st.session_state:st.session_state['route_widget']=st.session_state['choice_route']
   route=st.selectbox('Traitement',ROUTES,key='route_widget',on_change=remember_route,help='Automatique utilise uniquement les services que vous avez activés. Le moteur local prend le relais au besoin.')
   selected={k:v for k,v in connections.items() if route in ('Automatique',PROVIDERS[k]+' uniquement')}
   if st.session_state.get('save_route_error'):st.warning('Choix mémorisé pour cette session seulement.')
   if not selected and route not in ('Automatique','Hors ligne'):st.caption('Le service choisi est déconnecté. Traduction locale.')
  assistant=None;ready=True
  aid=st.selectbox('Relecture facultative',['Selon le traitement','IA locale','OpenAI par API'],help='Pour relire sans API, utilisez le fichier de relecture dans le rapport après traduction.')
  if aid!='Selon le traitement' and selected:st.caption('Cette relecture utilise la traduction locale. Groq et Microsoft sont désactivés pour ce travail.')
  if aid=='IA locale':
   st.caption('Seul le serveur sur cet ordinateur sera contacté. Choisissez un modèle installé hors ligne. Le serveur gère lui-même ses connexions.')
   server=st.selectbox('Serveur',['Ollama','LM Studio','Autre serveur compatible OpenAI'])
   port={'Ollama':11434,'LM Studio':1234}.get(server)
   if port is None:port=st.number_input('Port local',min_value=1,max_value=65535,value=8080)
   model=st.text_input('Nom du modèle installé',placeholder='Identifiant exact du modèle')
   ready=bool(model.strip())
   assistant=dict(mode='local',port=port,model=model.strip())
   st.caption('Relecture de 12 extraits au maximum par document. Si le serveur est indisponible, la traduction habituelle reste disponible.')
  elif aid=='OpenAI par API':
   import hashlib
   consent_id=hashlib.sha256(repr([(f.name,f.file_id) for f in files]+[src,dst,st.session_state.get('review_round',0)]).encode()).hexdigest()[:20]
   st.warning('Service payant distinct de ChatGPT. Au maximum 12 extraits originaux et traduits par fichier, dans la limite de 12 500 caractères. Aucune clé enregistrée dans les travaux.')
   model=st.text_input('Modèle OpenAI',value='gpt-5.4-mini')
   if model.strip()=='gpt-5.4-mini':st.caption('Exemple indicatif hors taxes · 4 000 jetons en entrée et 2 000 en sortie coûtent environ 0,012 USD au tarif standard de décembre 2026. Une seule requête par livre.')
   token=st.text_input('Clé API pour cet envoi',type='password',key='key_'+consent_id)
   consent=st.checkbox('J’autorise l’envoi de ces extraits à OpenAI pour les documents sélectionnés.',value=False,key='allow_'+consent_id,disabled=not files)
   ready=bool(token.strip() and model.strip() and consent)
   assistant=dict(mode='openai',model=model.strip(),key=token.strip(),consent=consent)
  if has_specialist and src=='deu_Latn' and st.button('Comparer les moteurs (sans cache)',disabled=busy()):
   samples=['Die Energiearbeit erfordert eine sorgfältige Vorbereitung.','Die Bedeutung der Formel hängt vom Zusammenhang ab.','Der Schüler liest das Buch und schreibt seine Beobachtungen auf.','Es ist wichtig, die einzelnen Schritte zu unterscheiden.','Die Übung wird am nächsten Morgen wiederholt.','Die Konzentration auf das Ziel bleibt während der gesamten Arbeit erhalten.']
   rows=[]
   try:
    for candidate in ('nllb','opus'):
     with st.spinner(f'Benchmark {candidate}…'):
      elapsed,speed,translations=benchmark(loader().get(candidate,threads,(src,dst)),src,dst,samples)
     rows.append({'Moteur':candidate,'Threads':threads,'Secondes':round(elapsed,2),'Segments/s':round(speed,2),'Exemple':translations[0]})
    st.session_state['benchmark']=rows
   except Exception as ex:st.error(str(ex))
  if 'benchmark' in st.session_state and has_specialist:
   rows=st.session_state['benchmark'];st.dataframe(rows)
   winner=max(rows,key=lambda row:row['Segments/s'])
   st.caption(f"Plus rapide sur cet échantillon : {winner['Moteur']}. Vérifiez aussi la qualité.")
 kind=engine_choice(src,dst,quality,installed,selection,big)
 if kind=='nllb13' and quality=='Approfondi':st.caption('NLLB 1.3B avec 4 hypothèses : le plus précis et le plus lent (~165 caractères/s mesurés sur 2 cœurs, environ 1 h pour un livre de 600 000 caractères). Le mode Équilibré est environ 4 fois plus rapide (mesuré en allemand → français).')
 if kind=='nllb13' and hw['free_gb'] is not None and hw['free_gb']<3.5:st.warning(f"NLLB 1.3B a besoin d’environ 3,6 Go de RAM et seuls {hw['free_gb']} Go sont disponibles : fermez d’autres applications, ou choisissez le mode Équilibré.")
 if (src,dst) in SPECIALISTS and not has_specialist:st.caption('Un moteur spécialisé plus rapide existe pour cette paire : installez-le depuis la bibliothèque de moteurs (barre latérale).')
 if any(Path(f.name).suffix.lower()=='.pdf' for f in files) and target in ('Même format que le livre','pdf'):
  st.caption('Les pages scannées sont reconnues et remises en page lorsque leur structure le permet. Les pages complexes sont conservées avec une traduction en annexe si elles sont lisibles.')
 if assistant or src==dst:selected={}
 launch='Traduire'
 if selected:
  names=' + '.join(PROVIDERS[k] for k in ('azure','groq') if k in selected)
  launch='Traduire avec '+names
  if len(selected)==2:
   st.caption('Microsoft reçoit le texte à traduire. Groq reçoit des extraits avec leur contexte pour relecture ou le texte court si Microsoft est indisponible. Repli local automatique.')
  elif 'groq' in selected:
   st.caption('Groq reçoit les textes courts à traduire. Pour les livres, le moteur local traduit et Groq relit les passages prioritaires avec de courts extraits voisins. Repli local automatique.')
  else:st.caption('Le texte à traduire est envoyé à Microsoft par lots. Repli local automatique.')
 elif connections and not assistant:st.caption('Hors ligne · aucun texte transmis.')
 if st.button(launch,disabled=not files or not ready,type='primary'):
  entries=glossary_load(gloss) if gloss!='Aucun' else []
  for f in files:
   queue().add(f.name,f.getvalue(),dict(kind=kind,threads=threads,pair=[src,dst],src=src,dst=dst,beam={'Automatique':1,'Rapide':1,'Équilibré':2,'Approfondi':4}[quality],ocr=ocr,bilingual=bilingual,target=('pdf' if target=='Même format que le livre' and Path(f.name).suffix.lower()=='.pdf' else target),glossary=entries,glossary_name='' if gloss=='Aucun' else gloss),assistant=assistant,services=selected)
  st.toast(f'{len(files)} document(s) ajouté(s) à la file')
  if assistant and assistant['mode']=='openai':
   st.session_state['review_round']=st.session_state.get('review_round',0)+1
   st.rerun()

 def jobs_panel(jobs):
  for j in reversed(jobs):
   jid=j['id'];done,total=j['done'],j['total'];el=j['elapsed']
   with st.container(border=True):
    head=f"**{j['name']}** · {j['status']} · {label(j['options']['src']).split(' ·')[0]} → {label(j['options']['dst']).split(' ·')[0]} · {ENGINE_NAMES.get(j['options']['kind'],'NLLB')}"
    if j.get('services'):
     head=head.rsplit(' · ',1)[0]+' · Auto · '+' + '.join(PROVIDERS.get(k,'') for k in j['services'])
    st.markdown(head)
    phase_active=j['status']=='en cours' and j.get('stage_total',0)>0
    if phase_active:
     page,count=j['stage_page'],j['stage_total']
     st.progress(min(1.,(page-1)/count),text=f"{j['phase']} · {page}/{count} · {int(el//60)} min {int(el%60):02d} s")
    elif j['status']=='en cours' and (not total or j.get('phase')):
     st.caption(j.get('phase') or 'Préparation du livre…')
    live=j.get('online_live') or {}
    if j['status']=='en cours' and live.get('total'):
     engine_live='Microsoft' if live.get('service')=='azure' else 'Groq'
     amount=live.get('accepted',0)
     measured=time.time()-live.get('start',time.time())
     details=f"{engine_live} · {amount:,} caractères source validés".replace(',',' ')
     if amount and measured>=3:details+=f" · {round(amount*60/measured):,} car/min".replace(',',' ')
     if live.get('eta_s') and 'reprise dans' not in j.get('phase',''):
      details+=f" · étape estimée à {max(1,round(live['eta_s']-(time.time()-live.get('at',time.time()))))} s restantes"
     st.caption(details)
     if live.get('month') is not None:
      txt=f"Microsoft {live.get('tier')} · {live['used']:,} car. ce travail · {live['month']:,} ce mois (estimation locale UTC)"
      if live.get('remaining') is not None:txt+=f" · solde estimé {live['remaining']:,}"
      st.caption(txt.replace(',',' '))
    if total and not phase_active and not live:
     fraction=min(1.,j.get('fraction',done/total))
     st.progress(fraction,text=f'{100*fraction:.1f} % · {done}/{total} passages')
     if j['status']=='en cours' and j.get('eta') and fraction<1:
      st.caption(f"Temps écoulé · {el/60:.1f} min   —   Encore environ {max(1,round(j['eta']))} s" if j['eta']<90 else f"Temps écoulé · {el/60:.1f} min   —   Encore environ {j['eta']/60:.1f} min")
     elif j['status']=='terminé':st.caption(f'Durée · {el:.1f} secondes' if el<90 else f'Durée · {el/60:.1f} minutes')
    if j['error']:st.error(j['error'])
    c=st.columns(4)
    if j['status'] in ('en cours','en attente') and c[0].button('Pause',key='p'+jid):queue().pause(jid);st.rerun()
    if j['status'] in ('en pause','interrompu','erreur','annulé') and c[0].button('Reprendre',key='r'+jid):queue().resume(jid,services=selected);st.rerun()
    if j['status'] in ('en cours','en attente','en pause','interrompu') and c[1].button('Annuler',key='c'+jid):queue().cancel(jid);st.rerun()
    if j['status']!='en cours' and c[2].button('Retirer',key='x'+jid):queue().remove(jid);st.rerun()
    if j['status']=='terminé' and Path(j['result']).is_file():
     c[3].download_button('Enregistrer',Path(j['result']).read_bytes(),file_name=Path(j['result']).name,key='d'+jid)
    rep=j.get('report') or {}
    network=rep.get('en_ligne') or {}
    if j['status']=='terminé' and rep.get('document',{}).get('characters') and el>0 and not rep.get('performance',{}).get('document_reused'):
     st.caption(f"Débit global, lecture et mise en page comprises · {round(rep['document']['characters']*60/el):,} car/min".replace(',',' '))
    if network and j['status']=='terminé':
     counts=rep.get('stats',{})
     summary=[]
     for key,title in [('Traduction Microsoft','Microsoft · passages traduits'),('Traduction Groq','Groq · passages traduits'),('Relecture Groq','Groq · passages relus'),('corrections Groq','corrections Groq')]:
      if counts.get(key):summary.append(f'{title} {counts[key]}')
     if summary:st.caption('   /   '.join(summary))
     elif not network.get('alertes'):
      st.caption('Traitement local · aucune proposition en ligne retenue.' if counts.get('requêtes Groq') or counts.get('requêtes Microsoft') else 'Traitement local · aucun passage compatible à envoyer.')
     for warning in network.get('alertes',[]):st.warning(warning)
    if rep.get('performance',{}).get('document_reused'):
     st.caption('Traduction locale vérifiée et réutilisée. Le rapport décrit la traduction initiale.')
    if rep.get('stats'):
     with st.expander('Rapport de contrôle'):
      s=rep['stats'];perf=rep.get('performance',{})
      if network:
       st.write(' → '.join(network.get('parcours',[])))
       if network.get('journal'):
        from collections import Counter
        reasons=Counter(e['service']+' · '+e['reason'] for e in network['journal'] if e['event']=='reject')
        if reasons:st.caption('Rejets · '+' / '.join(k+' × '+str(v) for k,v in reasons.items()))
        if s.get('Relecture Groq') or s.get('hors budget Groq'):
         st.caption(f"Groq · {s.get('inchangés Groq',0)} validés sans modification · {s.get('corrections Groq',0)} corrections retenues · {s.get('hors budget Groq',0)} hors sélection")
        for service in ('Microsoft','Groq'):
         if s.get('attente ms '+service):st.caption(f"{service} · {s['attente ms '+service]/1000:.1f} s d’attente cumulée")
        met=network.get('mesures',{})
        if met.get('remaining') is not None:st.caption(f"F0 · solde mensuel local estimé après ce travail · {met['remaining']:,} car. Autres applications et tests de connexion exclus.".replace(',',' '))
        if st.toggle('Journal des lots et contrôles',key='journal'+jid):st.dataframe(network['journal'],use_container_width=True,hide_index=True)
       if s.get('requêtes Groq') or s.get('cache Groq'):
        st.caption(f"Groq · {s.get('requêtes Groq',0)} requête(s) · {s.get('jetons Groq',0)} jetons indiqués · {s.get('cache Groq',0)} en cache · {s.get('passages écartés Groq',0)} écartés")
       if s.get('requêtes Microsoft') or s.get('cache Microsoft'):
        st.caption(f"Microsoft · {s.get('caractères Microsoft',0)} caractères · {s.get('cache Microsoft',0)} en cache · {s.get('passages écartés Microsoft',0)} écartés")
      if 'jetons entrée API' in s:
       cost=f" · environ {s['estimation USD']:.5f} USD hors taxes au tarif standard de décembre 2026" if 'estimation USD' in s else ''
       st.caption(f"API · {s['jetons entrée API']} jetons en entrée · {s['jetons sortie API']} en sortie{cost}")
      if s.get('relecture indisponible'):st.warning('Relecture indisponible. Traduction locale conservée. Vérifiez le modèle et la connexion choisie.')
      if s.get('aucun extrait à relire'):st.caption('Aucun extrait adapté à une relecture ciblée.')
      if s.get('extraits relus') or s.get('corrections appliquées') or s.get('corrections écartées'):
       st.write(f"Relecture · {s.get('extraits relus',0)} extraits relus par IA · {s.get('corrections appliquées',0)} corrections appliquées · {s.get('corrections écartées',0)} écartées")
      if perf.get('device')=='cuda':st.caption('Calcul local sur GPU NVIDIA')
      if perf.get('device_fallback'):st.caption('GPU indisponible. Le processeur a pris le relais.')
      elif perf.get('device')=='cpu':st.caption(f"Calcul local sur CPU · {perf.get('workers',1)} groupe(s)")
      st.write(f"Phrases traduites : {s.get('phrases',0)} · depuis le cache : {s.get('cache',0)} · copiées telles quelles (ponctuation, nombres) : {s.get('copiés',0)}")
      st.write(f"Reprises automatiques : {s.get('reprises',0)} · redécoupages : {s.get('redécoupages',0)} · secours NLLB : {s.get('secours NLLB',0)} · signalées : {s.get('signalés',0)} · laissées en langue source : {s.get('non traduits',0)}")
      if s.get('phrases approfondies') or s.get('choix multiples'):
       st.caption(f"Contrôle local · {s.get('phrases approfondies',0)} phrases réexaminées · {s.get('phrases révisées',0)} révisions · {s.get('alternatives retenues',0)} autres hypothèses retenues")
      if s.get('termes observés') or s.get('relectures avec contexte'):
       st.caption(f"Cohérence du livre · {s.get('termes observés',0)} termes récurrents · {s.get('termes harmonisés',0)} harmonisations · {s.get('variantes à vérifier',0)} variantes à vérifier · {s.get('relectures avec contexte',0)} relectures Groq avec contexte")
      if s.get('indices à vérifier'):
       st.caption('Les alertes de sens et de terminologie sont des indices. Une variante ou une négation reformulée peut être correcte.')
      if s.get('titres approfondis') or s.get('phrases courtes revérifiées') or s.get('phrases reliées entre pages'):
       st.caption(f"Titres approfondis · {s.get('titres approfondis',0)}   —   Phrases courtes revérifiées · {s.get('phrases courtes revérifiées',0)}   —   Raccords entre pages · {s.get('phrases reliées entre pages',0)}")
      if s.get('mots reconstitués') or s.get('renvois de sommaire'):
       st.write(f"Mots reconstitués · {s.get('mots reconstitués',0)}   —   Renvois de sommaire préservés · {s.get('renvois de sommaire',0)}")
      if s.get('pages OCR') or s.get('pages OCR en cache'):
       st.write(f"Reconnaissance de texte · {s.get('pages OCR',0)} nouvelles pages · {s.get('pages OCR en cache',0)} récupérées · {s.get('scans en place',0)} remises en page")
      if s.get('pages en place') or s.get('pages en annexe'):
       st.write(f"Pages traitées sur place · {s.get('pages en place',0)}   —   Pages traduites en annexe · {s.get('pages en annexe',0)}")
      if s.get('paragraphes mixtes') or s.get('paragraphes fusionnés'):
       st.write(f"Mises en forme replacées : {s.get('mises en forme replacées',0)} · non replacées (texte conservé, style perdu) : {s.get('mises en forme non replacées',0)}")
      if j['options'].get('glossary_name'):
       st.write(f"Glossaire « {j['options']['glossary_name']} » : termes respectés {s.get('termes du glossaire respectés',0)} (dont réimposés {s.get('termes du glossaire réimposés',0)}) · non appliqués {s.get('termes du glossaire non appliqués',0)}")
      if rep.get('pdf'):
       st.write('Pages PDF à vérifier');st.dataframe([{'Page':n['page'],'Motif':n['reason']} for n in rep['pdf']],use_container_width=True)
      if rep.get('issues'):
       st.dataframe([{'Type':i['type'],'Source':i['source'],'Sortie':i['sortie'],'Terme':i.get('terme','')} for i in rep['issues']],use_container_width=True)
       buf=io.StringIO();w=csv.writer(buf);w.writerow(['type','source','sortie','terme']);w.writerows([[i['type'],i['source'],i['sortie'],i.get('terme','')] for i in rep['issues']])
       st.download_button('Exporter les passages signalés (CSV)',buf.getvalue().encode('utf-8-sig'),file_name=Path(j['name']).stem+'_controle.csv',key='csv'+jid)
      else:st.caption('Aucun passage signalé.')
      if rep.get('relire'):
       st.write(f"À relire en priorité : {len(rep['relire'])} passage(s), les 5 % où le moteur est le moins sûr de lui (indicatif).")
       st.dataframe([{'Confiance':round(100*2.718281828**r['confiance']),'Source':r['source'],'Traduction':r['sortie']} for r in rep['relire']],use_container_width=True,height=220)
      st.download_button('Rapport complet (JSON)',json.dumps(rep,ensure_ascii=False,indent=1).encode('utf-8'),file_name=Path(j['name']).stem+'_rapport.json',key='json'+jid)
      preview=ROOT/'jobs'/(jid+'.pairs.json')
      source=ROOT/'jobs'/(jid+Path(j['name']).suffix.lower())
      if j['status']=='terminé' and preview.is_file() and source.is_file() and st.toggle('Relire avec un fichier, sans API',key='assist'+jid):
       o=j['options'];packet=review_packet(read_local_json(preview),o['src'],o['dst'],rep.get('issues',[]))
       if not packet['passages']:st.caption('Aucun passage compatible avec la relecture ciblée.')
       else:
        st.caption('Le fichier contient jusqu’à 12 extraits à vérifier. Relisez-le avant de le partager. Transmettez-le à votre assistant avec la demande « Suis la consigne et rends-moi le fichier JSON de corrections ». Importez sa réponse ici.')
        st.download_button('Exporter les extraits',json.dumps(packet,ensure_ascii=False,indent=2).encode(),file_name='relecture.json',key='out'+jid)
        revised=st.file_uploader('Corrections reçues',type=['json'],key='in'+jid)
        if revised:
         try:
          edits=read_edits(revised.getvalue(),packet)
          if not edits:st.info('Aucune correction proposée.')
          else:
           st.dataframe([{'Avant':row['proposition'],'Après':edits[row['id']]} for row in packet['passages'] if row['id'] in edits],use_container_width=True)
           if st.button('Créer une copie corrigée',key='rev'+jid):
            queue().add(j['name'],source.read_bytes(),o,assistant={'mode':'file','edits':edits,'base':read_local_json(preview)});st.rerun()
         except (ValueError,TypeError,RecursionError):st.error('Fichier invalide ou passages différents. Utilisez les extraits exportés depuis ce rapport.')

      if rep.get('performance'):
       perf=rep['performance']
       st.caption(f"Calcul du moteur principal · {perf.get('inference_seconds',0):.1f} s   —   Appels · {perf.get('inference_calls',0)}")
    if rep.get('terminologie') and st.toggle('Terminologie',key='t'+jid,help='Termes du glossaire et noms propres probables : cohérence dans tout le document'):
     st.caption('« respecté » : segments dont la traduction contient le terme imposé (glossaire) ou le nom inchangé (noms propres probables). Cochez des termes pour les ajouter à un glossaire ; cible vide = ne jamais traduire.')
     rows=st.data_editor([{'ajouter':False,'terme':r['terme'],'cible':'' if r['origine']!='glossaire' else r['traduction imposée'],'origine':r['origine'],'segments':r['segments'],'respecté':r['respecté']} for r in rep['terminologie']],
                         disabled=['terme','origine','segments','respecté'],use_container_width=True,key='te'+jid,height=260)
     g1,g2=st.columns([2,1])
     names=glossary_names()
     dest=g1.selectbox('Glossaire de destination',names+['Nouveau : '+Path(j['name']).stem],key='tg'+jid)
     if g2.button('Ajouter la sélection',key='ta'+jid):
      name=safe_name(dest.removeprefix('Nouveau : ')) or 'Glossaire'
      entries=glossary_load(name);known={e['source'] for e in entries}
      o=j['options']
      entries+=[{'source':r['terme'],'cible':(r['cible'] or '').strip(),'de':o['src'],'vers':o['dst'],'note':''} for r in rows if r['ajouter'] and r['terme'] not in known]
      glossary_save(name,entries);st.toast(f'Glossaire « {name} » : {len(entries)} entrées. « Retraduire » l’applique ; le cache rend la reprise rapide.')
      st.session_state['gl'+jid]=name
    regloss=st.session_state.get('gl'+jid) or j['options'].get('glossary_name')
    if j['status']=='terminé' and regloss and (ROOT/'jobs'/(jid+Path(j['name']).suffix.lower())).is_file() and st.button(f'Retraduire avec le glossaire « {regloss} » à jour',key='g'+jid):
     queue().again(jid,services=selected,glossary=glossary_load(regloss),glossary_name=regloss);st.rerun()
    pairs=ROOT/'jobs'/(jid+'.pairs.json')
    if j['status']=='terminé' and pairs.is_file() and st.toggle('Aperçu bilingue',key='b'+jid):
     data=[list(x)+[None]*(3-len(x)) for x in read_local_json(pairs)];c1,c2=st.columns([3,1])
     q=c1.text_input('Rechercher',key='q'+jid);low=c2.toggle('Moins sûres d’abord',key='o'+jid,help='Classement par confiance du moteur : aide à choisir quoi relire en premier.')
     if low:data=sorted(data,key=lambda x:x[2] if x[2] is not None else 0)
     rows=[{'Original':a,'Traduction':b,'Confiance':None if c is None else round(100*2.718281828**c)} for a,b,c in data if not q or q.lower() in a.lower() or q.lower() in b.lower()]
     st.dataframe(rows[:400],use_container_width=True,height=320,column_config={'Confiance':st.column_config.NumberColumn('Confiance',help='Probabilité moyenne des mots choisis par le moteur (%). Indicatif : une valeur basse signale une phrase à relire, pas une erreur certaine.')})
 recent=queue().list()
 if recent:
  st.subheader('File de traduction')
  st.caption('Les traductions continuent pendant que vous utilisez l’interface. Résultats enregistrés dans le dossier « traductions ».')
  def active_ids(jobs):return {j['id'] for j in jobs if j['status'] in ('en cours','en attente')}
  active=active_ids(recent)
  if active:
   # A tick updates progress only. Keep completed downloads and tables outside the fragment.
   @st.fragment(run_every=1)
   def active_panel():
    current=queue().list()
    if active_ids(current)!=active:st.rerun()
    jobs_panel([j for j in current if j['id'] in active][:15])
   active_panel()
  jobs_panel([j for j in recent if j['id'] not in active][-15:])
  if st.button('Ouvrir le dossier des traductions'):
   folder=str(ROOT/'traductions')
   try:
    if platform.system()=='Darwin':subprocess.Popen(['open',folder])
    elif platform.system()=='Windows':os.startfile(folder)
    else:subprocess.Popen(['xdg-open',folder])
   except Exception as ex:st.caption(f'Dossier : {folder} ({ex})')
