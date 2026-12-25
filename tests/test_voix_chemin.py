"""Choix du modèle Whisper selon l'environnement (T43), sans charger de modèle."""

from sayli.api.voix import MODELE_PAR_DEFAUT, Whisper


def test_sayli_whisper_donne_le_dossier_du_modele(monkeypatch):
    monkeypatch.setenv("SAYLI_WHISPER", "/opt/modeles/whisper-small")
    monkeypatch.setenv("SAYLI_WHISPER_MODELE", "medium")
    assert Whisper().nom_modele == "/opt/modeles/whisper-small"


def test_sans_sayli_whisper_rien_ne_change(monkeypatch):
    monkeypatch.delenv("SAYLI_WHISPER", raising=False)
    monkeypatch.delenv("SAYLI_WHISPER_MODELE", raising=False)
    assert Whisper().nom_modele == MODELE_PAR_DEFAUT
    monkeypatch.setenv("SAYLI_WHISPER_MODELE", "medium")
    assert Whisper().nom_modele == "medium"


def test_argument_explicite_prioritaire(monkeypatch):
    monkeypatch.setenv("SAYLI_WHISPER", "/opt/modeles/whisper-small")
    assert Whisper(modele="small").nom_modele == "small"
