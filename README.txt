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

POLYGLOT 1.1.0 — fiabilité, phrases entières, bibliothèque de moteurs
Mise à jour : Centre de contrôle → Rechercher une mise à jour. model/, .venv/, cache.sqlite3 sont conservés. Aucune nouvelle dépendance.
- Traduction phrase par phrase : les paragraphes sont découpés en phrases (abréviations allemandes, initiales, ordinaux protégés). NLLB ne saute plus de phrases dans les longs paragraphes.
- Mots mis en forme (italique, Sperrschrift, gras) : la phrase entière est traduite, puis la mise en forme est replacée. Si elle ne peut pas l'être, le texte est gardé et seule la mise en forme est perdue (compté dans le rapport). Ancres, numéros de page et appels de note sont conservés.
- DOCX/PPTX : les fragments de mots créés par Word (« Ener » + « giearbeit ») sont réunis avant traduction. Markdown : emphase, liens et paragraphes traduits. SRT : chaque sous-titre traduit d'un bloc.
- Ponctuation : „ “ « » – sont inconnus des deux moteurs ; ils sont normalisés pour le modèle puis la typographie de la langue cible est restaurée (« » en français).
- Garde-fous : ponctuation et nombres seuls ne sont jamais envoyés au modèle (ils produisaient du texte inventé). Chaque phrase est contrôlée (sortie tronquée, répétitions, ajout, omission, nombres manquants) ; en cas de problème : nouvelle tentative, puis redécoupage, sinon la phrase originale est conservée et signalée. Une traduction inventée n'est jamais gardée.
- File de traduction : plusieurs fichiers, traitement en arrière-plan (un clic dans l'interface n'interrompt plus la traduction), pause, reprise, annulation, reprise après fermeture de l'application. Résultats dans le dossier traductions/.
- Rapport de contrôle par document (phrases reprises, signalées, laissées en langue source, export CSV) et aperçu bilingue.
- Bibliothèque de moteurs OPUS-MT (~150-170 Mo chacun, installables et supprimables) : allemand↔français, anglais↔français, espagnol↔français, italien→français, arabe↔français. Les autres paires (dont portugais, français→italien, langues africaines) utilisent NLLB. Un seul modèle est chargé en mémoire à la fois.
- Diagnostic matériel (cœurs, RAM, AVX2, disque). EPUB : langue écrite en code BCP 47 (fr), DOCTYPE conservé, mimetype conforme.
- Le cache v3 est au niveau de la phrase : les traductions de la 1.0 ne sont pas réutilisées (la segmentation a changé).
Mesures et limites : voir BENCHMARKS.md sur GitHub. Les mesures ont été faites sur un processeur Xeon limité à 2 cœurs et AVX2, pas sur le MacBook 2017 : les durées réelles y seront différentes.
Moteurs OPUS-MT : Helsinki-NLP (CC BY 4.0), conversions CTranslate2 de michaelfeil et ooeoeo (Apache 2.0).
