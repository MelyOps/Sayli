# Sayli

Entendre, comprendre, répondre en un clic. En local, la voix ne quitte jamais l'ordinateur.

Sayli aide les personnes sourdes et malentendantes à suivre une conversation :
il transcrit ce qui est dit, reconnaît si chaque phrase est une question,
une consigne ou une info, et propose des réponses en boutons.
Sayli ne répond jamais à la place de la personne : c'est elle qui choisit.

> Statut : en développement, rendu le 4 janvier 2027.

## Pour tester tout de suite

- Démo en ligne : <À COMPLÉTER : lien de la démo>. La première ouverture peut prendre
  une minute : l'application s'éteint quand personne ne l'utilise, et se rallume au
  premier appel.
- Sans micro : écrire une phrase dans le champ de texte, puis cliquer sur **Analyser**.
- Avec micro : cliquer sur **Enregistrer**, parler, puis cliquer sur **Arrêter**.
  L'enregistrement s'arrête tout seul au bout de 2 minutes.
- On peut aussi choisir un fichier avec **Envoyer un fichier audio** (2 minutes ou
  10 Mo au maximum).

## Où va la voix

- **En local** (avec Docker, voir « Lancer chez vous ») : tout se passe sur votre
  ordinateur. Le modèle Whisper est dans l'image, et l'application ne télécharge rien
  pendant qu'elle tourne. La voix ne quitte jamais l'ordinateur.
- **Dans la démo en ligne** : l'audio est envoyé à notre propre conteneur sur Azure.
  Il y est transcrit en mémoire. L'application n'écrit ni l'audio ni le texte sur le
  disque, ne les conserve pas et ne les écrit pas dans ses journaux.
  - Une précision technique : le serveur web (Starlette) garde en mémoire un envoi
    jusqu'à 1 Mo. Au-delà, il le met dans un fichier temporaire du conteneur pendant
    la requête, puis l'efface.
  - Pour l'instant, le serveur web journalise chaque visite, comme la plupart des
    sites : l'adresse IP, la page demandée (par exemple `POST /transcrire`) et le code
    de réponse, jamais le contenu. Dans Azure, ces journaux sont gardés 30 jours dans
    Log Analytics. <À COMPLÉTER : vérifier après le premier déploiement si l'adresse
    journalisée est celle du visiteur ou celle du proxy d'Azure.>
- **« Garder »** (garder une carte pour la relire plus tard) est désactivé dans la
  démo en ligne. Il ne s'active que si la variable `SAYLI_GARDER` donne un fichier, et
  la démo en ligne ne la définit pas. Il est aussi désactivé par défaut dans l'image
  Docker.

## Le problème

Au guichet, au travail ou chez le médecin, presque tout se dit à l'oral. Sans
interprète, une personne sourde peut rater une question ou une consigne, et
répondre prend du temps.

## Comment ça marche

1. **Transcrire** : Whisper (modèle `small`) transforme la voix en texte, sur votre
   ordinateur en local, ou dans notre conteneur pour la démo en ligne.
2. **Découper et classer** : chaque phrase devient une carte (question, consigne, info ou hors catégorie).
3. **Répondre** : des boutons adaptés. La réponse choisie s'affiche en grand, pour la
   montrer à la personne en face ; « Autre… » permet d'écrire sa propre réponse.
4. **Fiabiliser** : un nouveau modèle ne remplace l'ancien que s'il passe la gate
   sur un jeu de test scellé. La surveillance de la dérive, sans garder le texte, est
   prévue.

## Lancer chez vous

Il faut Docker. Les tags publiés sont les SHA de commit courts, plus `latest`
(dernière version de `main`).

```bash
docker run --rm -p 127.0.0.1:8000:8000 ghcr.io/melyops/sayli:latest
```

Puis ouvrir <http://localhost:8000>. `127.0.0.1` garde l'application accessible
seulement depuis votre ordinateur.

Cette version n'a pas le classifieur entraîné. Ses données d'entraînement sont sous
licence non commerciale, donc il n'est pas publié dans l'image (voir `DECISIONS.md`,
T42). Elle utilise une règle simple : une phrase qui finit par « ? » est une question,
tout le reste est une info. Elle ne reconnaît donc pas les consignes.

L'image est construite pour `amd64` (processeurs Intel et AMD). Sur un Mac à puce
Apple, elle tourne en émulation, donc lentement :

```bash
docker run --rm --platform linux/amd64 -p 127.0.0.1:8000:8000 ghcr.io/melyops/sayli:latest
```

### Pour développer

Python 3.11 :

```bash
git clone https://github.com/MelyOps/sayli.git && cd sayli
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
pip install -e .
pre-commit install
pytest -q
```

