# Déploiement sans mot de passe : GitHub Actions se connecte à Azure par OIDC.
# Azure fait confiance à un jeton GitHub seulement s'il vient du dépôt MelyOps/Sayli,
# environnement production. Le sujet est comparé lettre par lettre (casse vérifiée
# avec gh repo view le 23 décembre 2026). Le dépôt utilise le format immuable de
# GitHub (noms + id numériques) : voir les variables *_github dans variables.tf.

locals {
  proprietaire_github = split("/", var.depot_github)[0]
  nom_depot_github    = split("/", var.depot_github)[1]
  # Ex. : repo:MelyOps@191847833/Sayli@1483653806:environment:production
  sujet_oidc = "repo:${local.proprietaire_github}@${var.id_proprietaire_github}/${local.nom_depot_github}@${var.id_depot_github}:environment:${var.environnement_github}"
}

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
  subject                   = local.sujet_oidc
}

# Moindre privilège : Contributor sur la Container App seulement, pas sur le groupe.
resource "azurerm_role_assignment" "github_container_app" {
  scope                = azurerm_container_app.sayli.id
  role_definition_name = "Contributor"
  principal_id         = azurerm_user_assigned_identity.github.principal_id
  principal_type       = "ServicePrincipal"
}
