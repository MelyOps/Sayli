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
