"""Surveillance par PSI : phrases, logs et répartitions inventés."""

import json
import math

import pytest

from sayli.modele.export import exporter
from sayli.surveillance.journal import mesurer, tranche
from sayli.surveillance.psi import extraire, lire_logs, main, niveau, psi, repartitions


class FauxModele:
    def predict(self, textes):
        return ["consigne" if t.startswith("Ferme") else "info" for t in textes]


def ligne(etiquette="info", longueur="4-8", regle=False):
    return json.dumps({"etiquette": etiquette, "longueur": longueur, "regle": regle})


# --- Le calcul ---


def test_repartitions_identiques_donnent_0():
    assert psi({"a": 30, "b": 70}, {"a": 30, "b": 70}) == 0


def test_seules_les_parts_comptent_pas_la_taille():
    assert psi({"a": 3, "b": 7}, {"a": 300, "b": 700}) == pytest.approx(0)


def test_repartition_tres_differente_depasse_le_seuil_de_derive():
    valeur = psi({"question": 25, "info": 75}, {"question": 75, "info": 25})
    assert valeur == pytest.approx(math.log(3), abs=0.01)  # 2 x 0,5 x ln(3)
    assert valeur > 0.25
    assert niveau(valeur) == "dérive"


def test_categorie_absente_sans_division_par_zero():
    for reference, production in [
        ({"a": 10, "b": 0}, {"a": 5, "b": 5}),
        ({"a": 5, "b": 5}, {"a": 10, "b": 0}),
    ]:
        valeur = psi(reference, production)
        assert math.isfinite(valeur)
        assert valeur > 0.25


def test_repartition_vide_refusee():
    with pytest.raises(ValueError, match="vide"):
        psi({"a": 1}, {"a": 0})


@pytest.mark.parametrize(
    ("valeur", "attendu"),
    [
        (0, "stable"),
        (0.099, "stable"),
        (0.1, "à surveiller"),
        (0.25, "à surveiller"),
        (0.251, "dérive"),
    ],
)
def test_niveaux(valeur, attendu):
    assert niveau(valeur) == attendu


# --- Les mesures ---


@pytest.mark.parametrize(
    ("mots", "attendu"),
    [
        (1, "1-3"),
        (3, "1-3"),
        (4, "4-8"),
        (8, "4-8"),
        (9, "9-15"),
        (15, "9-15"),
        (16, "plus de 15"),
    ],
)
def test_tranches(mots, attendu):
    assert tranche("mot " * mots) == attendu
    assert tranche("mot " * mots + "?") == attendu  # le « ? » isolé n'est pas un mot


def test_mesurer_dit_si_la_regle_a_decide():
    assert mesurer("Tu viens\u00a0?", "question")["regle"] is True
    assert mesurer("Tu viens (?)", "info")["regle"] is False


# --- La lecture des logs ---


def test_logs_exportes_les_autres_lignes_sont_ignorees(tmp_path):
    logs = tmp_path / "export.log"
    logs.write_text(
        "\n".join(
            [
                "INFO:     Application startup complete.",
                ligne("question", "1-3", True),
                "2026-12-28T10:00:00Z stdout F " + ligne(),
                '{"autre": "json"}',
                "",
            ]
        ),
        encoding="utf-8",
    )
    mesures, ignorees = lire_logs(logs)
    assert ignorees == 2
    assert repartitions(mesures) == {
        "etiquette": {"question": 1, "consigne": 0, "info": 1, "hors_categorie": 0},
        "longueur": {"1-3": 1, "4-8": 1, "9-15": 0, "plus de 15": 0},
        "regle": {"oui": 1, "non": 1},
    }


@pytest.mark.parametrize(
    "mauvaise",
    [
        ligne(etiquette="salutation"),
        ligne(longueur="42"),
        ligne(regle="oui"),
        ligne(etiquette=["info"]),
        "} {",
        "{pas du json}",
    ],
)
def test_ligne_invalide_ignoree(mauvaise):
    assert extraire(mauvaise) is None


# --- Les deux commandes, de bout en bout ---


@pytest.fixture
def reference(tmp_path):
    phrases = tmp_path / "phrases.csv"
    phrases.write_text(
        "id,source,texte\n1,x,Zorglub dort.\n2,x,Ferme la porte. Tu viens ?\n", encoding="utf-8"
    )
    exporter(FauxModele(), tmp_path / "modele")
    sortie = tmp_path / "resultats" / "reference.json"
    main(
        ["reference", "--modele", str(tmp_path / "modele")]
        + ["--phrases", str(phrases), "--sortie", str(sortie)]
    )
    return sortie


def test_reference_par_carte_et_sans_texte(reference, capsys):
    contenu = json.loads(reference.read_text(encoding="utf-8"))
    assert contenu["n"] == 3  # la 2e phrase donne deux cartes, comme dans l'API
    assert len(contenu["empreinte_modele"]) == 12
    assert contenu["repartitions"]["etiquette"] == {
        "question": 1,
        "consigne": 1,
        "info": 1,
        "hors_categorie": 0,
    }
    tout = reference.read_text(encoding="utf-8") + capsys.readouterr().out
    assert "Zorglub" not in tout
    assert "porte" not in tout


def test_calculer_affiche_le_psi_par_variable(reference, tmp_path, capsys):
    identiques = [
        ligne("info", "1-3"),
        ligne("consigne", "1-3"),
        ligne("question", "1-3", True),
    ]
    logs = tmp_path / "prod.log"
    logs.write_text("\n".join(identiques * 40), encoding="utf-8")
    capsys.readouterr()
    main(["calculer", "--logs", str(logs), "--reference", str(reference)])
    sortie = capsys.readouterr().out
    assert sortie.count("PSI 0,000  stable") == 3
    assert "peu fiable" in sortie  # la référence n'a que 3 cartes

    logs.write_text("\n".join([ligne("hors_categorie", "plus de 15")] * 40), encoding="utf-8")
    main(["calculer", "--logs", str(logs), "--reference", str(reference)])
    assert capsys.readouterr().out.count("dérive") == 3


def test_calculer_refuse_un_fichier_sans_mesure(reference, tmp_path):
    logs = tmp_path / "vide.log"
    logs.write_text("INFO: rien\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="Aucune mesure"):
        main(["calculer", "--logs", str(logs), "--reference", str(reference)])


def test_reference_refuse_un_jeu_scelle(tmp_path):
    with pytest.raises(SystemExit, match="scellé"):
        main(["reference", "--regle-seule", "--phrases", str(tmp_path / "scelle_x.csv")])
