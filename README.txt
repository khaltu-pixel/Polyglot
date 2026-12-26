PolyGLT 1.9.0 — Traduction automatique de livres et de documents

Prise en main
1. Déposez le livre et indiquez la langue de départ et la langue d’arrivée.
2. Gardez « Même format que le livre » ou choisissez un autre format.
3. Cliquez sur « Traduire ». Le résultat est enregistré dans le dossier traductions.
   Gardez le programme ouvert pendant le traitement. Après un arrêt, utilisez
   « Reprendre » pour réutiliser les lots sauvegardés. Les options avancées
   restent facultatives.

Mise à jour
Quand la file est au repos, ouvrez le Centre de contrôle dans la barre latérale.
Cliquez sur « Rechercher une mise à jour », puis « Installer la mise à jour ».
Fermez et relancez PolyGLT avec le raccourci habituel. Aucun nouveau paquet
n’est requis. Le cache, les modèles, les travaux et les glossaires sont conservés.
Les réglages de vitesse peuvent être mesurés à nouveau au premier usage.

Première installation
Sur Mac, lancez install_mac.command avec Python 3.11 ou 3.12. Sous Windows,
lancez install_windows.bat. Une connexion est nécessaire pour télécharger
les dépendances et les modèles, ainsi que pour les mises à jour.
Sans service activé, la traduction est locale. Les fichiers d’origine, les
résultats, le cache et les rapports peuvent contenir du texte privé.
Ne les ajoutez pas à un dépôt partagé. Usage personnel non commercial avec
NLLB-200, sous licence CC BY-NC 4.0. Les autres moteurs ont leurs propres licences.

Nouveautés en 1.9
• Utilisez le mode automatique comme avant. Sur ordinateur, les moteurs
  comparent des hypothèses déjà calculées et consacrent une seconde recherche
  à certaines phrases incertaines. Des contrôles ciblent les écarts de chiffres,
  les signes moins, les négations et certains sigles. Les langues et tournures
  couvertes varient. Une alerte appelle une relecture.
• Les traductions récurrentes servent de repères à l’intérieur du livre.
  Un glossaire explicite reste prioritaire. En mode local rapide, un second
  décodage peut harmoniser un terme isolé si le modèle confirme la variante
  et conserve le reste de la phrase. La préférence disparaît en fin de travail.
• Si Groq est activé pour la relecture, il peut aussi recevoir les extraits
  voisins admissibles (90 caractères de chaque côté), des indices de contrôle
  et des correspondances observées dans le livre. Le contexte est compris
  dans le budget du lot. Les relectures liées à un autre contexte sont
  recalculées. Les rapports techniques excluent les extraits et les termes.
• Les modèles installés restent inchangés. Aucun abonnement supplémentaire.
  Le cache local conserve les résultats ordinaires et réexamine sélectivement
  les entrées anciennes signalées ou suspectes. Un livre déjà exporté reste
  intact. Lancez une nouvelle traduction pour appliquer les nouveaux contrôles.

Historique et confidentialité
• Dans Atelier → Historique, consultez les performances et les incidents.
  Chaque tentative produit un rapport technique local, même en cas de pause,
  d’annulation ou d’échec. Après une fermeture brutale, relancez PolyGLT pour
  enregistrer l’interruption avec les dernières mesures disponibles.
  Le dossier rapports/année/mois/version contient ces fichiers JSON.
• Ces rapports excluent le texte, les noms de fichiers, les chemins et les clés.
  Ils incluent dates UTC, langues, volumes, réglages et mesures techniques.
  Les rapports de contrôle des livres restent distincts et ne sont jamais
  synchronisés par cette fonction. Une validation automatique ne prouve pas
  qu’une traduction est fidèle.
• Sous Confidentialité et synchronisation privée, désactivez la collecte si
  nécessaire. Les envois sont désactivés à l’installation. Une fois activés,
  ils incluent aussi l’historique technique local et les travaux hors ligne.
  Les envois reprennent en arrière-plan quand PolyGLT est ouvert et connecté.
• Avec GitHub CLI déjà connecté, utilisez le bouton pour créer ou relier le
  dépôt personnel privé PolyGLT-Telemetry. Sinon, sur Mac et Windows, suivez
  les deux liens pour créer ce dépôt privé avec un README et un jeton limité
  à ce seul dépôt avec Contents en lecture et écriture. Collez le jeton
  uniquement dans le champ dédié de PolyGLT. Le coffre système le protège.
  Autorisez l’accès au dépôt privé dans la connexion GitHub de ChatGPT si
  vous souhaitez lui demander d’analyser les rapports lors d’une autre session.
