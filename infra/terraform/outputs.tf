output "url" {
  description = "Adresse publique de la démo Sayli."
  value       = "https://${azurerm_container_app.sayli.ingress[0].fqdn}"
}

output "client_id_github" {
  description = "Client ID de l'identité de déploiement (pas un secret) : secret GitHub AZURE_CLIENT_ID."
  value       = azurerm_user_assigned_identity.github.client_id
}

# Noms seulement : la clé du compte de stockage ne sort jamais en output.
output "nom_stockage" {
  description = "Compte de stockage du modèle."
  value       = azurerm_storage_account.modeles.name
}

output "nom_partage" {
  description = "Partage Azure Files qui contient le modèle."
  value       = azurerm_storage_share.modeles.name
}

output "nom_container_app" {
  description = "Container App de la démo."
  value       = azurerm_container_app.sayli.name
}
