import re
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]


def lignes_gitignore() -> set[str]:
    texte = (RACINE / ".gitignore").read_text(encoding="utf-8")
    lignes = (ligne.strip() for ligne in texte.splitlines())
    return {ligne for ligne in lignes if ligne and not ligne.startswith("#")}


def test_donnees_audios_modeles_ignores():
    obligatoires = {
        "data/",
        "*.wav",
        "*.mp3",
        "*.TextGrid",
        "*.zip",
        "models/",
        "*.joblib",
        "mlruns/",
        ".env",
    }
    manquantes = obligatoires - lignes_gitignore()
    assert not manquantes, f"Lignes manquantes dans .gitignore : {manquantes}"


def test_etat_terraform_ignore():
    # L'état Terraform et un plan enregistré contiennent la clé du compte de stockage
    # (T42) : jamais dans Git.
    obligatoires = {"*.tfstate", "*.tfstate.*", ".terraform/", "tfplan*", "*.tfplan"}
    manquantes = obligatoires - lignes_gitignore()
    assert not manquantes, f"Lignes manquantes dans .gitignore : {manquantes}"
    texte = (RACINE / ".gitignore").read_text(encoding="utf-8")
    exceptions = [ligne for ligne in texte.splitlines() if ligne.startswith("!") and "tf" in ligne]
    assert not exceptions, f"Exception qui réintroduirait l'état Terraform : {exceptions}"


def test_protections_pre_commit_presentes():
    config = (RACINE / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    assert "no-commit-to-branch" in config
    assert "gitleaks" in config


def test_ruff_meme_version_partout():
    dev = (RACINE / "requirements-dev.txt").read_text(encoding="utf-8")
    config = (RACINE / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    version_dev = re.search(r"^ruff==([\d.]+)$", dev, re.MULTILINE).group(1)
    version_hook = re.search(r"ruff-pre-commit\s+rev:\s*v([\d.]+)", config).group(1)
    assert version_dev == version_hook, "Changer ruff dans les deux fichiers"
