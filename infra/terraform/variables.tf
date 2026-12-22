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
