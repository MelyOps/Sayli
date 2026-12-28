"""Flow Prefect d'entraînement : mini-jeu inventé, tout dans tmp_path, aucun réseau externe."""

import csv
import importlib
import json
import logging
from dataclasses import replace

import pytest

pytest.importorskip("prefect")  # dépendance de développement : installée en CI
pl = importlib.import_module("sayli.pipeline")
harness = importlib.import_module("prefect.testing.utilities").prefect_test_harness

from sayli.modele.export import charger, exporter  # noqa: E402

# Phrases inventées : aucun extrait de corpus.
OBJETS = ["le vélo", "la lampe", "le panier", "la clé", "le livre", "la chaise", "le ballon",
          "la tasse", "le carton", "la valise"]  # fmt: skip
PHRASES = {
    "question": [f"vous voyez {o} ?" for o in OBJETS],
    "info": [f"{o} est dans l'entrée." for o in OBJETS],
    "hors_categorie": [f"merci pour {o}, au revoir." for o in OBJETS],
    "consigne": [f"range {o} tout de suite." for o in OBJETS],
}
ACTES = {"question": "ask", "info": "inform", "hors_categorie": "ack"}


def ecrire(chemin, colonnes, lignes):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows([colonnes, *lignes])
    return chemin


def petit_modele():
    return pl.entrainer.creer_pipeline().fit(["le bus passe", "tu viens"], ["info", "question"])


@pytest.fixture(scope="module", autouse=True)
def base_prefect_temporaire():
    with harness():
        yield


@pytest.fixture
def chemins(tmp_path):
    dev = [(f"id_secret_{e}_{i}", t, e) for e, ts in PHRASES.items() for i, t in enumerate(ts)]
    ecrire(
        tmp_path / "miam" / "train.csv",
        ["Utterance", "Dialogue_Act"],
        [(t, acte) for e, acte in ACTES.items() for t in PHRASES[e]],
    )
    exporter(petit_modele(), tmp_path / "models" / "champion")
    return pl.Chemins(
        miam=tmp_path / "miam",
        consignes=ecrire(
            tmp_path / "consignes.csv", ["texte"], [(t,) for t in PHRASES["consigne"]]
        ),
        dailydialog=ecrire(
            tmp_path / "dd.csv", ["texte", "etiquette"], [("tu as faim ?", "question")]
        ),
        consensus=ecrire(tmp_path / "c.csv", ["id", "etiquette"], [(i, e) for i, _, e in dev]),
        phrases=ecrire(
            tmp_path / "p.csv", ["id", "source", "texte"], [(i, "x", t) for i, t, _ in dev]
        ),
        champion=tmp_path / "models" / "champion",
        modeles=tmp_path / "models",
        resultats=tmp_path / "resultats",
        gagnant=tmp_path / "models" / "gagnant",
        artefacts=tmp_path / "mlruns",
        suivi=f"sqlite:///{tmp_path / 'mlflow.db'}",
    )


@pytest.fixture
def journal():
    """Tous les messages des logs de Prefect, erreurs et traces comprises."""
    lignes = []

    class Memoire(logging.Handler):
        def emit(self, record):
            lignes.append(self.format(record))

    memoire = Memoire()
    loggers = [logging.getLogger(f"prefect.{nom}") for nom in ("flow_runs", "task_runs")]
    for logger in loggers:
        logger.addHandler(memoire)
    yield lignes
    for logger in loggers:
        logger.removeHandler(memoire)


@pytest.fixture
def appels(monkeypatch):
    """Note l'ordre des appels aux vrais scripts, sans changer ce qu'ils font."""
    noms = []

    def espionner(module, nom_fonction, nom):
        vraie = getattr(module, nom_fonction)

        def espion(*args):
            noms.append(nom(*args))
            return vraie(*args)

        monkeypatch.setattr(module, nom_fonction, espion)

    espionner(pl, "compter_lignes", lambda _: "verifier")
    espionner(pl.entrainer, "main", lambda argv: argv[1])
    espionner(pl.gate_candidats, "main", lambda _: "gate")
    espionner(pl, "sha256", lambda _: "exporter")
    return noms


@pytest.fixture
def entrainement_rapide(monkeypatch):
    """Remplace l'entraînement par l'export d'un modèle minuscule."""

    def faux_main(argv):
        options = dict(zip(argv[::2], argv[1::2], strict=True))
        exporter(petit_modele(), pl.Path(options["--export"]) / options["--jeu"])
        return {"n_train": 2, "n_validation": 0, "validation": {"macro_f1": 0.0}}

    monkeypatch.setattr(pl.entrainer, "main", faux_main)


def options(chemins):
    return [x for nom, v in vars(chemins).items() for x in (f"--{nom}", str(v))]


def test_de_bout_en_bout_dans_l_ordre(chemins, appels, journal, capsys):
    r = pl.main(options(chemins))

    assert list(dict.fromkeys(appels)) == [
        "verifier", "challenger", "challenger_b", "gate", "exporter"
    ]  # fmt: skip
    assert appels == sorted(appels, key=list(dict.fromkeys(appels)).index)  # rien d'entremêlé

    (fichier,) = chemins.resultats.glob("gate_*.json")
    gate = json.loads(fichier.read_text(encoding="utf-8"))
    assert r == {"retenu": gate["retenu"], "sha256": gate["sha256_modeles"][gate["retenu"]]}
    assert pl.sha256(chemins.gagnant / "modele.joblib") == r["sha256"]
    assert len(charger(chemins.gagnant).predict(["range la boîte."])) == 1

    logs = "\n".join(journal)
    assert "consignes : 10 lignes" in logs and "exporté" in logs
    capture = capsys.readouterr()
    for sortie in (logs, capture.out, capture.err):
        assert "id_secret" not in sortie
        assert not any(t in sortie for textes in PHRASES.values() for t in textes)


