# Sayli

Entendre, comprendre, répondre en un clic. La voix ne quitte jamais l'appareil.

Sayli aide les personnes sourdes et malentendantes à suivre une conversation :
il transcrit en local ce qui est dit, reconnaît si chaque phrase est une question,
une consigne ou une info, et propose des réponses en boutons.
Sayli ne répond jamais à la place de la personne : c'est elle qui choisit.

> Statut : en développement, rendu le 4 janvier 2027.

## Le problème

Au guichet, au travail ou chez le médecin, presque tout se dit à l'oral. Sans
interprète, une personne sourde peut rater une question ou une consigne, et
répondre prend du temps.

## Comment ça marche

1. **Transcrire** : Whisper transforme la voix en texte, en local, sur l'appareil.
2. **Découper et classer** : chaque phrase devient une carte (question, consigne ou info).
3. **Répondre** : des boutons adaptés, lus à voix haute si la personne le veut.
4. **Fiabiliser** : un nouveau modèle ne remplace l'ancien que s'il passe la gate
   sur un jeu de test scellé, et on surveille la dérive sans garder le texte.

## Données

Aucune donnée n'est stockée dans ce dépôt : elles restent dans `data/`, sur nos PC.

| Source | Usage | Licence |
| --- | --- | --- |
| MIAM (partie LORIA) | entraînement | CC BY-SA 4.0 (fiche : aussi NC), usage non commercial |
| Consignes relues à la main | entraînement | les nôtres |
| DailyDialog, traduit | entraînement du challenger | CC BY-NC-SA 4.0 |
| MPF (Multicultural Paris French) v4.1 | test en oral réel | CC BY-NC-SA 4.0 |
| ding-01 (DinG annoté), Zenodo | test en oral réel | CC BY 4.0, DOI 10.5281/zenodo.15537425 |
| CFPP2000 | test en oral réel | accès libre (conditions à respecter) |
| Common Voice Spontaneous | test en oral réel | CC0 |

## Équipe

- [@MelyOps](https://github.com/MelyOps) : DevSecOps (socle, sécurité de l'image, Terraform)
  et MLOps (évaluation de Whisper, gate, export, rollback).
- [@yasmine-chikh](https://github.com/yasmine-chikh) : MLOps (données, entraînement,
  MLflow, Prefect, drift, model card) et DevSecOps (CI, Docker, accessibilité).

## Limites connues

Sayli suppose de savoir lire le français écrit. Il ne remplace pas un interprète, et ne doit
pas servir seul pour une décision médicale, juridique ou une urgence.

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
