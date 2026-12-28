# Stockage privé du classifieur (T42). Le modèle n'est pas dans l'image : il est
# entraîné sur des données sous licence non commerciale et ne doit pas être publié
# sur GHCR, qui est public. Il est déposé dans un partage Azure Files, monté en
# lecture seule dans la Container App.

# Règles des scanners écartées, avec leur raison (détails dans la PR) :
# trivy:ignore:AVD-AZU-0012 réseau public : Container Apps (sans VNet) monte le partage par son point public
# trivy:ignore:AVD-AZU-0057 journalisation : faite par le diagnostic setting du service Files (plus bas)
# trivy:ignore:AVD-AZU-0058 géo-réplication : le modèle est reproductible (copie locale + SHA-256)
resource "azurerm_storage_account" "modeles" {
  #checkov:skip=CKV_AZURE_59:Container Apps sans VNet monte Azure Files par le point public ; restreindre demande VNet + point privé, hors budget de la démo
  #checkov:skip=CKV2_AZURE_33:point de terminaison privé = VNet + coût mensuel, hors budget de la démo étudiante
  #checkov:skip=CKV2_AZURE_40:azurerm_container_app_environment_storage n'accepte que access_key (SMB) ou NFS (VNet + Premium) en azurerm 4.81
  #checkov:skip=CKV_AZURE_206:LRS suffit, le modèle est reproductible (copie locale, script d'entraînement, SHA-256)
  #checkov:skip=CKV2_AZURE_1:quelques Mo de modèle, chiffrés par Microsoft et par l'infrastructure ; Key Vault + clé gérée hors budget
  #checkov:skip=CKV2_AZURE_38:la règle ne regarde que la corbeille des blobs ; aucun blob ici, le partage Files a sa corbeille de 7 jours (share_properties)
  #checkov:skip=CKV_AZURE_33:aucune file d'attente utilisée ; les accès au partage sont journalisés par le diagnostic setting Files
  name                             = var.nom_stockage
  resource_group_name              = azurerm_resource_group.sayli.name
  location                         = azurerm_resource_group.sayli.location
  account_kind                     = "StorageV2"
  account_tier                     = "Standard"
  account_replication_type         = "LRS"
  min_tls_version                  = "TLS1_2"
  https_traffic_only_enabled       = true
  allow_nested_items_to_be_public  = false
  cross_tenant_replication_enabled = false
  local_user_enabled               = false
  sftp_enabled                     = false
  # Requis : Container Apps monte Azure Files (SMB) avec la clé du compte.
  shared_access_key_enabled = true
  # Double chiffrement au repos (service + infrastructure), sans coût.
  infrastructure_encryption_enabled = true
  tags                              = var.tags

  # Un jeton SAS éventuel expire au bout d'un jour.
  sas_policy {
    expiration_period = "01.00:00:00"
    expiration_action = "Log"
  }

  # Corbeille de 7 jours pour les fichiers du partage (suppression par erreur).
  share_properties {
    retention_policy {
      days = 7
    }
  }
}

resource "azurerm_storage_share" "modeles" {
  name               = "modeles"
  storage_account_id = azurerm_storage_account.modeles.id
  quota              = 1 # Gio : un modèle TF-IDF + régression logistique pèse quelques Mo
}

# Le partage, vu par l'environnement Container Apps : en lecture seule.
resource "azurerm_container_app_environment_storage" "modeles" {
  name                         = "modeles"
  container_app_environment_id = azurerm_container_app_environment.sayli.id
  account_name                 = azurerm_storage_account.modeles.name
  share_name                   = azurerm_storage_share.modeles.name
  access_key                   = azurerm_storage_account.modeles.primary_access_key
  access_mode                  = "ReadOnly"

  # Le mode express refuse le stockage : attendre le passage en mode standard.
  depends_on = [azapi_resource_action.environnement_standard]
}

# Qui lit, écrit ou supprime dans le partage : journal dans Log Analytics (30 jours).
resource "azurerm_monitor_diagnostic_setting" "modeles_fichiers" {
  name                       = "diag-modeles-fichiers"
  target_resource_id         = "${azurerm_storage_account.modeles.id}/fileServices/default"
  log_analytics_workspace_id = azurerm_log_analytics_workspace.sayli.id

  enabled_log {
    category = "StorageRead"
  }

  enabled_log {
    category = "StorageWrite"
  }

  enabled_log {
    category = "StorageDelete"
  }
}
