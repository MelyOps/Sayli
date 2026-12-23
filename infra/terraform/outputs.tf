output "url" {
  description = "Adresse publique de la démo Sayli."
  value       = "https://${azurerm_container_app.sayli.ingress[0].fqdn}"
}

output "client_id_github" {
  description = "Client ID de l'identité de déploiement (pas un secret) : secret GitHub AZURE_CLIENT_ID."
  value       = azurerm_user_assigned_identity.github.client_id
}
