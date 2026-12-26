# PolyGLT 1.9.0

Déposez un livre, choisissez les langues et le format de sortie, puis cliquez sur le bouton de traduction. PolyGLT fonctionne hors ligne avec OPUS-MT et NLLB avant toute activation de service.

**Mise à jour** — Dans votre installation existante, ouvrez **Centre de contrôle → Rechercher une mise à jour → Installer la mise à jour**, puis relancez le programme. L’adresse du dépôt reste inchangée pour les installations précédentes.

## Contrôles de la version 1.9

Les moteurs locaux comparent plusieurs hypothèses quand la première semble fautive. Une seconde lecture ciblée vise les phrases de prose incertaines. Les contrôles portent notamment sur les chiffres, les signes et les négations. Leur couverture dépend de la langue. Les variantes terminologiques sont repérées à l’intérieur de chaque livre. Un glossaire explicite garde la priorité.

Lorsque vous activez Groq, une relecture peut inclure jusqu’à 90 caractères du passage voisin de chaque côté et des suggestions terminologiques propres à ce livre. Les passages protégés et les éléments du glossaire restent exclus du contexte envoyé. Cette mémoire disparaît en fin de travail. La clé de cache des relectures tient compte du contexte. Les textes et les exemples ne figurent pas dans les rapports techniques.

Relancez la traduction pour bénéficier de ces contrôles sur un livre déjà traité. Les fichiers déjà exportés restent intacts. Les modèles installés sont réutilisés sans réentraînement et sans nouveau service. Le détail des essais figure dans [les mesures de qualité et de vitesse](BENCHMARKS.md).

## Traduction et suivi

Laissez **F0** et la région de votre ressource Microsoft si vous avez le forfait gratuit. Le suivi sépare le débit local, les demandes d’attente du service, les erreurs réseau et le plafond mensuel estimé. La reprise conserve les passages validés. La relecture Groq cible les passages à risque et le rapport distingue les corrections des validations sans modification. Les repères de mots fournis par Microsoft aident à replacer les styles lorsqu’ils sont disponibles et non ambigus.

## Historique et synchronisation facultative

**Atelier → Historique** affiche les temps, les pannes, la répartition des moteurs, les motifs de rejet et les comparaisons entre versions. Les mesures ne remplacent pas une relecture humaine. Chaque tentative est enregistrée localement sous `rapports/AAAA/MM/version/identifiant.json` tant que la collecte est active. Aucun envoi de rapport par défaut.

Dans **Confidentialité et synchronisation privée**, choisissez l’une des deux méthodes pour lier votre dépôt personnel **PolyGLT-Telemetry**.

- GitHub CLI déjà connecté permet de créer ou relier ce dépôt privé en un clic.
- Sur macOS et Windows, [créez le dépôt](https://github.com/new?name=PolyGLT-Telemetry&visibility=private) en sélectionnant **Private** avec un README. [Créez un jeton à portée limitée](https://github.com/settings/personal-access-tokens/new) pour ce seul dépôt avec **Contents → Read and write**. Utilisez uniquement le champ masqué de PolyGLT. Le jeton est conservé dans le coffre système.

La synchronisation inclut les rapports techniques précédents et les travaux hors ligne. Elle exclut les textes, titres, chemins, clés et rapports de contrôle des livres. Les métadonnées (heure, langues, volumes, environnement) peuvent être sensibles. Le compte GitHub est associé aux commits. Vous pouvez couper les envois, désactiver la collecte et supprimer un rapport local ou sa copie de la branche en ligne. L’historique Git reste conservé. N’ajoutez aucun autre collaborateur au dépôt sans vérifier ses droits.

Pour une analyse ultérieure par ChatGPT, accordez séparément l’accès à ce dépôt privé dans le connecteur GitHub. L’analyse se fait sur demande. Pour exploiter une copie locale du dépôt avec les sources complètes, utilisez `python analyse_reports.py chemin-du-depot-prive`. Le tableau de bord intégré fonctionne aussi sans GitHub.

## Activer Groq une fois

Dans **Centre de contrôle → Connexions · Groq et Microsoft → Groq**, collez votre clé dans le champ masqué et cliquez sur **Tester et activer Groq**. Le test utilise une phrase fictive. Le Trousseau macOS ou le Gestionnaire d’identifiants Windows peut mémoriser la clé. Aucun terminal supplémentaire.

| Services activés | Traitement automatique |
|---|---|
| Aucun | Traduction sur votre ordinateur |
| Groq | Traduction directe des textes courts admissibles. Sur un livre, traduction locale puis relecture ciblée par Groq |
| Microsoft Translator | Traduction des passages admissibles par lots, avec reprise locale |
| Microsoft et Groq | Traduction principale par Microsoft, puis relecture ciblée par Groq. Si Microsoft est indisponible, le traitement Groq et local reste disponible |

Les fichiers et leur mise en page restent sur votre ordinateur. Les services que vous activez reçoivent le texte nécessaire, éventuellement l’intégralité du texte d’un document. Pour garder le texte sur votre machine, choisissez **Options avancées → Traitement → Hors ligne** avant de lancer un travail. Aucun basculement automatique vers l’API OpenAI.

Les quotas et la facturation dépendent du compte de chaque fournisseur. Les contrôles et la relecture sélective ne garantissent pas la fidélité de toutes les traductions. Le rapport détaille les interventions et les éventuels replis.

[Installation, utilisation et limites](README.txt) · [Mesures et protocole](BENCHMARKS.md)
