# Sayli

Entendre, comprendre, répondre en un clic. En local, la voix ne quitte jamais l'ordinateur.

Sayli aide les personnes sourdes et malentendantes à suivre une conversation :
il transcrit ce qui est dit, reconnaît si chaque phrase est une question,
une consigne ou une info, et propose des réponses en boutons.
Sayli ne répond jamais à la place de la personne : c'est elle qui choisit.

> Statut : en développement, rendu le 4 janvier 2027.

## Pourquoi Sayli, alors que mon téléphone transcrit déjà ?

Le téléphone affiche ce qui est dit. Sayli essaie en plus de repérer ce qu'on attend
de la personne (une question à laquelle répondre, une consigne à suivre), et lui
propose des réponses qu'elle choisit elle-même.

<À COMPLÉTER : passage provisoire, à réécrire.>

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
  - Un audio accepté (10 Mo au plus) reste en mémoire du début à la fin. Un envoi de
    plus de 10 Mo passe par un fichier temporaire du conteneur, effacé à la fin de la
    requête, puis il est refusé sans être décodé.
  - Le serveur web ne journalise pas les visites : ni adresse IP, ni liste des pages
    demandées.
- **Ce que l'application journalise** : pour chaque carte, trois mesures servent à
  surveiller la dérive du modèle (voir « Comment ça marche ») : l'étiquette prédite,
  une tranche de longueur (1-3, 4-8, 9-15 ou plus de 15 mots) et si la règle « ? » a
  décidé. Jamais le texte.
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
   ordinateur en local, ou dans notre conteneur pour la démo en ligne. Si le son est
   presque nul, Whisper n'est pas lancé. S'il invente sur un silence une phrase connue
   (un générique de sous-titres), elle est écartée. Sans aucune carte, la page affiche
   « Je n'ai rien entendu. Vérifiez le micro, puis réessayez. » Pendant
   l'enregistrement, elle dit si du son arrive.
2. **Découper et classer** : chaque phrase devient une carte. Le modèle lui donne une
   étiquette (question, consigne, info ou hors catégorie), puis des règles de mots
   vérifient le type affiché. « Hors catégorie » s'affiche « Discussion ». On coupe après
   « . », « ? » ou « ! », quand la personne fait une pause, et, au-delà de 20 mots, à la
   virgule la plus proche du milieu. Au-delà de 30 mots sans ponctuation, on coupe avant
   une majuscule ou un mot de liaison (« du coup », « parce que »). Une carte n'est
   jamais coupée entre un nombre et son mot (« 9 heures »).
3. **Répondre** : des boutons adaptés. La réponse choisie s'affiche en grand, pour la
   montrer à la personne en face ; « Autre… » permet d'écrire sa propre réponse.
