"""T55 : ne rien inventer sur du silence, sans perdre de vraie phrase.

Faux modèle Whisper, faux segments, sons fabriqués et phrases inventées : aucun vrai audio.
"""

import re
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from sayli.api import voix
from sayli.api.voix import FREQUENCE, AudioIllisible, Whisper, niveau, phrase_inventee, presque_muet
from sayli.voix import silence

AMARA = "Sous-titres réalisés par la communauté d'Amara.org"
STATIQUE = Path(voix.__file__).parent / "static"


def son(secondes, amplitude):
    """Une note de 200 Hz : le niveau vaut environ 0,7 fois l'amplitude."""
    temps = np.arange(int(secondes * FREQUENCE)) / FREQUENCE
    return (amplitude * np.sin(2 * np.pi * 200 * temps)).astype(np.float32)


def segment(texte, sans_parole=0.1, confiance=-0.3):
    return SimpleNamespace(
        start=0.0,
        end=1.0,
        text=texte,
        no_speech_prob=sans_parole,
        avg_logprob=confiance,
        words=None,
    )


def whisper_qui_rend(*segments):
    """Un vrai objet Whisper avec un faux modèle, qui note ses appels."""
    appels = []

    def transcribe(audio, **options):
        appels.append(options)
        return iter(segments), None

    whisper = Whisper(modele="faux")
    whisper._modele = SimpleNamespace(transcribe=transcribe)
    return whisper, appels


def textes(whisper, echantillons):
    return [s.texte for s in whisper.transcrire(echantillons)]


# --- Filet 1 : le niveau sonore ---


@pytest.mark.parametrize(
    "echantillons",
    [
        np.zeros(3 * FREQUENCE, dtype=np.float32),
        son(3, 0.0005),
        np.full(FREQUENCE, 0.2, dtype=np.float32),  # décalage constant, sans aucun son
        np.zeros(0, dtype=np.float32),
    ],
    ids=["silence", "souffle", "décalage", "vide"],
)
def test_silence_whisper_pas_lance(echantillons):
    whisper, appels = whisper_qui_rend(segment(AMARA))
    assert whisper.transcrire(echantillons) == []
    assert appels == []


def test_vraie_phrase_dite_doucement_gardee():
    whisper, _ = whisper_qui_rend(segment("Tu peux fermer la porte ?"))
    assert textes(whisper, son(1, 0.005)) == ["Tu peux fermer la porte ?"]


@pytest.mark.parametrize("silence_apres", [1, 60])
def test_phrase_suivie_de_silence_gardee(silence_apres):
    muet = np.zeros(silence_apres * FREQUENCE, dtype=np.float32)
    whisper, _ = whisper_qui_rend(segment("On mange à midi."))
    assert textes(whisper, np.concatenate([son(1, 0.01), muet])) == ["On mange à midi."]


def test_son_plus_court_qu_une_fenetre():
    assert not presque_muet(son(0.05, 0.1))
    assert niveau(son(1, 0.1)) == pytest.approx(0.0707, abs=0.001)


# --- Filet 2 : Whisper doute ---


@pytest.mark.parametrize(
    ("sans_parole", "confiance", "garde"),
    [
        (0.9, -0.9, False),  # pas de parole ET doute
        (0.9, -0.3, True),  # pas de parole, mais sûr de son texte
        (0.1, -0.9, True),  # doute, mais il y a de la parole
        (0.1, -0.3, True),
    ],
)
def test_les_deux_signes_ensemble_jamais_un_seul(sans_parole, confiance, garde):
    whisper, _ = whisper_qui_rend(segment("Le bus arrive.", sans_parole, confiance))
    assert textes(whisper, son(1, 0.1)) == (["Le bus arrive."] if garde else [])


# --- Filet 3 : les phrases connues ---


@pytest.mark.parametrize(
    "texte",
    [
        AMARA,
        " Sous-titres réalisés para la communauté d’Amara.org ",
        "SOUS-TITRAGE SOCIÉTÉ RADIO-CANADA.",
    ],
)
def test_phrase_connue_ecartee_meme_si_whisper_est_sur(texte):
    whisper, _ = whisper_qui_rend(segment(texte))
    assert whisper.transcrire(son(1, 0.1)) == []


@pytest.mark.parametrize(
    "texte",
    [
        f"Hier j'ai lu « {AMARA} » à la fin du film.",
        "Tu as mis les sous-titres ?",
        "J'écoute Radio-Canada.",
        "",
    ],
)
def test_phrase_qui_y_ressemble_gardee(texte):
    assert not phrase_inventee(texte)


def test_seul_le_segment_invente_est_ecarte():
    whisper, _ = whisper_qui_rend(segment("À demain !"), segment(AMARA))
    assert textes(whisper, son(1, 0.1)) == ["À demain !"]


def test_toujours_sans_vad():
    whisper, appels = whisper_qui_rend(segment("On y va ?"))
    whisper.transcrire(son(1, 0.1))
    assert appels[0]["vad_filter"] is False


# --- La page (son comportement est vérifié dans tests/e2e) ---


def test_meme_seuil_dans_la_page_et_dans_l_api():
    script = (STATIQUE / "app.js").read_text(encoding="utf-8")
    seuil = re.search(r"const NIVEAU_PRESQUE_NUL = ([\d.]+);", script)
    assert float(seuil[1]) == voix.NIVEAU_PRESQUE_NUL


# --- Le script à lancer sur nos audios ---


def test_script_compte_sans_afficher_de_texte(tmp_path, monkeypatch, capsys):
    contenus = {
        "01-zorglub.wav": b"parole",
        "02.ogg": b"muet",
        "03.M4A": b"invente",
        "04.webm": b"casse",
        "05.mp3": b"rien",
        "reference.tsv": b"01\tZorglub dort.",
    }
    for nom, octets in contenus.items():
        (tmp_path / nom).write_bytes(octets)

    class FauxWhisper:
        def decoder(self, audio):
            if audio == b"casse":
                raise AudioIllisible("Audio illisible.")
            amplitudes = {b"muet": 0, b"parole": 0.1, b"invente": 0.2, b"rien": 0.3}
            return son(1, amplitudes[audio])

        def segments_bruts(self, echantillons):
            force = round(float(echantillons.max()), 1)
            return {
                0.1: [segment("Zorglub dort."), segment(AMARA)],
                0.2: [segment(AMARA)],
                0.3: [],
            }[force]

    monkeypatch.setattr(silence, "Whisper", FauxWhisper)
    monkeypatch.setattr(sys, "argv", ["silence", str(tmp_path)])
    silence.main()
    sortie = capsys.readouterr().out
    assert dict(ligne.strip().split(" : ") for ligne in sortie.splitlines()) == {
        "audios": "5",
        "audios gardés": "1",
        "audios écartés": "3",
        "dont son presque nul": "1",
        "dont aucun segment rendu par Whisper": "1",
        "dont tous les segments écartés": "1",
        "audios illisibles": "1",
        "segments écartés en tout": "2",
        "niveau le plus bas": "0.0",
    }
    assert "zorglub" not in sortie.lower()


def test_script_sans_audio(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["silence", str(tmp_path)])
    with pytest.raises(SystemExit):
        silence.main()
