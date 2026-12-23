# Déploiement sans mot de passe : GitHub Actions se connecte à Azure par OIDC.
# Azure fait confiance à un jeton GitHub seulement s'il vient du dépôt MelyOps/Sayli,
# environnement production. Le sujet est comparé lettre par lettre (casse vérifiée
# avec gh repo view le 23 décembre 2026).

resource "azurerm_user_assigned_identity" "github" {
  name                = "id-${var.prefixe}-github"
  location            = azurerm_resource_group.sayli.location
  resource_group_name = azurerm_resource_group.sayli.name
  tags                = var.tags
}

resource "azurerm_federated_identity_credential" "github_production" {
  name                      = "github-production"
  user_assigned_identity_id = azurerm_user_assigned_identity.github.id
  issuer                    = "https://token.actions.githubusercontent.com"
  audience                  = ["api://AzureADTokenExchange"]
  subject                   = "repo:${var.depot_github}:environment:production"
}

# Moindre privilège : Contributor sur la Container App seulement, pas sur le groupe.
resource "azurerm_role_assignment" "github_container_app" {
  scope                = azurerm_container_app.sayli.id
  role_definition_name = "Contributor"
  principal_id         = azurerm_user_assigned_identity.github.principal_id
  principal_type       = "ServicePrincipal"
}
