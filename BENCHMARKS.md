# POLYGLOT 1.2.0 — mesures réelles

Toutes les mesures ci-dessous ont été faites avec les **vrais modèles** (CTranslate2 4.9.2, INT8),
pas avec des simulateurs. Machine de mesure : processeur Intel Xeon 2,3 GHz, **limité à 2 cœurs**
(`taskset`) et forcé en **AVX2** (`CT2_FORCE_CPU_ISA=AVX2`), pour approcher le MacBook Pro 2017
(i5 2 cœurs, AVX2). **Ce n'est pas le Mac de l'utilisateur** : les durées absolues y seront
différentes (probablement plus longues). Les rapports entre moteurs sont plus fiables que les durées.

## 0. Nouveautés 1.2.0 (mêmes conditions, vrais modèles)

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

Sélection automatique (`core.engine_choice`) dérivée de ce tableau : Rapide/Automatique → moteur
spécialisé ; Équilibré → spécialisé sauf si NLLB gagne plus de 0,5 chrF ; Approfondi → meilleur chrF.
FLORES est un texte encyclopédique général : il ne mesure pas la terminologie ésotérique.

## 4. Pistes étudiées et non retenues (pour l'instant)

- **Balises de substitution** pour garder l'italique : mesuré, peu fiable (OPUS 40/62 paragraphes
  intacts, NLLB 33/62, NLLB invente du texte). Remplacé par la relocalisation après traduction
  (61 % des mises en forme replacées sur le livre ; le texte n'est jamais perdu).
- **Réduction du vocabulaire NLLB** (vmap) : la couche de sortie (256 000 jetons) pèse environ la moitié
  du décodeur ; gain potentiel réel mais non encore mesuré, risque sur la qualité. Prochaine étape.
- **ONNX Runtime / OpenVINO / Core ML / GPU Iris Plus** : nouvelle dépendance lourde (impossible à
  livrer par le système de mise à jour actuel), gain non démontré face à CTranslate2 INT8 + MKL sur CPU.
- **fr→it, pt↔fr** : aucun modèle OPUS-MT CTranslate2 testable trouvé ; NLLB reste utilisé.
- **Threads 2 vs 4 (hyper-threading)** : non mesurable fidèlement hors du Mac ; le calibrage automatique,
  le sélecteur (Options avancées) et « Comparer les moteurs » restent dans l'application.

## Reproduire

```
python -m unittest test_core test_engine test_workshop test_quality test_glossary test_updater   # sans modèle
python -m unittest test_integration                                                 # vrais modèles
```
