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

POLYGLOT 1.3.3 — PDF (scannés ou non) : texte reconstruit avant traduction, OCR plus rapide
Mise à jour : Centre de contrôle → Rechercher une mise à jour. model/, .venv/, cache.sqlite3, glossaires/ sont conservés. Aucune nouvelle dépendance.
- Le texte d'un PDF est reconstruit avant d'être traduit, pour toutes les langues : les en-têtes et pieds de page répétés et les numéros de page sont retirés (avant, ils étaient traduits au milieu des phrases) ; une phrase coupée par un changement de page est traduite entière (avant : deux morceaux traduits séparément) ; les lignes forment des paragraphes (plus de retours à la ligne au milieu des phrases) ; les intertitres restent à part ; les mots coupés en fin de ligne sont recollés (WLAN-Türklingel, emotional dependence).
- Prudence : un titre de chapitre (Chapter 1, Chapter 2…) n'est jamais pris pour un en-tête, car son numéro ne suit pas la pagination ; une ligne qui se termine comme une phrase n'est jamais retirée. Mieux vaut un en-tête oublié qu'une ligne de texte perdue.
- Mesuré sur 8 PDF de test (anglais, français, allemand, espagnol ; couche texte et scan) : en-têtes traduits 43–51 par document → 0 ; phrases arrivant entières au moteur 90,6–95,8 % → 99,2–99,8 % (couche texte) et 84,7–93,7 % → 90,3–98,1 % (scans : le reste est dû aux erreurs de lecture de l'OCR) ; aucun titre perdu. Qualité de traduction mesurée contre des traductions humaines : +0,1 à +0,26 chrF (peu de phrases sont concernées, mais ce sont celles qui étaient incompréhensibles).
- Pages scannées lues en parallèle (2 à la fois) et Tesseract limité à un fil par page (avant : engorgement) : PDF scanné de 97 pages, 596 s → 188 s au total, dont lecture 553 s → 138 s (2 cœurs).
- Le texte lu par OCR est gardé sur l'ordinateur (dossier ocr-cache/, jamais publié) : reprendre, annuler puis relancer, ou retraduire un PDF scanné ne relit plus les pages (livre scanné de 202 pages : 125 s → 5 s).
- File de traduction : la lecture OCR a sa propre barre de progression ; l'estimation du temps restant ne compte plus la durée de l'OCR (avant, l'OCR lent faisait croire à une traduction lente et l'estimation était fausse).
- Vitesse de traduction proprement dite : inchangée (mesurée, à ± 5 %).
- Non testé sur Mac dans cette version : la lecture Apple Vision de deux pages à la fois (testée ici avec Tesseract).

POLYGLOT 1.3.2 — mise à jour possible même si raw.githubusercontent.com est bloqué
- Si le réseau bloque raw.githubusercontent.com (« No route to host »), la mise à jour passe par api.github.com. Chaque fichier reste vérifié par son empreinte SHA-256.
- Mise à jour depuis le Terminal, si le bouton échoue : dans le dossier de POLYGLOT, .venv/bin/python updater.py

POLYGLOT 1.3.1 — moteurs accélérés et plus justes
- Plus rapide, même qualité (FLORES, écarts ≤ 0,13 chrF) : lots de 128 phrases au lieu de 64, passes de 1 024 segments, tokenisation mémorisée, décodage du texte 4 à 15 fois plus rapide (sortie identique). Livre complet allemand → français : NLLB 527 s → 451 s (−14,5 % ; −27 % depuis la 1.2.0), OPUS 107–111 s → 97–102 s. RAM : +0,05 à +0,09 Go.
- Contrôle des nombres plus juste : « 11:35 pm » → « 23h35 », « 1200 GMT » → « 12h00 », « about 40 » → « une quarantaine » ne sont plus pris pour des erreurs. Moins de retraductions inutiles (tc-big anglais → français : 9 → 3 reprises, −11 % de temps) et moins de phrases signalées à tort. Une vraie omission (« 15 miles » disparu) reste signalée.
- Typographie française : espace insécable avant : ; ! ? (« Il a dit : »), y compris pour les traductions déjà en cache ; les heures (10:30) et adresses web ne sont pas touchées.
- Une reprise de phrase n'a plus droit à la longueur maximale que si la première réponse était tronquée : une boucle s'arrête plus tôt.
- Mesurés et non retenus : plus d'hypothèses ou pénalités (répétition, longueur) pour OPUS (≤ +0,5 chrF pour 2 fois plus de temps), décodage MBR (+0,7 chrF mais 2,3 fois plus lent), combinaison OPUS + NLLB par consensus (−0,1 à +1,0 chrF selon la paire, deux modèles en mémoire), option GEMM « packed » de CTranslate2 (résultats contradictoires).

POLYGLOT 1.3.0 — moteurs plus précis, version bilingue, phrases à relire
Mise à jour : Centre de contrôle → Rechercher une mise à jour. model/, .venv/, cache.sqlite3, cpu-profiles.json, glossaires/ sont conservés. Aucune nouvelle dépendance.
- Anglais ↔ français : nouveaux moteurs OPUS-MT « tc-big » (~230 Mo chacun), nettement plus précis (chrF 72,2 au lieu de 68,4 en anglais → français ; 67,7 au lieu de 65,2 en français → anglais), un peu plus lents mais encore 3 à 4 fois plus rapides que NLLB. À installer depuis la bibliothèque ; les anciens moteurs anglais peuvent y être supprimés.
- Moteur haute qualité facultatif NLLB 1.3B (~1,4 Go, ~3,6 Go de RAM) : mêmes 200 langues, +0,7 à +2,5 chrF mesurés face à NLLB 600M sur les 12 paires testées (lingala, kikongo, swahili compris). Utilisé en mode « Approfondi » seulement là où il bat le moteur spécialisé d'au moins 0,5 chrF, ou choisi à la main. Déconseillé si moins de 8 Go de RAM.
- NLLB plus rapide (~20 %) quand la source et la cible s'écrivent en alphabet latin : la sortie est limitée aux mots latins (carte de vocabulaire construite localement, rien n'est téléchargé), sans perte de qualité mesurée ; les citations grecques ou cyrilliques restent possibles.
- Version bilingue (EPUB, HTML) : chaque paragraphe original, en plus pâle, suivi de sa traduction.
- « À relire en priorité » : chaque phrase reçoit un indice de confiance du moteur ; le rapport liste les 5 % les moins sûres et l'aperçu bilingue peut les trier en premier. Mesuré : les 10 % les moins sûres sont nettement moins bonnes (8 à 12 points chrF de moins que la moyenne).
- PDF : les mots coupés en fin de ligne (« Erkennt-\nnis ») sont recollés ; adresses web : la ponctuation finale n'en fait plus partie.
- Typographie : « possible », mais (et non « possible , » mais) — corrigé aussi pour les traductions déjà en cache.
- Testés et non retenus : moteurs OPUS-MT français ↔ lingala, kikongo, swahili (7 à 18 points chrF sous NLLB).
Licences : tc-big = Helsinki-NLP (CC BY 4.0), conversion CTranslate2 craftwise (aucune licence déclarée par le dépôt de conversion) ; NLLB 1.3B = Meta (CC BY-NC 4.0), conversion OpenNMT. Révisions figées, téléchargées uniquement à la demande.

