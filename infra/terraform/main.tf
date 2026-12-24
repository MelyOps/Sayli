resource "azurerm_resource_group" "sayli" {
  name     = "rg-${var.prefixe}-demo"
  location = var.location
  tags     = var.tags
}

resource "azurerm_log_analytics_workspace" "sayli" {
  name                = "log-${var.prefixe}-demo"
  location            = azurerm_resource_group.sayli.location
  resource_group_name = azurerm_resource_group.sayli.name
  sku                 = "PerGB2018"
  retention_in_days   = 30
  tags                = var.tags
}

resource "azurerm_container_app_environment" "sayli" {
  name                       = "cae-${var.prefixe}-demo"
  location                   = azurerm_resource_group.sayli.location
  resource_group_name        = azurerm_resource_group.sayli.name
  log_analytics_workspace_id = azurerm_log_analytics_workspace.sayli.id
  tags                       = var.tags
}

resource "azurerm_container_app" "sayli" {
  name                         = "ca-${var.prefixe}-demo"
  container_app_environment_id = azurerm_container_app_environment.sayli.id
  resource_group_name          = azurerm_resource_group.sayli.name
  revision_mode                = "Single"
  tags                         = var.tags

  template {
    min_replicas = 0
    max_replicas = 1

    container {
      name   = "sayli"
      image  = var.image
      cpu    = 1.0
      memory = "2Gi" # Whisper small (décision T29)

      # Dossier exporté par la T33 (modele.joblib + modele.sha256), lu par l'API.
      env {
        name  = "SAYLI_MODELE"
        value = "/modeles/${var.dossier_modele}"
      }

      volume_mounts {
        name = "modeles"
        path = "/modeles"
      }
    }

    volume {
      name         = "modeles"
      storage_type = "AzureFile"
      storage_name = azurerm_container_app_environment_storage.modeles.name
    }
  }

  # L'image est mise à jour par le workflow deploy.yml : Terraform ne la remet pas en arrière.
  lifecycle {
    ignore_changes = [template[0].container[0].image]
  }

  ingress {
    external_enabled = true
    target_port      = 8000

    traffic_weight {
      percentage      = 100
      latest_revision = true
    }
  }
}
