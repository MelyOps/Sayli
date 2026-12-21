import pytest

from sayli.voix.wer import (
    est_question,
    lire_references,
    normaliser,
    score_points_interrogation,
)


def test_normaliser():
    assert normaliser("Tu viens, ce soir ?") == "tu viens ce soir"
    assert normaliser("C’est l'heure !") == "c'est l'heure"
    assert normaliser("peut-être") == "peut-être"


def test_est_question():
    assert est_question("Tu viens ?")
    assert not est_question("Viens.")


def test_points_interrogation():
    refs = ["Tu viens ?", "Vous avez la carte ?", "Fermez la porte."]
    hyps = ["Tu viens ?", "Vous avez la carte.", "Fermez la porte ?"]
    r = score_points_interrogation(refs, hyps)
    assert r["questions_reference"] == 2
    assert r["rappel"] == pytest.approx(0.5)
    assert r["precision"] == pytest.approx(0.5)


def test_lire_references(tmp_path):
    fichier = tmp_path / "reference.tsv"
    fichier.write_text("01\tTu viens ?\n02\tFermez la porte.\n\n", encoding="utf-8")
    assert lire_references(fichier) == {"01": "Tu viens ?", "02": "Fermez la porte."}


def test_wer_avec_jiwer():
    jiwer = pytest.importorskip("jiwer")
    ref = normaliser("Tu viens ce soir ?")
    hyp = normaliser("Tu viens se soir.")
    assert jiwer.wer(ref, hyp) == pytest.approx(0.25)
