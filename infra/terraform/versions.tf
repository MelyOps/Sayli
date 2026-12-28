terraform {
  required_version = ">= 1.6"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
    # azapi : pour les réglages qu'azurerm n'expose pas (mode de l'environnement).
    azapi = {
      source  = "Azure/azapi"
      version = "~> 2.0"
    }
  }
}

# Pas de subscription_id ici : il vient de la variable d'environnement ARM_SUBSCRIPTION_ID.
provider "azurerm" {
  features {}
}

# Même connexion qu'azurerm (variables ARM_*), aucun identifiant ici.
provider "azapi" {}
