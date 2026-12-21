import pytest

from sayli.evaluation.kappa import comparer, lire_annotations


def test_accord_parfait():
    a = {"1": "question", "2": "consigne", "3": "info"}
    r = comparer(a, dict(a))
    assert r["kappa"] == pytest.approx(1.0)
    assert r["desaccords"] == []


def test_un_desaccord():
    a = {"1": "question", "2": "consigne", "3": "info", "4": "info"}
    b = {"1": "question", "2": "info", "3": "info", "4": "info"}
    r = comparer(a, b)
    assert r["desaccords"] == ["2"]
    assert r["accord_brut"] == pytest.approx(0.75)
    assert 0 < r["kappa"] < 1


def test_id_differents():
    with pytest.raises(ValueError, match="mêmes id"):
        comparer({"1": "info"}, {"2": "info"})


def test_etiquette_inconnue(tmp_path):
    fichier = tmp_path / "a.csv"
    fichier.write_text("id,etiquette\n1,questoin\n", encoding="utf-8")
    with pytest.raises(ValueError, match="inconnues"):
        lire_annotations(fichier)


def test_id_en_double(tmp_path):
    fichier = tmp_path / "a.csv"
    fichier.write_text("id,etiquette\n1,question\n2,info\n1,consigne\n", encoding="utf-8")
    with pytest.raises(ValueError, match="id en double 1"):
        lire_annotations(fichier)
