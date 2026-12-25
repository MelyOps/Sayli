variable "location" {
  description = "Région Azure de la démo."
  type        = string
  default     = "francecentral"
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

variable "depot_github" {
  description = "Dépôt GitHub autorisé à déployer, avec la casse exacte (sujet OIDC)."
  type        = string
  default     = "MelyOps/Sayli"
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
