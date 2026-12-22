output "url" {
  description = "Adresse publique de la démo Sayli."
  value       = "https://${azurerm_container_app.sayli.ingress[0].fqdn}"
}
