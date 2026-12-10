# POLYGLOT 1.1.0 — mesures réelles

Toutes les mesures ci-dessous ont été faites avec les **vrais modèles** (CTranslate2 4.9.2, INT8),
pas avec des simulateurs. Machine de mesure : processeur Intel Xeon 2,3 GHz, **limité à 2 cœurs**
(`taskset`) et forcé en **AVX2** (`CT2_FORCE_CPU_ISA=AVX2`), pour approcher le MacBook Pro 2017
(i5 2 cœurs, AVX2). **Ce n'est pas le Mac de l'utilisateur** : les durées absolues y seront
différentes (probablement plus longues). Les rapports entre moteurs sont plus fiables que les durées.

## 1. Livre complet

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
- **Threads 2 vs 4 (hyper-threading)** : non mesurable fidèlement hors du Mac ; le sélecteur et le bouton
  « Comparer les moteurs » restent dans l'application.

## Reproduire

```
python -m unittest test_core test_engine test_workshop test_quality test_updater   # sans modèle
python -m unittest test_integration                                                 # vrais modèles
```
