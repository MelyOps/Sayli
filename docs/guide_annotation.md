# Guide d'annotation Sayli (v0)

Une étiquette par phrase : question, consigne, info ou hors_categorie.
On annote la phrase telle qu'elle est dite à la personne, sans imaginer ce qu'il y a derrière.

## Ordre de décision (on s'arrête à la première règle qui s'applique)

1. Inaudible ou incompréhensible (xx, (xxx), phrase coupée sans sens) : hors_categorie.
2. Réaction sans contenu et sans demande (« Ouais. », « Hum. », « Ah bon ? »,
   « D'accord. », « Ah ouais. ») : hors_categorie.
   Une phrase courte qui demande quelque chose reste une consigne ou une question
   (« Viens. », « Laisse tomber. », « Tu pars ? »).
3. Discours rapporté (après « il m'a dit », « ils me font », « je leur fais ») : info,
   même si la phrase rapportée est une question ou un ordre.
4. Finit par « ? » : question. Une demande polie avec « ? » (« Tu peux fermer ? »)
   est une question.
5. Demande d'agir adressée à la personne (impératif, « faut », « il faut », « tu dois »,
   « vous devez », « n'oublie pas ») : consigne. Une heure ou une dose ne change rien.
6. Sinon : info.

## Exemples

| Phrase | Étiquette | Règle |
| --- | --- | --- |
| C'était bien ce jour-là xx. | hors_categorie | 1 |
| Ouais. | hors_categorie | 2 |
| Ah bon ? | hors_categorie | 2 |
| Il m'a fait on rentre comment. | info | 3 |
| Ma mère m'a dit ramène le pain. | info | 3 |
| Tu peux me passer le sel ? | question | 4 |
| Tu pars quand ? | question | 4 |
| Tu sais où sont mes clés ? | question | 4 |
| Tu dois prendre ton médicament avant 12 h ? | question | 4 |
| Prends le médicament avant 12 h. | consigne | 5 |
| Faut être là avant 9 h pour pas rater le train. | consigne | 5 |
| Laisse tomber. | consigne | 5 |
| Viens. | consigne | 5 |
| Le magasin ferme à 19 h. | info | 6 |
| Il fait froid ici. | info | 6 |
| Moi je préfère le foot. | info | 6 |

## Phrases sans ponctuation

Si un corpus n'a pas de ponctuation, ajouter « ? » à la fin quand la phrase est
clairement une question à l'oral, puis suivre l'ordre de décision.

## Nettoyage MPF, avant d'annoter

- Ignorer les tiers Silences et Commentaire.
- Écarter les énoncés avec x, xx, (xxx) et les questions supposées (?).
- Enlever les chevrons < > (garder le texte), les pauses (.) (..), les bruits (rire),
  les marques @s et leurs crochets.
- Enlever les amorces : un mot qui finit par un tiret suivi d'une espace (« ta- »),
  jamais « peut-être ».

## Méthode

- À l'aveugle : on ne regarde jamais la prédiction du modèle avant d'avoir annoté.
- Les 50 premières phrases sont annotées par les deux, chacune de son côté.
  On calcule le kappa, on discute les désaccords, on corrige ce guide (v1),
  puis on se partage le reste.
- Le jeu de test est séparé par locuteur, avec 2 à 3 phrases au maximum par personne.
- En cas d'hésitation : on note la règle hésitante dans une colonne commentaire,
  on ne devine pas.