• L’option Supprimer ce rapport permet aussi de retirer sa copie de la branche
  courante si elle a été synchronisée et si le dépôt est connecté. Les commits
  GitHub restent dans son historique. Les envois engagés peuvent se terminer.

Connexion facultative à Groq et Microsoft
1. Ouvrez la barre latérale puis « Connexions · Groq et Microsoft ».
2. Dans Groq, collez la clé dans « Clé Groq ». Utilisez « Tester et activer
   Groq ». Le test envoie une courte phrase fictive en anglais et vérifie
   le résultat français. Gardez Microsoft déconnecté si vous ne l’utilisez pas.
3. Déposez le livre et choisissez les langues et le format comme d’habitude.
   Le bouton indique les services choisis. Le mode automatique est présélectionné
   après la première activation. Un choix hors ligne antérieur reste prioritaire.
4. Si vous souhaitez ensuite utiliser Microsoft, créez une ressource Translator
   et indiquez sa clé ainsi que sa région, par exemple westeurope. Pour une
   ressource globale, laissez la région vide. Utilisez « Tester et activer Microsoft ».
   Vérifiez le niveau de la ressource et les limites de votre compte.

Comment le mode automatique travaille
• Groq seul traduit directement les documents courts éligibles avec GPT-OSS 120B.
  Le seuil est de 5 500 caractères de texte admissible et 36 passages distincts,
  chacun de 2 300 caractères au maximum. Le découpage se fait aux frontières
  des phrases quand c’est possible. Sur un livre plus long, le moteur local
  traduit d’abord, puis Groq relit en priorité les passages signalés et incertains.
  Le budget de relecture varie de 3 à 18 appels selon le volume. Un lot
  contient au plus 16 passages et 4 650 caractères, versions source et cible
  et éventuels indices de contexte compris. Une validation sans changement est distinguée d’une correction.
• Microsoft reçoit jusqu’à 1 000 textes par lot, avec un maximum de 16 650
  caractères en F0 et 40 000 en S1 à S4. Le profil gratuit est présélectionné.
  Conservez la région de la ressource et choisissez un profil payant uniquement
  si votre abonnement a changé. Aucun changement de contrat dans PolyGLT.
  En F0, les envois s’adaptent aux caractères déjà soumis sur 60 secondes
  et une heure. Deux lots rapprochés peuvent être suivis d’une attente.
  PolyGLT peut avancer le travail local indépendant pendant cette période.
  Les profils payants autorisent deux requêtes simultanées dans le budget.
  Si l’alignement Microsoft est exploitable, PolyGLT l’utilise pour replacer
  les styles. Un repérage ambigu reste signalé. Vérifiez le rapport du livre.
  Les passages contenant des éléments protégés ou des termes de glossaire
  reconnus restent traités en local. Les formats sont reconstruits sur l’ordinateur.
• Une réponse vide, mal alignée ou présentant des écarts de chiffres ou de
  longueur suspects est écartée. PolyGLT utilise alors la version du premier
  moteur ou lance la traduction locale pour les seuls passages manquants.
  Les résultats valides sont mémorisés séparément pour chaque service.
  Le rapport précise le parcours, les alertes et le nombre de passages retenus.
• Le suivi indique les débits, les estimations de délai et le motif des pauses.
  Un HTTP 429 signale une limitation temporaire. PolyGLT respecte Retry-After,
  conserve le délai après redémarrage et prévoit jusqu’à cinq tentatives
  par lot, sous réserve des budgets disponibles. En cas d’attente prolongée,
  le moteur local peut prendre le relais sur certains lots. Les lots suivants
  peuvent revenir à Microsoft. Le code 403001 signale un quota gratuit épuisé.
  Un problème de clé, de région ou de réseau a son propre diagnostic. Pendant une pause, la requête engagée peut se terminer. Après un
  redémarrage, la reprise utilise uniquement les services du travail initial
  qui sont encore autorisés et connectés. Les autres passages sont traités localement.

Données et coût
• Seuls les services activés reçoivent du texte. Ils peuvent recevoir tout le
  texte d’un document court ou, pour Microsoft, le texte du livre par lots.
  Groq reçoit également les propositions de traduction pour la relecture.
  Le fichier, son nom, ses illustrations et les clés des autres services
  ne sont pas joints à ces requêtes. Les textes peuvent être confidentiels.
