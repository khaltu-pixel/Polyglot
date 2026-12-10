POLYGLOT 0.3 — COSMOS — usage personnel non commercial
Python 3.11 recommandé. Windows : install_windows.bat puis launch_windows.bat. Mac : install_mac.command puis launch_mac.command (si nécessaire ouvrir Terminal et lancer bash suivi du chemin du fichier). Internet requis pour installer les dépendances et le modèle (~650 Mo). Ensuite le serveur local écoute uniquement 127.0.0.1. Aucun compte/API. Le modèle est une conversion tierce de NLLB-200, licence CC BY-NC 4.0, dépôt Adom4600/nllb-200-distilled-600M-ct2-int8. Le script d'installation effectue un essai réel allemand-français. Si cet essai échoue, ne pas considérer le moteur comme installé correctement.
PDF -> TXT (pas de conservation de mise en page), EPUB -> EPUB (ressources conservées, texte traduit par nœud XML, limites de contexte et de mise en page), TXT -> TXT. OCR facultatif : installer Tesseract et les données deu+eng+fra séparément. Cache SQLite local, relancer le même document pour réutiliser les segments. Pas de garantie linguistique, notamment pour les langues peu dotées. Les tests inclus utilisent une fonction factice, pas le modèle. Windows/macOS et interface non exécutés dans le conteneur. Pas de binaire autonome.

V0.3 : interface cosmique CSS, 110 étoiles, 4 météores, planète flottante, mode mouvement réduit. Aucun asset réseau. Tests documentaires : 9/9 réussis. Rendu Streamlit non testé (dépendance absente du conteneur).

POLYGLOT 1.0 — moteur spécialisé et CPU
- Conservez model/, .venv/ et cache.sqlite3 en remplaçant les fichiers du programme.
- Centre de contrôle : Installer OPUS-MT (~155 Mo, connexion requise une fois).
- Automatique/Rapide : OPUS-MT allemand → français si installé ; NLLB sinon.
- Équilibré/Approfondi : NLLB par défaut ; choix manuel possible.
- Le nombre de threads est réglé d'après les cœurs physiques sur macOS.
- Comparer les moteurs : même échantillon, cache temporaire, temps d'inférence et exemple.
- Chaque moteur garde son propre cache ; reprendre avec les mêmes paramètres réutilise les lots terminés.
- Calibre 7.26 pour macOS Ventura ; inutile pour EPUB → EPUB.
- OPUS-MT provient de Helsinki-NLP, conversion CTranslate2 de michaelfeil (Apache 2.0).
