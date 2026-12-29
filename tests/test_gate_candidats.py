"""Gate des candidats A et B : prédictions, modèles et phrases inventés."""

import json
import random

import numpy as np
import pytest
from sklearn.metrics import f1_score

from sayli.evaluation import gate_candidats as gc
from sayli.modele.export import exporter

CLASSES = gc.CLASSES


def bruiter(vrais, part_fausse, graine):
    """Prédictions inventées : une part des étiquettes est remplacée au hasard."""
    tirage = random.Random(graine)  # noqa: S311
    return [tirage.choice(CLASSES) if tirage.random() < part_fausse else v for v in vrais]


# --- Mesures ---


def test_macro_f1_comme_scikit_learn():
    vrais = CLASSES * 10
    predits = bruiter(vrais, 0.4, 1)
    attendu = f1_score(vrais, predits, labels=CLASSES, average="macro", zero_division=0)
    assert gc.evaluer(vrais, predits)["macro_f1"] == pytest.approx(attendu)


def test_les_4_classes_comptent_meme_absentes():
    f1 = gc.f1_par_classe(np.array(["info", "info"]), np.array(["info", "info"]))
    assert f1.sum() == pytest.approx(1.0)
    assert gc.macro_f1(np.array(["info"]), np.array(["info"])) == pytest.approx(0.25)


# --- Bootstrap apparié ---


def test_l_intervalle_contient_le_vrai_ecart():
    # Une grande population inventée donne le vrai écart ; on n'en montre que 300 phrases.
    population = CLASSES * 10_000
    bon, moyen = bruiter(population, 0.2, 1), bruiter(population, 0.5, 2)
    v, x, y = np.array(population), np.array(bon), np.array(moyen)
    vrai_ecart = float(gc.macro_f1(v, x) - gc.macro_f1(v, y))
    pris = random.Random(3).sample(range(len(population)), 300)  # noqa: S311
    r = gc.ecart_apparie(
        [population[i] for i in pris], [bon[i] for i in pris], [moyen[i] for i in pris]
    )
    assert r["ic95_bas"] < vrai_ecart < r["ic95_haut"]
    assert r["ic95_bas"] < r["ecart"] < r["ic95_haut"]
    assert r["ic95_bas"] > 0


def test_bootstrap_apparie_et_reproductible():
    vrais = CLASSES * 10
    x, y = bruiter(vrais, 0.2, 1), bruiter(vrais, 0.5, 2)
    # Mêmes phrases pour les deux modèles : un modèle comparé à lui-même donne toujours 0.
    assert gc.ecart_apparie(vrais, x, x) == {"ecart": 0.0, "ic95_bas": 0.0, "ic95_haut": 0.0}
    assert gc.ecart_apparie(vrais, x, y) == gc.ecart_apparie(vrais, x, y)
    assert gc.TIRAGES == 10_000 and gc.GRAINE == 2026


# --- La règle, étape par étape ---


def ecart(valeur, bas, haut=0.9):
    return {"ecart": valeur, "ic95_bas": bas, "ic95_haut": haut}


def regle(a=(0.3, 0.1), b=(0.3, 0.1), b_a=(0.0, -0.1), rappel_a=0.8, rappel_b=0.8):
    scores = {n: {"rappel_question": r} for n, r in (("R0", 0.8), ("A", rappel_a), ("B", rappel_b))}
    return gc.decider(scores, {"A-R0": ecart(*a), "B-R0": ecart(*b), "B-A": ecart(*b_a)})


@pytest.mark.parametrize(
    ("cas", "retenu"),
    [
        ({}, "A"),  # égalité : le plus simple l'emporte
        ({"b_a": (0.05, 0.01)}, "B"),  # pile à la marge
        ({"b_a": (0.15 - 0.10, 0.01)}, "B"),  # 0,05 en virgule flottante
        ({"b_a": (0.049, 0.01)}, "A"),  # marge non atteinte
        ({"b_a": (0.20, 0.0)}, "A"),  # l'intervalle touche 0
        ({"a": (0.3, -0.01)}, "B"),  # seul B passe : pas de marge demandée
        ({"b": (0.3, 0.0)}, "A"),
        ({"a": (0.3, 0.0), "b": (-0.1, -0.2)}, "R0"),  # aucun ne passe
        ({"rappel_a": 0.79}, "B"),
        ({"rappel_b": 0.79, "b_a": (0.5, 0.4)}, "A"),  # B meilleur partout, mais refusé
        ({"rappel_a": 0.79, "rappel_b": 0.79}, "R0"),
    ],
)
def test_regle(cas, retenu):
    assert regle(**cas)["retenu"] == retenu


