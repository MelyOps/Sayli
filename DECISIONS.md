# Décisions du projet Sayli

Décisions du 8 décembre 2026.

## Méthode de travail

- **Branches courtes.** Une branche par tâche, une pull request et une relecture
  par l’autre contributrice. Chaque contribution reste visible dans l’historique.
  Les longues branches individuelles ont été écartées.
- **Fusion en squash.** Chaque PR intégrée laisse un seul commit sur `main`.
  GitHub supprime automatiquement la branche après la fusion.
- **Validation écrite.** La relectrice utilise `Approve` sur une PR ou écrit
  « Validé » dans l’issue si la tâche ne nécessite pas de PR. L’autrice fusionne
  sa PR après approbation. La relecture reste ainsi consultable.
- **Protection de `main`.** Une PR, une approbation et les contrôles
  `lint-et-tests` et `gitleaks` sont requis. Le ruleset impose un historique
  linéaire et bloque les force pushes. Toute exception utilisée par l’admin est
  documentée dans la PR.

## Outils et versions

- **Python 3.11** sur les postes, dans la CI et dans l’image Docker. Utiliser
  la même version facilite la reproduction des tests.
- **Versions figées.** Ruff est initialement en version `0.8.4`.
  Toute mise à jour de Ruff doit être reportée dans `requirements-dev.txt`
  et `.pre-commit-config.yaml` pour garder les mêmes contrôles en local et en CI.
- **Contrôle des secrets.** Gitleaks vérifie les changements en local et dans
  la CI. GitHub complète ces contrôles avec la protection au push et le suivi
  des secrets dans le dépôt.
- **Dependabot.** Les vérifications de versions sont hebdomadaires pour pip
  et GitHub Actions. Chaque PR de mise à jour passe par la CI et une relecture
  avant la fusion.
- **av figé en 18.1.1 (1er janvier 2027).** faster-whisper 1.2.1 utilise av pour lire
  l’audio, sans fixer sa version. La CI a donc installé av 19.2.0, qui refuse l’argument
  `metadata_errors` : le décodage échouait. Dependabot ignore les versions majeures
  d’av. À revoir quand faster-whisper acceptera av 19.

## Données

- **DinG.** Utiliser `ding-01`, le corpus annoté publié sur Zenodo sous
  CC BY 4.0 (DOI `10.5281/zenodo.15537425`). Les phrases sont extraites des
  lignes `# ::snt` de `ding1-1` et `ding1-2`. Le dépôt GitLab Inria était
  inaccessible au moment du choix.
- **CFPP2000.** Utiliser les transcriptions de six entretiens accessibles via
  Cocoon. Écarter du jeu scellé les locuteurs mineurs et les tours qui se
  chevauchent. Pour les phrases sans ponctuation, appliquer le guide
  d’annotation. Les noms des locuteurs restent hors du projet.
- **MPF.** Les métadonnées des locuteurs ne sont pas utilisées. Aucun extrait
  du corpus ne figure dans le dépôt, les slides ou la vidéo.
- **Stockage local.** Les données et les audios restent sur les postes.
  Le dossier `data/` est exclu du dépôt Git et de l’image Docker.
- **Entraînement.** MIAM (partie LORIA), les 397 consignes relues, et DailyDialog
  traduit pour le challenger. Little Questions et MASSIVE sont écartés.
