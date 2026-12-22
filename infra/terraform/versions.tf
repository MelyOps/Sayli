terraform {
  required_version = ">= 1.6"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
  }
}

# Pas de subscription_id ici : il vient de la variable d'environnement ARM_SUBSCRIPTION_ID.
provider "azurerm" {
  features {}
}
