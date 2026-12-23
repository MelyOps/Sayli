"""Configuration de Dependabot : l'image reste en Python 3.11."""

from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parent.parent


def ecosysteme(nom: str) -> dict:
    config = yaml.safe_load((RACINE / ".github" / "dependabot.yml").read_text(encoding="utf-8"))
    (trouve,) = [u for u in config["updates"] if u["package-ecosystem"] == nom]
    return trouve


def test_docker_ignore_les_montees_mineures_et_majeures_de_python():
    ignores = ecosysteme("docker")["ignore"]
    python = [i for i in ignores if i["dependency-name"] == "python"]
    assert python == [
        {
            "dependency-name": "python",
            "update-types": ["version-update:semver-minor", "version-update:semver-major"],
        }
    ]


def test_les_autres_ecosystemes_sans_ignore():
    assert "ignore" not in ecosysteme("pip")
    assert "ignore" not in ecosysteme("github-actions")
