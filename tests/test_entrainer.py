"""Tests de l'entraînement : mini-jeu inventé, MLflow dans tmp_path, aucun réseau."""

import csv

import pytest

from sayli.modele import entrainer as en
from sayli.modele.export import charger

# Phrases inventées : aucun extrait de corpus.
QUESTIONS = [f"tu viens à la piscine {j} ?" for j in ("lundi", "mardi", "jeudi", "samedi")] + [
    "on mange où ce soir ?",
    "il est quelle heure ?",
    "tu as vu mes clés ?",
    "vous prenez le bus ?",
]
INFOS = [f"le marché ouvre à {h} heures." for h in (7, 8, 9, 10)] + [
    "le train a du retard.",
    "il pleut depuis ce matin.",
    "la boulangerie est fermée.",
    "mon frère arrive demain.",
]
REACTIONS = [
    "oui.",
    "non.",
    "d'accord.",
    "bonjour.",
    "au revoir.",
    "merci beaucoup.",
    "ah bon.",
    "ok.",
]
CONSIGNES = [f"range ta chambre avant {h} heures." for h in (5, 6, 7, 8)] + [
    "ferme la fenêtre.",
    "prends ton manteau.",
    "attends-moi devant la gare.",
    "éteins la lumière.",
]


def ecrire(chemin, colonnes, lignes):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.writer(f)
        ecrivain.writerow(colonnes)
        ecrivain.writerows(lignes)
    return chemin


@pytest.fixture
def jeux(tmp_path):
    miam = tmp_path / "miam"
    lignes = (
        [("A", t, "ask", "d1", "f1") for t in QUESTIONS]
        + [("B", t, "inform", "d1", "f1") for t in INFOS]
        + [("A", t, "ack", "d2", "f1") for t in REACTIONS]
        + [("B", "il faut trouver le moule.", "find_mold", "d2", "f1")]  # acte écarté
    )
    ecrire(
        miam / "train.csv",
        ["Speaker", "Utterance", "Dialogue_Act", "Dialogue_ID", "File_ID"],
        lignes,
    )
    consignes = ecrire(tmp_path / "consignes.csv", ["texte"], [(t,) for t in CONSIGNES])
    dailydialog = ecrire(
        tmp_path / "dailydialog_fr.csv",
        ["id", "texte", "etiquette"],
        [("dd_1", "tu as faim ?", "question"), ("dd_2", "pose ton sac ici.", "consigne")],
    )
    phrases = ecrire(
        tmp_path / "a_annoter.csv",
        ["id", "source", "texte"],
        [
            ("p1", "x", "tu viens demain ?"),
            ("p2", "x", "ferme la porte."),
            ("p3", "x", "il fait froid."),
        ],
    )
    consensus = ecrire(
        tmp_path / "consensus.csv",
        ["id", "etiquette"],
        [("p1", "question"), ("p2", "consigne"), ("p3", "info")],
    )
    return {
        "miam": miam,
        "consignes": consignes,
        "dailydialog": dailydialog,
        "phrases": phrases,
        "consensus": consensus,
        "racine": tmp_path,
    }


@pytest.fixture(autouse=True)
def sans_telemetrie(monkeypatch):
    monkeypatch.setenv("MLFLOW_DISABLE_TELEMETRY", "true")
    monkeypatch.setenv("DO_NOT_TRACK", "true")


def test_correspondance_miam(jeux):
    exemples = en.lire_miam(jeux["miam"])
    etiquettes = {e for _, e in exemples}
    assert etiquettes == {"question", "info", "hors_categorie"}
    assert all(t != "il faut trouver le moule." for t, _ in exemples)


def test_consignes_sans_colonne_etiquette(jeux):
    exemples = en.lire_etiquetes(jeux["consignes"], par_defaut="consigne")
    assert {e for _, e in exemples} == {"consigne"}


def test_etiquette_inconnue_refusee(tmp_path):
    chemin = ecrire(tmp_path / "x.csv", ["texte", "etiquette"], [("bonjour.", "salutation")])
    with pytest.raises(ValueError):
        en.lire_etiquetes(chemin)


