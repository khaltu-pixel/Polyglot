# PolyGLT 1.9.0 — essais des moteurs locaux

## Temps et fidélité à une référence

Mesures sur CPU Linux x86-64, deux fils de calcul, CTranslate2 INT8. OPUS-MT a traduit les 400 premières lignes allemandes de FLORES-200 devtest et NLLB-200 600M les 48 premières lignes anglaises. La référence est la ligne française correspondante. Chaque version a traité les mêmes entrées, avec les mêmes modèles et un cache temporaire vide, puis les a retraduites avec ce cache. Le chronomètre couvre `Engine.translate_many` après chargement du modèle. La lecture, la mise en page, les appels réseau et la vérification terminologique du document entier sont exclus.

| Moteur et direction | Cache vide 1.8 → 1.9 | Cache rempli 1.8 → 1.9 | chrF2 1.8 → 1.9 | BLEU 1.8 → 1.9 |
|---|---:|---:|---:|---:|
| OPUS-MT allemand → français | 11,879 → 11,106 s | 0,151 → 0,065 s | 60,59 → 60,63 | 33,27 → 33,29 |
| NLLB anglais → français | 10,430 → 10,067 s | 0,011 → 0,014 s | 71,09 → 71,09 | 50,18 → 50,18 |

Les temps sont les médianes de trois essais par version en alternant l’ordre de passage. Cache vide, les durées baissent de 6,5 % et de 3,5 %. Les plages se chevauchent. Pour OPUS elles vont de 11,617 à 11,989 s en 1.8 et de 10,884 à 11,913 s en 1.9. Pour NLLB elles vont de 9,929 à 10,602 s et de 9,724 à 10,345 s. Cache rempli, NLLB prend 3 ms de plus en médiane. Le second passage redonne le même texte sans appel au modèle. Ces petits échantillons ne permettent pas de prédire le temps d’un livre entier sur Mac ou Windows.

Lors du dernier essai comparatif, 2 des 400 sorties allemandes ont changé et aucune des 48 sorties anglaises. La relecture des deux différences montre un changement mineur de formulation et, dans l’autre cas, un gain de précision avec une erreur d’accord encore présente. Les scores automatiques SacreBLEU 2.6.0 mesurent la proximité avec une référence. Ils ne suffisent pas à établir une amélioration linguistique générale. Après les derniers ajustements de la relecture, une vérification sur un autre environnement a reproduit les scores 1.9. Les durées de ce contrôle sont exclues de la comparaison.

## Reproduire la mesure

Installer les modèles correspondants, placer les fichiers alignés dans le répertoire de travail et rendre `sacrebleu==2.6.0` disponible dans l’environnement de test. Cette dépendance est facultative pour le développement. Pour comparer à la 1.8, utiliser une copie du même script dans le dossier de cette version. Alterner les versions avec un essai à la fois pour reproduire l’ordre du test.

```sh
python bench_quality.py deu_Latn.devtest fra_Latn.devtest --limit 400 --trials 3
python bench_quality.py eng_Latn.devtest fra_Latn.devtest --src eng_Latn --engine nllb --limit 48 --trials 3
```

## Vérifications complémentaires

La suite couvre les négations, les nombres, la conservation de répétitions longues, les glossaires, le choix entre plusieurs hypothèses, la séparation des contextes en cache et le filtrage des rapports. Un PDF synthétique de 45 pages a conservé ses 45 horaires avec le modèle NLLB local. Le deuxième traitement a réutilisé les 45 réponses de relecture simulées. Les services Microsoft et Groq ont été simulés pour les essais de régression. Aucun gain de débit ou de qualité chez ces fournisseurs n’est déduit de ces simulations.

Les programmes de mise à jour de neuf versions publiées entre 1.0.1 et 1.8.0 ont été vérifiés dans des installations temporaires, avec téléchargement simulé des fichiers de la version cible. Les modèles, travaux, glossaires, traductions, rapports et caches témoins ont été conservés.

---

# PolyGLT 1.8.0 — moteur en ligne et suivi

## Débit sur des textes synthétiques

Ce test compare le planificateur Microsoft sur une horloge virtuelle. Il ne mesure ni Azure en production, ni le temps total de traduction d’un livre. Chaque passage artificiel fait 138 caractères. Le faux serveur répond en 350 ms. Le cache est vide au départ. Le contrôle final répète les passages acceptés pour détecter les requêtes en double.

| Passages | Caractères | Requêtes 1.7 → 1.8 | Secondes simulées 1.7 → 1.8 |
|---:|---:|---:|---:|
| 548 | 75 624 | 6 → 5 | 122,73 → 120,38 |
| 2 483 | 342 654 | 27 → 21 | 636,71 → 600,50 |
| 10 000 | 1 380 000 | 107 → 84 | 2 594,75 → 2 461,32 |

