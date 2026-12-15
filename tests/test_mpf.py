import pytest

from sayli.donnees.mpf import nettoyer

# Toutes les phrases sont inventées : aucun extrait de MPF dans le dépôt.


@pytest.mark.parametrize(
    ("brut", "attendu"),
    [
        ("tu viens demain", "tu viens demain"),
        ("<on y va> ce soir", "on y va ce soir"),
        ("je sais (.) pas (..) trop", "je sais pas trop"),
        ("c'était drôle (rire) vraiment", "c'était drôle vraiment"),
        ("[voilà]@s quoi", "voilà quoi"),
        ("je ta- tu viens", "je tu viens"),
        ("peut-être demain", "peut-être demain"),
        ("il a dit ouais-", "il a dit"),
    ],
)
def test_nettoyer(brut, attendu):
    assert nettoyer(brut) == attendu


@pytest.mark.parametrize(
    "brut",
    ["je sais xx", "x", "c'est (xxx) là", "tu viens (?)", "(rire)", "   "],
)
def test_enonces_ecartes(brut):
    assert nettoyer(brut) is None


def test_mot_avec_x_garde():
    assert nettoyer("le taxi arrive") == "le taxi arrive"


TEXTGRID = """File type = "ooTextFile"
Object class = "TextGrid"

xmin = 0
xmax = 3
tiers? <exists>
size = 2
item []:
    item [1]:
        class = "IntervalTier"
        name = "LOC1"
        xmin = 0
        xmax = 3
        intervals: size = 3
        intervals [1]:
            xmin = 0
            xmax = 1
            text = "tu viens (.) ce soir"
        intervals [2]:
            xmin = 1
            xmax = 2
            text = "xx"
        intervals [3]:
            xmin = 2
            xmax = 3
            text = ""
    item [2]:
        class = "IntervalTier"
        name = "Silences"
        xmin = 0
        xmax = 3
        intervals: size = 1
        intervals [1]:
            xmin = 0
            xmax = 3
            text = "silence"
"""


def test_lire_textgrid(tmp_path):
    pytest.importorskip("praatio")
    from sayli.donnees.mpf import lire_textgrid

    fichier = tmp_path / "exemple.TextGrid"
    fichier.write_text(TEXTGRID, encoding="utf-8")

    enonces = lire_textgrid(fichier)

    assert [e["texte"] for e in enonces] == ["tu viens ce soir"]
    assert enonces[0]["locuteur"] == "exemple_LOC1"
    assert enonces[0]["debut"] == "0.000"