• Gardez vos clés privées. Sur Mac et Windows, « Mémoriser sur cet ordinateur »
  utilise le coffre du système. Si le stockage échoue, la clé reste en mémoire
  pour la session. « Déconnecter » demande sa suppression du coffre.
  Le cache et les rapports de contrôle du livre peuvent contenir du texte.
• Dans Options avancées, choisissez Traitement puis Hors ligne pour les futurs
  travaux. L’application mémorise ce choix. Une modification ne rappelle pas
  une requête déjà envoyée. L’option de relecture OpenAI est distincte et payante.
  Elle nécessite une autorisation explicite. La choisir ou choisir une IA locale
  remplace le parcours Groq et Microsoft pour le travail concerné.
• Utilisez un compte Groq gratuit et une ressource Microsoft Translator F0 pour
  éviter un forfait payant. PolyGLT limite les tentatives de traduction à 90
  requêtes Groq par jour et 2 000 000 caractères Microsoft F0 par mois, par
  installation et en temps UTC. Le compteur local exclut les tests de connexion.
  PolyGLT utilise le décompte fourni par Microsoft quand il est disponible.
  Une opération sans réponse peut rester comptée par prudence. Les anciennes
  réservations locales sont conservées. Seul Azure connaît le solde de votre
  compte, notamment si plusieurs installations utilisent la même clé. Les
  limites et les tarifs des fournisseurs priment. Vérifiez vos comptes.
  https://console.groq.com/keys
  https://console.groq.com/docs/rate-limits
  https://azure.microsoft.com/fr-fr/pricing/details/translator/

Lecture et qualité en version 1.6
• La progression distingue lecture, reconnaissance, traduction et mise en page.
  Chaque page reconnue est mémorisée dans le cache local. Un autre fichier
  ou une autre langue source entraîne une nouvelle lecture.
• Les scans clairs de prose sur une colonne sont recomposés si la place suffit.
  L’outil rapproche les titres des signets, harmonise les en-têtes répétitifs
  et peut relier deux parties d’une phrase entre deux pages. Un contrôle du
  texte rendu cherche les caractères manquants. Vérifiez les césures, colonnes,
  citations, tableaux et pages complexes dans le rapport. Une couverture
  illustrée peut garder sa composition avec une note de traduction en bas
  à gauche, à ouvrir dans un lecteur PDF compatible avec les annotations.
• Le moteur approfondit jusqu’à 64 titres courts de signets PDF. Il réexamine
  aussi une sélection de phrases courtes incertaines dans tous les formats.
  Les indices de confiance ne garantissent pas la justesse du sens.

Autres possibilités de relecture dans tous les formats de traduction
Les modes suivants permettent une relecture par fichier, par IA locale ou
par OpenAI. Ces modes ciblent jusqu’à 12 passages par livre et 12 500
caractères de texte source et traduit cumulés. Un passage de plus de 4 200
caractères cumulés est exclu. Des erreurs peuvent subsister ailleurs.

• Sans clé, ouvrez Rapport de contrôle après une traduction terminée, puis
  « Relire avec un fichier, sans API ». Exportez les extraits. Vérifiez le
  fichier avant de le transmettre à un assistant de confiance. Demandez-lui
  de suivre la consigne et de rendre le JSON de corrections. Importez ce
  fichier, vérifiez l’aperçu et cliquez sur « Créer une copie corrigée ».
  Conservez le travail initial et ses fichiers pendant la relecture.
• Pour automatiser la relecture, ouvrez Options avancées puis Relecture
  facultative avant de lancer la traduction. Avec IA locale, démarrez Ollama
  ou LM Studio et indiquez le nom exact du modèle installé sur l’ordinateur.
  Le serveur doit accepter les requêtes /v1/chat/completions sans authentification
  sur 127.0.0.1. Vérifiez qu’il utilise un modèle hors ligne et qu’il dispose
  d’assez de mémoire. PolyGLT ne bascule jamais automatiquement vers OpenAI.
• OpenAI par API est un service payant distinct de ChatGPT. Indiquez une clé
  et autorisez l’envoi des extraits pour les documents sélectionnés. Une seule
  requête par livre peut contenir du texte privé. PolyGLT demande store=false
  et ne conserve la clé ni dans les travaux ni dans le rapport. Les règles du
  prestataire s’appliquent aux données envoyées. Le rapport affiche les jetons
  signalés par le service et une estimation en dollars pour GPT-5.4 mini ou
  GPT-5.4, au tarif standard de décembre 2026 hors taxes et réductions.
  Vérifiez la facture du fournisseur pour connaître le montant réel.
