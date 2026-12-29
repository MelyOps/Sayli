# Données de Sayli

Aucune donnée n'est dans ce dépôt. Chaque jeu est téléchargé à la main par l'équipe
et reste dans `data/` (ignoré par Git), sur nos postes. Ce fichier dit d'où vient chaque
jeu, sous quelle licence, et à quoi il sert.

## Les jeux

| Jeu | Usage | Licence | Source | Dans `data/` |
| --- | --- | --- | --- | --- |
| MIAM, partie LORIA | entraînement | CC BY-SA 4.0 (étiquette HF) ; la fiche mentionne aussi NC, on applique la plus stricte : usage non commercial | <https://huggingface.co/datasets/PierreColombo/miam> (configuration loria) | `data/miam/` |
| Consignes relues (397) | entraînement | les nôtres | équipe Sayli | `data/consignes/` |
| DailyDialog, traduit | entraînement du challenger | CC BY-NC-SA 4.0 | texte anglais <https://huggingface.co/datasets/roskoN/dailydialog> (copie de <http://yanran.li/dailydialog>), traduit en français par l'équipe avec l'API DeepL (offre gratuite) | `data/dailydialog/` |
| MPF v4.1 | test en oral réel | CC BY-NC-SA 4.0 | <https://doi.org/10.82270/mpf/v4.1> | `data/mpf/` |
| ding-01 (DinG annoté), v0.4 | test en oral réel | CC BY 4.0 | <https://doi.org/10.5281/zenodo.15537425> | `data/ding/` |
| CFPP2000, 6 entretiens | test en oral réel | Accès libre sur Cocoon, licence non affichée lors de nos vérifications (notices indisponibles) : par prudence, usage recherche et enseignement uniquement, aucune redistribution. À revérifier après le 4 janvier. | Cocoon (collection Corpus de Français Parlé Parisien des années 2000), site officiel <http://cfpp2000.univ-paris3.fr/> | `data/cfpp/` |
| Common Voice Spontaneous | test en oral réel (bonus) | CC0 | <https://commonvoice.mozilla.org> | `data/common_voice/` |
| Nos audios (15 + 15) | test de Whisper | les nôtres, jamais publiés | équipe Sayli | `data/audios_*/` |
| Phrases vécues (jeu dev et jeu scellé) | réglage et gate | les nôtres, jamais publiés | équipe Sayli | `data/` |

## Provenance des consignes

Fichier `data/consignes/consignes.csv` : 397 phrases, une seule colonne `texte`.

Les consignes mélangent des phrases écrites par l'équipe, à partir de situations
vécues, et des phrases générées avec l'aide d'une IA. Toutes ont été relues une par
une, et celles qui ne sonnaient pas naturelles ont été supprimées. Le fichier ne garde
pas l'origine de chaque phrase.

Limite : les phrases générées ressemblent plus à de l'écrit qu'à de l'oral, c'est pour
ça que l'évaluation se fait sur de l'oral réel (le DEV).

Vérifié le 25 décembre 2026, en ne comptant que des nombres : aucune consigne
n'apparaît, ni à l'identique ni presque (similarité supérieure à 0,85), dans le DEV
(95 phrases) ni dans le jeu scellé vérifié (46 phrases).

## Modèles tiers

| Modèle | Usage | Licence | Source | Où |
| --- | --- | --- | --- | --- |
| Whisper `small` converti pour faster-whisper | transcription dans l'API | MIT (carte du modèle sur Hugging Face) | <https://huggingface.co/Systran/faster-whisper-small>, révision `536b0662742c02347bc0e980a01041f333bce120` | dans l'image Docker, `/opt/modeles/whisper-small` |

La licence MIT permet de redistribuer le modèle dans l'image publique, à condition de
garder son avis de licence. Notre classifieur, lui, reste hors de l'image : il est
entraîné sur des données sous licence non commerciale (voir DECISIONS.md, T42).

## Citations

- CFPP2000 : Branca-Rosoff S., Fleury S., Lefeuvre F., Pires M., 2012, Discours sur la ville.
  Présentation du Corpus de Français Parlé Parisien des années 2000 (CFPP2000).

## Ce qu'on s'interdit

- Aucun extrait de MPF, de CFPP ou d'un autre corpus de vraies personnes dans le dépôt,
  les slides, la vidéo ou les posts. Les tests du code utilisent des phrases inventées.
- Aucun nom de locuteur dans le projet. Les identifiants de locuteurs servent seulement
  à séparer le jeu de test par personne.
- CFPP : on exclut les locuteurs mineurs et les tours de parole qui se chevauchent.
- Common Voice : on ne repartage rien et on ne cherche jamais à identifier qui parle.
- Licences NC (MPF, DailyDialog, MIAM) : usage non commercial uniquement, c'est le cas de Sayli.
- DailyDialog traduit : œuvre dérivée sous CC BY-NC-SA 4.0, jamais publiée.
- CFPP2000 : aucune licence de partage, chacune le télécharge elle-même.
- Nos audios et nos phrases vécues ne quittent jamais nos postes, et ne sont jamais
  envoyés à une IA.

## Les scripts

| Script | Entrée | Sortie (hors Git) |
| --- | --- | --- |
| `python -m sayli.donnees.ding` | `data/ding/ding-01/data/ding1/` | `data/interim/ding.csv` |
| `python -m sayli.donnees.mpf` | `data/mpf/` | `data/interim/mpf.csv` |
| `python -m sayli.donnees.dailydialog --n 2000` (clé dans `DEEPL_API_KEY`) | téléchargé dans `data/dailydialog/brut/` | `data/dailydialog/dailydialog_fr.csv` et `cache.json` |
| `python -m sayli.modele.entrainer --jeu champion` (ou `challenger`, `challenger_b`, option `--test-oral data/annotation/consensus.csv`) | `data/miam/*.csv`, `data/consignes/consignes.csv`, et `data/dailydialog/dailydialog_fr.csv` pour les deux challengers | `models/<jeu>/`, `mlflow.db`, `mlruns/` |
| `python -m sayli.voix.wer data/audios_xxx` | audios + `reference.tsv` | `data/resultats/` |
| `python -m sayli.voix.silence data/audios_*` | les audios | affichage de nombres seulement |
| `python -m sayli.voix.pauses data/<dossier>` | nos histoires inventées, enregistrées | affichage de nombres seulement |
| `python -m sayli.evaluation.kappa a.csv b.csv` | deux fichiers d'annotation | affichage seulement |