def test_rappel_sous_r0_refuse_avec_de_vraies_predictions():
    vrais = CLASSES * 15
    r0 = ["question" if v == "question" else "info" for v in vrais]
    # B trouve tout sauf une question : meilleure macro-F1, mais rappel sous R0.
    b = list(vrais)
    b[vrais.index("question")] = "info"
    r = gc.comparer(vrais, {"R0": r0, "R1": r0, "A": r0, "B": b})
    assert r["comparaisons"]["B-R0"]["ic95_bas"] > 0
    assert r["retenu"] == "R0"
    assert "B refusé à l'étape 1" in r["raisons"][1]


def test_egalite_avec_de_vraies_predictions():
    vrais = CLASSES * 15
    r0 = ["question" if v == "question" else "info" for v in vrais]
    r = gc.comparer(vrais, {"R0": r0, "R1": r0, "A": vrais, "B": vrais})
    assert r["retenu"] == "A"


# --- De bout en bout, sur un DEV inventé ---

PHRASES = {
    f"id_secret_{classe}_{i}": (texte.format(i), classe)
    for i in range(10)
    for classe, texte in {
        "question": "tu prends le bus {} ?",
        "consigne": "range la boîte {}.",
        "info": "le bus {} est en retard.",
        "hors_categorie": "ah bon {}.",
    }.items()
}


class FauxModele:
    """Prédit d'après une table texte -> étiquette, « info » par défaut."""

    def __init__(self, table):
        self.table = table

    def predict(self, textes):
        return [self.table.get(t, "info") for t in textes]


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
    # Aucun modèle ne connaît les questions : seule la règle « ? » peut les trouver.
    sans_question = {t: e for t, e in PHRASES.values() if e != "question"}
    consignes = {t: e for t, e in sans_question.items() if e == "consigne"}
    exporter(FauxModele({}), tmp_path / "r1")
    exporter(FauxModele(consignes), tmp_path / "a")
    exporter(FauxModele(sans_question), tmp_path / "b")
    return [
        "--consensus", str(consensus), "--phrases", str(phrases),
        "--r1", str(tmp_path / "r1"), "--a", str(tmp_path / "a"), "--b", str(tmp_path / "b"),
        "--resultats", str(tmp_path / "resultats"),
    ]  # fmt: skip


def test_de_bout_en_bout_sans_texte_ni_id(arguments, tmp_path, capsys):
    r = gc.main(arguments)
    assert r["retenu"] == "B" and r["n"] == 40
    assert r["scores"]["B"]["macro_f1"] == pytest.approx(1.0)
    assert r["scores"]["R1"]["rappel_question"] == 0.0  # R1 est évalué sans la règle « ? »
    assert r["scores"]["A"]["rappel_question"] == 1.0
    assert np.sum(r["scores"]["A"]["confusion"]) == 40

    (fichier,) = (tmp_path / "resultats").iterdir()
    assert fichier.name == f"gate_{r['date'][:10]}.json"
    contenu = fichier.read_text(encoding="utf-8")
    assert json.loads(contenu) == r
    capture = capsys.readouterr()
    assert "Retenu : B" in capture.out
    for sortie in (contenu, capture.out, capture.err):
        assert "id_secret" not in sortie
        assert not any(texte in sortie for texte, _ in PHRASES.values())


def test_une_seule_fois(arguments, tmp_path):
    ancien = tmp_path / "resultats" / "gate_2026-01-01.json"  # même un autre jour
    ancien.parent.mkdir()
    ancien.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        gc.main(arguments)
    assert ancien.read_text(encoding="utf-8") == "{}"


@pytest.mark.parametrize("ligne", ["id_secret_en_trop,info\n", "id_secret_info_0,info\n"])
def test_dev_incoherent_refuse_sans_montrer_d_id(arguments, tmp_path, capsys, ligne):
    with (tmp_path / "consensus_dev.csv").open("a", encoding="utf-8") as f:
        f.write(ligne)
    with pytest.raises(SystemExit) as erreur:
        gc.main(arguments)
    assert "id_secret" not in str(erreur.value)
    assert capsys.readouterr().out == ""
    assert not (tmp_path / "resultats").exists()


@pytest.mark.parametrize("option", ["--consensus", "--phrases"])
@pytest.mark.parametrize("chemin", ["scelle_x.csv", "scelle/jeu.csv"])
def test_jeu_interdit_refuse(arguments, option, chemin):
    with pytest.raises(SystemExit, match="scellé"):
        gc.main([*arguments, option, chemin])