- **DailyDialog traduit (T35, 23 décembre 2026).** Trois choix de correspondance
  entre les actes de DailyDialog et nos étiquettes :
  1. `inform` devient `info`, `question` devient `question`, `directive` devient
     `consigne`, sauf une directive qui finit par « ? » : elle devient `question`,
     comme le ferait le guide d'annotation sur sa forme ;
  2. `commissive` est écarté : une promesse (« Je t'appelle demain ») n'entre dans
     aucune de nos 4 catégories ;
  3. on ne garde que les répliques d'une seule phrase : une réplique de plusieurs
     phrases mélange souvent plusieurs actes, avec une seule étiquette.

  Le sous-ensemble est équilibré : au plus n/3 phrases par étiquette (n = 2000,
  graine 2026). DailyDialog n'a pas de `hors_categorie`. Un texte vu avec deux
  étiquettes différentes est écarté. Le texte anglais vient d'une version figée de
  `roskoN/dailydialog`. Il est traduit par l'API DeepL (offre gratuite), et la clé
  reste dans une variable d'environnement. Un cache évite de traduire deux fois la
  même phrase. Limite : une traduction ressemble à de l'écrit propre, pas à l'oral.
  On évalue donc toujours sur l'oral réel (le consensus).
- **Sources et licences** : détaillées dans `docs/donnees.md`.

## Évaluation

- **Jeu DEV.** Les 50 premières phrases vécues servent à analyser les erreurs
  et à améliorer le classifieur.
- **DEV agrandi (T38, 24 décembre 2026).** Le premier DEV ne contient qu'une seule
  `consigne` : impossible de mesurer le rappel de cette classe avec une phrase.
  Un deuxième tirage ajoute des phrases, avec la même graine (2026) et le même
  plafond de 2 phrases par locuteur, compté sur les deux tirages ensemble. Il exclut les phrases déjà tirées et les
  pièges (par id et par texte). Le tirage est mixte : une part aléatoire, comme le
  premier, et une part ciblée sur les phrases qui contiennent un indice de consigne
  (impératifs fréquents en « tu » et en « vous » comme « attends », « regardez »,
  verbes de jeu comme « donne », « posez », et « il faut », « faut que »,
  « tu peux », « vous pouvez » ; liste dans `tirage.py`). Ces indices ne font que
  proposer des candidates : l'étiquette est décidée à l'annotation, à l'aveugle.
  Biais assumé : les phrases ciblées ne sont pas représentatives du corpus. Elles
  sur-représentent les consignes à indice explicite, et les tournures « tu peux… ? »
  sont souvent des questions. Le mode de chaque phrase (`aleatoire` ou `cible`) est
  donc gardé dans un fichier à part (`tirage_2_modes.csv`), hors du fichier à
  annoter pour que l'annotation reste à l'aveugle, afin de donner les scores
  séparément et de ne jamais présenter la part ciblée comme un échantillon
  représentatif.
  DinG n'a que 5 locuteurs, tous déjà au plafond de 2 phrases après le premier
  tirage : le deuxième tirage ne prend donc que du MPF (30 phrases aléatoires et
  15 ciblées), et le DEV agrandi garde ses 10 phrases DinG. Les verbes de jeu
  (« donne », « lance », « pose », « passe » et leurs formes en « vous ») restent
  dans la liste : ils peuvent aussi trouver des consignes dans MPF, et serviront
  pour un futur corpus de jeu.
- **Jeu scellé.** Les 60 phrases finales, 30 rédigées et annotées par chacune,
  restent à part. Il ne s'ouvre qu'une seule fois, sur le modèle final (voir la
  gate, T33). Les erreurs individuelles ne sont pas examinées pour ajuster
  le modèle.
- **Annotation.** Appliquer les six règles du guide v0 dans l’ordre et
  attribuer une seule étiquette : `question`, `consigne`, `info` ou
  `hors_categorie`. Mesurer l’accord avec le kappa de Cohen sur 50 phrases
  annotées indépendamment avant de rédiger la v1 du guide.
  Le discours rapporté qui transmet une consigne fait partie des cas à
  examiner lors de cette révision.
- **Guide d'annotation v1** (22 décembre 2026). Kappa de Cohen de 0,44 sur les
  50 phrases annotées à l'aveugle (accord modéré). La frontière
  `info` / `hors_categorie`, source de la plupart des désaccords, est précisée.
  Nouvelles règles : une phrase qui demande un contexte extérieur ou qui est
  trop décousue pour être résumée va en `hors_categorie` ; une affirmation
  familière dite pour vérifier est une `question` ; une demande d'action pour
  la prochaine fois est une `consigne`. Le discours rapporté est examiné avant
  la question : il reste une `info`. Cette méthode en sept questions remplace
  les six règles du guide v0. Détails dans `docs/guide_annotation.md`.
- **Gate champion / challenger (T33, 23 décembre 2026, fixée avant tout
  entraînement).** Un nouveau modèle (challenger) ne remplace le modèle actuel
  (champion) que si les deux conditions sont réunies :
  1. sa macro-F1 dépasse celle du champion d'au moins 0,05. Sur 50 phrases, une
     seule phrase fait déjà bouger la macro-F1 de plusieurs points : la marge
     évite de promouvoir un modèle meilleur par hasard ;
  2. son rappel des questions ne baisse jamais : rater une question est l'erreur
     la plus grave pour Sayli.

  La décision se prend sur le jeu de DEV (le consensus des 50 phrases annotées).
  Le jeu scellé ne s'ouvre qu'une seule fois, sur le modèle final, à la fin du
  projet ; le script refuse de l'ouvrir une deuxième fois. Les modèles sont
  exportés avec leur empreinte SHA-256, vérifiée avant chaque chargement.

  Le marqueur `scelle_ouvert.json` est local (dans `data/`, hors Git) : il évite
  une ouverture par erreur. Chacune ouvre son jeu scellé une seule fois, sur son PC,
  avec le même modèle final ; le SHA du modèle dans les deux résumés committés
  (`docs/resultats/`) le prouve. Les scores des phrases vécues et des phrases
  rédigées par IA sont donnés à part, avec leur nombre de phrases.
- **Entraînement du classifieur (T36, 23 décembre 2026).**
  - **Données.** Le champion apprend sur MIAM (partie LORIA) et les consignes relues.
    Le challenger apprend sur les mêmes données, plus DailyDialog traduit (T35).
    Un texte présent deux fois n'est gardé qu'une fois. S'il a deux étiquettes
    différentes, il est écarté : une même phrase ne peut donc pas être à la fois en
    entraînement et en validation.
  - **Correspondance MIAM (proposée, aucune n'existait).** `ask` devient
    `question`, `inform` devient `info`. Les réactions sans contenu (`ack`, `yes`,
    `no`, `greet`, `quit`, `kindAtt`) deviennent `hors_categorie`, comme la règle c
    du guide v1. Les actes propres au jeu sérieux de LORIA (`find_mold`,
    `inform_job`, `next_step`…), ainsi que `help`, `reqRep` et `other`, sont
    écartés : ils peuvent être des questions comme des informations, et on ne
    devine pas.
  - **Modèle.** TF-IDF sur les mots (1 à 2 mots) et sur les caractères (`char_wb`,
    2 à 5), avec `sublinear_tf`, puis une régression logistique
    (`class_weight="balanced"`, `max_iter=2000`). Le modèle est simple, rapide sur
    CPU et lisible : c'est la baseline.
  - **Validation.** 20 % des phrases, découpage stratifié, graine 2026.
  - **Suivi.** MLflow en local (`sqlite:///mlflow.db`, artefacts dans `mlruns/`,
    télémétrie coupée). Le modèle est enregistré sous `sayli-classifieur`, et le
    premier reçoit l'alias `champion`. Il est aussi exporté dans
    `models/<jeu>/` avec son SHA-256, pour la gate.
  - **Évaluation.** `--test-oral` mesure le modèle sur le jeu de DEV (consensus).
    Le script refuse tout fichier de `data/scelle/` et n'affiche aucune phrase.
  - **Limite.** Les scores de validation viennent du même type de données que
    l'entraînement, donc de l'écrit propre. Seul l'oral réel (`--test-oral`)
    compte pour la gate.
- **Nouvelle règle de gate et candidats (T39, 25 décembre 2026, fixée avant toute
  nouvelle comparaison).** Elle remplace la règle de décision de la T33.
  - **Gate du 24 décembre non retenue.** Le jeu de DEV ne contient qu'une seule
    consigne : une seule phrase bien ou mal classée fait basculer le score de cette
    étiquette, donc la macro-F1 est instable. Ce résultat ne permet pas de choisir.
  - **Raccourci identifié.** 88 % des questions de MIAM contiennent « vous ». Le
    modèle peut donc associer « vous » à `question`, au lieu d'apprendre ce qui fait
    vraiment une question.
  - **Références.** Elles servent à comparer, elles ne sont pas candidates.
    - R0, la règle seule : un « ? » final donne `question`, sinon `info`.
    - R1, le champion actuel : affiché seulement pour comparaison, il ne compte pas
      dans la décision.
  - **Candidats.** Leur nombre est fixé à 2 : aucun autre ne sera ajouté.
    - A, hybride : la règle « ? » d'abord, le challenger actuel pour le reste.
    - B, hybride : la même règle « ? » d'abord, puis un modèle réentraîné par
      augmentation contrefactuelle.
  - **Règle de décision, dans l'ordre.**
    1. Le rappel des questions ne descend pas sous celui de R0.
    2. La macro-F1 bat celle de R0, et l'intervalle de confiance à 95 % de l'écart
       (bootstrap apparié) reste au-dessus de 0.
    3. Si A et B passent tous les deux, B ne gagne que s'il bat A d'au moins 0,05 de
       macro-F1, avec un intervalle au-dessus de 0. Sinon, A gagne : à égalité, le
       plus simple l'emporte.
  - **Le « (?) » de MPF.** Il veut dire « question supposée » par la personne qui a
    transcrit. Il ne compte pas comme un « ? ».
  - **Jeu scellé.** Il reste fermé jusqu'à ce choix et au test de bout en bout du
    jour 6. Il s'ouvre ensuite une seule fois par PC.
- **Candidat B : augmentation contrefactuelle (T45, 25 décembre 2026, écrite avant
  l'entraînement).** Jeu `challenger_b` de `entrainer.py`.
  - **Attribut parasite : le vouvoiement.** 88 % des questions de MIAM contiennent
    « vous » (T39). On copie donc ces questions au tutoiement, avec la même étiquette :
    « Vous avez faim ? » donne « Tu as faim ? » (exemple inventé). Le pronom change, pas
    la réponse : le modèle ne peut plus s'appuyer sur « vous » seul.
  - **30 % des copies sans « ? » final** (graine 2026), pour imiter une transcription
    qui perd la ponctuation.
  - **Ne garder que le sûr.** La conversion suit une table courte
    (`donnees/contrefactuel.py`) : 10 verbes irréguliers et une liste de verbes en -er,
    au présent. Verbe ou temps hors de la table, genre inconnu après « votre »,
    « avec vous » (il faudrait « toi »), accord au pluriel (« vous êtes prêts ») : la
    phrase est rejetée. Une copie mal conjuguée apprendrait du faux français.
  - **Validation intacte.** Le découpage est celui du challenger. Les copies sont
    ajoutées après, côté entraînement, et seulement à partir de questions de MIAM déjà
    en entraînement : copier une question de validation donnerait la réponse au modèle.
    Aucune copie ne vient du DEV ni des jeux scellés.
  - **Suivi.** Le run MLflow porte le tag `augmentation = augmentation contrefactuelle`,
    la part visée, la graine et les comptes (copies, rejets, copies sans « ? »).
  - **Limites.** Seules les questions sont copiées : le modèle pourrait apprendre le
    raccourci inverse, « tu = question ». Les phrases rejetées gardent leur « vous »,
    donc le raccourci est affaibli, pas supprimé. La gate (T46) dira si B fait mieux.
- **Gate des candidats (T46, 28 décembre 2026, écrite avant de la lancer).**
  `evaluation/gate_candidats.py` applique la règle de la T39 telle quelle, sur le DEV
  agrandi. Précisions de calcul que la règle ne donnait pas :
  - **Macro-F1 sur les 4 étiquettes, toujours**, même si un tirage du bootstrap n'en
    contient que 3. Sinon, deux modèles seraient notés sur un nombre de classes différent.
  - **Bootstrap apparié** : 10 000 tirages, graine 2026, les mêmes phrases pour les deux
    modèles. L'intervalle à 95 % va du 2,5e au 97,5e centile des écarts.
  - **« Au-dessus de 0 »** : la borne basse est strictement positive. Un écart égal à
    0,05 suffit à B contre A (« au moins »).
  - **Un seul candidat passe** : il est retenu. **Aucun ne passe** : on garde R0.
  - **Une seule fois.** Le script refuse de démarrer si `docs/resultats/` contient déjà
    un `gate_*.json`. Ce fichier ne contient que des nombres, des empreintes et la
    raison du choix, jamais une phrase ni un id.
  - **Jeu scellé en hybride.** `gate.py --final` accepte `--hybride`, pour noter le
    gagnant comme il tournera dans l'API.
  - **Limite.** L'étape 1 ne peut pas refuser un hybride : la règle « ? » passe d'abord,
    donc son rappel des questions est au moins celui de R0. C'est l'étape 2 qui décide.
- **Résultat de la gate (T46, 28 décembre 2026).** Le candidat A est retenu. Chiffres
  complets : `docs/resultats/gate_2026-12-27.json` (date du fichier en heure UTC).
  - **DEV agrandi** : 95 phrases, dont 20 questions, 8 consignes, 36 info et
    31 hors_categorie.
  - **Scores** :

    | Modèle | Macro-F1 | Rappel des questions |
    |---|---|---|
    | R0 | 0,379 | 0,80 |
    | R1 | 0,287 | 0,20 |
    | A | 0,543 | 0,85 |
    | B | 0,558 | 0,85 |

  - **Écarts de macro-F1**, avec l'intervalle à 95 % :
    A-R0 : +0,164 [+0,058 ; +0,261]. B-R0 : +0,179 [+0,070 ; +0,276].
    B-A : +0,015 [+0,000 ; +0,044].
  - **Pourquoi A.** B ne bat pas A d'au moins 0,05 avec un intervalle au-dessus de 0.
    À égalité, le plus simple l'emporte.
  - **Limites.** Pour A, les consignes (F1 0,40) et hors_categorie (F1 0,375) restent
    faibles. La confusion entre info et hors_categorie est fréquente. Le DEV ne contient
    que 8 consignes : leur score est fragile.
  - **Suite.** Le jeu scellé s'ouvrira au jour 6, avec
    `--final --hybride --modele models/challenger`.
- **Mesure de bout en bout, de l'audio à l'étiquette (T53, 29 décembre 2026, écrite
  avant de voir le résultat).** `python -m sayli.evaluation.bout_en_bout` classe chaque
  phrase deux fois avec le même modèle hybride : une fois avec le texte écrit par une
  personne, une fois avec le texte de Whisper (réglages de production de `api/voix.py`).
  - **Ce qu'elle sert à faire.** Décrire le système tel qu'il marche. Elle ne sert pas à
    changer le modèle A, les règles ni les seuils.
  - **Deux modes.** Le DEV (95 phrases) : les phrases MPF sont découpées en mémoire dans
    leur audio, avec une marge fixe de 0,2 s avant et après, sans dépasser les bords du
    fichier. Cette marge est fixée avant la mesure et n'est pas réglée sur les résultats.
    Nos audios inventés (`--dossier`) : sans fichier d'étiquettes, pas de macro-F1,
    seulement la part de phrases qui reçoivent la même étiquette dans les deux cas.
  - **Rien n'est retiré.** Une phrase où Whisper ne rend rien reste dans le calcul,
    comptée « rien entendu » et comme une erreur : un oubli de sa vraie classe, sans
    fausse alarme dans une autre. Les phrases sans audio sont comptées et affichées :
    DinG, fichier absent, ou phrase dont la fin (sans la marge) dépasse la durée du
    fichier (`hors_du_fichier`) : son son n'existe pas, ce n'est pas une erreur de
    Whisper. Si seule la marge dépasse, la phrase est mesurée. Les audios illisibles sont comptés à part : un fichier absent
    est normal, un fichier qu'on n'arrive pas à lire est un problème à voir.
  - **Chiffres seulement.** Phrases mesurées, sans audio, audio illisible, rien entendu,
    macro-F1 et rappel des questions dans les deux cas, écart de macro-F1 avec son
    intervalle à 95 % (bootstrap apparié de la gate), part des « ? » gardés, taux
    d'erreur de mots, empreinte du modèle et nom du modèle Whisper. Jamais une phrase, un id ou un nom de
    fichier, même dans une erreur. Un chemin vers un jeu scellé est refusé, et un
    résultat existant n'est jamais écrasé. Le DEV écrit
    `docs/resultats/bout_en_bout_<date>.json`. Le mode `--dossier` écrit
    `bout_en_bout_dossier_<date>_<empreinte>.json`, avec les 12 premiers caractères du
    SHA-256 de `reference.tsv` : chacune peut le lancer le même jour sur ses audios, sans
    conflit et sans qu'aucun nom de dossier apparaisse.
  - **Tri des audios (29 décembre 2026, avant de voir le moindre score).** Chaque audio
    MPF est comparé à sa transcription : le volume du son doit monter et descendre aux
    moments où le texte dit que quelqu'un parle. Le contrôle n'utilise pas Whisper pour
    comprendre les mots. Sur 57 enregistrements : 47 alignés et gardés, 4 décalés (de
    0,6 à 2,5 s) et 6 incertains, écartés. Restent 74 phrases MPF sur 85 ; les 11 autres
    sont écartées parce que leur audio est refusé ou s'arrête avant elles.
  - **Limites.** La coupe en cartes n'est pas mesurée ici. La marge peut attraper un mot
    d'une autre personne. La mesure ne porte que sur les phrases qui ont un audio : ses
    scores ne se comparent pas à ceux de la gate (95 phrases), seulement entre eux. Le
    script écrit aussi cette dernière limite dans sa sortie. Les audios incertains sont
    peut-être plus bruyants, donc plus difficiles que ceux qu'on garde. Et chaque phrase
    est transcrite seule, alors qu'en vrai Whisper entend tout l'enregistrement.
- **Résultat (T53, 30 décembre 2026).** Mode DEV, Whisper `small`. Chiffres complets :
  `docs/resultats/bout_en_bout_2026-12-30.json`.
  - **Scores**, sur les 74 phrases mesurées :

    | Texte classé | Macro-F1 | Questions trouvées |
    |---|---|---|
    | Écrit par une personne | 0,550 | 10 sur 11 |
    | Écrit par Whisper | 0,358 | 4 sur 11 |

  - **Écart** (Whisper moins personne) : -0,192, intervalle à 95 % [-0,333 ; -0,055].
  - **Autres chiffres.** 21 phrases n'ont pas d'audio, Whisper n'entend rien sur 3,
    il garde 4 « ? » sur 10, son taux d'erreur de mots est de 0,66, et les deux textes
    donnent la même étiquette pour 47 % des phrases.
  - **Ce qu'on apprend.** L'intervalle est entièrement sous 0 : la transcription coûte
    vraiment au classement sur ces phrases. Première amélioration à faire après le
    rendu : la transcription, avant le classifieur.
  - **Limites.** Il n'y a que 11 vraies questions : ces chiffres sont fragiles. Les
    audios incertains ont été écartés avant la mesure. Ces scores ne se comparent pas
    à ceux de la gate.
  - **Rien ne change.** Ce résultat ne change ni le modèle, ni les règles, ni les seuils.
- **Surveillance de la dérive par PSI (T48, 28 décembre 2026).** Le PSI compare la
  répartition des cartes en production à celle du DEV. Mode d'emploi :
  `docs/surveillance.md`.
  - **Trois mesures, jamais le texte.** Chaque carte laisse une ligne de log JSON :
    étiquette prédite, tranche de longueur (1-3, 4-8, 9-15, plus de 15 mots), et si la
    règle « ? » a décidé. Une tranche plutôt que le nombre exact : on en dit le moins
    possible sur la phrase. Un test vérifie qu'aucun mot n'arrive dans les logs.
  - **Seuils habituels** : stable sous 0,1, à surveiller de 0,1 à 0,25, dérive au-dessus.
  - **0,001 ajouté à chaque part**, pour qu'une catégorie absente ne provoque pas de
    division par zéro.
  - **Référence** : les prédictions du modèle en production sur le DEV agrandi, avec le
    même découpage en cartes que l'API. Elle est à refaire à chaque changement de modèle.
  - **Limites.** Le DEV est petit et enrichi en consignes (T38) : un écart sur les
    étiquettes peut venir de là. Sous 100 cartes, le script prévient que le PSI est peu
    fiable. Le PSI dit que quelque chose a bougé, pas que le modèle se trompe.
    Le DEV a été transcrit par des humains, la production par Whisper, qui perd parfois
    les « ? » : un écart sur `regle` peut apparaître dès le premier calcul, sans vraie
    dérive (ajouté en T61).
- **Orchestration avec Prefect plutôt qu'Airflow (T47, 28 décembre 2026).**
  `src/sayli/pipeline.py` enchaîne la vérification des données, l'entraînement des
  candidats A et B, la gate et l'export du gagnant.
  - **Pourquoi Prefect.** Airflow est la référence historique, mais il demande un
    ordonnanceur, une base de données et un serveur qui tournent en permanence. Prefect
    se lance comme un simple script (`python -m sayli.pipeline`) : le temps du run, il
    démarre seul un petit service local, puis l'arrête. C'est assez pour deux personnes,
    un PC et un entraînement lancé à la main.
  - **Dépendance de développement seulement** (`requirements-dev.txt`) : l'image Docker
    n'entraîne rien, elle n'a pas besoin de Prefect.
  - **Pas de copie de code.** Les tâches appellent `entrainer.py` et `gate_candidats.py`.
    Le gagnant est copié octet pour octet dans `models/gagnant/` : son SHA-256 est celui
    que la gate a jugé.
  - **Une étape qui échoue arrête la suite.** Si la gate plante ou si aucun candidat ne
    passe, rien n'est exporté. Aucune relance automatique, car la gate ne se lance qu'une
    fois : si un résultat existe déjà, le flow s'arrête avant l'entraînement.
  - **Vie privée.** Un chemin vers un jeu scellé arrête le flow avant la première tâche.
    Les logs n'ont que des nombres, et une erreur inattendue n'y laisse que son type et
    la ligne de code, car son message peut contenir un bout du fichier lu. La télémétrie
    est coupée et le flow ignore tout serveur Prefect distant réglé sur le poste.
  - **Gate officielle et rejeu.** La gate officielle a été lancée à la main, avant le flow.
    Un rejeu vérifie que le pipeline est reproductible, sans changer la décision. Il se
    fait dans un dossier à part :

    ```bash
    mkdir -p /tmp/demo
    python -m sayli.pipeline --modeles /tmp/demo/models --gagnant /tmp/demo/models/gagnant --resultats /tmp/demo/resultats --suivi sqlite:////tmp/demo/mlflow.db --artefacts /tmp/demo/mlruns
    ```

    Si `--resultats` change, `--modeles` et `--gagnant` doivent changer aussi. Sinon le flow
    refuse de démarrer : il écraserait le modèle jugé ou le modèle gagnant.
  - **Limite.** Pas de planification ni d'alerte : il faut lancer la commande soi-même.
- **Démo de l'entraînement sur des phrases inventées (T62 et T63, 29 décembre 2026).**
  `make demo` entraîne le champion puis lance le pipeline Prefect sur `exemples/`, sans
  accès à `data/`. Un relecteur ou la CI peut ainsi vérifier la chaîne complète.
  - **Données.** 150 phrases inventées, sans prénom ni lieu réel, aux formats lus par
    `entrainer.py` et `pipeline.py`. Le DEV de démo a les 4 étiquettes et ne partage
    aucune phrase avec l'entraînement. Le modèle s'appelle « démo » : ses scores ne
    disent rien de la qualité de Sayli.
  - **Tout dans `demo_sortie/`** (ignoré par git) : modèles, résultats de la gate,
    suivi MLflow et état de Prefect. Chaque chemin est donné en option, aucune valeur
    par défaut ne reste, donc rien n'est lu dans `data/` ni écrit dans `models/`,
    `docs/resultats/` ou `mlflow.db`. Le Makefile fige `DEMO` et `EXEMPLES` : on ne
    peut pas les changer en ligne de commande, et `make demo` n'efface que
    `demo_sortie/`. Un test le vérifie à partir de `make -n demo`.
  - **Makefile.** Cibles `aide` (par défaut), `installer`, `test`, `e2e`, `qualite`,
    `lancer` et `demo`. Les commandes s'arrêtent à la première erreur.
  - **CI.** `make demo` tourne à la fin du job lint-et-tests : une rupture entre
    `entrainer.py`, la gate et le pipeline casse la CI.
  - **Limite.** Avec si peu de phrases, la gate est facile à passer : la démo prouve que
    la chaîne tourne, pas que le modèle est bon.
- **Garde-fou contre les fausses consignes (T66, 30 décembre 2026, écrite avant de
  mesurer).** Deux tests réels de l'application ont montré des infos classées consigne.
  Les vraies consignes et toutes les questions étaient justes.
  - **Ces tests ne servent plus de preuve.** Les règles ci-dessous viennent d'eux : les
    réussir ensuite ne prouve rien. Les tests du code utilisent d'autres phrases, inventées.
  - **Une seule comparaison, sur le DEV agrandi.** A est le modèle retenu en T46. A+règles
    est le même modèle, sans réentraînement, avec les règles ci-dessous.
  - **Règle de décision, dans l'esprit de la T39.** A+règles remplace A seulement si :
    1. le rappel des questions ne baisse pas par rapport à A ;
    2. sa macro-F1 bat celle de A, avec un intervalle à 95 % de l'écart strictement
       au-dessus de 0 (bootstrap apparié, 10 000 tirages, graine 2026).

    Sinon, on garde A. Les règles ne sont pas retouchées après avoir vu le résultat.
  - **Les règles**, appliquées après la règle « ? », qui passe toujours en premier :
    - *Marqueurs du début* (« ok », « du coup », « bon », « en fait »…) : enlevés pour
      classer seulement, le texte affiché ne change pas. « Tiens » n'est enlevé que devant
      une ponctuation, un autre marqueur, un sujet ou la fin de la carte : dans « Tiens la
      porte », c'est un verbe.
    - *Réactions et exclamations* : une carte qui n'est faite que de réactions (« d'accord »,
      « pas faux »…) ou de marqueurs, ou une exclamation sans verbe conjugué ni signe de
      demande, devient `hors_categorie`.
    - *Garde-fou* : une consigne prédite n'est gardée que s'il y a un signe de demande
      (impératif au début, « vous devez », « merci de », « s'il te plaît », « il faut » au
      début…). Sinon, on prend la plus probable des deux classes `info` et
      `hors_categorie`. Il ne fait que retirer des consignes, il n'en ajoute jamais.
  - **Désactivées par défaut.** La production ne change pas avant la décision. Si A+règles
    gagne, une autre PR les activera partout où A est utilisé (API, mesure de bout en bout,
    référence de la dérive, `gate.py --final`).
  - **Jeu scellé.** Il s'ouvre après, une seule fois, sur le modèle final.
  - **Limites.** Le DEV a déjà servi une fois, pour choisir A (T46) : ce n'est plus un jeu
    neuf. Il n'a que 8 consignes, donc l'intervalle sera large. Les verbes sont reconnus avec
    des listes et des terminaisons, sans analyse grammaticale : un verbe rare peut être
    manqué. Une consigne sans signe de demande (« Tu fermes la porte. ») est perdue.
  - **Résultat (30 décembre 2026) : on garde A, les règles restent désactivées.** Chiffres
    dans `docs/resultats/gate_garde_2026-12-30.json`, sur les 95 phrases du DEV agrandi.

    | | A | A+règles |
    |---|---|---|
    | Macro-F1 | 0,543 | 0,554 |
    | Rappel des questions | 0,85 | 0,85 |
    | F1 des infos | 0,587 | 0,651 |
    | Fausses consignes | 12 | 1 |
    | Vraies consignes trouvées (sur 8) | 5 | 2 |

    Le rappel des questions ne baisse pas. L'écart de macro-F1 est de +0,011, mais son
    intervalle à 95 % est [-0,094 ; +0,113] : il contient 0, donc le gain n'est pas prouvé.
    Les règles changent 15 étiquettes sur 95.
  - **Ce qu'on apprend.** Les règles enlèvent presque toutes les fausses consignes, et les
    infos sont mieux classées. En échange, elles perdent 3 vraies consignes sur les 5 que A
    trouvait.
  - **Leçon.** La règle de décision suivait la macro-F1, alors que la gêne vue dans
    l'application vient des fausses consignes. On ne change pas la règle après coup. Une
    prochaine gate pourrait fixer d'avance un critère sur la précision des consignes, sur de
    nouvelles phrases annotées.

## Produit et cloud

- **Sayli ne répond jamais à la place de la personne.** Elle propose des boutons,
  la personne choisit.
- **Heures, dates et doses affichées telles quelles.** Sayli ne les interprète jamais :
  une erreur sur un médicament peut être grave.
- **Périmètre.** v1 sur ordinateur. Bonus : bouton Garder (stockage local) et
  surlignage des heures. v2 : mobile (PWA), historique, recherche, rappels, plusieurs voix.
- **Boutons de la v1.** Question fermée : Oui, Non, Je ne sais pas, Une minute, Répéter.
  Question ouverte : Je ne sais pas, Une minute, Répéter, Autre… Question « X ou Y » :
  X, Y, Je ne sais pas, Une minute, Répéter. Consigne : D'accord, Je m'en occupe,
  Pas maintenant, Répéter. Info : Compris, Merci, Répéter.
- **Boutons plus naturels (T56 et T58, 29 décembre 2026).** Toujours des règles fixes,
  aucune réponse générée, aucun emoji. « Autre… » est sur toutes les cartes, juste
  avant Répéter, qui reste le dernier.
  - Questions : « ou pas », « ou non », « oui ou non », « ou quoi » donnent Oui, Non.
    Une liste de trois choix ou plus (« du thé, du café ou du jus ») devient une
    question ouverte : on ne cache jamais un choix. « X ou Y » ne donne deux boutons
    que si X et Y font 3 mots ou moins, sans sujet (tu, t', je, j', on, il, elle,
    ils, elles, nous, vous, ça, c'est) ; sinon la question est ouverte. « Tu sais
    quoi ? » (quoi en fin de phrase) : Non, quoi ? et Dis-moi (Dites-moi au
    vouvoiement). « Tu sais où… ? » : Oui, Non, où ? et Aucune idée.
  - Info et hors catégorie, ordre fixe : Sérieux ?, Oh non, Haha, Ok (tu) ou Ah bon ?,
    Ah mince, Je vois, D'accord (vous). Une info pratique (demain, prévois, prévoyez,
    travaux) remplace Ok ou D'accord par « Merci de me prévenir ». Consigne : les
    boutons de la v1, plus Autre….
  - Politesse seule (sauf une question) : Bonjour ; Bonsoir ; Salut (pour Salut et
    Coucou) ; Au revoir et Bonne journée ; De rien et Avec plaisir (pour Merci).
  - Registre : on compte les mots de tutoiement (tu, te, toi, ton, ta, tes, t') et de
    vouvoiement (vous, votre, vos), sans « rendez-vous ». La carte prend le plus
    fréquent ; sinon celui de tout l'enregistrement ; sinon vous. Avant, le code
    mettait tu par défaut, contrairement à la règle ci-dessous : c'était un bug.
  - **Trois règles ajoutées en T66 (30 décembre 2026)**, après deux tests réels. Elles ne
    touchent que les boutons, pas les étiquettes ni la gate.
    - *Politesses* : « tout le monde » est accepté après bonjour, bonsoir, salut, merci ou
      au revoir.
    - *Demande polie en question* : « tu peux », « vous pouvez », « peux-tu »,
      « pouvez-vous » ou « pourriez-vous » au début, suivi d'un infinitif, ou « s'il te
      plaît » / « s'il vous plaît » dans la question, donne D'accord, Oui, Non, Une minute.
      Une permission (« je peux… ? », « on peut… ? ») garde Oui, Non. Deux exceptions : un
      vrai choix « X ou Y » garde ses deux choix, et une question ouverte avec « s'il vous
      plaît » (« Où est la gare… ») reste ouverte, car Oui ou Non n'y répond pas.
    - *« X ou Y » de même forme* : si Y a un article, X garde le sien (cherché jusqu'à deux
      mots plus tôt) ; si un seul des deux a un article, on l'enlève. L'article ne compte
      plus dans la limite de 3 mots.
  - **Type affiché et textes longs (T67, 30 décembre 2026)**, après de nouveaux essais de
    l'application. C'est un choix d'affichage, pas un nouveau modèle.
    - *Ce qui ne change pas* : le modèle A, son étiquette (champ `etiquette`), le journal, la
      dérive et la gate. Les scores publiés et les jeux scellés, toujours fermés, mesurent A.
    - *Type affiché* (champ `type_affiche`, `produit/type_affiche.py`) : une consigne sans
      signe de demande s'affiche en info ; une info avec un ordre clair s'affiche en consigne ;
      une question sans « ? » ni forme de question suit ces deux règles.
    - *Cartes gardées* : le champ `etiquette` d'une carte gardée contient le type affiché à la
      personne, pas l'étiquette du modèle A.
    - *Écart assumé à la gate T66*, qui garde A sans règles parce que le gain n'est pas prouvé.
      On utilise quand même des règles pour l'affichage, car les fausses consignes gênent la
      lecture. Ces règles viennent des phrases essayées : les réussir ne prouve rien.
    - *Filet* : quand la carte montre une info à la place de la réponse du modèle, le bouton
      utile reste proposé : « Je m'en occupe » pour une consigne, Oui et Non pour une question.
    - *Jeux scellés, une seule ouverture (règle écrite avant)* : score principal, le modèle A,
      comme prévu. Score secondaire, calculé en même temps par `gate.py --final --hybride` : le
      type affiché. Les deux sont publiés, même si l'affichage fait moins bien. Rien ne change
      après.
    - *Textes sans ponctuation* : une carte de plus de 30 mots est coupée avant une
      majuscule qui ouvre une phrase (« Mais », « Bon »…), puis avant un mot de liaison
      (« du coup », « parce que »…). Aucun mot n'est changé.
    - *Politesses* (`produit/politesse.py`) : bonjour, au revoir, bonne journée, merci,
      pardon, bon appétit… ont leurs réponses toutes prêtes, au « tu » ou au « vous »
      (« Merci, vous aussi »). Cette liste remplace celle décrite plus haut. Une carte qui dit
      autre chose en plus garde ses boutons habituels.
    - *Essai sur des phrases neuves* : 70 cartes inventées par l'équipe, jamais vues en
      écrivant les règles. Type juste ou acceptable : 52 avant, 63 avec les règles. Un seul
      avis a donné les bonnes réponses, et info et hors catégorie comptent pareil : c'est un
      essai, pas une mesure solide. Les règles ont ensuite été complétées avec ces phrases,
      qui ne peuvent donc plus servir de preuve. Un second essai de 235 cartes a montré
      environ 7 types nettement faux ; les bugs simples ont été corrigés, puis les règles
      sont gelées jusqu'au rendu.
    - *Boutons* : « ou plutôt un café » donne « Un café » ; « est-ce que… ? » et « une table
      qui se libère ? » donnent Oui et Non ; une demande polie est reconnue après une virgule.
      « Tu viens ou tu viens pas ? » donne Oui et Non. Le 8 sur 10 du 29 décembre
      décrit les boutons d'avant la T66 et la T67.
    - *Mesure sur le DEV (95 phrases)*, pour décrire et non pour régler. Modèle A : 5 vraies
      consignes trouvées sur 8, 12 fausses ; 17 questions sur 20, 5 fausses ; macro-F1 0,543.
      Type affiché : 2 vraies consignes sur 8, 1 fausse ; 16 questions sur 20, 0 fausse ;
      macro-F1 0,565. « Consigne » est donc juste 2 fois sur 3 affichées, contre 5 sur 17 : c'est mieux, mais
      il y a trop peu de cas pour conclure. **On perd une question**, alors que nos gates
      refusent toute baisse des questions, l'erreur la plus grave : écart assumé aussi.
      Le découpage donne toujours 97 cartes : la référence de la dérive reste valable.
    - *Whisper oublie des « ? »* : dans 15 scènes lues à voix haute, environ 23 questions sur 42
      sont arrivées comme des questions. Essai d'une phrase d'amorce ponctuée (`hotwords`),
      avec une règle fixée avant : 4 « ? » gardés sur 6 au lieu de 5 sur une voix, WER de 0,098
      au lieu de 0,080 sur l'autre. L'amorce n'est pas retenue, le réglage ne change pas.
    - *Limites* : des listes de mots, sans analyse grammaticale. « Tu fermes la porte. » n'est
      pas reconnue. Les coupes des textes longs tombent parfois au milieu d'une idée.
  - Limite : dans « X ou Y », X est coupé au nombre de mots de Y, donc « une ou deux
    valises » donne encore un bouton maladroit.
  - Des phrases essayées par l'équipe ont servi à écrire ces règles : elles ne
    mesurent donc pas la qualité des boutons.
  - **Essai à l'aveugle (29 décembre 2026).** 10 phrases inventées par l'autre membre
    de l'équipe (yasmine-chikh), passées dans Sayli avec le modèle A. Ce n'est pas une
    utilisatrice : elle ne connaissait pas les règles, mais elle connaît Sayli. Règle
    fixée avant : 1 point si elle dirait vraiment au moins un des boutons, et si aucun
    n'est gênant. Elle a noté elle-même : 8 sur 10.
  - Les deux échecs : une info prise pour une consigne par le modèle, donc avec les
    boutons d'une consigne ; une bonne nouvelle avec « Oh non » et « Haha ». Rien n'a
    été corrigé après la note. 10 phrases et une seule personne : c'est un essai, pas
    une mesure solide.
- **Tutoiement** détecté dans la phrase ; par défaut, vouvoiement.
- **Découpage** : pauses de Whisper et . ? ! ; pas de coupure après M., Mme, Dr. ;
  « … » ne coupe pas. Chaque phrase fait sa carte, même courte comme « Attends. »
  ou « Stop ! » : ces mots doivent rester visibles pour une personne sourde.
  Règles complétées en T57 (pauses entre les mots, virgules), voir plus bas.
- **Réponses sous forme de boutons.** Les propositions suivent des règles.
  La personne décide si elle veut utiliser une réponse proposée.
- **Garder (T32, 23 décembre 2026).** Les cartes gardées restent sur l'appareil, dans
  un fichier JSON lisible par la seule personne (droits 0600), jamais sur un serveur :
  ce sont des phrases de sa vie privée. On ne garde que le texte, l'étiquette et la
  date, jamais l'audio, qui contient la voix d'autres personnes. Les cartes sont
  effacées au bout de 7 jours : assez pour retrouver un rendez-vous ou une consigne
  de la semaine, pas plus (paramètre `JOURS_CONSERVATION`). La personne peut aussi
  supprimer une carte ou tout effacer. Limite assumée : le fichier n'est pas chiffré.
- **API et page web (T37, 23 décembre 2026).** FastAPI assemble les briques existantes,
  sans les réécrire : découpage en cartes, règles des boutons, Garder, chargement du
  modèle vérifié par SHA-256.
  - *Routes.* `GET /sante` pour la Container App, `POST /analyser` (texte) et
    `POST /transcrire` (audio) rendent une liste de cartes `{texte, etiquette, boutons}`.
    Le texte d'une carte est celui de la transcription, tel quel : heures, dates et doses
    ne sont jamais réécrites. Un bouton ne fait qu'afficher en très grand la réponse
    choisie par la personne ; « Autre… » lui laisse écrire la sienne.
  - *Audio.* Limites : 10 Mo et 2 minutes. On lit au plus 10 Mo + 1 octet, donc un
    fichier trop gros n'est jamais décodé. L'audio est décodé en mémoire (`io.BytesIO`),
    sans fichier temporaire, puis oublié ; ni l'audio ni le texte ne sont écrits dans les
    logs. Whisper suit la décision T29 : `small`, sans VAD, sans contexte, en français
    (`medium` possible sur PC avec `SAYLI_WHISPER_MODELE`). Il n'est chargé qu'à la
    première transcription. Limite : la durée n'est connue qu'après décodage, car les
    enregistrements du navigateur (WebM) n'indiquent pas leur durée ; 10 Mo bornent la
    mémoire utilisée.
  - *Classification.* Le modèle exporté si `SAYLI_MODELE` donne son dossier. Si
    `SAYLI_MODELE` n'est pas défini, une règle provisoire, nommée comme telle dans le
    code : « ? » final -> question, sinon info. Elle ne reconnaît pas les consignes.
  - *Fail closed (T41, 25 décembre 2026).* Si `SAYLI_MODELE` est défini et que le modèle
    manque ou que son empreinte est invalide, l'API refuse de démarrer, avec un message
    clair dans les logs. Le fichier modifié n'est jamais ouvert : un modèle modifié est un
    incident, pas un cas de repli. `GET /sante` indique le classifieur servi (`modele` ou
    `regle_provisoire`), le début du SHA-256 du modèle chargé et le modèle Whisper.
  - *Garder dans l'API.* Actif seulement si `SAYLI_GARDER` donne le chemin du fichier.
    Sur un PC, la personne choisit où ses cartes sont gardées ; dans le cloud, la
    variable n'est pas définie, donc rien n'est gardé sur un serveur.
  - *Page.* Gros caractères, texte presque noir sur blanc, focus très visible, tout au
    clavier, lien d'évitement, zone `aria-live="polite"` pour les nouvelles cartes,
    réponse en très grand dans une fenêtre `<dialog>` (Échap pour fermer). Le texte est
    inséré avec `textContent`, jamais comme du HTML, et une politique CSP n'autorise que
    les fichiers du site. Un champ texte permet d'essayer sans micro. Sayli vise les
    bases du RGAA, sans prétendre à une conformité ; le contrôle automatique viendra au
    jour 5.
  - *Image.* La CMD lance `uvicorn` sur le port 8000, celui de Terraform. Le modèle
    Whisper n'est pas dans l'image : il est téléchargé au premier appel. Il faudra le
    mettre dans l'image ou sur un volume (`SAYLI_WHISPER_DOSSIER`) avant la démo cloud.
- **Vie privée de l'API (T61, 29 décembre 2026).** Deux détails restaient à régler.
  - *Pas d'adresse IP.* Le `CMD` de l'image lance uvicorn avec `--no-access-log`. Son
    journal d'accès écrivait une adresse IP à chaque visite, à côté de nos mesures de
    dérive, gardées 30 jours. On ne journalise que ce qui sert à surveiller la dérive et
    les erreurs. En échange, on ne voit plus la liste des requêtes dans les journaux.
  - *Audio en mémoire jusqu'à 10 Mo.* Starlette écrivait dans un fichier temporaire tout
    envoi de plus de 1 Mo, ce qui rendait inexacte l'entrée T37 (« sans fichier
    temporaire »). Le seuil (`MultiPartParser.spool_max_size`) passe à 10 Mo + 1 octet :
    tout audio accepté reste en mémoire. Starlette n'a pas de paramètre pour ce seuil, on
    change donc l'attribut de sa classe ; un test échouera si une mise à jour le renomme.
  - *Limites.* Un envoi de plus de 10 Mo passe encore par un fichier temporaire, effacé à
    la fin de la requête, avant d'être refusé : il n'est jamais décodé. Un envoi accepté
    occupe plus de mémoire qu'avant, jusqu'à 10 Mo par fichier.
- **Démo cloud.** Limiter le cloud à l’image applicative, à une démo avec
  des phrases de test et aux métriques. Les données, les audios et les notes
  restent en local.
- **Infrastructure.** Utiliser Azure for Students pour la démo, avec un
  budget de 20 $ par mois et des alertes à 50 % et 90 %. Les ressources
  seront déclarées dans Terraform.
- **Déploiement par OIDC (T34, 23 décembre 2026).** GitHub Actions se connecte à
  Azure sans aucun secret longue durée : GitHub fournit un jeton signé de quelques
  minutes, qu'Azure n'accepte que pour le sujet
  `repo:MelyOps/Sayli:environment:production` (corrigé en T44, voir plus bas ;
  identité managée + credential
  fédéré). Les 3 secrets GitHub (client, tenant, abonnement) sont des identifiants,
  pas des mots de passe. L'identité n'a le rôle Contributor que sur la Container
  App. Le déploiement est manuel (`workflow_dispatch`) et passe par l'environnement
  protégé `production`. La Container App passe à 1 vCPU et 2 Gio de mémoire pour
  Whisper `small` (décision T29). L'état Terraform reste local pour la démo : une
  seule personne applique, et un backend distant (compte de stockage) serait une
  ressource de plus à sécuriser et à payer. Le `terraform apply` se fera de jour,
  au jour 5, après un `terraform plan` relu.
- **Environnement GitHub `production` protégé (23 décembre 2026).** Un
  déploiement attend l'accord d'une relectrice : MelyOps ou yasmine-chikh.
  `prevent_self_review` est activé : celle qui lance le déploiement ne peut pas
  l'approuver elle-même. `can_admins_bypass` est désactivé : même une
  administratrice ne peut pas sauter cette étape. Le déploiement n'est autorisé que
  depuis la branche `main`. Configuré par l'API GitHub et vérifié avec `gh api`.
- **Classifieur hors de l'image, partage en lecture seule (T42, 24 décembre 2026).**
  Le classifieur est entraîné sur MIAM et DailyDialog, sous licences non
  commerciales (NC) : il ne doit pas être publié dans l'image, qui est publique sur
  GHCR. Il est déposé dans un partage Azure Files privé (« modeles », 1 Gio) et
  monté en lecture seule (`ReadOnly`) sur `/modeles` dans la Container App : même
  si l'API est compromise, elle ne peut pas remplacer le modèle. L'API vérifie en
  plus son SHA-256 avant de le charger (T33). Le compte de stockage n'accepte que
  HTTPS en TLS 1.2 ou plus, sans accès anonyme, avec double chiffrement au repos ;
  les accès au partage sont journalisés dans Log Analytics.
  Risque assumé : Container Apps monte Azure Files avec la clé du compte, et cette
  clé est écrite en clair dans l'état Terraform, qui reste local. L'état ne doit
  donc jamais quitter le PC de la personne qui applique (`*.tfstate` est ignoré
  par Git, et un test le vérifie). Si la clé fuit, on la régénère dans Azure puis
  on refait `terraform apply`. Les limites de la démo (point d'accès public du
  compte, pas de point privé ni de clé gérée par nous) sont listées avec leur
  raison dans `storage.tf`.
- **Sujet OIDC au format immuable (T44, 24 décembre 2026).** Le dépôt utilise le
  format immuable de GitHub (`use_immutable_subject = true`) : le jeton contient les
  noms et les id numériques du compte et du dépôt. Un nom peut être réutilisé (compte
  ou dépôt renommé, supprimé puis recréé par quelqu'un d'autre) ; un id, jamais.
  Avec ce format, un dépôt homonyme ne peut donc pas obtenir l'accès à Azure. Le
  sujet écrit en T34 (`repo:MelyOps/Sayli:environment:production`) n'aurait jamais
  correspondu : le premier déploiement aurait échoué. Il devient
  `repo:MelyOps@191847833/Sayli@1483653806:environment:production`, construit dans
  `identity.tf` à partir de variables documentées (`depot_github`,
  `id_proprietaire_github`, `id_depot_github`, `environnement_github`). Vérifié de
  deux façons : `gh api repos/MelyOps/Sayli/actions/oidc/customization/sub`
  (`sub_claim_prefix = "repo:MelyOps@191847833/Sayli@1483653806"`), puis un workflow
  temporaire (`oidc-sub.yml`, supprimé dans la même PR) qui n'affichait que le champ
  `sub` du jeton : le run 51661049857 a montré
  `repo:MelyOps@191847833/Sayli@1483653806:ref:refs/heads/infra/oidc-sujet-immuable`.
  La partie `ref` vient de ce que ce job n'avait pas d'environnement ; le job de
  déploiement, lui, tourne dans l'environnement `production`. Si le compte ou le
  dépôt est renommé, il faut mettre à jour `depot_github` (les id ne changent pas,
  mais les noms font partie du sujet), puis relancer l'apply.
- **Région Germany West Central (T44, 25 décembre 2026).** France Central est
  bloquée par la politique de l'abonnement Azure for Students (nom affiché par
  `az account show`) : les régions autorisées sont polandcentral, belgiumcentral,
  spaincentral, germanywestcentral et norwayeast.
  On choisit Germany West Central (`germanywestcentral`) : région autorisée, en Europe
  pour que les données y restent, avec Azure Container Apps disponible (vérifié avec
  `az provider show`). Le premier apply ciblé n'a créé que le groupe de ressources,
  vide, en France Central : comme la région d'un groupe ne peut pas changer, le
  prochain plan le remplacera (1 to destroy attendu, seulement pour lui).
- **État Terraform local, sauvegardé chiffré (T44, 25 décembre 2026).** L'état
  Terraform reste sur le PC de la personne qui applique ; il est sauvegardé chiffré
  hors du PC après chaque apply (il contient la clé du compte de stockage, voir T42).
  Un backend distant (un compte de stockage Azure avec verrouillage) serait l'étape
  suivante, notamment pour que les deux membres puissent faire un apply.
- **Environnement Container Apps en mode standard (T44, 28 décembre 2026).** Azure a
  créé l'environnement en mode « express », qui refuse le stockage
  (`ExpressEnvironmentResourceNotSupported`). Ajouter le profil Consumption ne suffit
  pas : il était déjà là. azurerm n'a pas d'argument pour ce mode, donc on impose le
  mode standard (`environmentMode = "WorkloadProfiles"`) avec azapi, par un PATCH sur
  l'environnement existant, sans le recréer ; Terraform ignore ensuite le profil
  ajouté par Azure (`ignore_changes = [workload_profile]`). Sur un abonnement neuf, il
  faut d'abord activer `Microsoft.App` et `Microsoft.ManagedIdentity`
  (`az provider register`). Le premier apply a été interrompu : le compte de stockage
  déjà créé a été repris avec `terraform import`, sans rien recréer. Un budget de 20 $
  par mois a été créé à la main, avec des alertes à 50 % et 90 % : il prévient, il ne
  coupe rien.
- **Alerte de dérive lancée à la main (T64, 29 décembre 2026).**
  `python -m sayli.surveillance.alerte` lit un export des journaux et prépare une issue
  GitHub si un PSI dépasse 0,25. L'issue n'est ouverte qu'avec `--ouvrir`.
  - *Des chiffres seulement.* Le dépôt est public : l'issue contient les PSI, le seuil et
    le nombre de cartes, jamais une ligne de journal. Un test le vérifie.
  - *Sur nos PC, pas dans GitHub Actions.* L'identité du workflow de déploiement n'a de
    droits que sur la Container App. Lui ouvrir les journaux donnerait un accès de plus à
    GitHub, pour une démo où une vérification à la main suffit.
  - *Minimum de cartes.* Pas d'alerte sous 100 cartes en production. Une référence de moins
    de 100 cartes est signalée dans l'issue sans bloquer : le DEV est petit, l'alerte ne
    partirait jamais.
  - *Essai (`--essai`).* Joue toute l'alerte avec des chiffres inventés, sans lire de
    journaux. L'issue a un autre titre et dit que c'est un essai ; elle aussi demande `--ouvrir`.
  - *Limite.* Rien n'est automatique : sans personne pour la lancer, pas d'alerte.
- **Démo en ligne plus rapide (T60, 29 décembre 2026).** Le conteneur passe de 1 vCPU
  et 2 Gio à 2 vCPU et 4 Gio, pour que Whisper `small` transcrive plus vite. La
  variable `OMP_NUM_THREADS = "2"` limite faster-whisper au nombre de cœurs alloués :
  par défaut il prend 4 fils, plus que les cœurs disponibles. Rien d'autre ne change
  (toujours `min_replicas = 0`, même modèle Whisper). Le coût d'une minute active
  augmente avec les ressources ; le budget et ses alertes restent en place. Le gain a
  été mesuré après l'apply :

  | Mesure | Avant (1 vCPU, 2 Gio) | Après (2 vCPU, 4 Gio) |
  | --- | --- | --- |
  | Temps de transcription d'un audio de 9,2 s | 9,8 s | 3,0 s |
  | Première réponse après une mise en veille | 40,6 s | 30,9 s |

  - **Méthode.** Même fichier, même commande, 4 essais de chaque côté le 29 décembre
    2026 : le premier après une mise en veille, puis la valeur du milieu des trois
    suivants (avant : 9,58, 9,93 et 9,84 s ; après : 2,95, 3,16 et 2,87 s). Ce temps
    comprend l'envoi du fichier et la réponse par internet, pas seulement Whisper.
  - **Résultat.** Environ 3,3 fois plus rapide. Deux réglages ont changé ensemble
    (ressources et `OMP_NUM_THREADS`) : on ne sait pas dire la part de chacun.
  - **Limite.** Un seul essai de réveil de chaque côté, et l'image en ligne était
    `latest`, sans tag fixe. Le premier déploiement par GitHub avec un tag fixe reste
    à faire.

## Docker et transcription

- **Image de base.** Utiliser `python:3.11-slim`. Scan Trivy du 8 décembre 2026
  (vulnérabilités hautes et critiques) : 486 dont 6 critiques pour `python:3.11`,
  56 et aucune critique pour `python:3.11-slim`. pip, setuptools et wheel
  sont retirés de l'image finale (voir T30).
- **Image durcie (T30, 23 décembre 2026).** Build en 2 étapes, utilisateur sans droits
  (uid 10001), et pip, setuptools et wheel retirés de l'image finale : ils ne servent
  pas à l'exécution, et les 2 failles Python HIGH du scan du 23 décembre étaient dans
  setuptools. La base est épinglée par son digest : chaque build part de la même base.
  En revanche, `apt-get upgrade` applique les correctifs Debian du jour, donc le
  résultat peut varier d'un build à l'autre. C'est un compromis volontaire : la
  sécurité d'abord. Dependabot propose le nouveau digest chaque semaine.
  Les 53 failles HIGH du système n'ont aucun correctif publié dans Debian 13 au
  23 décembre 2026 (0 avec `--ignore-unfixed`). Prochaine étape possible : une base
  distroless ou une Docker Hardened Image.
- **Whisper dans l'image (T43, 24 décembre 2026).** Le modèle `small` converti pour
  faster-whisper (`Systran/faster-whisper-small`, licence MIT) est téléchargé au build,
  à une révision figée (commit `536b0662742c02347bc0e980a01041f333bce120`), et
  l'empreinte SHA-256 de `model.bin` est vérifiée. Il est rangé dans
  `/opt/modeles/whisper-small`, propriété de root et en lecture seule pour
  l'utilisateur `sayli`. L'API le trouve par `SAYLI_WHISPER`, et `HF_HUB_OFFLINE=1`
  interdit tout téléchargement au démarrage. Compromis de taille : l'image grossit
  d'environ 486 Mo (`model.bin` pèse 483 546 902 octets). En échange, le premier
  appel après une mise en veille ne dépend plus de Hugging Face ni du réseau, le
  modèle utilisé est exactement celui qui a été scanné et figé, et le conteneur
  n'a pas besoin d'un dossier modifiable pour le cache. Seul `small` est dans
  l'image ; `medium` reste une option sur PC (décision T29).
  Cette entrée règle le point laissé ouvert dans l'entrée T37 (Whisper téléchargé
  au premier appel).
