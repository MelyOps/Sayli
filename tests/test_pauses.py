"""Le script qui aide à choisir le seuil de pause (T57). Faux Whisper, phrases inventées."""

import sys

import pytest

from sayli.api.voix import AudioIllisible
from sayli.produit.decoupage import Mot, Segment
from sayli.voix import pauses

MOTS = (
    Mot(0.0, 0.2, " Zorglub"),
    Mot(0.2, 0.4, " a"),
    Mot(0.4, 0.6, " faim"),
    Mot(1.2, 1.4, " il"),  # 0,6 s de silence avant
    Mot(1.4, 1.6, " mange"),
    Mot(1.6, 1.8, " tout"),
)


class FauxWhisper:
    transcrits = 0

    def decoder(self, audio):
        if audio == b"casse":
            raise AudioIllisible("Audio illisible.")
        return audio

    def transcrire(self, echantillons):
        FauxWhisper.transcrits += 1
        return [Segment(0.0, 1.8, "".join(m.texte for m in MOTS), MOTS), Segment(5, 6, " Merci.")]


def test_affiche_seulement_des_nombres(tmp_path, monkeypatch, capsys):
    (tmp_path / "zorglub.wav").write_bytes(b"histoire")
    (tmp_path / "autre.ogg").write_bytes(b"casse")
    (tmp_path / "notes.txt").write_text("Zorglub", encoding="utf-8")
    monkeypatch.setattr(pauses, "Whisper", FauxWhisper)
    monkeypatch.setattr(FauxWhisper, "transcrits", 0)
    monkeypatch.setattr(sys, "argv", ["pauses", str(tmp_path)])
    pauses.main()
    sortie = capsys.readouterr().out
    assert sortie.splitlines() == [
        "audios : 2 (illisibles : 1)",
        "pause de 0,3 s · cartes : 2 · mots dans la plus longue : 4 · "
        "cartes de plus de 20 mots : 0 · cartes de moins de 3 mots : 0",
        "pause de 0,5 s · cartes : 2 · mots dans la plus longue : 4 · "
        "cartes de plus de 20 mots : 0 · cartes de moins de 3 mots : 0",
        "pause de 0,8 s · cartes : 1 · mots dans la plus longue : 7 · "
        "cartes de plus de 20 mots : 0 · cartes de moins de 3 mots : 0",
    ]
    assert FauxWhisper.transcrits == 1  # un seul passage de Whisper pour les trois seuils
    assert "zorglub" not in sortie.lower()


def test_sans_audio(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["pauses", str(tmp_path)])
    with pytest.raises(SystemExit):
        pauses.main()
