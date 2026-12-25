# Contribuer à Sayli

## Le principe

main est toujours stable. Chaque tâche = une issue, une branche courte, une PR,
une relecture par l'autre, une fusion en squash. Personne ne commite directement sur main.

## Installer le projet

    git clone https://github.com/MelyOps/sayli.git && cd sayli
    python3.11 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt -r requirements-dev.txt
    pip install -e .
    pre-commit install

Toujours `python3.11`, jamais `python3` : sur un Ubuntu récent, `python3` peut être la 3.13 ou la 3.14.

## Fusionner

La fusion est bloquée tant qu'il manque une approbation de l'autre (Approve, pas Comment)
ou que les checks `lint-et-tests` et `gitleaks` ne sont pas verts. L'autrice fusionne
en squash. Un commit poussé après l'approbation l'annule : il faut réapprouver.

Une PR Dependabot peut être approuvée et fusionnée par n'importe laquelle de nous deux
si la CI est verte, sauf si l'une de nous y a poussé un commit : dans ce cas, c'est
l'autre qui approuve.

## Nommer sa branche

type/nom-court : feat/, fix/, docs/, test/, build/, ci/, chore/, data/.
Exemples : docs/readme, ci/lint-tests-secrets, feat/decoupage-phrases.

## Écrire ses commits (conventional commits)

| Type | Pour | Exemple |
| --- | --- | --- |
| feat | une fonctionnalité | feat: découpage des phrases dans l'API |
| fix | une correction | fix: « où » n'est plus pris pour « ou » |
| docs | la documentation | docs: guide d'annotation v1 |
| test | des tests | test: phrases pièges du découpage |
| build | dépendances, outillage | build: pre-commit et ruff |
| ci | la CI | ci: publier l'image sur GHCR |
| chore | l'entretien | chore: ignorer les archives |

Travail fait à deux : à la fin du message de commit, après une ligne vide,
Co-authored-by: pseudo <id+pseudo@users.noreply.github.com>

## Les données et l'anonymat

- Jamais de données, d'audio, de modèle, d'archive ni de secret dans Git : tout reste dans data/.
- Jamais de vrai nom ni d'email personnel : pseudos GitHub et adresses noreply uniquement.
- Jamais d'extrait de MPF ou d'un autre corpus de vraies personnes, même en exemple.
- Jamais git add . : on nomme les fichiers.
- Les jeux de test sont figés avant l'entraînement et ne servent jamais à entraîner.

## Avant d'ouvrir une PR

1. git status : aucun fichier inattendu.
2. pre-commit run --all-files
3. pytest -q
4. Remplir le modèle de PR.

## La relecture

- Sous 24 h. Au-delà, l'admin peut fusionner via la bypass list, en l'écrivant dans la PR.
- La relectrice lance le code chez elle et laisse au moins un vrai commentaire.
- CI rouge : on corrige, on ne contourne pas.

## Dépannage

- Premier pre-commit run très long : il installe gitleaks (quelques minutes).
- end-of-file-fixer ou trailing-whitespace en Failed : ils ont corrigé le fichier.
  Refaire git add sur le fichier, puis relancer git commit.
- nano s'ouvre pendant un git merge : Ctrl+X, puis Entrée (le message par défaut convient).
- Une PR Dependabot de ruff est rouge : ruff doit changer aussi dans .pre-commit-config.yaml.
- « don't commit to branch » : vous êtes sur main, faire git switch -c type/nom puis recommiter.
- « This branch is out-of-date » sur une PR : bouton Update branch.
- gh « not logged in » : relancer gh auth login.
- CI rouge : onglet Actions, cliquer l'étape en erreur, lire les dernières lignes.
