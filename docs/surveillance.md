# Surveiller la dérive en production (PSI)

La **dérive**, c'est quand les phrases reçues en production ne ressemblent plus à
celles sur lesquelles on a évalué le modèle. On la mesure avec le **PSI** (Population
Stability Index), qui compare deux répartitions : la référence et la production.

| PSI | Niveau | Que faire |
| --- | --- | --- |
| moins de 0,1 | stable | rien |
| 0,1 à 0,25 | à surveiller | refaire le calcul avec plus de cartes |
| plus de 0,25 | dérive | chercher la cause (section 4) |

## 1. Ce que l'API écrit dans ses logs

Une ligne JSON par carte, avec trois mesures et rien d'autre :

```json
{"etiquette": "question", "longueur": "4-8", "regle": true}
```

- `etiquette` : l'étiquette prédite ;
- `longueur` : une tranche de nombre de mots (`1-3`, `4-8`, `9-15`, `plus de 15`) ;
- `regle` : `true` si la règle « ? » a décidé, `false` si c'est le modèle.

**Jamais le texte, jamais l'audio.** Un test de `tests/test_api.py` le vérifie.
L'image lance aussi uvicorn avec `--no-access-log` (T61) : aucune adresse IP n'est
écrite à côté de ces mesures.

## 2. Produire la référence

À faire une fois, puis à **chaque changement de modèle en production**, sur le PC qui a
le DEV. Le script lit les phrases en local et n'écrit que des comptes.

Si un modèle tourne en production (`/sante` répond `"classifieur": "modele"`) :

```bash
python -m sayli.surveillance.psi reference --modele models/<dossier_du_modele>
```

Si c'est la règle « ? » seule (`"classifieur": "regle_provisoire"`) :

```bash
python -m sayli.surveillance.psi reference --regle-seule
```

Le résultat va dans `docs/resultats/reference_drift.json`. Son champ `empreinte_modele`
doit être égal à `empreinte` dans `/sante` : sinon, on compare deux modèles différents.

## 3. Exporter les logs et lancer le calcul

La Container App envoie sa sortie standard dans Log Analytics, qui la garde 30 jours.
Il peut y avoir quelques minutes de retard. Se connecter avec `az login`, puis :

```bash
ESPACE="$(az monitor log-analytics workspace show \
  --resource-group rg-sayli-demo --workspace-name log-sayli-demo \
  --query customerId -o tsv)"

az monitor log-analytics query --workspace "$ESPACE" --timespan P7D \
  --analytics-query 'ContainerAppConsoleLogs_CL
    | where ContainerAppName_s == "ca-sayli-demo"
    | where Log_s has "etiquette" and Log_s has "longueur"
    | project Log_s' \
  --query "[].Log_s" -o tsv > export_drift.log
```

`P7D` veut dire « les 7 derniers jours ». Les fichiers `*.log` sont ignorés par Git :
l'export ne part pas dans le dépôt.

Puis le calcul :

```bash
python -m sayli.surveillance.psi calculer --logs export_drift.log
```

Exemple de sortie (chiffres inventés) :

```text
Référence : 120 cartes · production : 240 cartes (0 lignes ignorées)
etiquette  PSI 0,042  stable
longueur   PSI 0,131  à surveiller
regle      PSI 0,018  stable
```

Une ligne qui n'a pas exactement les trois mesures attendues est ignorée et comptée.
Supprimer `export_drift.log` après le calcul.

## 4. Lire le résultat

- **Sous 100 cartes**, le script prévient : le PSI peut monter par simple hasard.
- **Dérive sur `longueur`** : les phrases sont plus courtes ou plus longues. Regarder
  d'abord le micro, le bruit et le découpage en cartes.
- **Dérive sur `regle`** : Whisper écrit plus ou moins de « ? » qu'avant.
- **Dérive sur `etiquette`** seule : les usages ont changé, ou le modèle se trompe
  autrement.
- **Le DEV contient plus de consignes que la vie courante** (tirage ciblé, T38) : un
  écart sur `etiquette` peut venir de là dès le premier calcul.
- **Le DEV a été transcrit par des humains, la production par Whisper**, qui perd
  parfois les « ? ». Un écart sur `regle` peut donc apparaître dès le premier calcul,
  sans vraie dérive.

Le PSI dit que quelque chose a bougé, pas que le modèle se trompe. Pour le savoir, il
faut de nouvelles phrases annotées, avec l'accord des personnes. En cas de dérive,
ouvrir une issue avec les chiffres seulement.

## 5. Ouvrir une alerte

L'alerte (T64) se lance à la main, avec le même export que la section 3 :

```bash
python -m sayli.surveillance.alerte --logs export_drift.log            # montre l'issue
python -m sayli.surveillance.alerte --logs export_drift.log --ouvrir   # l'ouvre sur GitHub
```

- Une issue est proposée si au moins un PSI dépasse 0,25. Elle contient **des chiffres
  seulement** : les PSI, le seuil et le nombre de cartes. Elle est publique, comme le dépôt.
- Sans `--ouvrir`, rien n'est envoyé : on relit d'abord.
- Sous 100 cartes en production, aucune issue : le PSI peut monter par simple hasard. Si
  c'est la référence qui a moins de 100 cartes, l'issue le dit.
- Si une alerte est déjà ouverte, le script donne son numéro au lieu d'en créer une autre.
- Pour essayer l'alerte sans journaux : `python -m sayli.surveillance.alerte --essai`. Les
  chiffres sont inventés et l'issue le dit, avec un titre à part. Rien n'est envoyé sans
  `--ouvrir`.
- `--ouvrir` a besoin de GitHub CLI, connecté avec `gh auth login`.
