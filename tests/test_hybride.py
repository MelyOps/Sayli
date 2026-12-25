"""Normalisation unique et modèle hybride : faux modèles et phrases inventées."""

import csv
import json

import pytest
from fastapi.testclient import TestClient

from sayli.api.app import creer_app
from sayli.evaluation import gate
from sayli.modele import entrainer, hybride
from sayli.modele.export import exporter
from sayli.modele.hybride import RegleR0, classer
from sayli.texte import normaliser

INSECABLE = "\u00a0"
FINE = "\u202f"
BRUT = f"  Tu  viens{INSECABLE}ce soir{FINE}(?)  "
PROPRE = "Tu viens ce soir (?)"


class ModeleFixe:
    """Répond toujours la même étiquette, et note les textes reçus."""

    def __init__(self, etiquette):
        self.etiquette = etiquette
        self.recus = []

    def predict(self, textes):
        self.recus.extend(textes)
        return [self.etiquette] * len(textes)


class ModeleSensible:
    """« consigne » seulement si le texte reçu est exactement PROPRE."""

    def predict(self, textes):
        return ["consigne" if t == PROPRE else "hors_categorie" for t in textes]


def ecrire(chemin, colonnes, *lignes):
    with chemin.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows([colonnes, *lignes])
    return chemin


# --- normaliser ---


@pytest.mark.parametrize(
    ("brut", "attendu"),
    [
        (f"Tu viens{INSECABLE}?", "Tu viens ?"),
        (f"Tu viens{FINE}?", "Tu viens ?"),
        (f"Il   pleut {INSECABLE} fort.", "Il pleut fort."),
        (f"{FINE} Ferme la porte ! {INSECABLE}", "Ferme la porte !"),
        ("NON, Attends... (?)", "NON, Attends... (?)"),  # casse et ponctuation gardées
        ("", ""),
    ],
)
def test_normaliser(brut, attendu):
    assert normaliser(brut) == attendu
    assert normaliser(attendu) == attendu


# --- La même normalisation partout ---


def test_meme_fonction_importee_partout():
    assert entrainer.normaliser is normaliser
    assert gate.normaliser is normaliser
    assert hybride.normaliser is normaliser  # l'API passe par hybride.classer


def test_meme_texte_a_l_entrainement_dans_la_gate_et_dans_l_api(tmp_path, monkeypatch):
    miam = tmp_path / "miam"
    miam.mkdir()
    ecrire(miam / "train.csv", ["Utterance", "Dialogue_Act"], [BRUT, "inform"])
    etiquetes = ecrire(tmp_path / "e.csv", ["texte", "etiquette"], [BRUT, "info"])
    jeu = ecrire(tmp_path / "jeu.csv", ["texte", "attendu"], [BRUT, "info"])
    phrases = ecrire(tmp_path / "p.csv", ["id", "source", "texte"], ["p1", "x", BRUT])
    consensus = ecrire(tmp_path / "c.csv", ["id", "etiquette"], ["p1", "info"])

    assert entrainer.lire_miam(miam) == [(PROPRE, "info")]
    assert entrainer.lire_etiquetes(etiquetes) == [(PROPRE, "info")]
    assert gate.lire_jeu(jeu)[0] == [PROPRE]
    assert gate.lire_dev(consensus, phrases)[0] == [PROPRE]  # sert aussi à --test-oral

    exporter(ModeleSensible(), tmp_path / "modele")
    monkeypatch.setenv("SAYLI_MODELE", str(tmp_path / "modele"))
    client = TestClient(creer_app(garder_actif=False))
    cartes = client.post("/analyser", json={"texte": BRUT}).json()
    assert [c["etiquette"] for c in cartes] == ["consigne"]


# --- classer et R0 ---


@pytest.mark.parametrize("etiquette", ["question", "consigne", "info", "hors_categorie"])
@pytest.mark.parametrize("texte", ["Tu viens ?", f"Tu viens{INSECABLE}?", f"Tu viens{FINE}? "])
def test_point_d_interrogation_donne_question_quel_que_soit_le_modele(texte, etiquette):
    modele = ModeleFixe(etiquette)
    assert classer([texte], modele) == ["question"]
    assert modele.recus == []


def test_question_supposee_laissee_au_modele():
    modele = ModeleFixe("consigne")
    assert classer([BRUT], modele) == ["consigne"]
    assert modele.recus == [PROPRE]


def test_classer_garde_l_ordre():
    textes = ["Il pleut.", "Tu viens ?", "Il neige.", "On mange ?"]
    assert classer(textes, ModeleFixe("info")) == ["info", "question", "info", "question"]
    assert classer([], ModeleFixe("info")) == []


def test_r0():
    textes = [f"Tu viens{FINE}?", "Tu viens (?)", "Ferme la porte."]
    assert RegleR0().predict(textes) == ["question", "info", "info"]


def test_api_avec_modele_applique_la_regle(tmp_path, monkeypatch):
    exporter(ModeleFixe("consigne"), tmp_path)
    monkeypatch.setenv("SAYLI_MODELE", str(tmp_path))
    client = TestClient(creer_app(garder_actif=False))
    cartes = client.post("/analyser", json={"texte": "Tu viens ? Ferme la porte."}).json()
    assert [c["etiquette"] for c in cartes] == ["question", "consigne"]


# --- Options de la gate ---


@pytest.fixture
def args_gate(tmp_path):
    jeu = ecrire(
        tmp_path / "jeu.csv",
        ["texte", "attendu"],
        [f"Tu viens{INSECABLE}?", "question"],
        ["Ferme la porte.", "consigne"],
    )
    exporter(ModeleFixe("info"), tmp_path / "champion")
    exporter(ModeleFixe("consigne"), tmp_path / "challenger")
    return [
        "--champion", str(tmp_path / "champion"),
        "--challenger", str(tmp_path / "challenger"),
        "--jeu", str(jeu),
        "--sortie", str(tmp_path / "gate.json"),
    ]  # fmt: skip


def test_gate_sans_option_inchangee(args_gate):
    r = gate.main(args_gate)
    assert r["challenger"]["exactitude"] == pytest.approx(0.5)
    assert set(r) == {
        "jeu", "date", "n", "marge", "champion", "challenger", "promu", "raisons",
    }  # fmt: skip


def test_gate_hybride_et_r0(args_gate, tmp_path):
    r = gate.main([*args_gate, "--hybride", "--r0"])
    assert r["challenger"]["exactitude"] == pytest.approx(1.0)
    assert r["champion"]["exactitude"] == pytest.approx(0.0)  # le champion reste seul
    assert r["r0"]["rappel_question"] == pytest.approx(1.0)
    assert r["r0"]["exactitude"] == pytest.approx(0.5)
    assert r["challenger_hybride"] is True
    assert json.loads((tmp_path / "gate.json").read_text(encoding="utf-8")) == r


@pytest.mark.parametrize("option", ["--hybride", "--r0"])
def test_gate_options_refusees_avec_final(tmp_path, option):
    marqueur = tmp_path / "ouvert.json"
    with pytest.raises(SystemExit):
        gate.main([
            "--final", "--modele", "m", "--jeu", "x.csv", option,
            "--scelle-ouvert", str(marqueur),
        ])  # fmt: skip
    assert not marqueur.exists()
