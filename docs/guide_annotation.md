# Guide d'annotation Sayli (v1)

Une étiquette par phrase : question, consigne, info ou hors_categorie.
On annote la phrase telle qu'elle est dite à la personne, sans imaginer ce qu'il y a derrière.

Tous les exemples de ce guide sont inventés.

## Mesure de l'accord

- Annotation croisée à l'aveugle de 50 phrases (10 DinG, 40 MPF, 42 locuteurs),
  le 22 décembre 2026, avec le guide v0.
- Kappa de Cohen : 0,44 (accord brut 64 %), soit un accord modéré.
- 18 désaccords :

  | Désaccord | Nombre |
  | --- | --- |
  | info / hors_categorie | 11 |
  | question / hors_categorie | 3 |
  | question / info | 3 |
  | info / consigne | 1 |

- La frontière info / hors_categorie est la principale difficulté : la v1 la précise
  (règles a, b et c ci-dessous).
- L'étiquette de consensus a été décidée à deux. Le fichier reste hors Git.

## La méthode pour trancher (v1)

Se poser les questions dans cet ordre, et s'arrêter dès qu'on a une réponse.

a. Incompréhensible, trop coupée, ou impossible à comprendre sans un contexte
   extérieur (les règles d'un jeu, une situation qu'on ne connaît pas) ?
   → hors_categorie.

b. Décousue : hésitations, répétitions, idée qui change en cours de route, au point
   qu'on ne peut pas résumer en quelques mots ce qui est dit
   (« Ben non mais attends euh le machin là bref tu vois quoi ») ? → hors_categorie.

c. Seulement une réaction, sans demande ni information (« Ah ouais, carrément »,
   « Comme tu veux », « Ok merci », « Super ! ») ? → hors_categorie.

d. Discours rapporté : la personne répète ce que quelqu'un d'autre a dit, même si
   c'est une question ou un ordre (« Il a dit qu'il viendrait à huit heures »,
   « Ma mère m'a dit ramène le pain ») ? → info.

e. On attend une réponse ou une confirmation, même sans « ? » (« Ça veut dire quoi »,
   « C'est bon pour toi, hein », « Dis-moi si tu viens ») ? → question.
   - En langage familier, une affirmation dite à la personne en face pour vérifier
     (« Je pensais que tu finissais tard aujourd'hui ») demande une confirmation
     → question.
   - Une question claire suivie d'un bout inaudible ou d'un « bon ben » reste une
     question (« Il reste du café ? Bon ben (xxx) »).

f. On demande une action, maintenant ou pour la prochaine fois (« Ferme la porte »,
   « Fallait réserver avant », « Faudra prévenir la prochaine fois ») ? → consigne.

g. Sinon (on affirme, explique, raconte, décrit, et on peut le résumer) → info.

**Exception** : une demande polie en forme de question (« Vous pouvez fermer la
fenêtre ? ») → consigne, comme dans les tests de comportement
(`tests/comportement/pieges.csv`).

### Exemples

| Phrase | Étiquette | Règle |
| --- | --- | --- |
| Ben non mais attends euh le machin là bref tu vois quoi. | hors_categorie | b |
| Ah ouais, carrément. | hors_categorie | c |
| Ok merci. | hors_categorie | c |
| Il a dit qu'il viendrait à huit heures. | info | d |
| Ma mère m'a dit ramène le pain. | info | d |
| Ça veut dire quoi | question | e |
| C'est bon pour toi, hein. | question | e |
| Dis-moi si tu viens. | question | e |
| Je pensais que tu finissais tard aujourd'hui. | question | e |
| Il reste du café ? Bon ben (xxx) | question | e |
| Ferme la porte. | consigne | f |
| Fallait réserver avant. | consigne | f |
| Faudra prévenir la prochaine fois. | consigne | f |
| Vous pouvez fermer la fenêtre ? | consigne | exception |
| Le magasin ferme à 19 h. | info | g |

## Passages inaudibles (xxx)

(xxx) ne suffit pas pour mettre hors_categorie. On classe l'intention si elle reste
claire SANS contexte extérieur :

| Phrase | Étiquette | Pourquoi |
| --- | --- | --- |
| Tu peux me passer le (xxx) ? | question | la demande reste claire |
| Le bus était (xxx) en retard. | info | l'information reste claire |
| Faut que (xxx) le truc. | hors_categorie | on ne sait pas ce qui est demandé |
| Une phrase sur les règles d'un jeu qu'on ne connaît pas, avec (xxx) | hors_categorie | il faut un contexte extérieur |

## Points de vigilance

- **Annoncer un essai** : on applique la méthode normalement.
  « Un, deux, un, deux, on m'entend ? » est une question ;
  « Je fais un essai du son » est une info.
- **Indications de transcription** (« [rires] », « [bruit de fond] »,
  « [discussion en anglais] ») → hors_categorie : ce n'est pas une phrase prononcée.
- **Fragment compréhensible comme correction ou précision** : « Ma voisine, plutôt »
  → info.
- **Remarque sur la situation** : « Tu me fais rire, toi » → info.
- **Formule d'accord seule** : « Si tu veux », « Comme vous voulez » → hors_categorie.

## Phrases sans ponctuation

Si un corpus n'a pas de ponctuation, ajouter « ? » à la fin quand la phrase est
clairement une question à l'oral, puis suivre la méthode pour trancher.

## Nettoyage MPF, avant d'annoter

- Ignorer les tiers Silences et Commentaire.
- Écarter les énoncés avec x, xx, (xxx) et les questions supposées (?).
- Enlever les chevrons < > (garder le texte), les pauses (.) (..), les bruits (rire),
  les marques @s et leurs crochets.
- Enlever les amorces : un mot qui finit par un tiret suivi d'une espace (« ta- »),
  jamais « peut-être ».

## Méthode

- À l'aveugle : on ne regarde jamais la prédiction du modèle avant d'avoir annoté.
- Les 50 premières phrases ont été annotées par les deux, chacune de son côté
  (voir « Mesure de l'accord »). Les désaccords ont donné cette v1 ; le reste
  est partagé entre les deux.
- Le jeu de test est séparé par locuteur, avec 2 à 3 phrases au maximum par personne.
- En cas d'hésitation : on note la règle hésitante dans une colonne commentaire,
  on ne devine pas.

## Mémo

- **q** = on attend une réponse ou une confirmation.
- **c** = on demande une action, maintenant ou pour la prochaine fois.
- **i** = on transmet une information, un récit, une parole rapportée ou une pensée
  qu'on peut résumer.
- **h** = réaction sans contenu, phrase trop coupée, décousue, ou qui demande un
  contexte extérieur.

En cas de doute : chercher ce que la personne essaie de FAIRE avec sa phrase.
