# Fiche du modèle : sayli-classifieur

Cette fiche dit ce que fait le modèle de Sayli, sur quoi il a appris, ce qu'il vaut et
où il se trompe. Chaque partie indique le fichier d'où viennent ses chiffres.
« À COMPLÉTER » veut dire : pas encore mesuré, ou pas encore écrit dans le dépôt.

## 1. Le modèle

Le modèle lit une phrase en français et lui donne une étiquette : `question`,
`consigne`, `info` ou `hors_categorie`. Sayli s'en sert pour choisir les boutons de
réponse à proposer.

| | |
| --- | --- |
| Nom | `sayli-classifieur` |
| Version retenue | candidat A : la règle « ? » d'abord, puis le modèle `challenger` pour le reste |
| Registre MLflow (local, hors du dépôt) | alias `champion`, version 2 |
| Empreinte SHA-256 | `b08bdaad280d63b2d6c277e18cd51cc865756134fbe2170f02c0fd54f02e98b0` |
| Graine | 2026 |

**La règle « ? ».** Une phrase qui finit par « ? » est une question. Le modèle n'est
appelé que pour les autres phrases. L'empreinte et la version MLflow désignent le modèle
seul : la règle est dans le code (`src/sayli/modele/hybride.py`).

**Attention aux noms.** Dans la gate, « champion » désigne l'ancien modèle (R1), entraîné
sans DailyDialog. Dans MLflow, l'alias `champion` désigne maintenant la version 2,
c'est-à-dire le `challenger` retenu.

**La méthode.**

1. TF-IDF : chaque phrase devient une liste de nombres, à partir de ses mots (seuls et
   par deux) et de ses petits morceaux de 2 à 5 caractères.
2. Régression logistique : elle apprend quel poids donner à chaque morceau pour chaque
   étiquette. Avec `class_weight="balanced"`, une étiquette rare compte autant qu'une
   étiquette fréquente.

**Pourquoi ce choix.** C'est une baseline, un premier modèle simple qui sert de point de
comparaison. Il est lisible (on peut regarder le poids de chaque morceau) et rapide sur
un processeur ordinaire (CPU), sans carte graphique.

Sources : `docs/resultats/gate_2026-12-27.json` (empreinte),
`src/sayli/modele/entrainer.py` (méthode, graine), `DECISIONS.md` (T36, T39, T46).

## 2. Usage prévu et usages à éviter

**Prévu.** Aider une personne sourde ou malentendante à suivre une conversation : repérer
si on lui pose une question ou si on lui donne une consigne, et lui proposer des
réponses. C'est toujours elle qui choisit. Usage non commercial uniquement.

**À éviter.**

- S'en servir seul pour une décision médicale ou juridique, ou dans une urgence.
- S'en servir à la place d'un interprète.
- S'en servir pour surveiller ou juger les personnes qui parlent.
- S'en servir dans une autre langue que le français : il n'a appris que sur du français.

Sources : `README.md` (« Limites connues »), `DECISIONS.md` (« Produit et cloud »),
`docs/donnees.md` (licences).

## 3. Données d'entraînement

| Source | Étiquettes apportées | Phrases | Licence |
| --- | --- | --- | --- |
| MIAM, partie LORIA | `question`, `info`, `hors_categorie` | 8 688 | CC BY-SA 4.0, la fiche mentionne aussi NC : on applique la plus stricte, usage non commercial |
| Consignes relues à la main | `consigne` | 397 | les nôtres |
| DailyDialog, traduit en français (DeepL) | `question`, `consigne`, `info` | 1 998 (2 000 demandées, au plus un tiers par étiquette) | CC BY-NC-SA 4.0 |

**Nombre de phrases par étiquette, après suppression des doublons :**

| question | consigne | info | hors_categorie | Total |
| --- | --- | --- | --- | --- |
| 1 315 | 1 060 | 1 259 | 1 937 | 5 571 |

- Les nombres par source sont comptés avant de retirer les doublons : 11 083 phrases au
  total. Une phrase présente plusieurs fois n'est ensuite gardée qu'une fois ; si elle a
  deux étiquettes différentes, elle est écartée. Il en reste 5 571.
- 80 % des phrases servent à apprendre et 20 % à vérifier (validation).
- Les consignes sont en partie écrites par l'équipe, en partie générées avec l'aide d'une
  IA. Toutes ont été relues une par une.
- Aucune consigne ne se retrouve, même presque à l'identique, dans le DEV.

