# Parcours cognitif de Sayli (T52)

> **Statut : grille vide, à remplir à deux.** Aucune observation n'a encore été faite.
> Une case vide veut dire « pas encore testé ».

Un **parcours cognitif**, c'est jouer le rôle d'une personne qui découvre l'appli, étape par
étape, et noter où elle se perdrait. On le complète avec les 10 critères de Nielsen.

## 1. Avant de commencer

| À noter | Valeur |
| --- | --- |
| Date | |
| Participantes | |
| Adresse ou environnement testé | |
| Version testée (SHA du commit) | |
| Navigateur et appareil | |

- On teste **sans le son**, sur l'appli en ligne.
- On utilise seulement des phrases inventées : aucune donnée, aucun vrai nom.
- **Scénario 3** : le bouton « Garder cette carte » n'apparaît que si le serveur a la variable
  `SAYLI_GARDER`. Le Terraform du dépôt ne la définit pas : vérifier en ligne, et sinon jouer
  ce scénario en local et le noter.

## 2. Les 3 personas

Des profils inventés : aucune vraie personne.

| Persona | Son profil | Ce que Sayli doit réussir pour elle ou lui |
| --- | --- | --- |
| Lina | sourde de naissance, la LSF est sa première langue, le français écrit est plus difficile | comprendre une carte sans lire une longue phrase |
| Bernard | devenu malentendant avec l'âge, parle bien mais entend mal, peu à l'aise avec le numérique | trouver le bouton pour démarrer, lire en gros caractères |
| Sarah | sourde, très à l'aise à l'écrit, utilise le clavier | aller vite, tout faire au clavier, répondre en un clic |

### Ce qui appuie ces profils

| Pour | Ce que disent les sources | Source |
| --- | --- | --- |
| Lina | Le français écrit peut être plus difficile pour des personnes nées sourdes, parce qu'elles ont eu moins accès à l'information. Ce n'est pas à cause de la LSF, et ce n'est pas vrai pour tout le monde. Donc : phrases courtes et mots simples. | Conseil national de l'Ordre des médecins, février 2021, page 9 : <https://www.conseil-national.medecin.fr/sites/default/files/2025-05/cnom_rapport_cru_2020.pdf> |
| Bernard | Après 85 ans, environ une personne sur deux est gênée pour entendre (DREES, rapport 2009-2010). | <https://surdites-info-service.fr/les-chiffres-de-la-surdite-et-de-la-perte-daudition> |
| Sarah | Un quart des soignants interrogés ne prennent les rendez-vous que par téléphone : être à l'aise à l'écrit ne suffit donc pas toujours. Le nombre de réponses n'est pas indiqué. | Infosens : <https://www.infosens.fr/projets/enquetes-acces-aux-soins> |
| Le bouton « Tu peux répéter ? » | Dans des entretiens, des personnes racontent qu'elles n'osent pas toujours faire répéter. Ce sont des entretiens, pas un pourcentage. | Étude qualitative de l'Inpes, 31 personnes interrogées en 2010 et 14 en 2011, pages 12 et 13 : <https://www.firah.org/upload/notices2/avril2013/rapport-a-la-sante-surdite-resultats-etude-qualitative.pdf> |

## 3. Les 3 scénarios

Chaque persona joue les trois.

| N° | Situation | Ce qu'on cherche à savoir |
| --- | --- | --- |
| 1 | Chez le médecin, on lui dit « Vous pouvez vous allonger ? » | Voit-elle que c'est une consigne, et que faire ? |
| 2 | Entre amis, on lui demande « Tu viens demain ? » | Voit-elle que c'est une question, et peut-elle répondre en un clic ? |
| 3 | On lui donne un rendez-vous (phrase inventée à choisir ensemble) | Arrive-t-elle à le garder, puis à le supprimer ? |

## 4. La grille d'observation

À chaque étape, 4 questions : la personne sait-elle quoi faire ? Voit-elle le bouton ?
Comprend-elle que c'est le bon ? Comprend-elle ce qui s'est passé après ?

