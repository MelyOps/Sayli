variable "location" {
  description = "Région Azure de la démo (autorisée par la politique de l'abonnement, en Europe)."
  type        = string
  default     = "germanywestcentral"
}

variable "prefixe" {
  description = "Préfixe des noms de ressources."
  type        = string
  default     = "sayli"
}

variable "image" {
  description = "Image de l'application Sayli, publiée sur GHCR."
  type        = string
  default     = "ghcr.io/melyops/sayli:latest"
}

variable "tags" {
  description = "Étiquettes ajoutées à chaque ressource."
  type        = map(string)
  default = {
    projet = "sayli"
    usage  = "demo"
  }
}

# Sujet OIDC au format immuable de GitHub (use_immutable_subject = true) :
#   repo:<propriétaire>@<id propriétaire>/<dépôt>@<id dépôt>:environment:<environnement>
# Les id numériques ne changent jamais, même si un compte ou un dépôt est renommé,
# supprimé puis recréé par quelqu'un d'autre sous le même nom.
# Valeurs vérifiées le 24 décembre 2026 :
#   gh api repos/MelyOps/Sayli/actions/oidc/customization/sub (sub_claim_prefix)
#   gh api repos/MelyOps/Sayli --jq '.owner.id, .id'
# et observées dans le jeton du run 51661049857 (workflow temporaire oidc-sub).

variable "depot_github" {
  description = "Dépôt GitHub autorisé à déployer, propriétaire/dépôt, avec la casse exacte (sujet OIDC)."
  type        = string
  default     = "MelyOps/Sayli"

  validation {
    condition     = can(regex("^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$", var.depot_github))
    error_message = "Format attendu : propriétaire/dépôt."
  }
}

variable "id_proprietaire_github" {
  description = "Id numérique du propriétaire du dépôt (gh api repos/<dépôt> --jq .owner.id)."
  type        = string
  default     = "191847833"

  validation {
    condition     = can(regex("^[0-9]+$", var.id_proprietaire_github))
    error_message = "L'id du propriétaire est un nombre."
  }
}

variable "id_depot_github" {
  description = "Id numérique du dépôt (gh api repos/<dépôt> --jq .id)."
  type        = string
  default     = "1483653806"

  validation {
    condition     = can(regex("^[0-9]+$", var.id_depot_github))
    error_message = "L'id du dépôt est un nombre."
  }
}

variable "environnement_github" {
  description = "Environnement GitHub protégé dont le jeton OIDC est accepté (voir deploy.yml)."
  type        = string
  default     = "production"
}

variable "nom_stockage" {
  description = "Nom du compte de stockage du modèle : unique dans tout Azure, 3 à 24 minuscules ou chiffres."
  type        = string
  default     = "stsaylimodeles"

  validation {
    condition     = can(regex("^[a-z0-9]{3,24}$", var.nom_stockage))
    error_message = "3 à 24 caractères, minuscules et chiffres seulement."
  }
}

variable "dossier_modele" {
  description = "Sous-dossier du partage qui contient modele.joblib et modele.sha256 (export de la T33). Nom fixe, qui ne dépend pas du candidat gagnant de la gate."
  type        = string
  default     = "classifieur"
}
