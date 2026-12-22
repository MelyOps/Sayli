"""Vérifie que l'image Docker ne peut pas embarquer les données ni les secrets."""

from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent


def lignes_dockerignore() -> set[str]:
    texte = (RACINE / ".dockerignore").read_text(encoding="utf-8")
    return {ligne.strip() for ligne in texte.splitlines() if ligne.strip()}


@pytest.mark.parametrize("exclu", ["data/", ".venv/", ".git/", "CLAUDE.md", ".claude/"])
def test_dockerignore_exclut(exclu):
    assert exclu in lignes_dockerignore()
