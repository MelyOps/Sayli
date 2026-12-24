"""Sujet OIDC du federated credential Azure (infra/terraform/identity.tf).

Le dépôt utilise le format immuable de GitHub : le jeton porte
repo:<propriétaire>@<id>/<dépôt>@<id>:environment:<env>. Azure compare ce sujet
lettre par lettre : s'il diffère, le déploiement est refusé.
Les tests lisent les fichiers Terraform comme du texte (pas besoin de terraform).
"""

import re
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parent.parent
TERRAFORM = RACINE / "infra" / "terraform"
SUJET_ATTENDU = "repo:MelyOps@191847833/Sayli@1483653806:environment:production"
FORMAT_IMMUABLE = re.compile(
    r"^repo:[A-Za-z0-9-]+@[0-9]+/[A-Za-z0-9._-]+@[0-9]+:environment:[A-Za-z0-9_-]+$"
)


def valeurs_par_defaut() -> dict[str, str]:
    texte = (TERRAFORM / "variables.tf").read_text(encoding="utf-8")
    blocs = re.findall(r'variable "(\w+)" \{(.*?)\n\}', texte, flags=re.S)
    valeurs = {}
    for nom, corps in blocs:
        defaut = re.search(r'^\s*default\s*=\s*"([^"]*)"', corps, flags=re.M)
        if defaut:
            valeurs[nom] = defaut.group(1)
    return valeurs


def sujet_calcule() -> str:
    """Rejoue en Python le local sujet_oidc de identity.tf avec les valeurs par défaut."""
    texte = (TERRAFORM / "identity.tf").read_text(encoding="utf-8")
    gabarit = re.search(r'^\s*sujet_oidc\s*=\s*"([^"]+)"', texte, flags=re.M).group(1)
    var = valeurs_par_defaut()
    proprietaire, depot = var["depot_github"].split("/")
    remplacements = {
        "local.proprietaire_github": proprietaire,
        "local.nom_depot_github": depot,
        "var.id_proprietaire_github": var["id_proprietaire_github"],
        "var.id_depot_github": var["id_depot_github"],
        "var.environnement_github": var["environnement_github"],
    }
    sujet = re.sub(r"\$\{([\w.]+)\}", lambda m: remplacements[m.group(1)], gabarit)
    assert "${" not in sujet
    return sujet


def test_credential_utilise_le_local_sujet_oidc():
    texte = (TERRAFORM / "identity.tf").read_text(encoding="utf-8")
    assert re.search(r"^\s*subject\s*=\s*local\.sujet_oidc\s*$", texte, flags=re.M)


def test_sujet_egal_a_la_valeur_observee():
    # Valeur vue dans le jeton du run 51661049857, partie ref remplacée par l'environnement.
    assert sujet_calcule() == SUJET_ATTENDU


def test_sujet_au_format_immuable():
    assert FORMAT_IMMUABLE.match(sujet_calcule())


def test_ancien_format_sans_id_absent():
    texte = (TERRAFORM / "identity.tf").read_text(encoding="utf-8")
    assert "repo:${var.depot_github}:" not in texte
    assert not re.search(r'"repo:MelyOps/Sayli:', texte)


def test_ids_numeriques():
    var = valeurs_par_defaut()
    assert var["id_proprietaire_github"].isdigit()
    assert var["id_depot_github"].isdigit()


def test_environnement_identique_a_deploy_yml():
    deploy = yaml.safe_load(
        (RACINE / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
    )
    environnements = {job.get("environment") for job in deploy["jobs"].values()}
    assert valeurs_par_defaut()["environnement_github"] in environnements


def test_format_refuse_un_sujet_sans_id():
    assert not FORMAT_IMMUABLE.match("repo:MelyOps/Sayli:environment:production")
    assert not FORMAT_IMMUABLE.match("repo:MelyOps@191847833/Sayli@1483653806:ref:refs/heads/main")
