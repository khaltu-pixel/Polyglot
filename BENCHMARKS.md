# POLYGLOT 1.3.3 — mesures réelles

Toutes les mesures ci-dessous ont été faites avec les **vrais modèles** (CTranslate2 4.9.2, INT8),
pas avec des simulateurs. Machine de mesure : processeur Intel Xeon 2,3 GHz, **limité à 2 cœurs**
(`taskset`) et forcé en **AVX2** (`CT2_FORCE_CPU_ISA=AVX2`), pour approcher le MacBook Pro 2017
(i5 2 cœurs, AVX2). **Ce n'est pas le Mac de l'utilisateur** : les durées absolues y seront
différentes (probablement plus longues). Les rapports entre moteurs sont plus fiables que les durées.

## 0. Nouveautés 1.3.3 — PDF : texte reconstruit avant traduction, OCR (mêmes conditions)

**Banc d'essai PDF (reproductible).** 600 phrases FLORES-200 devtest par langue, regroupées en
141 paragraphes de 2 à 6 phrases avec un titre « Chapitre n » tous les 9 paragraphes, mises en page
comme un livre (A5, texte justifié, en-tête courant, numéro de page) par Calibre : 43 à 51 pages.
Chaque PDF existe en deux versions : couche texte, et scan (pages rendues en image 200 dpi, lues
par Tesseract 5). On compare ce qui est réellement envoyé au moteur (unités de traduction après
découpage en phrases), avec 1.3.2 et avec 1.3.3, sur le même texte extrait.

| PDF | phrases entières 1.3.2 → 1.3.3 | en-têtes traduits | fragments sans fin de phrase | titres perdus |
|---|---|---|---|---|
| anglais, texte | 590/616 (95,8 %) → 611/616 (99,2 %) | 43 → 0 | 12 → 0 | 0 |
| anglais, scan | 572/616 (92,9 %) → 591/616 (95,9 %) | 43 → 0 | 12 → 1 | 0 |
| français, texte | 573/616 (93,0 %) → 611/616 (99,2 %) | 49 → 0 | 24 → 1 | 0 |
| français, scan | 522/616 (84,7 %) → 556/616 (90,3 %) | 49 → 0 | 23 → 0 | 0 |
| allemand, texte | 558/616 (90,6 %) → 615/616 (99,8 %) | 51 → 0 | 35 → 7 | 0 |
| allemand, scan | 538/616 (87,3 %) → 593/616 (96,3 %) | 51 → 0 | 35 → 7 | 0 |
| espagnol, texte | 589/616 (95,6 %) → 615/616 (99,8 %) | 49 → 0 | 19 → 1 | 0 |
| espagnol, scan | 577/616 (93,7 %) → 604/616 (98,1 %) | 49 → 0 | 19 → 0 | 0 |

Pour les scans, les phrases restantes ne sont pas coupées : elles diffèrent de l'original à cause
de l'OCR (apostrophes, caractères mal lus). Les 7 « fragments » allemands restants n'en sont pas :
ce sont des phrases complètes qui finissent par le guillemet allemand « “ », que la mesure ne
comptait pas comme fin de phrase (vérifié une par une).

**Qualité de traduction** (chrF document entier contre la traduction humaine FLORES en français,
moteurs OPUS-MT, beam 1) :

| PDF → français | 1.3.2 | 1.3.3 |
|---|---|---|
| anglais (tc-big), texte / scan | 84,47 / 84,43 | 84,71 / 84,69 |
| allemand, texte / scan | 79,89 / 79,88 | 79,99 / 79,99 |
| espagnol, texte / scan | 79,36 / 79,34 | 79,62 / 79,59 |

Gain modeste en moyenne (+0,1 à +0,26) : seules 4 à 9 % des phrases étaient touchées, mais ce sont
celles qui sortaient incompréhensibles (« se convaincra qu'il DANS LES SIGNES EAUX 17 n'a aucun
désir »).

**Livre réel scanné** (202 pages, anglais, 12 pages avec couche texte) : après reconstruction,
aucun en-tête courant ni numéro de page dans le texte, aucune phrase coupée en fin de paragraphe
(contrôle : paragraphe sans ponctuation finale suivi d'une minuscule = 0), 2 pages illisibles
signalées. Traduction tc-big anglais → français, 2 cœurs : 194–197 s (nouveau découpage) contre
181–209 s (ancien), soit une vitesse **inchangée** (écart dans la variation entre deux essais).

**OCR.** PDF scanné de 97 pages, Tesseract, 2 cœurs : 1.2.0 596 s au total dont lecture 553 s ;
1.3.3 188 s dont lecture 138 s (2 pages à la fois, un fil Tesseract par page ; sans cette limite,
4 processus × 4 fils saturaient la machine). Livre de 202 pages : lecture en 122 s.
Cache OCR (livre de 202 pages, 2 cœurs) : 1re lecture 125,0 s ; reprise ou retraduction 5,2 s, texte
identique page par page (clé : empreinte du PDF + numéro de page + moteur OCR + langue).

## 0 bis. Nouveautés 1.3.1 — moteurs accélérés (mêmes conditions, vrais modèles)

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

## 0 ter. Nouveautés 1.3.0 (mêmes conditions, vrais modèles)

FLORES-200 devtest, **200 phrases**, pipeline POLYGLOT 1.3 complet, beam 1 sauf mention, 2 cœurs AVX2.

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

## 0 quater. Nouveautés 1.2.0 (mêmes conditions, vrais modèles)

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