Sur le deuxième scénario, la durée simulée baisse de 5,7 % et le nombre d’appels de 22,2 %. Le pic des envois acceptés sur 60 secondes passe de 38 916 à 33 120 caractères. Le simulateur n’impose aucune sanction pour les pics de l’ancienne version. Ces résultats dépendent de la longueur des passages et des fenêtres disponibles au départ.

En injectant une seule réponse HTTP 429 au septième appel avec un délai de 24 s, la version 1.7 s’arrête à 564 passages côté Microsoft. La 1.8 reprend et termine les 2 483 passages en 22 appels et 685,22 s simulées. Sur 10 000 passages, elle termine en 85 appels. Le temps local de secours de la 1.7 est inconnu, ce scénario mesure donc la couverture et la reprise.

Pour reproduire le test, exécuter `python bench_services.py` dans les sources 1.8. Pour comparer une autre version, copier ce script hors des deux répertoires et définir PYTHONPATH vers les sources et l’environnement de la version cible. Le test ne demande aucune clé.

## Origine des attentes et des rejets

Dans le code 1.7 de `Online.request`, chaque envoi programmait le suivant à la taille du lot divisée par 530. Un lot de 13 000 caractères donnait 24,53 s, dont il fallait déduire le temps de requête. Le message « quota atteint » était attribué à toutes les réponses HTTP 429. Une seule nouvelle tentative était permise si le serveur demandait au maximum quatre secondes. Le compteur du livre additionnait les réponses réussies. Le plafond de l’installation additionnait les réservations du mois, y compris les refus. Ces deux chiffres ne mesuraient pas le même usage.

La version 1.8 sépare le plafond du forfait gratuit, les fenêtres locales de débit, les refus d’accès, le code 403001 et les autres erreurs. Le F0 vise 2 millions de caractères par heure répartis sur des fenêtres glissantes de 60 s et un maximum local de 2 millions par mois UTC. Un délai après saturation est partagé entre travaux et conservé après redémarrage. Le débit baisse après un refus temporaire. Une attente plus longue peut encore apparaître après deux envois rapprochés. Le compteur utilise X-metered-usage quand il est présent. Les essais sans réponse restent estimés par prudence. Les tests de connexion, autres machines et autres applications ne sont pas inclus dans le solde local.

L’ancienne relecture Groq s’arrêtait à trois lots. Les lots sont désormais attribués selon le volume et les alertes, avec un plafond de 18 appels. Le nombre de corrections ne mesure ni le nombre de passages contrôlés ni leur qualité. Le journal distingue notamment chiffres, balisage, répétition, omission probable et longueur. La restauration des styles exploite les correspondances non ambiguës et l’alignement Microsoft lorsqu’il est disponible. Les cas sans correspondance et les chevauchements restent signalés. Aucun gain linguistique ou typographique sur des livres réels ne peut être déduit de ces simulations.

## Vérification et limites

- `python -m unittest discover -v` couvre les services simulés, le cache, les interruptions, la confidentialité, l’intégrité des mises à jour et les formats. Les essais des moteurs réels nécessitent les modèles installés. Les tests des anciens installateurs requièrent un historique Git complet.
- Les contrôles effectués sous Linux incluent OPUS-MT et NLLB réels, la restitution d’un PDF synthétique de 45 pages avec NLLB et Groq simulé, l’interface et huit versions du programme de mise à jour. Les accès GitHub privés et les coffres macOS et Windows sont simulés. Les performances réelles des fournisseurs, le rendu des ouvrages complexes et les coffres natifs restent à contrôler sur les appareils concernés.
- Les rapports techniques sont filtrés à l’écriture et relus avant transfert. Un rapport modifié ou hors schéma est ignoré. La relecture automatique des fichiers est limitée à 8 Mo par rapport. La détection des régressions de vitesse compare les médianes de profils similaires avec au moins trois essais à froid par version. Les résultats restent sensibles au matériel, au document et au réseau. Une régression signalée appelle une vérification sur un échantillon de référence.

## Références techniques

