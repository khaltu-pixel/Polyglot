from pathlib import Path
import os
os.environ.pop('HF_HUB_OFFLINE',None)
os.environ['HF_HUB_DISABLE_PROGRESS_BARS']='0'
from huggingface_hub import snapshot_download
from huggingface_hub.utils import enable_progress_bars
root=Path(__file__).resolve().parent
enable_progress_bars()
print('Téléchargement / vérification du modèle NLLB (barres par fichier : taille, vitesse, ETA).',flush=True)
snapshot_download('Adom4600/nllb-200-distilled-600M-ct2-int8',revision='45fca03',local_dir=root/'model',allow_patterns=['*.json','*.model','model.bin'],max_workers=2)
print('Chargement du moteur local…',flush=True)
from core import Engine
engine=Engine(root/'model',root/'cache.sqlite3')
print('Test linguistique 1/1 : allemand → français…',flush=True)
print('Résultat :',engine.translate('Guten Morgen.','deu_Latn','fra_Latn'),flush=True)
