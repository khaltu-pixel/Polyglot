# PolyGLT 1.7.0

Déposez un livre, choisissez les langues et le format de sortie, puis cliquez sur le bouton de traduction. PolyGLT fonctionne hors ligne avec OPUS-MT et NLLB avant toute activation de service.

**Mise à jour** — Dans votre installation existante, ouvrez **Centre de contrôle → Rechercher une mise à jour → Installer la mise à jour**, puis relancez le programme. L’adresse du dépôt reste inchangée pour les installations précédentes.

## Activer Groq une fois

Dans **Centre de contrôle → Connexions · Groq et Microsoft → Groq**, collez votre clé dans le champ masqué et cliquez sur **Tester et activer Groq**. Le test utilise une phrase fictive. Le Trousseau macOS ou le Gestionnaire d’identifiants Windows peut mémoriser la clé. Aucun terminal supplémentaire.

| Services activés | Traitement automatique |
|---|---|
| Aucun | Traduction sur votre ordinateur |
| Groq | Traduction directe des textes courts admissibles. Sur un livre, traduction locale puis relecture ciblée par Groq |
| Microsoft Translator | Traduction des passages admissibles par lots, avec reprise locale |
| Microsoft et Groq | Traduction principale par Microsoft, puis relecture ciblée par Groq. Si Microsoft est indisponible, le traitement Groq et local reste disponible |

Les fichiers et leur mise en page restent sur votre ordinateur. Les services que vous activez reçoivent le texte nécessaire, éventuellement l’intégralité du texte d’un document. Pour ne rien transmettre, choisissez **Options avancées → Traitement → Hors ligne** avant de lancer un travail. Aucun basculement automatique vers l’API OpenAI.

Les quotas et la facturation dépendent du compte de chaque fournisseur. Les contrôles et la relecture sélective ne garantissent pas la fidélité de toutes les traductions. Le rapport détaille les interventions et les éventuels replis.

[Installation, utilisation et limites](README.txt) · [Mesures et protocole](BENCHMARKS.md)