Répondre par **oui**, **non**, **en partie** ou **sans objet**, et expliquer chaque « non » ou
« en partie » dans la remarque. Ajouter une ligne si une étape manque.

### Lina

| Persona | Scénario | Étape | Sait quoi faire ? | Voit le bouton ? | Le comprend ? | Comprend le résultat ? | Remarque |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Lina | 1 | écrire la phrase et l'analyser | | | | | |
| Lina | 1 | lire la carte et son type | | | | | |
| Lina | 1 | savoir quoi faire ensuite | | | | | |
| Lina | 2 | écrire la phrase et l'analyser | | | | | |
| Lina | 2 | lire la carte et son type | | | | | |
| Lina | 2 | répondre en un clic | | | | | |
| Lina | 3 | écrire la phrase et l'analyser | | | | | |
| Lina | 3 | garder la carte | | | | | |
| Lina | 3 | retrouver la carte gardée | | | | | |
| Lina | 3 | supprimer la carte gardée | | | | | |

### Bernard

| Persona | Scénario | Étape | Sait quoi faire ? | Voit le bouton ? | Le comprend ? | Comprend le résultat ? | Remarque |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Bernard | 1 | écrire la phrase et l'analyser | | | | | |
| Bernard | 1 | lire la carte et son type | | | | | |
| Bernard | 1 | savoir quoi faire ensuite | | | | | |
| Bernard | 2 | écrire la phrase et l'analyser | | | | | |
| Bernard | 2 | lire la carte et son type | | | | | |
| Bernard | 2 | répondre en un clic | | | | | |
| Bernard | 3 | écrire la phrase et l'analyser | | | | | |
| Bernard | 3 | garder la carte | | | | | |
| Bernard | 3 | retrouver la carte gardée | | | | | |
| Bernard | 3 | supprimer la carte gardée | | | | | |

### Sarah

| Persona | Scénario | Étape | Sait quoi faire ? | Voit le bouton ? | Le comprend ? | Comprend le résultat ? | Remarque |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Sarah | 1 | écrire la phrase et l'analyser | | | | | |
| Sarah | 1 | lire la carte et son type | | | | | |
| Sarah | 1 | savoir quoi faire ensuite | | | | | |
| Sarah | 2 | écrire la phrase et l'analyser | | | | | |
| Sarah | 2 | lire la carte et son type | | | | | |
| Sarah | 2 | répondre en un clic | | | | | |
| Sarah | 3 | écrire la phrase et l'analyser | | | | | |
| Sarah | 3 | garder la carte | | | | | |
| Sarah | 3 | retrouver la carte gardée | | | | | |
| Sarah | 3 | supprimer la carte gardée | | | | | |

## 5. Les 10 critères de Nielsen

À passer en revue à la fin, une fois les 9 parcours joués.

| N° | Critère | Ce qu'on a observé | Problème ? (oui ou non) | Correction proposée |
| --- | --- | --- | --- | --- |
| 1 | Visibilité de l'état du système | | | |
| 2 | Correspondance avec le monde réel | | | |
| 3 | Contrôle et liberté | | | |
| 4 | Cohérence et standards | | | |
| 5 | Prévention des erreurs | | | |
| 6 | Reconnaissance plutôt que rappel | | | |
| 7 | Flexibilité et efficacité | | | |
| 8 | Esthétique et design minimaliste | | | |
| 9 | Aide à reconnaître et corriger les erreurs | | | |
| 10 | Aide et documentation | | | |

## 6. Problèmes trouvés

Une ligne par problème, avec l'issue créée pour le corriger.

| Problème | Persona et scénario, ou critère | Issue |
| --- | --- | --- |
| | | |

## 7. Limites de la méthode

- Nous sommes entendantes et nous connaissons déjà l'appli.
- Ce parcours ne remplace pas des tests avec de vrais utilisateurs sourds et malentendants.
- Ces profils sont inventés. Des sources publiques les appuient, mais aucune personne
  concernée ne les a relus. Une critique connue dit que ces personas enferment dans des
  clichés et qu'il vaut mieux tester avec les personnes elles-mêmes :
  <https://ericwbailey.website/published/on-inclusive-personas-and-inclusive-user-research/>
