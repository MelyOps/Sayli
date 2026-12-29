"""Les phrases inventées de exemples/ et la commande `make demo`.

Ces fichiers ne servent qu'à la démo : leurs scores ne disent rien de la qualité de Sayli.
"""

import csv
import shutil
import subprocess
from dataclasses import fields
from pathlib import Path

import pytest

from sayli.evaluation.kappa import ETIQUETTES

RACINE = Path(__file__).resolve().parent.parent
EXEMPLES = RACINE / "exemples"

COLONNES = {
    "miam/exemple.csv": ["Utterance", "Dialogue_Act"],
    "consignes.csv": ["texte"],
    "dailydialog.csv": ["texte", "etiquette"],
    "dev_etiquettes.csv": ["id", "etiquette"],
    "dev_phrases.csv": ["id", "source", "texte"],
}
COLONNE_TEXTE = {
    "miam/exemple.csv": "Utterance",
    "consignes.csv": "texte",
    "dailydialog.csv": "texte",
    "dev_phrases.csv": "texte",
}
INTERDITS = ("data/", "models/", "docs/", "mlflow.db", "mlruns")


def lire(nom: str) -> tuple[list[str], list[dict[str, str]]]:
    with (EXEMPLES / nom).open(encoding="utf-8", newline="") as f:
        lecteur = csv.DictReader(f)
        return list(lecteur.fieldnames or []), list(lecteur)


def cle(texte: str) -> str:
    return " ".join(texte.lower().split())


def textes(nom: str) -> list[str]:
    return [ligne[COLONNE_TEXTE[nom]] for ligne in lire(nom)[1]]


@pytest.mark.parametrize("nom", COLONNES)
def test_bonnes_colonnes(nom):
    colonnes, lignes = lire(nom)
    assert colonnes == COLONNES[nom]
    assert lignes, f"{nom} est vide"
    for ligne in lignes:
        assert all((ligne[c] or "").strip() for c in colonnes), f"{nom} : case vide"


def test_actes_miam_connus():
    actes = {ligne["Dialogue_Act"] for ligne in lire("miam/exemple.csv")[1]}
    assert actes == {"ask", "inform", "greet"}


def test_etiquettes_connues():
    assert {ligne["etiquette"] for ligne in lire("dailydialog.csv")[1]} <= set(ETIQUETTES)


def test_dev_a_les_quatre_etiquettes_et_les_memes_id():
    etiquettes = lire("dev_etiquettes.csv")[1]
    assert {ligne["etiquette"] for ligne in etiquettes} == set(ETIQUETTES)
    ids_etiquettes = [ligne["id"] for ligne in etiquettes]
    ids_phrases = [ligne["id"] for ligne in lire("dev_phrases.csv")[1]]
    assert len(ids_etiquettes) == len(set(ids_etiquettes))
    assert sorted(ids_etiquettes) == sorted(ids_phrases)


def test_aucun_doublon():
    tous = [cle(t) for nom in COLONNE_TEXTE for t in textes(nom)]
    doublons = {t for t in tous if tous.count(t) > 1}
    assert not doublons, f"{len(doublons)} phrases en double"


def test_aucune_phrase_commune_entre_entrainement_et_dev():
    fichiers = ("miam/exemple.csv", "consignes.csv", "dailydialog.csv")
    entrainement = {cle(t) for nom in fichiers for t in textes(nom)}
    dev = {cle(t) for t in textes("dev_phrases.csv")}
    assert not entrainement & dev


def test_environ_150_phrases():
    assert 120 <= sum(len(textes(nom)) for nom in COLONNE_TEXTE) <= 180


def test_readme_previent_que_les_scores_ne_disent_rien():
    texte = (EXEMPLES / "README.md").read_text(encoding="utf-8")
    assert "démo" in texte
    assert "IA" in texte
    assert "RIEN" in texte


def test_demo_sortie_ignore_par_git():
    lignes = (RACINE / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "demo_sortie/" in lignes


# --- make demo ---


def make_n(*arguments: str) -> str:
    """Les commandes de `make demo`, affichées sans être lancées (make -n)."""
    make = shutil.which("make")
    if make is None:
        pytest.skip("make absent")
    sortie = subprocess.run(  # noqa: S603 (arguments fixes, écrits dans ce test)
        [make, "-n", "demo", *arguments], cwd=RACINE, capture_output=True, text=True, check=True
    )
    return sortie.stdout


@pytest.fixture(scope="module")
def commandes_demo() -> str:
    return make_n()


def morceaux(commandes: str) -> list[str]:
    return commandes.replace("\\\n", " ").replace('"', " ").split()


def test_demo_n_ecrit_ni_ne_lit_hors_de_exemples_et_demo_sortie(commandes_demo):
    for mot in morceaux(commandes_demo):
        if mot.startswith(("demo_sortie/", "sqlite:///demo_sortie/")):
            continue
        assert not any(interdit in mot for interdit in INTERDITS), mot


def test_demo_ne_vide_que_demo_sortie(commandes_demo):
    suppressions = [ligne for ligne in commandes_demo.splitlines() if "rm " in ligne]
    assert suppressions == ["rm -rf -- demo_sortie"]


def test_demo_ne_vide_que_demo_sortie_meme_avec_une_autre_valeur():
    sortie = make_n("DEMO=data", "EXEMPLES=data")
    assert "rm -rf -- demo_sortie" in sortie
    assert "data" not in morceaux(sortie)


def _options_de(commandes: str, module: str) -> set[str]:
    ligne = next(c for c in commandes.replace("\\\n", " ").splitlines() if f"-m {module} " in c)
    return {mot for mot in ligne.split() if mot.startswith("--")}


def test_entraineur_sans_chemin_par_defaut(commandes_demo):
    attendues = {"--miam", "--consignes", "--dailydialog", "--phrases", "--suivi"}
    attendues |= {"--artefacts", "--export"}
    assert attendues <= _options_de(commandes_demo, "sayli.modele.entrainer")


def test_pipeline_sans_chemin_par_defaut(commandes_demo):
    pytest.importorskip("prefect")
    from sayli.pipeline import Chemins

    attendues = {f"--{champ.name}" for champ in fields(Chemins)}
    assert attendues == _options_de(commandes_demo, "sayli.pipeline")


def test_demo_finit_par_le_message_d_avertissement():
    texte = (RACINE / "Makefile").read_text(encoding="utf-8")
    assert (
        "Démo réussie. Modèle « démo », phrases inventées : ces scores ne sont pas ceux de Sayli."
    ) in texte