• Les corrections passent des contrôles de longueur, de nombres, de liens,
  de balises et de glossaire. Une réponse invalide ou un service indisponible
  laisse la traduction habituelle disponible. Interrompre la requête ne garantit
  pas son annulation chez le fournisseur. Les réglages de relecture du travail
  sont en mémoire et sont perdus si vous fermez PolyGLT avant la fin.

Optimisations de la version 1.5
• PolyGLT règle le calcul sur le travail restant après lecture du cache.
  Quand le document le permet, il compare deux répartitions du travail CPU
  sur des phrases distinctes de longueur voisine, puis garde leurs traductions.
  Le réglage est local et peut varier selon le moteur et les langues.
• Sous Windows ou Linux, si CTranslate2 dispose déjà de CUDA et d’une carte
  NVIDIA compatible, PolyGLT peut traiter les lots importants sur le GPU.
  En cas d’échec, le CPU reprend le lot. Aucun pilote n’est installé.
  Les détails figurent dans le rapport. Sur Mac, la traduction utilise le CPU.
• Les documents terminés sans alerte avec cette version peuvent être repris
  directement depuis l’historique. Conservez le résultat et l’entrée dans la file.
  Le contenu du livre, les langues, le moteur, le mode de qualité, le glossaire
  et la présentation doivent correspondre. Les fichiers sont vérifiés avant
  réutilisation. Une modification déclenche le traitement habituel, qui conserve
  le cache de phrases. Chaque demande produit un fichier séparé.
• Une traduction au format natif peut alimenter une autre conversion compatible
  sans nouvelle traduction. PDF vers PDF suit une procédure de mise en page
  distincte de l’extraction PDF vers texte. Les conversions utilisent Calibre.
• Les documents Office évitent une double lecture des images. L’OCR externe
  attend une page à lire. La progression se met à jour sans recharger les
  résultats précédents à chaque seconde.

Fonctions et limites
• En allemand vers le français, le mode automatique utilise le moteur OPUS-MT
  s’il est installé. Sinon, NLLB reste disponible. L’installation facultative
  d’OPUS-MT se fait dans la bibliothèque de moteurs du Centre de contrôle.
  La sélection de vocabulaire se construit localement avec les fichiers existants.
  Les passages douteux peuvent être repris avec le vocabulaire complet.
• Les lignes de sommaire gardent leurs pointillés et leur numéro de page.
  Les coupures typiques de conversions défectueuses sont traitées selon les
  indices présents dans le livre. Ces corrections sont heuristiques. Vérifiez
  les noms et termes spécialisés dans le rapport ou l’aperçu bilingue.
• Les alertes sont conservées lors des reprises. Le temps restant est une
  estimation qui tient compte de la quantité de texte. Les longs passages,
  les reprises, l’OCR et l’export peuvent modifier la durée effective.
• EPUB vers EPUB garde les ressources et la structure. Le lecteur adapte la
  pagination. Une emphase difficile à localiser peut perdre son style.
• PDF vers PDF garde les pages et tente de replacer le texte dans ses zones.
  La police peut changer. En cas de manque de place ou de mise en page complexe,
  l’original reste en place et la traduction est ajoutée en annexe. Le rapport
  donne les numéros de page. Les scans complexes restent en place.
  L’OCR utilise Apple Vision sur Mac compatible, ou Tesseract s’il est disponible.
  Une page illisible est signalée. Un fichier sans aucun texte lisible nécessite
  un OCR fonctionnel. Choisissez TXT pour une simple extraction traduite.
• Les conversions entre formats, par exemple EPUB vers PDF, utilisent Calibre.
  Une conversion peut modifier la pagination.

Historique des versions précédentes
Les notes ci-dessous décrivent les anciennes versions. Pour les réglages actuels,
utilisez les indications ci-dessus.