- **Publication de l'image sur GHCR (T31, 23 décembre 2026).** L'image est publiée
  sur GitHub Container Registry (`ghcr.io/melyops/sayli`, en minuscules car GHCR
  refuse les majuscules) : c'est gratuit pour un dépôt public, le paquet est lié au
  dépôt, et il n'y a aucun secret à gérer, car la CI se connecte avec le
  `GITHUB_TOKEN` temporaire du workflow. Seul le job de publication a le droit
  `packages: write`, et il ne tourne jamais sur une pull request. L'image est
  scannée par Trivy **avant** d'être poussée : une image qui a une faille connue ne
  doit jamais atteindre le registre, même quelques minutes. Le scan bloque seulement
  sur les failles CRITICAL qui ont un correctif : les 53 HIGH du système n'ont aucun
  correctif publié dans Debian 13 (voir la PR #77), donc bloquer sur les HIGH
  empêcherait toute livraison sans rien corriger. Les HIGH restent affichées dans un
  rapport non bloquant. Tags : SHA court du commit (celui que `deploy.yml` déploie),
  version sur les tags `v*`, et `latest` seulement sur main. L'image poussée porte
  sa provenance et son SBOM. Toutes les actions sont épinglées par SHA complet :
  le 19 mars 2026, 76 des 77 tags de `aquasecurity/trivy-action` ont été réécrits
  vers du code qui volait les secrets de CI, et un binaire Trivy v0.69.4 malveillant
  a été publié (avis GHSA-69fq-xp46-6x23). Un SHA ne peut pas être déplacé, un tag
  si. Pour la même raison, la version du binaire Trivy est fixée (v0.70.0).
  Ce workflow n'est pas un check obligatoire : avec son
  filtre de chemins, une PR qui ne touche pas l'image ne le déclenche pas, et elle
  resterait bloquée.
- **Dependabot limité aux correctifs de Python 3.11 (23 décembre 2026).** Pour
  l'image Docker, Dependabot ne propose plus que les nouveaux digests et les
  correctifs 3.11.x : les versions mineures et majeures de Python sont ignorées.
  Tout le projet, la CI et les dépendances sont testés en Python 3.11 ; passer à une
  nouvelle version mineure du langage est une décision d'équipe, pas une mise à jour
  automatique.
- **Transcription.** Démarrer la v1 avec `faster-whisper` et le modèle `small`
  pour la transcription locale sur CPU. Comparer cette configuration à
  `openai-whisper` sur les mêmes audios, avec la même taille de modèle.
  Mesurer le temps de transcription, le taux d’erreur sur les mots (WER)
  et les erreurs qui affectent la détection des questions et des consignes.
  Le choix pourra évoluer selon les résultats.
- **Réglages de Whisper (T29, 22 décembre 2026).** Comparaison sur 15 audios
  (5 au calme, 5 avec du bruit, 5 loin du téléphone), dont 6 questions de référence.
  Tous les essais sont faits sans contexte (`condition_on_previous_text` désactivé).
  Le « WER sens » compare après avoir mis les nombres en chiffres et écrit l’oral
  familier en entier (« chais pas » devient « je sais pas »).

  | Réglage | WER | WER sens | Rappel du « ? » | Secondes par audio |
  | --- | --- | --- | --- | --- |
  | small, sans VAD | 0,543 | 0,477 | 0,83 | 4,05 |
  | small, avec VAD | 0,512 | 0,439 | 0,67 | 3,64 |
  | medium, sans VAD | 0,378 | 0,326 | 0,67 | 6,18 |
  | medium, avec VAD | 0,449 | 0,371 | 0,50 | 11,93 * |

  \* Premier lancement de `medium`, chargement du modèle inclus : temps surestimé.

  Décision : pas de VAD, car elle fait perdre des questions. `small` sans VAD pour
  la démo cloud : il est rapide et tient en mémoire. `medium` sans VAD en option
  qualité sur PC. Pour le proposer dans le cloud, la Container App devra avoir plus
  de mémoire : la T25 (Terraform) est à revoir au jour 6.
  Limites : 15 audios d’une seule voix ; une question d’écart n’est pas significative ;
  la condition « loin » reste mauvaise quel que soit le réglage.
- **Dire quand on n'a rien entendu (T55, 29 décembre 2026).** Micro muet, Whisper a
  inventé un générique de sous-titres. Une personne sourde ne peut pas savoir que
  personne n'a dit ça : mieux vaut « Je n'ai rien entendu ». Mais rater une vraie phrase
  est grave aussi, donc chaque filet est prudent.
  - *Trois filets, dans `voix.py`.* (1) Son presque nul (`NIVEAU_PRESQUE_NUL` = 0,001) :
    Whisper n'est pas lancé. On regarde le dixième de seconde le plus fort, pas la
    moyenne, pour garder une phrase courte suivie d'un silence. (2) Segment écarté si
    `no_speech_prob` > 0,6 ET `avg_logprob` < -0,7, jamais un seul des deux.
    faster-whisper le fait déjà sous -1,0 : on est un peu plus sévère. (3) Segment écarté
    si tout son texte est une phrase d'une courte liste (Amara.org, Radio-Canada).
  - *Toujours pas de VAD* (décision T29) : elle fait perdre des questions.
  - *Page.* Sans carte : « Je n'ai rien entendu. Vérifiez le micro, puis réessayez. »
    Pendant l'enregistrement, un texte dit si du son arrive. Après 3 secondes sans son :
    « Le micro ne capte rien. » Le lecteur d'écran n'annonce que ce changement (et le
    retour du son), pas le niveau en continu.
  - *Seuils.* Ce sont des choix de départ, pas des mesures. À vérifier avec
    `python -m sayli.voix.silence data/audios_*`, qui n'affiche que des nombres : aucun
    des 15 audios de la T29 ne doit être écarté, sinon le seuil est trop sévère.
  - *Limites.* Whisper donne ses deux probabilités par fenêtre de 30 secondes au plus,
    pas par phrase. Une phrase inventée hors de la liste, dont Whisper est sûr, passe
    encore. Un bruit fort sans parole passe le premier filet.
- **Des cartes courtes quand on parle sans pause (T57, 29 décembre 2026).** Un récit dit
  d'une traite n'a que des virgules : il donnait une seule carte de plusieurs dizaines de
  mots. `decoupage.py` coupe maintenant dans cet ordre.
  - *Règles.* (a) Après « . », « ? » ou « ! », comme avant. (b) Quand le silence entre deux
    mots dépasse `PAUSE` ; Whisper donne pour cela le temps de chaque mot
    (`word_timestamps=True`). (c) Au-delà de 20 mots, à la virgule la plus proche du
    milieu, puis on recommence si besoin.
  - *Jamais.* Couper entre un nombre et son mot (« 9 heures », « à 16 h »), ni créer une
    carte de moins de 3 mots, sauf une phrase entière (« Merci. »). Une phrase qui finit par
    « ? » n'est jamais coupée à la virgule : le début perdrait son « ? ». Si elle fait
    20 mots ou moins, elle n'est pas coupée non plus à une pause : « Est-ce que vous avez…
    votre carte vitale ? » reste une seule carte.
  - *Texte.* Il reste celui de Whisper, virgule finale comprise. Si les mots datés ne
    redonnent pas exactement le texte du segment, on garde le texte et les temps du segment.
  - *`/analyser`.* Un texte tapé n'a pas de temps : seules les règles (a) et (c) s'appliquent.
  - *Seuil.* `PAUSE` reste à 0,8 s, un choix de départ et pas une mesure. À régler avec
    `python -m sayli.voix.pauses` sur nos histoires inventées : il compare 0,3, 0,5 et
    0,8 s et n'affiche que des nombres.
  - *Conséquence.* Les longueurs de cartes changent : la référence de la dérive (T48) est à
    recalculer.
  - *Limites.* Un récit long sans virgule ni pause reste une longue carte. Un mot isolé
    entre deux silences, sans ponctuation, reste collé à la suite. Les temps des mots sont
    estimés par Whisper, et ce calcul ajoute du travail : la vitesse est à remesurer en ligne.
    Une info et une question dites à la suite sans point restent sur la même carte (jusqu'à
    20 mots).
- **Design professionnel (1er janvier 2027).** Exception au gel du jour 6, décidée à deux,
  avant l'audit T50 et l'ouverture des jeux scellés. Seule la page change : ni le modèle, ni
  l'API, ni les règles de boutons.
  - *Police.* Atkinson Hyperlegible (Braille Institute), dessinée pour être lisible. Licence
    SIL OFL 1.1, gardée dans `static/fonts/OFL.txt`. Elle est servie par Sayli : rien n'est
    chargé depuis Internet. Repli sur la police du système.
  - *Structure.* La première version en messagerie était confuse : on ne comprenait plus à quoi
    sert Sayli. On revient à la logique de la page de base (enregistrer, envoyer ou écrire,
    lire les cartes, répondre). Le reste est dans 3 onglets : Mes phrases, Rendez-vous, À faire.
  - *Palette.* Fond #F4F6FB, texte #121A2B, bleu #2F5BEA, corail #FF7A59 ; en sombre, fond
    #0F1522 et cartes #182033. Chaque type a une couleur, une icône ET un mot. Le corail est
    trop clair pour du texte sur blanc : il sert seulement aux liserés et aux cadres.
  - *Clair ou sombre.* La page suit le système, sauf si la personne a choisi. Son choix est gardé.
  - *Contrastes.* Minimum visé : 4,5:1 pour les textes, 3:1 pour les contours.
    `tests/test_contrastes.py` les recalcule à chaque fois.
  - *Réponses.* 3 au plus par carte, les autres derrière « Plus… ». L'API ne change pas : c'est
    la page qui trie. La réponse est dite par l'appareil et notée sur la carte (« Répondu »).
    Elle n'est plus affichée en plein écran ; « Montrer » le fait pour les phrases prêtes.
    « Vous pouvez répéter ? » est un seul bouton flottant.
  - *Voix.* Seulement une voix française installée dans l'appareil : certaines voix de
    navigateur envoient le texte à un serveur. Sans voix locale, la page l'écrit. Le micro se
    met en pause pendant que l'appareil parle.
  - *Dans l'appareil.* La liste « À faire », les phrases prêtes et l'affichage sont dans
    `localStorage`. Les cartes et les rendez-vous ne sont jamais stockés ; seule une consigne
    ajoutée à la liste par la personne y est gardée. Le `.ics` est fabriqué dans le navigateur.
  - *Dates.* Des règles simples, qui peuvent se tromper : la date comprise est toujours écrite.
    Si le jour écrit ne correspond pas (« mardi 14 » alors que le 14 est un jeudi), un
    avertissement s'affiche. Le texte de la carte n'est pas réécrit.
  - *Micro.* Bleu au repos, rouge quand il écoute. Le nom du bouton change (Enregistrer,
    Arrêter), sans `aria-pressed` en plus. Le temps écoulé est affiché mais pas lu.
  - *Limite.* axe ne voit qu'une partie des problèmes : l'audit T50 reste à faire.

## Documentation

- **Droits de réutilisation.** Le README indique « Tous droits réservés »
  pour le code de Sayli. Les données et outils tiers gardent leurs licences.