**Pourquoi le modèle n'est pas dans l'image publique.** MIAM et DailyDialog sont utilisés
sous licence non commerciale, et l'image Docker est publique. Le modèle est donc rangé
dans un stockage privé, que la démo en ligne lit sans pouvoir le modifier. L'image
publique utilisée seule n'a que la règle « ? » : elle ne reconnaît pas les consignes.

Sources : `docs/donnees.md`, `DECISIONS.md` (T35, T36, T42),
`src/sayli/modele/entrainer.py` (`ACTES_MIAM`, `PART_VALIDATION`, et `assembler` pour les
nombres par étiquette), `mlflow.db` (version 2 : nombres par source et total). Cette base
est locale, hors du dépôt.

## 4. Évaluation

La **gate** est l'examen que passe un nouveau modèle avant de pouvoir être utilisé. Elle
n'a été lancée qu'une fois, sur le DEV agrandi : 95 phrases d'oral réel, transcrites et
étiquetées par des personnes.

| question | consigne | info | hors_categorie | Total |
| --- | --- | --- | --- | --- |
| 20 | 8 | 36 | 31 | 95 |

### Résultats

- **Macro-F1** : une note de 0 à 1, moyenne des quatre étiquettes. Chaque étiquette
  compte autant, même la plus rare.
- **Rappel des questions** : la part des vraies questions que le modèle retrouve.

| Modèle | Macro-F1 | Rappel des questions |
| --- | --- | --- |
| R0 : la règle « ? » seule | 0,379 | 0,80 |
| **A : la règle « ? », puis le challenger (retenu)** | **0,543** | **0,85** |
| B : comme A, avec des questions copiées au tutoiement | 0,558 | 0,85 |

### Écarts de macro-F1

L'intervalle à 95 % dit entre quelles valeurs l'écart se trouve sans doute. Il est calculé
en retirant au hasard les 95 phrases, 10 000 fois (bootstrap apparié, graine 2026).

| Comparaison | Écart | Intervalle à 95 % |
| --- | --- | --- |
| A contre R0 | +0,164 | de +0,058 à +0,261 |
| B contre R0 | +0,179 | de +0,070 à +0,276 |
| B contre A | +0,015 | de +0,000 à +0,044 |

### La règle de décision, fixée avant

Elle a été écrite le 25 décembre 2026 (T39), avant de comparer les candidats :

1. Le rappel des questions ne descend pas sous celui de R0.
2. La macro-F1 bat celle de R0, avec un intervalle entièrement au-dessus de 0.
3. Si A et B passent, B ne gagne que s'il bat A d'au moins 0,05, avec un intervalle
   au-dessus de 0. Sinon A gagne, car il est plus simple.

A et B passent les étapes 1 et 2. B ne bat pas A d'au moins 0,05 : **A est retenu**.

L'étape 1 ne pouvait pas refuser A ni B : ils appliquent d'abord la même règle « ? » que
R0. C'est donc l'étape 2 qui les a vraiment testés.

### Le point faible : les consignes

| Étiquette | F1 du modèle A |
| --- | --- |
| question | 0,810 |
| info | 0,587 |
| consigne | 0,400 |
| hors_categorie | 0,375 |

**A annonce 17 consignes, et seulement 5 sont justes.** Les 12 autres sont 6 infos et
6 phrases hors catégorie. Il retrouve 5 des 8 vraies consignes. En pratique, une simple
info peut donc recevoir les boutons d'une consigne. Avec 8 consignes seulement, ce score
est fragile. A confond aussi souvent `info` et `hors_categorie`.

Sources : `docs/resultats/gate_2026-12-27.json` (tous les chiffres), `DECISIONS.md`
(T39, T46).

## 5. Ce qui n'est pas encore mesuré

| Mesure | Ce qu'elle dira | Résultat |
| --- | --- | --- |
| Jeu scellé | la note finale, sur des phrases jamais utilisées pour choisir ou régler le modèle ; il ne s'ouvre qu'une fois | À COMPLÉTER |
| Bout en bout (T53) | ce que devient l'étiquette quand le texte vient de Whisper et non d'une personne | À COMPLÉTER |

En attendant, les scores de la partie 4 ne sont pas la note finale. Le DEV a servi à
choisir entre les candidats, et une partie de ses phrases a servi à analyser les erreurs :
ces scores peuvent donc être un peu trop bons.

Source : `DECISIONS.md` (« Évaluation », T39, T53).

## 6. Limites et biais

