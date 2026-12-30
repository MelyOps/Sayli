"""Gate A contre A+règles (T66) : modèle et phrases inventés."""

import json

import numpy as np
import pytest

from sayli.evaluation import gate_garde as gg
from sayli.modele.export import exporter

PHRASES = {
    f"id_secret_{classe}_{i}": (texte.format(i), classe)
    for i in range(10)
    for classe, texte in {
        "question": "tu prends le bus {} ?",
        "consigne": "range la boîte {}.",
        "info": "le bus {} est en retard.",
        "hors_categorie": "quel bazar numéro {} !",
    }.items()
}


class ToutConsigne:
    """Voit des consignes partout, comme le défaut que les règles corrigent."""

    classes_ = np.array(["consigne", "hors_categorie", "info", "question"])

    def predict(self, textes):
        return ["consigne"] * len(textes)

    def predict_proba(self, textes):
        return [[0.7, 0.1, 0.2, 0.0]] * len(textes)


@pytest.fixture
def arguments(tmp_path):
    consensus, phrases = tmp_path / "consensus_dev.csv", tmp_path / "a_annoter_dev.csv"
    consensus.write_text(
        "id,etiquette\n" + "".join(f"{i},{e}\n" for i, (_, e) in PHRASES.items()), encoding="utf-8"
    )
    phrases.write_text(
        "id,source,texte\n" + "".join(f"{i},x,{t}\n" for i, (t, _) in PHRASES.items()),
        encoding="utf-8",
    )
    exporter(ToutConsigne(), tmp_path / "a")
    return [
        "--consensus", str(consensus), "--phrases", str(phrases),
        "--a", str(tmp_path / "a"), "--resultats", str(tmp_path / "resultats"),
    ]  # fmt: skip


def cas(ecart, bas, rappel=0.8):
    scores = {"A": {"rappel_question": 0.8}, gg.AVEC_REGLES: {"rappel_question": rappel}}
    return gg.decider(scores, {"ecart": ecart, "ic95_bas": bas, "ic95_haut": 0.9})["retenu"]


def test_regle():
    assert cas(0.1, 0.01) == gg.AVEC_REGLES
    assert cas(0.1, 0.0) == "A"  # l'intervalle touche 0
    assert cas(0.1, -0.01) == "A"
    assert cas(0.0, 0.0) == "A"
    assert cas(0.3, 0.2, rappel=0.75) == "A"  # le rappel des questions baisse


def test_de_bout_en_bout_sans_texte_ni_id(arguments, tmp_path, capsys):
    r = gg.main(arguments)
    assert r["retenu"] == gg.AVEC_REGLES and r["n"] == 40
    assert r["scores"][gg.AVEC_REGLES]["macro_f1"] == pytest.approx(1.0)
    assert r["scores"]["A"]["rappel_question"] == 1.0
    assert r["etiquettes_changees"] == 20
    assert r["bootstrap"]["tirages"] == 10_000 and r["bootstrap"]["graine"] == 2026

    (fichier,) = (tmp_path / "resultats").iterdir()
    assert fichier.name == f"gate_garde_{r['date'][:10]}.json"
    contenu = fichier.read_text(encoding="utf-8")
    assert json.loads(contenu) == r
    capture = capsys.readouterr()
    for sortie in (contenu, capture.out, capture.err):
        assert "id_secret" not in sortie
        assert not any(texte in sortie for texte, _ in PHRASES.values())


def test_une_seule_fois_mais_la_gate_des_candidats_ne_bloque_pas(arguments, tmp_path):
    resultats = tmp_path / "resultats"
    resultats.mkdir()
    (resultats / "gate_2026-01-01.json").write_text("{}", encoding="utf-8")
    gg.main(arguments)
    avant = {f.name: f.read_bytes() for f in resultats.iterdir()}
    with pytest.raises(SystemExit):
        gg.main(arguments)
    assert {f.name: f.read_bytes() for f in resultats.iterdir()} == avant


@pytest.mark.parametrize("option", ["--consensus", "--phrases"])
def test_jeu_scelle_refuse(arguments, option):
    with pytest.raises(SystemExit, match="scellé"):
        gg.main([*arguments, option, "scelle/jeu.csv"])
