"""Contrastes de la page, calculés avec la formule WCAG à partir des variables de style.css.

Pour voir les valeurs : pytest -s tests/test_contrastes.py
"""

import re
from pathlib import Path

import pytest

import sayli.api

STYLE = Path(sayli.api.__file__).parent / "static" / "style.css"

TEXTES = [  # (texte, fond) : 4,5:1 au moins
    ("texte", "fond"),
    ("texte", "surface"),
    ("texte-doux", "fond"),
    ("texte-doux", "surface"),
    ("sur-bleu", "bleu"),
    ("bleu", "surface"),
    ("erreur", "surface"),
    ("question", "surface"),
    ("consigne", "surface"),
    ("info", "surface"),
    ("hors-categorie", "surface"),
    ("sur-enregistrement", "enregistrement"),
    ("bleu", "fond"),
    ("sur-marque", "marque"),
    ("sur-bulle", "bulle"),
    ("sur-corail", "corail"),
    ("montre-texte", "montre-fond"),
    ("montre-fond", "montre-bleu"),
]
CONTOURS = [  # 3:1 au moins
    ("bordure", "surface"),
    ("bordure", "fond"),
    ("montre-bordure", "montre-fond"),
]


def palettes() -> dict[str, dict[str, str]]:
    """Les variables de couleur en clair, puis en sombre (le sombre remplace le clair)."""
    clair, sombre = STYLE.read_text(encoding="utf-8").split("@media (prefers-color-scheme: dark)")
    motif = re.compile(r"--([a-z-]+): (#[0-9a-f]{6});")
    variables = dict(motif.findall(clair))
    return {"clair": variables, "sombre": variables | dict(motif.findall(sombre))}


def luminance(couleur: str) -> float:
    canaux = [int(couleur[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, v, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canaux)
    return 0.2126 * r + 0.7152 * v + 0.0722 * b


def contraste(a: str, b: str) -> float:
    fonce, clair = sorted((luminance(a), luminance(b)))
    return (clair + 0.05) / (fonce + 0.05)


def test_formule_noir_sur_blanc():
    assert contraste("#000000", "#ffffff") == pytest.approx(21)


@pytest.mark.parametrize("mode", ["clair", "sombre"])
@pytest.mark.parametrize(
    ("devant", "fond", "minimum"),
    [(*paire, 4.5) for paire in TEXTES] + [(*paire, 3.0) for paire in CONTOURS],
)
def test_contraste_suffisant(mode, devant, fond, minimum):
    palette = palettes()[mode]
    valeur = contraste(palette[devant], palette[fond])
    print(f"{mode} | {devant} sur {fond} | {valeur:.1f}")
    assert valeur >= minimum
