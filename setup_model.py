"""Download and verify translation models.
  python setup_model.py                                   NLLB-200 (universal engine)
  python setup_model.py --specialist deu_Latn fra_Latn    one specialised OPUS-MT engine
  python setup_model.py --opus                            German -> French (kept for compatibility)
  python setup_model.py --nllb13                          NLLB-200 1.3B (optional, higher quality, ~1.4 GB, ~3.6 GB RAM)
A specialised model is marked ready only after a real test translation succeeded."""
from pathlib import Path
import os,sys
os.environ.pop('HF_HUB_OFFLINE',None)
os.environ.pop('TRANSFORMERS_OFFLINE',None)
os.environ['HF_HUB_DISABLE_PROGRESS_BARS']='0'
from huggingface_hub import snapshot_download
from huggingface_hub.utils import enable_progress_bars
root=Path(__file__).resolve().parent
enable_progress_bars()
SAMPLES={'deu':'Guten Morgen.','fra':'Bonjour à tous.','eng':'Good morning.','spa':'Buenos días.','ita':'Buongiorno a tutti.','arb':'صباح الخير.'}

def specialist(src,dst):
 from core import Engine,SPECIALISTS
 spec=SPECIALISTS.get((src,dst))
 if not spec:sys.exit(f'Aucun moteur spécialisé pour {src} → {dst}')
 target=root/'model'/spec['dir']
 print(f"Téléchargement {spec['repo']} (~{spec['size']} Mo)…",flush=True)
 snapshot_download(spec['repo'],revision=spec['rev'],local_dir=target,allow_patterns=['*.json','*.spm','*.txt','model.bin'],max_workers=2)
 e=Engine(target,root/'cache.sqlite3',kind='opus',pair=(src,dst))
 out=e.translate(SAMPLES.get(src[:3],'Test.'),src,dst,1)
 print('Test :',out,flush=True)
 if not out.strip():sys.exit('Test de traduction vide : moteur non validé')
 (target/'ready').write_text(spec['rev'])

def nllb13():
 from core import Engine,NLLB13
 target=root/'model'/NLLB13['dir']
 print(f"Téléchargement {NLLB13['repo']} (~{NLLB13['size']} Mo)…",flush=True)
 snapshot_download(NLLB13['repo'],revision=NLLB13['rev'],local_dir=target,allow_patterns=['*.json','model.bin'],max_workers=2)
 print('Chargement du moteur (préparation du vocabulaire latin)…',flush=True)
 e=Engine(target,root/'cache.sqlite3','nllb',2)
 out=e.translate('Das Buch liegt auf dem Tisch.','deu_Latn','fra_Latn',1)
 print('Test :',out,flush=True)
 if not out.strip() or e.untranslated:sys.exit('Test de traduction vide : moteur non validé')
 (target/'ready').write_text(NLLB13['rev'])

if '--nllb13' in sys.argv:
 nllb13();sys.exit(0)
if '--specialist' in sys.argv:
 i=sys.argv.index('--specialist');specialist(sys.argv[i+1],sys.argv[i+2]);sys.exit(0)
if '--opus' in sys.argv:
 specialist('deu_Latn','fra_Latn');sys.exit(0)
print('Téléchargement / vérification du modèle NLLB (barres par fichier : taille, vitesse, ETA).',flush=True)
snapshot_download('Adom4600/nllb-200-distilled-600M-ct2-int8',revision='45fca03',local_dir=root/'model',allow_patterns=['*.json','*.model','model.bin'],max_workers=2)
print('Chargement du moteur local…',flush=True)
from core import Engine
engine=Engine(root/'model',root/'cache.sqlite3')
print('Test linguistique 1/1 : allemand → français…',flush=True)
print('Résultat :',engine.translate('Guten Morgen.','deu_Latn','fra_Latn'),flush=True)