def test_dedoublonner():
    exemples = [
        ("Oui.", "hors_categorie"),
        ("oui.", "info"),
        ("Viens.", "consigne"),
        ("viens.", "consigne"),
    ]
    assert en.dedoublonner(exemples) == [("Viens.", "consigne")]


def test_challenger_ajoute_dailydialog(jeux):
    _, champion = en.assembler("champion", jeux["miam"], jeux["consignes"], jeux["dailydialog"])
    _, challenger = en.assembler("challenger", jeux["miam"], jeux["consignes"], jeux["dailydialog"])
    assert "dailydialog" not in champion
    assert challenger["dailydialog"] == 2
    memes = en.assembler("challenger", jeux["miam"], jeux["consignes"], jeux["dailydialog"])
    candidat_b = en.assembler("challenger_b", jeux["miam"], jeux["consignes"], jeux["dailydialog"])
    assert candidat_b == memes  # les copies ne sont ajoutées qu'après le découpage


def test_le_pipeline_apprend_les_4_etiquettes(jeux):
    exemples, _ = en.assembler("champion", jeux["miam"], jeux["consignes"], jeux["dailydialog"])
    resultat = en.entrainer(exemples)
    assert set(resultat["modele"].classes_) == {"question", "consigne", "info", "hors_categorie"}
    predits = resultat["modele"].predict(["tu viens à la piscine mardi ?", "ferme la fenêtre."])
    assert list(predits) == ["question", "consigne"]
    assert resultat["n_train"] + resultat["n_validation"] == len(exemples)


def test_le_jeu_scelle_est_refuse(tmp_path):
    scelle = tmp_path / "scelle"
    with pytest.raises(SystemExit):
        en.verifier_pas_scelle(tmp_path / "a.csv", scelle / "jeu.csv", scelle=scelle)
    en.verifier_pas_scelle(tmp_path / "a.csv", None, scelle=scelle)


def test_main_enregistre_une_run_et_exporte(jeux, capsys):
    racine = jeux["racine"]
    suivi = f"sqlite:///{racine / 'mlflow.db'}"
    arguments = [
        "--miam", str(jeux["miam"]),
        "--consignes", str(jeux["consignes"]),
        "--dailydialog", str(jeux["dailydialog"]),
        "--phrases", str(jeux["phrases"]),
        "--test-oral", str(jeux["consensus"]),
        "--suivi", suivi,
        "--artefacts", str(racine / "mlruns"),
        "--export", str(racine / "models"),
    ]  # fmt: skip
    premier = en.main(["--jeu", "champion", *arguments])
    second = en.main(["--jeu", "challenger", *arguments])
    troisieme = en.main(["--jeu", "challenger_b", *arguments])

    from mlflow import MlflowClient

    client = MlflowClient(tracking_uri=suivi)
    run = client.get_run(premier["run_id"])
    assert {"macro_f1", "rappel_question", "test_oral_macro_f1"} <= set(run.data.metrics)
    assert run.data.params["jeu"] == "champion"
    assert str(client.get_model_version_by_alias(en.NOM_MODELE, en.ALIAS).version) == "1"
    assert second["version"] == "2"
    assert premier["test_oral"]["n"] == 3

    # Candidat B : la run dit ce qui a été fait, avec ses paramètres.
    run_b = client.get_run(troisieme["run_id"])
    assert run_b.data.tags["augmentation"] == "augmentation contrefactuelle"
    assert run_b.data.params["contrefactuel_part_sans_point_visee"] == "0.3"
    assert run_b.data.params["contrefactuel_graine"] == "2026"
    copies = troisieme["contrefactuel"]
    assert run_b.data.params["contrefactuel_n_copies"] == str(copies["copies"])
    assert "augmentation" not in client.get_run(second["run_id"]).data.tags
    assert (racine / "models" / "challenger_b").is_dir()

    modele = charger(racine / "models" / "champion")
    assert len(modele.predict(["tu viens demain ?"])) == 1

    sortie = capsys.readouterr().out
    assert "Copies contrefactuelles :" in sortie
    assert "tu prends le bus" not in sortie
    for phrase in QUESTIONS + INFOS + CONSIGNES + ["tu viens demain ?", "ferme la porte."]:
        assert phrase not in sortie
