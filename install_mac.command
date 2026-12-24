#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
trap 'echo "Installation interrompue. Relancez ce fichier pour reprendre."' ERR
PY=""
for candidate in python3.11 python3.12 /usr/local/bin/python3.11 /opt/homebrew/bin/python3.11; do
 if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; assert sys.version_info[:2] in [(3,11),(3,12)]'; then PY="$candidate"; break; fi
done
if [ -z "$PY" ]; then
 echo 'Python 3.11 ou 3.12 requis. Installez Python 3.11 depuis python.org puis relancez.'
 open https://www.python.org/downloads/release/python-3119/
 exit 1
fi
echo '[1/3] Environnement Python compatible'
if [ -d .venv ] && ! .venv/bin/python -c 'import sys; assert sys.version_info[:2] in [(3,11),(3,12)]'; then mv .venv ".venv-old-$(date +%s)"; fi
"$PY" -m venv .venv
echo '[2/3] Bibliothèques précompilées (aucune compilation)'
.venv/bin/python -m pip install --only-binary=:all: -r requirements.txt
echo '[3/3] Téléchargement et test du moteur'
.venv/bin/python -u setup_model.py
mkdir -p "$HOME/Desktop"
if [ -e "$HOME/Desktop/PolyGLT.command" ]; then echo "Raccourci PolyGLT déjà présent."; exit 0; fi
printf '#!/bin/bash\nexec %q\n' "$PWD/launch_mac.command" > "$HOME/Desktop/PolyGLT.command"
chmod +x "$HOME/Desktop/PolyGLT.command"
echo 'Installation terminée. Raccourci PolyGLT sur le bureau.' 
