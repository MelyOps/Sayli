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


def test_sans_ligne_vide_apres_object_class(tmp_path):
    pytest.importorskip("praatio")
    from sayli.donnees.mpf import lire_textgrid

    fichier = tmp_path / "colle.TextGrid"
    texte = TEXTGRID.replace('Object class = "TextGrid"\n\n', 'Object class = "TextGrid"\n')
    fichier.write_text(texte, encoding="utf-8")
    assert [e["texte"] for e in lire_textgrid(fichier)] == ["tu viens ce soir"]
    assert fichier.read_text(encoding="utf-8") == texte  # l'original n'est pas modifié


def test_utf16(tmp_path):
    pytest.importorskip("praatio")
    from sayli.donnees.mpf import lire_textgrid

    fichier = tmp_path / "utf16.TextGrid"
    fichier.write_text(TEXTGRID, encoding="utf-16")
    assert [e["texte"] for e in lire_textgrid(fichier)] == ["tu viens ce soir"]


def test_fichier_vide(tmp_path):
    from sayli.donnees.mpf import lire_textgrid

    fichier = tmp_path / "vide.TextGrid"
    fichier.write_text("", encoding="utf-8")
    assert lire_textgrid(fichier) == []


def test_main_ne_plante_pas(tmp_path, monkeypatch, capsys):
    pytest.importorskip("praatio")
    import sys

    from sayli.donnees import mpf

    entree = tmp_path / "mpf"
    entree.mkdir()
    (entree / "bon.TextGrid").write_text(TEXTGRID, encoding="utf-8")
    (entree / "vide.TextGrid").write_text("", encoding="utf-8")
    (entree / "abime.TextGrid").write_text("pas un textgrid", encoding="utf-8")
    sortie = tmp_path / "mpf.csv"
    monkeypatch.setattr(sys, "argv", ["mpf", "--entree", str(entree), "--sortie", str(sortie)])
    mpf.main()
    affiche = capsys.readouterr().out
    assert "1 lus, 1 vides, 1 en erreur" in affiche
    assert "1 énoncés gardés, 1 locuteurs" in affiche


def test_tier_commentaire_ignore(tmp_path):
    pytest.importorskip("praatio")
    from sayli.donnees.mpf import lire_textgrid

    # Texte inventé : la tier « Commentaire » ne doit jamais sortir dans le CSV.
    texte = TEXTGRID.replace('name = "Silences"', 'name = "Commentaire"').replace(
        'text = "silence"', 'text = "note de transcription inventée"'
    )
    fichier = tmp_path / "commentaire.TextGrid"
    fichier.write_text(texte, encoding="utf-8")

    enonces = lire_textgrid(fichier)

    assert [e["texte"] for e in enonces] == ["tu viens ce soir"]
    assert {e["locuteur"] for e in enonces} == {"commentaire_LOC1"}
