# POLYGLOT 1.6.0

Traduisez des livres et des documents localement avec OPUS-MT et NLLB. Déposez le livre, choisissez les langues et le format, puis cliquez sur **Traduire**.

Si POLYGLOT est déjà installé, ouvrez **Centre de contrôle → Rechercher une mise à jour → Installer la mise à jour**, puis relancez le programme.

## Dans cette version

- Suivez la lecture des PDF page par page. Les reconnaissances réussies sont mises en cache pour les reprises.
- Les scans de texte en une colonne peuvent retrouver leur place. Les pages complexes gardent une traduction en annexe lorsque leur texte est lisible. Une note peut accompagner les couvertures illustrées.
- Le moteur consacre plus de calcul aux titres et à certaines phrases courtes incertaines. Des phrases à cheval sur deux pages scannées peuvent être traduites ensemble.
- Tous les formats de traduction bénéficient d’une relecture facultative de 12 extraits au maximum. Vous pouvez échanger un fichier JSON sans clé, choisir un modèle local ou autoriser une requête OpenAI payante. Par défaut, la traduction et la relecture restent hors ligne.

La qualité dépend du texte, de la reconnaissance des caractères et des modèles disponibles. Vérifiez le rapport, les noms et les passages difficiles.

[Installation, utilisation et limites](README.txt) · [Mesures et protocole](BENCHMARKS.md)