PolyGLT 0.3 — COSMOS — usage personnel non commercial
Python 3.11 recommandé. Windows : install_windows.bat puis launch_windows.bat. Mac : install_mac.command puis launch_mac.command (si nécessaire ouvrir Terminal et lancer bash suivi du chemin du fichier). Internet requis pour installer les dépendances et le modèle (~650 Mo). Ensuite le serveur local écoute uniquement 127.0.0.1. Aucun compte/API. Le modèle est une conversion tierce de NLLB-200, licence CC BY-NC 4.0, dépôt Adom4600/nllb-200-distilled-600M-ct2-int8. Le script d'installation effectue un essai réel allemand-français. Si cet essai échoue, ne pas considérer le moteur comme installé correctement.
PDF -> TXT (pas de conservation de mise en page), EPUB -> EPUB (ressources conservées, texte traduit par nœud XML, limites de contexte et de mise en page), TXT -> TXT. OCR facultatif : installer Tesseract et les données deu+eng+fra séparément. Cache SQLite local, relancer le même document pour réutiliser les segments. Pas de garantie linguistique, notamment pour les langues peu dotées. Les tests inclus utilisent une fonction factice, pas le modèle. Windows/macOS et interface non exécutés dans le conteneur. Pas de binaire autonome.

V0.3 : interface cosmique CSS, 110 étoiles, 4 météores, planète flottante, mode mouvement réduit. Aucun asset réseau. Tests documentaires : 9/9 réussis. Rendu Streamlit non testé (dépendance absente du conteneur).

PolyGLT 1.0 — moteur spécialisé et CPU
- Conservez model/, .venv/ et cache.sqlite3 en remplaçant les fichiers du programme.
- Centre de contrôle : Installer OPUS-MT (~155 Mo, connexion requise une fois).
- Automatique/Rapide : OPUS-MT allemand → français si installé ; NLLB sinon.
- Équilibré/Approfondi : NLLB par défaut ; choix manuel possible.
- Le nombre de threads est réglé d'après les cœurs physiques sur macOS.
- Comparer les moteurs : même échantillon, cache temporaire, temps d'inférence et exemple.
- Chaque moteur garde son propre cache ; reprendre avec les mêmes paramètres réutilise les lots terminés.
- Calibre 7.26 pour macOS Ventura ; inutile pour EPUB → EPUB.
- OPUS-MT provient de Helsinki-NLP, conversion CTranslate2 de michaelfeil (Apache 2.0).

PolyGLT 1.3.2 — mise à jour possible même si raw.githubusercontent.com est bloqué
- Si le réseau bloque raw.githubusercontent.com (« No route to host »), la mise à jour passe par api.github.com. Chaque fichier reste vérifié par son empreinte SHA-256.
- Mise à jour depuis le Terminal, si le bouton échoue : dans le dossier de PolyGLT, .venv/bin/python updater.py

PolyGLT 1.3.1 — moteurs accélérés et plus justes
- Plus rapide, même qualité (FLORES, écarts ≤ 0,13 chrF) : lots de 128 phrases au lieu de 64, passes de 1 024 segments, tokenisation mémorisée, décodage du texte 4 à 15 fois plus rapide (sortie identique). Livre complet allemand → français : NLLB 527 s → 451 s (−14,5 % ; −27 % depuis la 1.2.0), OPUS 107–111 s → 97–102 s. RAM : +0,05 à +0,09 Go.
- Contrôle des nombres plus juste : « 11:35 pm » → « 23h35 », « 1200 GMT » → « 12h00 », « about 40 » → « une quarantaine » ne sont plus pris pour des erreurs. Moins de retraductions inutiles (tc-big anglais → français : 9 → 3 reprises, −11 % de temps) et moins de phrases signalées à tort. Une vraie omission (« 15 miles » disparu) reste signalée.
- Typographie française : espace insécable avant : ; ! ? (« Il a dit : »), y compris pour les traductions déjà en cache ; les heures (10:30) et adresses web ne sont pas touchées.
- Une reprise de phrase n'a plus droit à la longueur maximale que si la première réponse était tronquée : une boucle s'arrête plus tôt.
- Mesurés et non retenus : plus d'hypothèses ou pénalités (répétition, longueur) pour OPUS (≤ +0,5 chrF pour 2 fois plus de temps), décodage MBR (+0,7 chrF mais 2,3 fois plus lent), combinaison OPUS + NLLB par consensus (−0,1 à +1,0 chrF selon la paire, deux modèles en mémoire), option GEMM « packed » de CTranslate2 (résultats contradictoires).

PolyGLT 1.3.0 — moteurs plus précis, version bilingue, phrases à relire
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

PolyGLT 1.2.0 — glossaires, phrases entières, bibliothèque de moteurs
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