- **Whisper et les « ? » perdus.** En vrai, le texte vient de Whisper, qui peut oublier un
  « ? », surtout quand on parle vite. La règle ne s'applique alors plus, et la question
  peut être mal classée. Whisper peut aussi changer un mot ou perdre une heure.
- **Un DEV petit et enrichi en consignes.** Avec 95 phrases, les intervalles sont larges.
  Une partie des phrases a été choisie parce qu'elle contenait un indice de consigne :
  les proportions ne sont pas celles de la vie courante.
- **L'oral familier.** Le modèle apprend surtout sur des phrases proches de l'écrit
  (traductions, phrases générées). Whisper transcrit aussi moins bien le français
  familier et l'argot.
- **L'accent.** Un accent a semblé plus difficile, pour une seule personne. C'est une
  observation, pas une mesure : on ne sait pas si Sayli marche aussi bien pour tous.
- **Le tu et le vous.** 88 % des questions de MIAM contiennent « vous ». Le modèle a donc
  pu apprendre que « vous » annonce une question. Le candidat B devait corriger cela,
  mais son gain était trop petit pour être retenu : le biais peut rester dans A.
- **Les demandes polies.** « Tu peux fermer la porte » est classée en consigne sans « ? »
  et en question avec « ? ». C'est un exemple essayé, pas une mesure.
- **Aucun test avec des personnes sourdes ou malentendantes.** On ne sait donc pas encore
  si Sayli les aide vraiment.

Sources : `README.md` (« Limites connues »), `DECISIONS.md` (T38, T39, T45, T46),
`docs/donnees.md`.

## 7. Vie privée et surveillance

- **Ni texte ni audio dans les journaux.** Pour chaque carte affichée, l'application note
  seulement trois mesures : l'étiquette prédite, une tranche de longueur (1-3, 4-8, 9-15
  ou plus de 15 mots) et si la règle « ? » a décidé.
- **La dérive est mesurée avec le PSI.** Ce nombre dit si les phrases reçues ressemblent
  encore à celles du DEV : stable sous 0,1, à surveiller de 0,1 à 0,25, dérive au-dessus.
  Il dit que quelque chose a changé, pas que le modèle se trompe. Le calcul se lance à la
  main. Le mode d'emploi est dans [`docs/surveillance.md`](surveillance.md).
- **Une alerte quand la dérive est forte.** Si un PSI dépasse 0,25, un script prépare une
  issue GitHub avec des chiffres seulement. Il se lance à la main, et rien n'est envoyé
  sans l'option `--ouvrir`. Sous 100 cartes, il n'y a pas d'alerte. Le mode d'emploi est
  dans [`docs/surveillance.md`, section 5](surveillance.md#5-ouvrir-une-alerte).
- **L'empreinte est vérifiée avant le chargement.** Un fichier de modèle peut exécuter du
  code quand on l'ouvre. L'application recalcule donc son SHA-256 et le compare à celui
  attendu avant de l'ouvrir.
- **En cas de doute, on n'ouvre pas (« fail closed »).** Si un modèle est demandé mais
  qu'il manque ou que son empreinte est fausse, l'application refuse de démarrer.

Sources : `src/sayli/surveillance/journal.py`, `src/sayli/surveillance/psi.py`,
`src/sayli/surveillance/alerte.py`, `src/sayli/modele/export.py`, `src/sayli/api/app.py`,
`DECISIONS.md` (T41, T48, T61, T64).

## 8. Reproductibilité

**Sans nos données : `make demo`.** Cette commande entraîne un modèle de démonstration sur
150 phrases inventées (`exemples/`), puis lance la gate et l'export. Elle prouve que la
chaîne fonctionne. Ses scores ne disent rien de la qualité de Sayli.

**Avec nos données : `python -m sayli.pipeline`.** Cette commande vérifie les données,
entraîne A et B, lance la gate et exporte le gagnant. Elle s'arrête si une gate a déjà
été faite. Pour un rejeu, il faut donner d'autres dossiers : la commande complète est
dans `DECISIONS.md` (T47).

**Le rejeu du 29 décembre 2026** a redonné les mêmes scores, les mêmes intervalles et la
même décision que la gate officielle. Le SHA-256 du fichier, lui, était différent : les
résultats se reproduisent, mais pas le fichier à l'octet près. Le modèle à déployer reste
donc celui que la gate a jugé, avec l'empreinte de la partie 1. C'est noté dans
[l'issue #103](https://github.com/MelyOps/Sayli/issues/103).

Sources : `Makefile`, `src/sayli/pipeline.py`, `DECISIONS.md` (T47, T62 et T63),
issue #103.