POLYGLOT 1.2.0 — glossaires, phrases entières, bibliothèque de moteurs
Mise à jour : Centre de contrôle → Rechercher une mise à jour. model/, .venv/, cache.sqlite3, cpu-profiles.json, glossaires/ sont conservés. Aucune nouvelle dépendance.
Conservé de la 1.1.1 : OCR Apple Vision (macOS, sans installation) puis Tesseract, pages PDF illisibles marquées [PAGE n — …] au lieu d'être perdues, calibrage CPU automatique mémorisé, secours NLLB pour les phrases qu'un moteur spécialisé n'arrive pas à traduire, éléments protégés.
- Glossaires universels (atelier « Glossaires ») : pour n'importe quelle paire de langues et n'importe quel domaine. Une entrée « source → cible » impose une traduction ; une cible vide interdit de traduire le terme (noms propres). Import/export CSV. Un terme écrit avec une majuscule est cherché en respectant la casse et une traduction imposée écrite avec une majuscule (Moi, Soi) doit la garder ; les formes fléchies sont reconnues (Wille, Willen, Willens). Chaque terme imposé est vérifié dans la traduction : s'il manque, il est réimposé (réécriture de la phrase source, puis remplacement direct), sinon le passage est signalé dans le rapport. Aucun glossaire n'est fourni d'office.
- Protections automatiques : adresses web et e-mail, identifiants (ISO-9001), ISBN/DOI, expressions symboliques (AbC+DeF) et suites de lettres (I-A-O, A-U-M) ne passent jamais par le moteur ; elles sont remises à l'identique. Les nombres sont contrôlés dans chaque phrase.
- Rapport « Terminologie » : chaque terme du glossaire avec son taux de respect dans tout le document, et les noms propres probables (sauf en allemand, où tous les noms communs ont une majuscule) avec le nombre de fois où ils sont restés inchangés. Cochez-les pour les ajouter à un glossaire, puis « Retraduire » : les phrases déjà traduites viennent du cache.
- Traduction phrase par phrase : les paragraphes sont découpés en phrases (abréviations allemandes, initiales, ordinaux protégés). NLLB ne saute plus de phrases dans les longs paragraphes.
- Mots mis en forme (italique, Sperrschrift, gras) : la phrase entière est traduite, puis la mise en forme est replacée. Si elle ne peut pas l'être, le texte est gardé et seule la mise en forme est perdue (compté dans le rapport). Ancres, numéros de page et appels de note sont conservés.
- DOCX/PPTX : les fragments de mots créés par Word (« Ener » + « giearbeit ») sont réunis avant traduction. Markdown : emphase, liens et paragraphes traduits. SRT : chaque sous-titre traduit d'un bloc.
- Ponctuation : „ “ « » – sont inconnus des deux moteurs ; ils sont normalisés pour le modèle puis la typographie de la langue cible est restaurée (« » en français).
- Garde-fous : ponctuation et nombres seuls ne sont jamais envoyés au modèle (ils produisaient du texte inventé). Chaque phrase est contrôlée (sortie tronquée, répétitions, ajout, omission, nombres manquants) ; en cas de problème : nouvelle tentative, puis redécoupage, sinon la phrase originale est conservée et signalée. Une traduction inventée n'est jamais gardée.
- File de traduction : plusieurs fichiers, traitement en arrière-plan (un clic dans l'interface n'interrompt plus la traduction), pause, reprise, annulation, reprise après fermeture de l'application. Résultats dans le dossier traductions/.
- Rapport de contrôle par document (phrases reprises, signalées, laissées en langue source, glossaire, pages PDF non lues, export CSV et JSON) et aperçu bilingue.
- Bibliothèque de moteurs OPUS-MT (~150-170 Mo chacun, installables et supprimables) : allemand↔français, anglais↔français, espagnol↔français, italien→français, arabe↔français. Les autres paires (dont portugais, français→italien, langues africaines) utilisent NLLB. Un seul modèle est chargé en mémoire à la fois, sauf le secours NLLB, chargé uniquement si une phrase échoue avec le moteur spécialisé.
- Diagnostic matériel (cœurs, RAM, AVX2, disque). EPUB : langue écrite en code BCP 47 (fr), DOCTYPE conservé, mimetype conforme.
- Le cache v4 est au niveau de la phrase : les traductions des versions précédentes ne sont pas réutilisées (la segmentation a changé). Un document déjà traduit sera donc retraduit une fois.
Mesures et limites : voir BENCHMARKS.md sur GitHub. Les mesures ont été faites sur un processeur Xeon limité à 2 cœurs et AVX2, pas sur le MacBook 2017 : les durées réelles y seront différentes.
Moteurs OPUS-MT : Helsinki-NLP (CC BY 4.0), conversions CTranslate2 de michaelfeil et ooeoeo (Apache 2.0).
