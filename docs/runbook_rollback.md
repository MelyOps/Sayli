# Runbook : revenir à une image précédente (rollback)

Quand l'utiliser : la nouvelle version de l'API en production ne répond plus, renvoie
des erreurs, ou se comporte mal, et on ne peut pas corriger tout de suite.

Principe : on redéploie une image **déjà publiée** sur GHCR, avec un tag plus ancien,
par **le même workflow** `deploy.yml`. Il n'y a pas d'autre chemin de déploiement :
même connexion OIDC, même environnement `production`, même approbation.

Ce que le rollback change : seulement l'image de la Container App. Il ne change ni le
modèle (dans le partage Azure Files `modeles`, hors de l'image), ni l'infrastructure
(Terraform ignore l'image grâce à `lifecycle.ignore_changes` : un `terraform apply`
ne remet pas l'ancienne image).

Toutes les commandes se lancent depuis la racine du dépôt.

## 1. Trouver l'image actuelle et les tags publiés

Image actuellement déployée :

```bash
az containerapp show --name ca-sayli-demo --resource-group rg-sayli-demo \
  --query "properties.template.containers[0].image" -o tsv
```

Révisions précédentes (avec leur image), pour retrouver la dernière qui marchait :

```bash
az containerapp revision list --name ca-sayli-demo --resource-group rg-sayli-demo \
  --query "[].{revision:name, image:properties.template.containers[0].image, active:properties.active, creee:properties.createdTime}" \
  -o table
```

Derniers tags publiés sur GHCR. Il faut une fois le droit `read:packages` pour `gh` :

```bash
gh auth refresh -h github.com -s read:packages
gh api "users/MelyOps/packages/container/sayli/versions?per_page=10" \
  --jq '.[] | "\(.created_at)  \(.metadata.container.tags | join(", "))"'
```

Les tags sont des SHA de commit courts (7 caractères), écrits par `image.yml`. Pour
voir ce que contient un tag :

```bash
git fetch origin
git log --oneline -1 <ancien_tag>
```

Choisir le dernier tag qui fonctionnait (en général : l'image de la révision d'avant).

## 2. Vérifier que l'ancien tag est compatible avec le modèle déployé

Le modèle (`modele.joblib`) ne bouge pas pendant un rollback. L'ancienne image doit
pouvoir l'ouvrir. Un fichier joblib n'est garanti qu'avec **la même version de
scikit-learn** que celle qui l'a créé, et une version de joblib égale ou plus récente.

Versions figées dans l'ancien tag et dans la version actuelle :

```bash
git show <ancien_tag>:requirements.txt | grep -E '^(scikit-learn|joblib)=='
git show origin/main:requirements.txt | grep -E '^(scikit-learn|joblib)=='
```

Versions réellement présentes dans l'ancienne image (sans réseau) :

```bash
docker run --rm --network none ghcr.io/melyops/sayli:<ancien_tag> \
  python -c "import sklearn, joblib; print('scikit-learn', sklearn.__version__, '| joblib', joblib.__version__)"
```

Test réel, sur le PC de la personne qui a le modèle : l'ancienne image charge le modèle,
en lecture seule, avec **notre fonction** `sayli.modele.export.charger`, comme l'API.
Elle recalcule le SHA-256 de `modele.joblib`, le compare à `modele.sha256`, et refuse
le fichier (`EmpreinteInvalide`) avant tout `joblib.load`. Un fichier joblib peut
exécuter du code à l'ouverture : on n'appelle **jamais** `joblib.load` directement.
En plus, le filtre rend toute alerte de version de scikit-learn
(`InconsistentVersionWarning`) bloquante. Le dossier doit contenir `modele.joblib` et
`modele.sha256`. Ces fichiers (et le dossier) doivent être lisibles par l'utilisateur
10001 de l'image, par exemple `chmod a+rX` sur le dossier et `chmod a+r` sur les deux
fichiers : sinon le test échoue sur une erreur de permission (`PermissionError`), pas de
version :

```bash
docker run --rm --network none \
  -v "<dossier du modèle sur ton PC>:/modeles/classifieur:ro" \
  ghcr.io/melyops/sayli:<ancien_tag> \
  python -c "
import warnings
from pathlib import Path
from sklearn.exceptions import InconsistentVersionWarning
from sayli.modele.export import charger
warnings.simplefilter('error', InconsistentVersionWarning)
charger(Path('/modeles/classifieur'))
print('modele ok')
"
```

- `modele ok` : on peut faire le rollback.
- `EmpreinteInvalide` (fichier modifié), `InconsistentVersionWarning` (autre version
  de scikit-learn), `FileNotFoundError` (fichier manquant) ou erreur d'import :
  **ne pas faire ce rollback**. L'API refuserait de démarrer. Choisir un tag plus
  récent qui a la même version de scikit-learn, ou corriger en avant (nouvelle PR,
  nouvelle image).

## 3. Relancer deploy.yml avec l'ancien tag

Le déploiement n'est autorisé que depuis `main` :

```bash
gh workflow run deploy.yml --ref main \
  -f tag=<ancien_tag> \
  -f raison="rollback : <cause en quelques mots>"
```

La raison est écrite dans le résumé du run : elle garde une trace de pourquoi on est
revenu en arrière. Elle ne doit contenir aucune donnée personnelle ni phrase réelle.

Suivre le run :

```bash
gh run list --workflow deploy.yml --limit 1
gh run watch <id_du_run>
```

**L'approbation de l'autre reste obligatoire**, même en urgence. Le run attend dans
l'environnement `production` : celle qui n'a pas lancé le run l'ouvre dans l'onglet
Actions et clique sur « Review deployments ». Celle qui lance ne peut pas approuver
(`prevent_self_review`), et personne ne peut sauter cette étape
(`can_admins_bypass` désactivé). On ne contourne pas cette règle pour aller plus vite.

## 4. Vérifier que l'API répond

Adresse de l'API (sur le PC qui a l'état Terraform, ou avec `az`) :

```bash
URL="$(terraform -chdir=infra/terraform output -raw url)"
# ou : URL="https://$(az containerapp show --name ca-sayli-demo --resource-group rg-sayli-demo --query properties.configuration.ingress.fqdn -o tsv)"
```

Santé. La Container App peut être en veille (`min_replicas = 0`) : le premier appel
peut prendre de 30 s à quelques minutes, d'où les nouvelles tentatives :

```bash
curl -fsS --retry 10 --retry-delay 15 --retry-all-errors --max-time 30 "$URL/sante"
```

Réponse attendue : `{"statut":"ok"}`.

Vérifier que c'est bien l'ancienne image qui tourne :

```bash
az containerapp show --name ca-sayli-demo --resource-group rg-sayli-demo \
  --query "properties.template.containers[0].image" -o tsv
```

Essai avec une phrase inventée :

```bash
curl -fsS -X POST "$URL/analyser" -H "Content-Type: application/json" \
  -d '{"texte": "Tu viens demain ?"}'
```

## 5. Après le rollback

- Ouvrir une issue : ce qui a cassé, le tag retiré, le tag remis, le lien du run.
- Corriger sur une branche, avec une PR, comme d'habitude.
- Une fois la nouvelle image publiée, revenir en avant par le même `deploy.yml`.
