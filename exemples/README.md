# Données d'exemple (démo)

Ce dossier sert à **`make demo`** : il permet d'entraîner et d'évaluer un modèle de
bout en bout sans avoir accès aux vrais corpus de `data/`.

- Toutes les phrases ont été **inventées**, avec l'aide d'une IA. Aucune
  ne vient d'un corpus réel. Elles ne contiennent aucun prénom ni aucun lieu réel.
- Le modèle obtenu s'appelle « **démo** ». Il est écrit dans `demo_sortie/` (ignoré par
  git), jamais dans `models/`, `docs/resultats/` ou `mlflow.db`.
- Ses scores ne disent **RIEN** de la qualité de Sayli : les phrases sont peu
  nombreuses, simples et écrites pour que la chaîne tourne. Ils montrent seulement
  que l'entraînement, la gate et l'export fonctionnent.

## Fichiers

| Fichier | Colonnes | Rôle |
|---|---|---|
| `miam/exemple.csv` | `Utterance`, `Dialogue_Act` (`ask`, `inform`, `greet`) | remplace MIAM |
| `consignes.csv` | `texte` | consignes d'entraînement |
| `dailydialog.csv` | `texte`, `etiquette` | remplace DailyDialog traduit |
| `dev_phrases.csv` | `id`, `source`, `texte` | phrases du DEV de démo |
| `dev_etiquettes.csv` | `id`, `etiquette` | étiquettes du DEV de démo (4 étiquettes) |

Aucune phrase n'est à la fois dans l'entraînement et dans le DEV
(vérifié par `tests/test_exemples.py`).
