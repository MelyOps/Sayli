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
      cpu    = 0.25
      memory = "0.5Gi"
    }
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
