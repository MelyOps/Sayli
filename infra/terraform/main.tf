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

  # Azure ajoute lui-même le profil Consumption (mode standard) : Terraform ne doit ni
  # le retirer ni recréer l'environnement.
  lifecycle {
    ignore_changes = [workload_profile]
  }
}

# Azure a créé l'environnement en mode « express », qui refuse le stockage
# (ExpressEnvironmentResourceNotSupported). azurerm n'a pas d'argument pour ce mode :
# on le passe en mode standard (WorkloadProfiles) sur place, par un PATCH, sans le recréer.
resource "azapi_resource_action" "environnement_standard" {
  type        = "Microsoft.App/managedEnvironments@2026-07-01"
  resource_id = azurerm_container_app_environment.sayli.id
  method      = "PATCH"
  body = {
    properties = {
      environmentMode = "WorkloadProfiles"
    }
  }
}

resource "azurerm_container_app" "sayli" {
  name                         = "ca-${var.prefixe}-demo"
  container_app_environment_id = azurerm_container_app_environment.sayli.id
  resource_group_name          = azurerm_resource_group.sayli.name
  revision_mode                = "Single"
  tags                         = var.tags
  depends_on                   = [azapi_resource_action.environnement_standard]

  template {
    min_replicas = 0
    max_replicas = 1

    container {
      name   = "sayli"
      image  = var.image
      cpu    = 2.0
      memory = "4Gi" # T60 : 2 cœurs et 4 Gio pour accélérer Whisper small en ligne

      # faster-whisper prend 4 fils par défaut, plus que les 2 cœurs alloués : on le
      # limite au nombre de cœurs (lu par CTranslate2 quand cpu_threads vaut 0).
      env {
        name  = "OMP_NUM_THREADS"
        value = "2"
      }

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