4. **Fiabiliser** :
   - un nouveau modèle ne remplace l'ancien que s'il passe la gate, une règle écrite
     avant de lancer l'évaluation (voir « Résultats ») ;
   - le jeu de test scellé ne s'ouvre qu'une fois, sur le modèle final :
     <À COMPLÉTER : jeux scellés> ;
   - la dérive est surveillée avec le PSI, à partir des trois mesures par carte
     (`docs/surveillance.md`). La référence est à recalculer après le nouveau
     découpage (T57, #143) : <À COMPLÉTER> ;
   - en cas de problème, on revient à une version précédente avec `deploy.yml`
     (`docs/runbook_rollback.md`).

## Résultats

Gate des candidats (T46), sur les 95 phrases du jeu de réglage (DEV) : 20 questions,
8 consignes, 36 infos et 31 hors catégorie. Détail : `docs/resultats/gate_2026-12-27.json`.

| Modèle | Macro-F1 | Rappel des questions | Exactitude |
| --- | --- | --- | --- |
| R0 : la règle « ? » seule | 0,379 | 0,80 | 0,547 |
| A : règle « ? » puis le classifieur | 0,543 | 0,85 | 0,558 |
| B : comme A, avec augmentation contrefactuelle | 0,558 | 0,85 | 0,568 |

A bat R0 de +0,164 en macro-F1 (intervalle à 95 % : de +0,058 à +0,261). B ne bat
pas A d'au moins 0,05 (+0,015, intervalle de +0,000 à +0,044) : A, le plus simple,
est retenu.

La fiche du modèle (données, évaluation, limites, vie privée) est dans
[`docs/fiche_modele.md`](docs/fiche_modele.md).

Ce que ce tableau ne prouve pas :

- **Le DEV est petit** (95 phrases) et enrichi en consignes : les intervalles sont
  larges, et les parts d'étiquettes ne sont pas celles de la vie courante.
- **Il est transcrit par des personnes, pas par Whisper** : il mesure le classement
  seul. La mesure de toute la chaîne, de l'audio à l'étiquette, sur les 74 phrases qui
  ont un audio : macro-F1 de 0,550 avec le texte écrit par une personne et de 0,358
  avec celui de Whisper ; 10 questions trouvées sur 11, puis 4 sur 11 (T53).
- **Ce n'est pas le résultat final** : le jeu scellé n'a pas encore été ouvert
  (<À COMPLÉTER : jeux scellés>).
- **Ce n'est pas un test avec des personnes sourdes ou malentendantes.**

## Architecture

```mermaid
flowchart LR
  subgraph Code
    P[Page web] --> API[API FastAPI]
    API --> W[Whisper small]
    W --> D[Découpage en cartes]
    D --> C["Classement : règle « ? » puis modèle"]
    C --> B[Boutons]
  end
  subgraph Modèle
    E[Entraînement, suivi MLflow] --> G[Gate sur le DEV]
    G --> X[Export avec empreinte SHA-256]
  end
  subgraph Infra
    CI[GitHub Actions] --> I[Image sur GHCR]
    I --> CA[Azure Container Apps]
    S[Stockage Azure privé] -->|lecture seule| CA
  end
  X --> S
  CA -.-> API
```

L'enchaînement entraînement, gate et export est orchestré par Prefect
(`python -m sayli.pipeline`). Le classifieur n'est pas dans l'image : en ligne, il est
monté en lecture seule depuis un stockage privé, et l'application vérifie son
empreinte avant de le charger.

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
licences des données d'entraînement. Les captures et le résumé des expériences sont dans
[`docs/suivi_experiences.md`](docs/suivi_experiences.md).

## Données

Aucune donnée n'est stockée dans ce dépôt : elles restent dans `data/`, sur nos PC.
Le détail (sources, licences, provenance des consignes) est dans `docs/donnees.md`.

| Source | Usage | Licence |
| --- | --- | --- |
| MIAM (partie LORIA) | entraînement | CC BY-SA 4.0 (fiche : aussi NC), usage non commercial |
| Consignes relues à la main | entraînement | les nôtres |
| DailyDialog, traduit | entraînement des candidats A et B | CC BY-NC-SA 4.0 |
| MPF (Multicultural Paris French) v4.1 | test en oral réel | CC BY-NC-SA 4.0 |
| ding-01 (DinG annoté), Zenodo | test en oral réel | CC BY 4.0, DOI 10.5281/zenodo.15537425 |
| CFPP2000 | test en oral réel | accès libre, licence non affichée : recherche et enseignement, sans redistribution |
| Common Voice Spontaneous | test en oral réel (bonus) | CC0 |

## Limites connues

Sayli suppose de savoir lire le français écrit. Il ne remplace pas un interprète, et ne doit
pas servir seul pour une décision médicale, juridique ou une urgence.

- **Pas encore de test avec des personnes sourdes ou malentendantes.** Les essais de
  l'application au micro ont été faits par l'équipe et une personne de l'entourage,
  avec des phrases inventées.
- **Whisper est la limite n° 1.** Il peut enlever, ajouter ou changer un mot, ou perdre
  une information clé comme une heure ou une personne. Les « ? » se perdent quand on
  parle vite. Sur un silence, une phrase inventée qui n'est pas dans notre courte liste
  passe encore. Il déforme aussi parfois un mot : « pas faux » est devenu « non faux ».
- **Le français familier et l'argot** sont moins bien transcrits.
- **Un accent** a semblé plus difficile pour une seule personne. C'est une
  observation, pas une mesure.
- **Le modèle voit trop de consignes.** Sur les 95 phrases du DEV, le modèle A annonce
  17 consignes : 5 sont justes, sur 8 vraies consignes. La page corrige donc le type
  affiché avec des règles de mots (« Ferme… », « il faudrait… »). Une consigne dite sans
  ces mots (« Tu fermes la porte. ») peut s'afficher en info : la phrase entière reste
  visible, et « Je m'en occupe » est proposé si le modèle avait vu une consigne.
- **Info et hors catégorie sont souvent confondues**, mais cela change rarement les
  boutons : les deux ont presque toujours les mêmes. Exception : une info pratique
  (« demain », « travaux »…) propose « Merci de me prévenir ».
- **Les demandes polies dépendent du « ? ».** Une même demande (« Tu peux fermer la
  porte ») est classée en consigne sans « ? » et en question avec « ? ». Son type et
  ses boutons dépendent donc du « ? » que Whisper écrit ou oublie. C'est un exemple
  essayé sur quelques phrases avec le modèle A, pas une mesure.
- **Le tu ou le vous** des boutons est choisi phrase par phrase.
- **Un long récit sans ponctuation** est coupé avec une liste de mots de liaison. Sans
  aucun de ces mots, il reste une seule longue carte.
- **Le jeu de réglage (DEV) est petit** (95 phrases) : les intervalles de confiance
  sont larges.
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
- Moins d'infos prises pour des consignes : une nouvelle gate, avec un critère sur la
  précision des consignes fixé d'avance et de nouvelles phrases annotées (voir T66 dans
  `DECISIONS.md`).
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
