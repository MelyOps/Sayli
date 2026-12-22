import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from sayli.voix import wer
from sayli.voix.wer import (
    NOMBRES,
    est_question,
    lire_conditions,
    lire_references,
    nom_sortie,
    normaliser,
    normaliser_sens,
    repartir_conditions,
    score_points_interrogation,
    transcrire,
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


# --- T29 : normalisation « sens », conditions, réglages de Whisper (phrases inventées) ---


@pytest.mark.parametrize(
    ("brut", "attendu"),
    [
        ("Chais pas trop.", "je sais pas trop"),
        ("Y'a du monde ce soir.", "il y a du monde ce soir"),
        ("Il y'a du monde.", "il y a du monde"),
        ("Y'aura de la place demain ?", "il y aura de la place demain"),
        ("T'as fini tes devoirs ?", "tu as fini tes devoirs"),
        ("J'te rappelle demain.", "je te rappelle demain"),
        ("Le car arrive dans vingt-deux minutes.", "le car arrive dans 22 minutes"),
        ("On a quatre-vingt-dix-sept places.", "on a 97 places"),
        ("Il reste soixante et onze tickets.", "il reste 71 tickets"),
        ("Rendez-vous à vingt-et-une heures.", "rendez-vous à 21 heures"),
        ("Il est une heure et quart.", "il est 1 heure et quart"),
        ("Cent euros ou zéro euro ?", "100 euros ou 0 euro"),
        ("Le bus 22 part tout de suite.", "le bus 22 part tout de suite"),
        ("Peut-être demain, ou après.", "peut-être demain ou après"),
    ],
)
def test_normaliser_sens(brut, attendu):
    assert normaliser_sens(brut) == attendu


def test_normaliser_sens_rapproche_lettres_et_chiffres():
    assert normaliser_sens("Tu as vingt-deux ans ?") == normaliser_sens("T'as 22 ans.")


def test_mots_proches_non_remplaces():
    assert normaliser_sens("Le chat sauta sur Yann") == "le chat sauta sur yann"
    assert normaliser_sens("Tasse de thé") == "tasse de thé"


def test_tous_les_nombres_de_0_a_100():
    assert sorted(set(NOMBRES.values()), key=int) == [str(n) for n in range(101)]


def test_lire_conditions():
    assert lire_conditions("5,5,5") == [5, 5, 5]
    with pytest.raises(ValueError):
        lire_conditions("5,5")


def test_repartir_conditions():
    numeros = ["03", "01", "02", "04", "05", "06"]
    assert repartir_conditions(numeros, [2, 3, 1]) == {
        "01": "calme",
        "02": "calme",
        "03": "bruit",
        "04": "bruit",
        "05": "bruit",
        "06": "loin",
    }


def test_repartir_conditions_mauvais_total():
    with pytest.raises(ValueError, match="totalise 4"):
        repartir_conditions(["01", "02", "03"], [2, 1, 1])


@pytest.mark.parametrize(
    ("modele", "vad", "contexte", "nom"),
    [
        ("small", True, False, "wer_small_vad_sanscontexte.json"),
        ("medium", False, True, "wer_medium_sansvad_contexte.json"),
    ],
)
def test_nom_sortie(modele, vad, contexte, nom):
    chemin = nom_sortie(Path("data/audios_essai"), modele, vad, contexte)
    assert chemin == Path("data/resultats/audios_essai") / nom


class FauxSegment:
    def __init__(self, text):
        self.text = text


class FauxWhisper:
    """Remplace faster_whisper.WhisperModel : aucun vrai modèle n'est chargé."""

    appels: list[dict] = []

    def __init__(self, modele, device, compute_type):
        self.modele = modele

    def transcribe(self, chemin, **options):
        FauxWhisper.appels.append({"modele": self.modele, **options})
        return [FauxSegment(" Tu viens ? ")], None


@pytest.mark.parametrize(("vad", "contexte"), [(True, False), (False, True)])
def test_transcrire_transmet_les_reglages(monkeypatch, vad, contexte):
    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FauxWhisper))
    FauxWhisper.appels = []
    textes = transcrire([Path("01.ogg")], "medium", vad=vad, contexte=contexte)
    assert textes == ["Tu viens ?"]
    assert FauxWhisper.appels == [
        {
            "modele": "medium",
            "language": "fr",
            "vad_filter": vad,
            "condition_on_previous_text": contexte,
        }
    ]


def test_main_par_condition(tmp_path, monkeypatch, capsys):
    pytest.importorskip("jiwer")
    dossier = tmp_path / "audios_essai"
    dossier.mkdir()
    refs = ["Tu viens ce soir ?", "Ferme la porte.", "Il reste vingt-deux places."]
    hyps = ["Tu viens ce soir ?", "Ferme la porte.", "Il reste 22 places."]
    lignes = [f"0{i}\t{texte}" for i, texte in enumerate(refs, start=1)]
    (dossier / "reference.tsv").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    for i in range(1, 4):
        (dossier / f"0{i}.ogg").write_bytes(b"")
    monkeypatch.setattr(wer, "transcrire", lambda fichiers, modele, vad, contexte: hyps)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["wer", str(dossier), "--sans-vad", "--conditions", "1,1,1"])

    wer.main()

    sortie = tmp_path / "data/resultats/audios_essai/wer_small_sansvad_sanscontexte.json"
    resultat = json.loads(sortie.read_text(encoding="utf-8"))
    assert resultat["vad"] is False
    assert resultat["contexte"] is False
    assert resultat["wer"] > 0
    assert resultat["wer_sens"] == 0
    assert resultat["par_condition"]["calme"] == {"audios": 1, "wer": 0.0, "wer_sens": 0.0}
    assert resultat["par_condition"]["loin"]["wer"] > 0
    assert resultat["par_condition"]["loin"]["wer_sens"] == 0
    assert "Il reste" not in capsys.readouterr().out
