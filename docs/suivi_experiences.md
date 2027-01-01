# Suivi des expériences

Les entraînements du classifieur sont suivis avec MLflow, en local : la base
(`mlflow.db`) et les artefacts (`mlruns/`) ne sont pas dans le dépôt. Cette page montre
ce suivi en 4 captures, prises le 1er janvier 2027.

## À lire avant les chiffres

Ces scores ne sont **pas** ceux de la gate.

| Score | Mesuré sur |
|---|---|
| `macro_f1`, `rappel_question`, `exactitude` | la validation : 20 % des données d'entraînement, donc de l'écrit propre |
| `test_oral_…` | l'ancien jeu de DEV : 50 phrases |
| Scores de la gate | le DEV agrandi : 95 phrases, avec la règle « ? » avant le modèle pour les candidats A et B |

La décision vient de la gate, pas de MLflow. Ses résultats sont dans
[`gate_2026-12-27.json`](resultats/gate_2026-12-27.json), et la règle de décision est dans
[`DECISIONS.md`](../DECISIONS.md).

## Les trois entraînements

![Liste des trois runs de l'expérience sayli, avec macro_f1 et rappel_question](captures/mlflow_runs.png)

L'expérience `sayli` contient trois runs :

- `champion` : MIAM et les consignes relues ;
- `challenger` : les mêmes données, plus DailyDialog traduit ;
- `challenger_b` : les données de `challenger`, plus l'augmentation contrefactuelle.

`champion` a la meilleure `macro_f1` (0,942, contre 0,840 et 0,842), mais sa validation ne
contient pas DailyDialog : ce n'est pas le même jeu que pour les deux autres. Sur les
50 phrases orales, `challenger` fait mieux que lui (0,368 contre 0,290).

## Le run `challenger`

![Métriques et paramètres du run challenger](captures/mlflow_run_challenger.png)

En haut, les métriques. En bas, les paramètres : la graine, les réglages du TF-IDF et de la
régression logistique, et le nombre de phrases par source. Ils servent à refaire
l'entraînement. `macro_f1` vaut 0,840 sur la validation et `test_oral_macro_f1` vaut 0,368
sur les 50 phrases : le modèle est bien moins bon sur l'oral que sur l'écrit propre.

## La matrice de confusion

![Fichier matrice_confusion.json du run challenger](captures/mlflow_matrice.png)

Elle est calculée sur la validation (1 115 phrases). Chaque bloc est une vraie étiquette,
chaque nombre une étiquette prédite, dans l'ordre `question`, `consigne`, `info`,
`hors_categorie`. Exemple : sur 263 questions, 237 sont bien reconnues. L'erreur la plus
fréquente est une `info` prise pour une `consigne` (42 fois).

La ligne qui affiche le chemin local du fichier a été masquée.

## Le registre des modèles

![Registre du modèle sayli-classifieur, alias champion sur la version 2](captures/mlflow_registre.png)

`sayli-classifieur` a trois versions, une par run : 1 pour `champion`, 2 pour `challenger`,
3 pour `challenger_b`. L'alias `champion` désigne le modèle retenu : la version 2. Il ne
faut pas le confondre avec le run nommé `champion`, qui est la version 1. Ce modèle est
celui du candidat A de la gate, utilisé après la règle « ? ».
