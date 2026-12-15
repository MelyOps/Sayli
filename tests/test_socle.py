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