Puis `uvicorn sayli.api.app:app --reload` et <http://127.0.0.1:8000>. Sans Docker, le
modèle Whisper n'est pas fourni : il est téléchargé à la première transcription. Les
règles de contribution sont dans `CONTRIBUTING.md`.

## Suivi des expériences

Les entraînements et les évaluations sont suivis avec MLflow, en local, sur nos PC
(`mlflow.db` et `mlruns/`, hors du dépôt). Les modèles ne sont pas publiés, à cause des
licences des données d'entraînement. Les captures et le résumé des expériences seront
dans `docs/` : <À COMPLÉTER>.

## Données

Aucune donnée n'est stockée dans ce dépôt : elles restent dans `data/`, sur nos PC.
Le détail (sources, licences, provenance des consignes) est dans `docs/donnees.md`.

| Source | Usage | Licence |
| --- | --- | --- |
| MIAM (partie LORIA) | entraînement | CC BY-SA 4.0 (fiche : aussi NC), usage non commercial |
| Consignes relues à la main | entraînement | les nôtres |
| DailyDialog, traduit | entraînement du challenger | CC BY-NC-SA 4.0 |
| MPF (Multicultural Paris French) v4.1 | test en oral réel | CC BY-NC-SA 4.0 |
| ding-01 (DinG annoté), Zenodo | test en oral réel | CC BY 4.0, DOI 10.5281/zenodo.15537425 |
| CFPP2000 | test en oral réel | accès libre (conditions à respecter) |
| Common Voice Spontaneous | test en oral réel | CC0 |

## Limites connues

Sayli suppose de savoir lire le français écrit. Il ne remplace pas un interprète, et ne doit
pas servir seul pour une décision médicale, juridique ou une urgence.

- **Pas encore de test avec des personnes sourdes ou malentendantes.** Les essais de
  l'application au micro ont été faits par l'équipe et une personne de l'entourage,
  avec des phrases inventées.
- **Whisper est la limite n° 1.** Il peut enlever, ajouter ou changer un mot, ou perdre
  une information clé comme une heure ou une personne. Les « ? » se perdent quand on
  parle vite.
- **Le français familier et l'argot** sont moins bien transcrits.
- **Un accent** a semblé plus difficile pour une seule personne. C'est une
  observation, pas une mesure.
- **Les consignes** sont le point faible du classifieur.
- **Les demandes polies** (« Vous pouvez baisser le volume ») sont classées en info
  sans « ? » et en question avec « ? ».
- **Le tu ou le vous** des boutons est choisi phrase par phrase.
- **Le jeu de réglage (DEV) est petit** (environ 95 phrases) : les intervalles de
  confiance sont larges.
- **Pour lancer Sayli simplement chez soi, il faut Docker.**

## Axes d'amélioration

- Des suggestions de réponses par un petit modèle de langue local.
- Un Whisper plus gros. Lors de la comparaison T29, `medium` faisait moins d'erreurs
  de mots que `small`, mais gardait moins bien les « ? » (voir `DECISIONS.md`).
- Mesurer l'effet de l'accent : Common Voice filtré par accent déclaré, et le
  benchmark CFPR avec accents présenté à LREC 2026.
- Whisper dans le navigateur.
- Lire la réponse choisie à voix haute, si la personne le veut.
- Une application mobile avec les modèles embarqués. Il faudrait réentraîner le
  classifieur sur des données à licence ouverte.
- Une annotation à plus grande échelle, avec un outil auto-hébergé comme Label Studio.
- Un backend Terraform distant, pour que les deux membres puissent faire un apply.

## Équipe

- [@MelyOps](https://github.com/MelyOps) : DevSecOps (socle, sécurité de l'image, Terraform)
  et MLOps (évaluation de Whisper, gate, export, rollback).
- [@yasmine-chikh](https://github.com/yasmine-chikh) : MLOps (données, entraînement,
  MLflow, Prefect, drift, model card) et DevSecOps (CI, Docker, accessibilité).

## Licence

Tous droits réservés. Le code est visible pour l'évaluation du projet de master ;
toute réutilisation nécessite une autorisation. Les données et outils de tiers
gardent leur licence.

## Crédits

MPF (Multicultural Paris French), version 4.1, Ortolang, 2023. Direction scientifique :
Françoise Gadet. https://doi.org/10.82270/mpf/v4.1. Référence : Gadet F. (dir.) 2017,
*Les parlers jeunes dans l'Île-de-France multiculturelle*, Ophrys. Dans Sayli, un
échantillon est segmenté et annoté pour l'évaluation ; les données ne sont pas
redistribuées.
