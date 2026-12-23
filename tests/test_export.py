"""Export et chargement d'un modèle, vérifiés par SHA-256 (faux modèle, phrases inventées)."""

import hashlib

import pytest

from sayli.modele.export import EmpreinteInvalide, charger, exporter


class FauxModele:
    """Répond « question » si la phrase finit par « ? », sinon « info »."""

    def predict(self, textes):
        return ["question" if t.strip().endswith("?") else "info" for t in textes]


def test_export_puis_chargement(tmp_path):
    empreinte = exporter(FauxModele(), tmp_path / "v1")
    contenu = (tmp_path / "v1" / "modele.joblib").read_bytes()
    assert empreinte == hashlib.sha256(contenu).hexdigest()
    assert (tmp_path / "v1" / "modele.sha256").read_text() == f"{empreinte}  modele.joblib\n"
    modele = charger(tmp_path / "v1")
    assert modele.predict(["Tu viens ce soir ?", "Le bus est en retard."]) == ["question", "info"]


def test_fichier_modifie_refuse(tmp_path, monkeypatch):
    exporter(FauxModele(), tmp_path)
    with (tmp_path / "modele.joblib").open("ab") as f:
        f.write(b"\x00")
    charge = []
    monkeypatch.setattr("sayli.modele.export.joblib.load", lambda *a: charge.append(a))
    with pytest.raises(EmpreinteInvalide, match="chargement refusé"):
        charger(tmp_path)
    assert charge == []  # joblib.load n'a jamais été appelé


def test_empreinte_absente_refusee(tmp_path):
    exporter(FauxModele(), tmp_path)
    (tmp_path / "modele.sha256").unlink()
    with pytest.raises(FileNotFoundError):
        charger(tmp_path)
