"""Tests de comportement : les pièges que le classifieur doit réussir.

Le fichier tests/comportement/pieges.csv contient des phrases inventées
(id, texte, attendu, piege). Ce test vérifie le fichier lui-même dès maintenant.
Quand le modèle existera, la gate s'en servira pour refuser un modèle qui rate un piège.
"""

import csv
from collections import Counter
from pathlib import Path

from sayli.evaluation.kappa import ETIQUETTES

PIEGES = Path(__file__).parent / "comportement" / "pieges.csv"


def lire():
    with PIEGES.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_colonnes():
    with PIEGES.open(encoding="utf-8", newline="") as f:
        assert csv.DictReader(f).fieldnames == ["id", "texte", "attendu", "piege"]


def test_etiquettes_valides():
    assert {c["attendu"] for c in lire()} <= set(ETIQUETTES)


def test_pas_de_doublon():
    cas = lire()
    assert len({c["id"] for c in cas}) == len(cas)
    assert len({c["texte"].lower() for c in cas}) == len(cas)


def test_chaque_classe_est_couverte():
    compte = Counter(c["attendu"] for c in lire())
    for etiquette in ("question", "consigne", "info"):
        assert compte[etiquette] >= 5, etiquette


def test_chaque_cas_dit_son_piege():
    assert all(c["piege"].strip() for c in lire())
