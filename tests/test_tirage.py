from collections import Counter

import pytest

from sayli.donnees.tirage import annotable, tirer

# Phrases inventées : aucun extrait de corpus.
LIGNES = [
    {
        "id": f"f_{i:03d}",
        "source": "x",
        "locuteur": f"loc{i % 6}",
        "texte": f"on se voit demain numéro {i}",
    }
    for i in range(60)
] + [{"id": "court", "source": "x", "locuteur": "loc9", "texte": "ouais"}]


def test_annotable():
    assert not annotable("ouais")
    assert annotable("tu viens demain ?")
    assert not annotable("mot " * 31)


def test_au_plus_deux_par_locuteur():
    choisies = tirer(LIGNES, n=10, par_locuteur=2, graine=1)
    assert len(choisies) == 10
    assert max(Counter(c["locuteur"] for c in choisies).values()) <= 2


def test_phrases_trop_courtes_ecartees():
    choisies = tirer(LIGNES, n=12, par_locuteur=2, graine=1)
    assert all(c["id"] != "court" for c in choisies)


def test_reproductible():
    assert tirer(LIGNES, 8, 2, graine=7) == tirer(list(reversed(LIGNES)), 8, 2, graine=7)


def test_pas_assez_de_phrases():
    with pytest.raises(ValueError):
        tirer(LIGNES, n=20, par_locuteur=2, graine=1)