[Débit et tailles des requêtes Microsoft](https://learn.microsoft.com/en-us/azure/ai-services/translator/service-limits) · [Forfait F0](https://azure.microsoft.com/en-us/pricing/details/translator/) · [Codes d’erreur](https://learn.microsoft.com/en-us/azure/ai-services/translator/text-translation/reference/status-response-codes) · [Mesure et alignement](https://learn.microsoft.com/en-us/azure/ai-services/translator/text-translation/reference/v3/translate) · [Limites Groq](https://console.groq.com/docs/rate-limits) · [API GitHub Contents](https://docs.github.com/en/rest/repos/contents)

Les projets [Azure SDK](https://github.com/Azure/azure-sdk-for-python), [Groq Python](https://github.com/groq/groq-python), [PyrateLimiter](https://github.com/vutran1710/PyrateLimiter), [backoff](https://github.com/litl/backoff) et [PyGithub](https://github.com/PyGithub/PyGithub) ont servi de références. L’implémentation utilise SQLite et la bibliothèque standard pour éviter une nouvelle installation de dépendances.

---

# PolyGLT 1.7.0 — traitement automatique

## Vérifications hors ligne

Les tests de `test_release17.py` utilisent des clés fictives et des réponses simulées. Ils contrôlent les deux protocoles HTTPS, les refus d’accès, les limites, la détection de réponses incomplètes, la séparation des caches et la récupération après interruption. Des échantillons synthétiques ont traversé les onze formats d’entrée avec chacun des deux services simulés. Des contrôles d’interface ont couvert l’activation, le choix hors ligne et la déconnexion.

Sur une machine Linux limitée à deux processeurs logiques, NLLB a traité un PDF de test de 45 pages en anglais vers le français. Ce document artificiel utilise des phrases proches avec des horaires différents. Avec un quota Groq épuisé simulé, le moteur local a terminé les 45 pages. Avec des réponses simulées valides, trois lots ont été relus et la réexécution a réutilisé les 45 résultats sans requête réseau. Les horaires ont été vérifiés dans le texte extrait des 45 pages.

Ce protocole contrôle le routage et la reprise. Il ne mesure pas la qualité ou la latence des fournisseurs en production. La validation d’une vraie clé passe par le test de connexion dans l’interface. Les coffres natifs de macOS et Windows restent à valider sur ces systèmes.

# PolyGLT 1.6.0 — vérifications

## PDF

Un essai local de composition a repris un PDF de 202 pages comprenant 188 pages scannées, 12 pages de texte et deux pages blanches. L’ancien résultat occupait 394 pages avec les annexes. Avec le texte français préexistant réparti sur les paragraphes des scans et des textes de substitution sur les autres pages, le nouveau rendu a conservé 202 pages, les 14 destinations de signets et les deux pages blanches. Les 188 scans de prose ont été recomposés à leur emplacement. Une note a préservé la couverture illustrée. Le moteur a identifié 162 raccords possibles entre pages.

Cet essai mesure la capacité de mise en page. Il ne valide ni une nouvelle traduction intégrale ni le sens des raccords. La longueur de la traduction finale, les images et les coordonnées fournies par le moteur OCR peuvent modifier le résultat.

Une mesure préliminaire de lecture du même PDF sous Linux avec Tesseract sur un fil a donné 391,53 secondes au premier passage et 8,19 secondes à la relecture, avec 188 pages reconnues en cache. Ces temps excluent traduction et rendu. La détection des deux pages blanches a ensuite été améliorée. Les performances d’Apple Vision et de Windows restent à mesurer sur les appareils concernés.

## Contrôles reproductibles

Dans une copie Git complète, lancez `python -m unittest test_release16` après installation des dépendances du projet. Les documents et les réponses des services de ce module sont synthétiques. Le test de réimportation applique une correction aux onze formats d’entrée. Les vérifications PDF incluent une couverture, une couche OCR invisible, deux colonnes, des pages blanches, une illustration, des signets et des libellés étroits. Les tests de relecture couvrent le consentement, le refus des identifiants invalides, une erreur HTTP, le calcul du prix et la reprise sans double envoi.

Deux essais complémentaires limités à deux processeurs logiques sous Linux ont utilisé NLLB anglais vers français et OPUS-MT allemand vers français sur des documents synthétiques. Le même travail relancé a retrouvé ses phrases en cache. Le protocole local a été vérifié avec un serveur de test. Aucune requête OpenAI payante n’a été effectuée.

# PolyGLT 1.5.0 — mesures de performance

## Livre complet

La file locale a traité un EPUB allemand de 2 033 passages distincts vers le français. Le premier passage a utilisé une base de phrases et un profil CPU vides. Le second a réutilisé la même installation après libération du moteur. Le chronomètre interne inclut le chargement des moteurs, la préparation, la traduction et la production du fichier. Il exclut le dépôt du fichier, le démarrage de l’interface et le délai d’affichage.

| Version | Première demande | Deuxième demande du même livre | Appels principaux à la deuxième demande |
|---|---:|---:|---:|
| 1.4.0 | 87,10 s | 7,318 s | 3 |
| 1.5.0 | 82,43 s | 0,005 s | 0 |

La version 1.5.0 a été exécutée puis la 1.4.0 sur les mêmes deux processeurs logiques sous Linux x86-64, avec AVX2, un plafond de 6 Gio d’espace virtuel par processus et les poids locaux déjà disponibles. OPUS-MT travaille en INT8, avec une seule hypothèse, et NLLB 600M intervient si nécessaire. Les fichiers de vocabulaire étaient déjà construits. Chaque version a effectué son propre réglage CPU.

Ces résultats ne permettent pas de prédire une durée sur un Mac. La fréquence, les caches du processeur, macOS, la température et la pression mémoire diffèrent. Lors d’un essai préliminaire dans l’ordre inverse, les temps de première traduction étaient de 84,86 s pour la 1.4.0 et de 84,40 s pour la version de développement. Un autre essai avec un calcul NLLB concurrent a pris 104,95 s. Le temps de première traduction varie sensiblement avec la charge. La réutilisation rapide suppose une entrée terminée sans alerte avec cette version, des fichiers intacts et des réglages compatibles.

L’archive produite a été rouverte et contrôlée. Les ressources, la structure des balises, les liens, les attributs de style vérifiés, les 23 renvois de sommaire et les 2 714 emplacements de texte non vides ont été conservés. Le contrôle automatique ne remplace pas la relecture. Le regroupement des phrases peut changer certaines traductions. Sur le dernier essai, les deux versions ont produit 2 030 textes identiques sur 2 033.

## Répartition du calcul

Les 200 premières entrées de FLORES-200 devtest allemand vers français ont été traduites avec OPUS-MT, cache vide, moteur préchauffé et une hypothèse. Les limites CPU ont été définies par affinité. Les nombres de threads ont été imposés pendant cet essai pour comparer les configurations. Les durées portent sur la traduction des phrases et les contrôles du moteur.

| Processeurs logiques autorisés | Groupes de calcul | Durée | chrF |
|---:|---:|---:|---:|
| 1 | 1 | 15,82 s | 58,76 |
| 2 | 1 | 11,76 s | 58,76 |
| 4 | 2 | 10,15 s | 58,76 |
| 8 | 4 | 8,96 s | 58,78 |

Pendant la mise au point, un groupe unique sur quatre puis huit processeurs a mis respectivement 19,37 s et 68,94 s. Ce sont deux réglages du calcul, pas une comparaison entre deux versions publiées. Un passage par configuration donne un ordre de grandeur. La disponibilité réelle des processeurs de cet environnement partagé varie.

Sur les 200 entrées, les sorties des versions 1.4.0 et 1.5.0 en calcul à deux threads et un seul groupe étaient identiques. La note chrF est calculée contre les références françaises du corpus, avec la même contrainte AVX2 pour les deux versions. Elle ne mesure pas directement la qualité d’un livre entier.

## Autres vérifications

- Rapport de terminologie sur un jeu synthétique de 2 200 passages anglais vers français, avec 180 noms et 40 entrées de glossaire. Durée de 4,35 s en 1.4.0 et 0,36 s en 1.5.0 pour un rapport identique. Ce test isole le contrôle terminologique.
- Les 94 tests hors modèles et les deux tests avec les vrais moteurs OPUS-MT et NLLB ont réussi. L’interface a été testée avec un historique, une reprise et des téléchargements.
- Le passage des lots au processus GPU et la reprise sur CPU ont été testés avec un moteur simulé. La machine de test ne disposait pas de carte NVIDIA. Aucune mesure de débit GPU n’est disponible. Les appels système macOS et Windows de détection des cœurs ont été simulés.
- Installation simulée avec les programmes de mise à jour publiés des versions 1.0.1, 1.1.1, 1.2.0, 1.3.2 et 1.4.0. Les données locales ont été contrôlées après installation.

## Refaire une mesure

Depuis une copie du dépôt avec les modèles installés et l’environnement Python de PolyGLT activé, lancer `python bench_local.py document.epub`. Pour une autre paire, utiliser par exemple `--source eng_Latn --cible fra_Latn`. Le script du dépôt effectue deux demandes dans un dossier temporaire. Il affiche les métriques et efface les documents de test à la sortie normale. Il utilise les modèles installés et peut initialiser leurs tables de vocabulaire locales.

Sur Linux x86-64 avec AVX2, `python bench_local.py document.epub --simuler-intel` limite le processus à deux processeurs logiques, à AVX2 et à un maximum de 6 Gio d’espace virtuel. Cette configuration reproduit certaines contraintes d’un portable de 8 Go. Elle ne reproduit ni un processeur Intel particulier ni un système macOS.

# PolyGLT 1.4.0 — essais locaux

Un même EPUB allemand de 2 033 passages distincts a été traduit en français avec la version 1.3.2 puis avec la version 1.4.0. Le texte et les résultats restent privés.

| Traitement | 1.3.2 | 1.4.0 |
|---|---:|---:|
| Première traduction du livre | 93,05 s | 55,92 s |
| Même livre avec le cache | 3,19 s | 2,18 s |
| Appels du moteur principal au premier passage | 86 | 56 |

Un second essai enchaînant les deux versions sur les deux mêmes cœurs a pris 92,00 s puis 58,18 s au premier passage, soit environ 37 % de temps en moins. Ces essais sont indicatifs. La charge et les cœurs disponibles ont varié. Le matériel de test sous Linux est limité à deux cœurs logiques avec AVX2. Il ne reproduit pas un Mac Intel. OPUS-MT allemand vers français tourne en INT8, avec une seule hypothèse et un seul groupe de deux threads. Le secours NLLB 600M est chargé à la demande. Le chronomètre couvre la fonction translate_document, de la lecture des données en mémoire à la production de l’EPUB, hors démarrage, chargement initial du moteur principal et réglage automatique. Chaque essai commence avec une base distincte sans traduction du livre. Les répétitions internes peuvent utiliser le cache dès le premier passage.

Contrôles effectués

- Les deux versions ont été comparées sur les 200 premières entrées FLORES-200 devtest allemand vers français. Sur cet échantillon, les sorties sont identiques, avec un score chrF de 59,14. Cela ne garantit pas la fidélité de chaque passage.
- Le livre d’essai conserve les ressources binaires, les attributs de lien, les styles vérifiés et les 23 renvois de sommaire. Les corrections des mots mal coupés dépendent des défauts de la source.
- Un PDF synthétique de deux pages a été traduit avec OPUS-MT. Les signets, le lien et l’illustration restent présents. Les cas de débordement et d’OCR ont également été testés sur des documents synthétiques.
- Les mises à jour ont été simulées avec les programmes d’installation des versions 1.0.1, 1.1.1, 1.2.0 et 1.3.2. Les données locales ont été vérifiées après installation.

# PolyGLT 1.3.1 — mesures réelles

Toutes les mesures ci-dessous ont été faites avec les **vrais modèles** (CTranslate2 4.9.2, INT8),
pas avec des simulateurs. Machine de mesure : processeur Intel Xeon 2,3 GHz, **limité à 2 cœurs**
(`taskset`) et forcé en **AVX2** (`CT2_FORCE_CPU_ISA=AVX2`), pour approcher le MacBook Pro 2017
(i5 2 cœurs, AVX2). **Ce n'est pas le Mac de l'utilisateur** : les durées absolues y seront
différentes (probablement plus longues). Les rapports entre moteurs sont plus fiables que les durées.

## 0. Nouveautés 1.3.1 — moteurs accélérés (mêmes conditions, vrais modèles)

**Livre complet (Steiner, de→fr, cache vide)** :

| Moteur | 1.2.0 | 1.3.0 | 1.3.1 | RAM 1.3.1 | Contrôle EPUB |
|---|---|---|---|---|---|
| NLLB 600M | 618 s | 527 s | **451 s** | 1,81 Go | 0 problème |
| OPUS de→fr | 113–116 s | 107–111 s | **97–102 s** | 0,47–0,50 Go | 0 problème |

NLLB : les deux versions 1.3 mesurées l'une après l'autre dans la même session (autre calcul sur les deux autres cœurs).
Reprises NLLB 36 → 34, phrases signalées 16 → 14 ; OPUS 22 → 20 et 30 → 29.

**Taille des lots** (FLORES de→fr, 400 phrases, secondes) :

| phrases / jetons par appel | OPUS | NLLB | RAM NLLB |
|---|---|---|---|
| 16 / 512 | 27,0 | 123,2 | — |
| 32 / 1024 | 19,0 | 82,6 | — |
| 64 / 2048 (1.3.0) | 17,0–18,5 | 78,1–79,0 | 1,78 Go |
| **128 / 4096 (1.3.1)** | 16,2 | 73,4–74,5 | 1,75 Go |
| 256 / 8192 | 15,7 | 73,9 | 1,74 Go |

Passes de 1 024 segments au lieu de 256 (livre OPUS) : 101,9–104,9 s → 96,9–98,1 s.

**Non-régression qualité** (FLORES devtest 200 phrases, chrF 1.3.0 → 1.3.1) : OPUS de→fr 59,0 → 59,13 ·
tc-big en→fr 72,2 → 72,14 · tc-big fr→en 67,7 → 67,67 · NLLB de→fr 60,3 → 60,26 · NLLB fr→lin 47,3 → 47,4 ·
NLLB ar→fr 55,93 (CHRF 300 phrases 1.1 : 55,8). Temps : OPUS de→fr 9,5 → 8,1 s, tc-big en→fr 15,3 → 12,9 s.

**Contrôle des nombres** : sur tc-big en→fr, 9 reprises dont 8 fausses alertes (heures 12 h → 24 h, « 1200 GMT »,
nombres ronds en lettres) → 3 reprises.

**Pistes mesurées et non retenues** (FLORES 200 phrases, chrF) :

| Piste | de→fr | fr→de | en→fr | Coût |
|---|---|---|---|---|
| OPUS beam 1 / 2 / 4 | 59,07 / 59,06 / 59,57 | 55,40 / 55,91 / 56,19 | 72,23 / 72,18 / 72,03 (tc-big) | ×1,2 / ×2 |
| repetition_penalty 1,1 | 58,79 | 55,45 | 71,87 | — |
| no_repeat_ngram_size 4 | 59,03 | 55,39 | 72,18 | — |
| MBR (4 / 8 hypothèses, OPUS) | 59,77 / 59,60 | — | 71,76 / 72,07 | ×2,3 / ×4,6 |
| MBR OPUS 4 + NLLB 4 | 61,12 (NLLB b4 : 60,48) | 57,06 (OPUS b4 : 56,10) | 71,95 (tc-big b4 : 72,05) | 2 modèles, ≈ NLLB b4 |
| CT2_USE_EXPERIMENTAL_PACKED_GEMM | OPUS −5 %, NLLB +4 % de temps | | | |

## 0 bis. Nouveautés 1.3.0 (mêmes conditions, vrais modèles)

FLORES-200 devtest, **200 phrases**, pipeline PolyGLT 1.3 complet, beam 1 sauf mention, 2 cœurs AVX2.

**Nouveaux moteurs anglais ↔ français (OPUS-MT tc-big, révisions figées)** :

| Paire | tc-big chrF / BLEU | ancien OPUS chrF | NLLB 600M chrF | NLLB 1.3B chrF | tc-big car./s | ancien OPUS car./s |
|---|---|---|---|---|---|---|
| en→fr | **72,2** / 51,3 | 68,4 | 69,0 | 70,6 | 1 825 | 2 912 |
| fr→en | 67,7 / 43,7 | 65,2 | 66,4 | **68,3** | 2 527 | 3 766 |

**NLLB 1.3B (facultatif) face à NLLB 600M** (chrF ; vitesse 1.3B, car./s) :

| Paire | 600M | 1.3B | car./s 1.3B |  | Paire | 600M | 1.3B | car./s 1.3B |
|---|---|---|---|---|---|---|---|---|
| de→fr | 60,3 | 62,5 | 431 | | fr→lin | 47,3 | 49,3 | 291 |
| en→fr | 69,0 | 70,6 | 266 | | lin→fr | 45,8 | 48,3 | 303 |
| fr→en | 66,4 | 68,3 | 443 | | fr→kon | 43,0 | 43,7 | 214 |
| por→fr | 63,3 | 64,4 | 275 | | kon→fr | 40,7 | 43,2 | 292 |
| fr→ita | 54,6 | 55,8 | 336 | | fr→swh | 52,6 | 54,4 | 373 |
| fr→por | 59,3 | 60,4 | 425 | | swh→fr | 55,3 | 57,7 | 269 |

NLLB 600M : 479–648 car./s sur les mêmes paires. RAM : 1.3B ≈ 3,4–3,6 Go (600M ≈ 1,7 Go).

**NLLB 1.3B face aux moteurs spécialisés** (table `CHRF13` de `core.py`, chrF spécialiste / 1.3B) :
de→fr 59,0 / **62,5** · fr→de 55,4 / 55,6 · en→fr **72,2** / 70,6 · fr→en 67,7 / **68,3** ·
es→fr 55,6 / **59,0** · fr→es 52,3 / **53,4** · it→fr 59,5 / **60,7** · ar→fr 53,7 / **59,2** · fr→ar 48,2 / **49,9**.
En mode Approfondi, le 1.3B n'est choisi que s'il gagne au moins 0,5 chrF (fr→de et en→fr restent au spécialiste,
5 à 15 fois plus rapide).

**Nombre d'hypothèses (de→fr)** : NLLB 1.3B beam 1 / 2 / 4 = 62,5 / 62,8 / 63,2 chrF à 431 / 291 / 165 car./s ;
NLLB 600M beam 2 / 4 = 60,7 / 60,8 chrF à 645 / 344 car./s. Le 1.3B en beam 1 est donc à la fois plus précis
et plus rapide que l'ancien mode Approfondi (600M beam 4).

**Carte de vocabulaire latin (vmap) pour NLLB** : de→fr, 150 phrases : 27,9–28,1 s → 22,8 s (−19 %),
chrF 59,3 identique. Activée seulement quand source et cible sont en alphabet latin : avec une source arabe,
CTranslate2 4.9.2 plantait (IndexError) — trouvé pendant ces mesures, jamais publié ; un échec éventuel
relance automatiquement la phrase sans carte (testé sur un texte allemand truffé de grec et de russe).

**Indice de confiance** (score moyen du moteur par phrase) : corrélation de Spearman avec le chrF de la phrase
0,42 (OPUS de→fr), 0,48 (NLLB de→fr), 0,49 (NLLB fr→lin). Les 10 % les moins sûres : 48,9 / 47,6 / 39,0 chrF
contre 60,2 / 59,9 / 47,2 en moyenne. Le rapport liste les 5 % les moins sûres (« À relire en priorité »).

**Livre complet (Steiner, de→fr, OPUS, cache vide)** : 111 s (bilingue : 107 s), RAM 0,45 Go, mêmes statistiques
qu'en 1.2.0, contrôle structurel EPUB : 0 problème (normal et bilingue). Rendu bilingue vérifié visuellement.
Typographie « possible , » corrigée : 23 occurrences dans ce livre, aussi dans les traductions déjà en cache.

**Testés et non retenus** — OPUS-MT pour les langues africaines (chrF OPUS / NLLB 600M) :
fr→lin 40,7 / 47,3 · lin→fr 31,0 / 45,8 · fr→kon 33,7 / 43,0 · kon→fr 24,0 / 40,7 ·
fr→swc 41,3 / 52,6 (NLLB vers swh) · swc→fr 37,0 / 55,3.

## 0 ter. Nouveautés 1.2.0 (mêmes conditions, vrais modèles)

La 1.2.0 réunit la 1.1.1 publiée sur `main` (OCR Apple Vision, calibrage CPU, secours NLLB, éléments
protégés) et le pipeline phrase par phrase, et ajoute les glossaires universels.

**Livre complet (Steiner, de→fr, OPUS-MT, cache vide)**, mesures alternées dans la même session :

| Version | Mode CPU | Durée | RAM max | EPUB (contrôle structurel) |
|---|---|---|---|---|
| 1.1.0 | séquentiel | 116–119 s | 0,46 Go | 0 problème |
| 1.2.0 | séquentiel | 113–116 s | 0,46 Go | 0 problème |
| 1.2.0 | parallèle (2 workers × 1 thread) | **90 s** | 0,43 Go | 0 problème |
| 1.2.0 NLLB | séquentiel | 618 s ¹ | 1,73 Go | 0 problème |

¹ mesuré pendant qu'un autre calcul occupait les deux autres cœurs de la machine ; 1.1.0 : 585 s.
Relance du livre avec le cache plein : 2,1 s.

**Mode parallèle (repris de la 1.1.1)** — FLORES-200 devtest, 300 phrases, 2 cœurs :

| Paire / moteur | chrF séquentiel | chrF parallèle | Durée séquentiel | Durée parallèle |
|---|---|---|---|---|
| de→fr OPUS | 59,7 | 59,7 | 12,9 s | 10,4 s |
| en→fr OPUS | 68,1 | 68,1 | 13,3 s | 8,7 s |
| de→fr NLLB | 60,5 | 60,3 | 76,7 s | 90,0 s |
| en→fr NLLB | 68,6 | 68,6 | 74,5 s | 88,5 s |

Le parallèle accélère OPUS-MT mais **ralentit NLLB** sur 2 cœurs. Le choix est donc mesuré par
l'application, une fois par machine et par moteur (`cpu-profiles.json`), et n'est pas imposé. La
qualité ne change pas (écart ≤ 0,2 chrF), mais la formulation varie dans environ 15 % des paragraphes
(regroupement différent des phrases dans les lots).

**Glossaire universel** (aucun glossaire fourni ; entrées de test saisies pour la mesure) :
- 13 phrases de test (de→fr, en→fr), 11 entrées (termes imposés, noms à ne pas traduire, termes de
  plusieurs mots) : tous les termes appliqués, avec OPUS-MT comme avec NLLB. Sans glossaire, NLLB
  traduisait les noms propres (« Herr Weiß » → « M. White », « Frau Schwarz » → « Mme Noire »).
- Mécanismes mesurés : réécrire le terme imposé dans la phrase source résout 11 cas sur 14 ; les codes
  de substitution (`ZX17`) sont recopiés intacts par les deux moteurs dans 16 cas sur 16.
- Livre complet avec « Wille → vouloir » et « Ich → Moi » : 29/29 et 22/22 segments respectés,
  1 passage non appliqué **signalé** dans le rapport. Défaut trouvé pendant ce test puis corrigé : le
  pronom « Ich » en début de phrase devenait « Moi, croit… ». Désormais, un terme dont la forme en
  minuscules existe aussi dans le document n'est pas imposé en début de phrase, où il est ambigu.
- Coût : chaque terme manquant demande une ou deux traductions supplémentaires de la phrase concernée.

**Passages en une autre langue** (licence anglaise du fichier Gutenberg dans un livre allemand) :
OPUS-MT de→fr les recopie tels quels. Ils sont désormais repérés comme « inchangé », envoyés au secours
NLLB s'il est installé, sinon signalés dans le rapport. Ils ne sont plus redécoupés inutilement.

## 1. Livre complet (1.1.0)

Rudolf Steiner, *Die Philosophie der Freiheit* (EPUB Gutenberg 53493, domaine public, 377 000 caractères,
allemand → français), traduction complète du fichier, cache vide, beam 1.

| Moteur | Durée | RAM max | Phrases traduites | Reprises auto | Signalées | Laissées en langue source |
|---|---|---|---|---|---|---|
| OPUS-MT de→fr (1.1) | **98–108 s** | 0,46 Go | 3 198 | 22 | 5 | 1 |
| NLLB-600M (1.1) | 585 s | 1,72 Go | 3 197 | 36 | 16 | 1 |

- 1.0.1, même machine, 300 premiers segments seulement : 2 065 car./s (OPUS) et 315 car./s (NLLB).
  1.1 sur le livre entier : ≈3 770 car./s (OPUS) et ≈645 car./s (NLLB). Les échantillons diffèrent :
  ce n'est pas une mesure d'accélération. L'objectif de la 1.1 est la **qualité et la fiabilité**.
- Relancer le même livre (cache plein) : 0,9 s.
- EPUB produit : contrôle structurel (mimetype, XML, manifeste, liens internes, identifiants, ressources
  identiques à l'octet) **0 problème**. L'outil officiel epubcheck n'a pas pu être exécuté dans
  l'environnement de développement.

### Défauts de la 1.0.1 constatés sur ce livre (vrais modèles)

- Guillemet seul `“` → « Ayant une durée de vie de trois ans, la Commission a décidé de ne pas soulever
  d'objection. » (OPUS) ; point seul `.` → « - Je suis désolé . » (NLLB) ; « Robert Hamerling » →
  « Les résultats de l'enquête » (NLLB). **Corrigé** : ponctuation et nombres ne vont plus au modèle.
- 796 segments sur 1 939 faisaient 3 mots ou moins (phrases coupées par l'italique) ; un fragment
  devenait un texte sur « la politique de la pêche ». **Corrigé** : le paragraphe est traduit en entier.
- NLLB supprimait des phrases entières dans les paragraphes longs. **Corrigé** : découpage en phrases.
- `„ “ « » – —` sont des caractères **inconnus** (`<unk>`) des deux tokenizers → `□` et mots tronqués.
  **Corrigé** : normalisation à l'entrée, typographie restaurée à la sortie.

## 2. Vitesse par paire (200 vraies phrases, 2 cœurs, AVX2, beam 1)

| Paire | OPUS-MT car./s | NLLB car./s | Rapport | RAM OPUS / NLLB |
|---|---|---|---|---|
| fr→en | 3 967 | 764 | 5,2× | 0,45 / 1,70 Go |
| fr→es | 3 862 | 693 | 5,6× | 0,48 / 1,70 Go |
| fr→de | 4 190 | 528 | 7,9× | 0,46 / 1,72 Go |
| fr→ar | 2 645 | 563 | 4,7× | 0,44 / 1,70 Go |
| en→fr | 4 197 | 686 | 6,1× | 0,46 / 1,81 Go |
| es→fr | 3 722 | 710 | 5,2× | 0,48 / 1,71 Go |
| ar→fr | 724 | 121 | 6,0× | 0,44 / 1,55 Go |
| de→fr (livre) | ≈3 700 | ≈645 | 5,8× | 0,46 / 1,72 Go |

## 3. Qualité (FLORES-200 devtest, 300 phrases, références humaines, beam 1)

| Paire | chrF OPUS | chrF NLLB | BLEU OPUS | BLEU NLLB |
|---|---|---|---|---|
| de→fr | 59,7 | 60,5 | 32,1 | 34,3 |
| fr→de | **55,9** | 54,5 | **25,6** | 24,3 |
| en→fr | 68,1 | 68,6 | 45,4 | 46,5 |
| fr→en | 66,1 | 67,2 | 39,3 | 42,3 |
| es→fr | 55,9 | 56,5 | 25,9 | 27,6 |
| fr→es | 52,0 | 52,1 | 23,9 | 23,6 |
| it→fr | 59,4 | 59,4 | 31,3 | 32,2 |
| ar→fr | 53,6 | **55,8** | 24,9 | 29,2 |
| fr→ar | **47,8** | 46,2 | **28,5** | 26,3 |

En→fr et fr→en : ancien moteur OPUS (1.2) ; depuis 1.3, tc-big (section 0).

Sélection automatique (`core.engine_choice`) dérivée de ce tableau : Rapide/Automatique → moteur
spécialisé ; Équilibré → spécialisé sauf si NLLB gagne plus de 0,5 chrF ; Approfondi → meilleur chrF.
FLORES est un texte encyclopédique général : il ne mesure pas la terminologie ésotérique.

## 4. Pistes étudiées et non retenues (pour l'instant)

- **Balises de substitution** pour garder l'italique : mesuré, peu fiable (OPUS 40/62 paragraphes
  intacts, NLLB 33/62, NLLB invente du texte). Remplacé par la relocalisation après traduction
  (61 % des mises en forme replacées sur le livre ; le texte n'est jamais perdu).
- **Réduction du vocabulaire NLLB** (vmap) : mesurée et intégrée en 1.3.0 (voir section 0).
- **ONNX Runtime / OpenVINO / Core ML / GPU Iris Plus** : nouvelle dépendance lourde (impossible à
  livrer par le système de mise à jour actuel), gain non démontré face à CTranslate2 INT8 + MKL sur CPU.
- **fr→it, pt↔fr** : aucun modèle OPUS-MT CTranslate2 testable trouvé ; NLLB reste utilisé.
- **Threads 2 vs 4 (hyper-threading)** : non mesurable fidèlement hors du Mac ; le calibrage automatique,
  le sélecteur (Options avancées) et « Comparer les moteurs » restent dans l'application.

## Reproduire

```
python -m unittest test_bilingual test_core test_engine test_workshop test_quality test_glossary test_updater   # sans modèle
python -m unittest test_integration                                                 # vrais modèles
```