def test_aucun_candidat_ne_passe_rien_n_est_exporte(chemins, entrainement_rapide, appels):
    # Un DEV que la règle « ? » classe déjà sans faute : aucun gain possible.
    lignes = [(f"q{i}", "question", t) for i, t in enumerate(PHRASES["question"])]
    lignes += [(f"i{i}", "info", t) for i, t in enumerate(PHRASES["info"])]
    ecrire(chemins.consensus, ["id", "etiquette"], [(i, e) for i, e, _ in lignes])
    ecrire(chemins.phrases, ["id", "source", "texte"], [(i, "x", t) for i, _, t in lignes])
    with pytest.raises(pl.ErreurPipeline, match="aucun candidat"):
        pl.entrainement(chemins)
    assert "gate" in appels and "exporter" not in appels
    assert not chemins.gagnant.exists()


def test_gate_en_erreur_rien_n_est_exporte(chemins, entrainement_rapide, appels, journal):
    with chemins.consensus.open("a", encoding="utf-8") as f:
        f.write("id_secret_en_trop,info\n")
    with pytest.raises(pl.ErreurPipeline, match="1 id ne sont que"):
        pl.entrainement(chemins)
    assert appels[-1] == "gate"
    assert not chemins.gagnant.exists()
    assert "id_secret" not in "\n".join(journal)


def test_gate_deja_lancee_les_modeles_ne_bougent_pas(chemins, appels):
    chemins.resultats.mkdir()
    (chemins.resultats / "gate_2026-01-01.json").write_text("{}", encoding="utf-8")
    with pytest.raises(pl.ErreurPipeline, match="qu'une fois"):
        pl.entrainement(chemins)
    assert appels == []


@pytest.fixture
def defauts(tmp_path, monkeypatch):
    """Dossiers par défaut fictifs : même si le refus casse, le vrai models/ ne risque rien."""
    racine = tmp_path / "defaut"
    for nom, dossier in {
        "modeles": racine / "models",
        "gagnant": racine / "models" / "gagnant",
        "resultats": racine / "resultats",
    }.items():
        monkeypatch.setattr(pl.Chemins, nom, dossier)
    return racine


@pytest.mark.parametrize(
    ("oubli", "risque"), [("modeles", "le modèle jugé"), ("gagnant", "le modèle gagnant")]
)
def test_rejeu_avec_un_oubli_refuse(chemins, defauts, appels, oubli, risque):
    incomplet = replace(chemins, **{oubli: getattr(pl.Chemins, oubli)})
    with pytest.raises(SystemExit, match=f"changer --{oubli} : sinon on écraserait {risque}"):
        pl.main(options(incomplet))
    assert appels == []
    assert not defauts.exists()


def test_rejeu_complet_ou_dossiers_par_defaut_acceptes(chemins, defauts):
    pl.refuser_rejeu_incomplet(chemins)
    pl.refuser_rejeu_incomplet(
        replace(chemins, **{n: getattr(pl.Chemins, n) for n in ("modeles", "gagnant", "resultats")})
    )


@pytest.mark.parametrize("champ", ["miam", "consignes", "dailydialog", "consensus", "phrases"])
def test_chemin_interdit_refuse_avant_toute_tache(chemins, appels, champ, tmp_path):
    mauvais = replace(chemins, **{champ: tmp_path / "scelle" / "jeu.csv"})
    with pytest.raises(SystemExit, match="scellé"):
        pl.main(options(mauvais))
    assert appels == []


def test_lien_vers_un_jeu_interdit_refuse(chemins, appels, tmp_path):
    cible = ecrire(tmp_path / "scelle" / "jeu.csv", ["Utterance"], [("bonjour.",)])
    (chemins.miam / "innocent.csv").symlink_to(cible)
    with pytest.raises(pl.ErreurPipeline, match="scellé"):
        pl.entrainement(chemins)
    assert appels == []


def test_fichier_vide_refuse(chemins, appels):
    ecrire(chemins.consignes, ["texte"], [])
    with pytest.raises(pl.ErreurPipeline, match="aucune ligne dans : consignes"):
        pl.entrainement(chemins)
    assert set(appels) == {"verifier"}


def test_une_erreur_de_lecture_ne_montre_pas_le_texte(chemins, journal):
    chemins.consignes.write_bytes("texte\nphrase inventée très secrète\n".encode("latin-1"))
    with pytest.raises(pl.ErreurPipeline, match=r"UnicodeDecodeError \(.+:\d+\)"):
        pl.entrainement(chemins)
    logs = "\n".join(journal)
    assert "UnicodeDecodeError" in logs
    assert "phrase invent" not in logs


def test_modele_change_apres_la_gate_refuse(chemins):
    exporter({"modele": "autre"}, chemins.modeles / "challenger")
    with pytest.raises(pl.ErreurPipeline, match="a changé"):
        pl.exporter_gagnant.fn("A", "0" * 64, chemins)
    assert not chemins.gagnant.exists()
