"""Gate champion / challenger, avec des faux modèles et des phrases inventées."""

import hashlib
import json

import pytest

from sayli.evaluation.gate import decider, main, metriques
from sayli.modele.export import exporter

PHRASES = {
    "p1": ("Tu as fermé la porte ?", "question"),
    "p2": ("On part à quelle heure ?", "question"),
    "p3": ("Range tes chaussures.", "consigne"),
    "p4": ("Pense à acheter du pain.", "consigne"),
    "p5": ("Le magasin ferme à midi.", "info"),
    "p6": ("Il pleut depuis ce matin.", "info"),
}


class FauxModele:
    """Prédit d'après une table texte -> étiquette, « info » par défaut."""

    def __init__(self, table):
        self.table = table

    def predict(self, textes):
        return [self.table.get(t, "info") for t in textes]


def table(*ids_justes):
    return {PHRASES[i][0]: PHRASES[i][1] for i in ids_justes}


def m(macro_f1, rappel_question):
    return {"macro_f1": macro_f1, "rappel_question": rappel_question, "exactitude": 0.0}


def test_metriques():
    r = metriques(
        ["question", "question", "info", "consigne"], ["question", "info", "info", "consigne"]
    )
    assert r["rappel_question"] == pytest.approx(0.5)
    assert r["exactitude"] == pytest.approx(0.75)
    assert r["macro_f1"] == pytest.approx((2 / 3 + 2 / 3 + 1) / 3)


def test_metriques_etiquette_inconnue():
    with pytest.raises(ValueError, match="inconnues"):
        metriques(["question"], ["reponse"])


def test_promotion():
    d = decider(m(0.60, 0.80), m(0.70, 0.80))
    assert d["promu"] is True
    assert len(d["raisons"]) == 2


def test_promotion_pile_a_la_marge():
    assert decider(m(0.10, 0.5), m(0.15, 0.5))["promu"] is True


def test_refus_marge_insuffisante():
    d = decider(m(0.60, 0.80), m(0.64, 0.90))
    assert d["promu"] is False
    assert "gain insuffisant" in d["raisons"][0]


def test_refus_si_rappel_des_questions_baisse():
    d = decider(m(0.50, 1.0), m(0.90, 0.5))
    assert d["promu"] is False
    assert "en baisse" in d["raisons"][1]


def ecrire_dev(dossier):
    consensus = dossier / "consensus.csv"
    phrases = dossier / "a_annoter.csv"
    consensus.write_text(
        "id,etiquette\n" + "".join(f"{i},{e}\n" for i, (_, e) in PHRASES.items()), encoding="utf-8"
    )
    phrases.write_text(
        "id,source,texte\n" + "".join(f"{i},invente,{t}\n" for i, (t, _) in PHRASES.items()),
        encoding="utf-8",
    )
    return consensus, phrases


def test_cli_sur_le_dev(tmp_path, capsys):
    consensus, phrases = ecrire_dev(tmp_path)
    exporter(FauxModele(table("p1")), tmp_path / "champion")
    exporter(FauxModele(table("p1", "p2", "p3", "p4")), tmp_path / "challenger")
    sortie = tmp_path / "gate.json"
    r = main([
        "--champion", str(tmp_path / "champion"),
        "--challenger", str(tmp_path / "challenger"),
        "--consensus", str(consensus),
        "--phrases", str(phrases),
        "--sortie", str(sortie),
    ])  # fmt: skip
    assert r["jeu"] == "dev" and r["n"] == 6 and r["promu"] is True
    assert json.loads(sortie.read_text(encoding="utf-8"))["promu"] is True
    affiche = capsys.readouterr().out
    assert not any(texte in affiche for texte, _ in PHRASES.values())


def test_cli_id_du_consensus_absent(tmp_path):
    consensus, phrases = ecrire_dev(tmp_path)
    with consensus.open("a", encoding="utf-8") as f:
        f.write("p9,info\n")
    exporter(FauxModele({}), tmp_path / "a")
    with pytest.raises(ValueError, match="1 id du consensus absents"):
        main([
            "--champion", str(tmp_path / "a"), "--challenger", str(tmp_path / "a"),
            "--consensus", str(consensus), "--phrases", str(phrases),
            "--sortie", str(tmp_path / "gate.json"),
        ])  # fmt: skip


SOURCES = {"p1": "vecue", "p2": "ia_redigee", "p3": "vecue",
           "p4": "ia_redigee", "p5": "vecue", "p6": "vecue"}  # fmt: skip


def ecrire_scelle(chemin, avec_source):
    if avec_source:
        lignes = "".join(f"{t},{e},{SOURCES[i]}\n" for i, (t, e) in PHRASES.items())
        chemin.write_text("texte,attendu,source\n" + lignes, encoding="utf-8")
    else:
        lignes = "".join(f"{t},{e}\n" for t, e in PHRASES.values())
        chemin.write_text("texte,attendu\n" + lignes, encoding="utf-8")
    return chemin


def args_final(tmp_path, modele, jeu):
    return [
        "--final", "--modele", str(modele), "--jeu", str(jeu),
        "--scelle-ouvert", str(tmp_path / "data" / "scelle_ouvert.json"),
        "--resumes", str(tmp_path / "docs" / "resultats"),
    ]  # fmt: skip


def test_final_evalue_le_dossier_donne_par_modele(tmp_path):
    jeu = ecrire_scelle(tmp_path / "scelle.csv", avec_source=False)
    exporter(FauxModele({}), tmp_path / "perdant")
    sha = exporter(FauxModele(table(*PHRASES)), tmp_path / "gagnant")
    r = main(args_final(tmp_path, tmp_path / "gagnant", jeu))
    assert r["sha256_modele"] == sha
    assert r["total"]["exactitude"] == pytest.approx(1.0)


def test_final_sans_source_donne_seulement_le_total(tmp_path, capsys):
    jeu = ecrire_scelle(tmp_path / "scelle.csv", avec_source=False)
    exporter(FauxModele(table("p1")), tmp_path / "m")
    r = main(args_final(tmp_path, tmp_path / "m", jeu))
    assert r["total"]["n"] == 6
    assert "par_source" not in r
    affiche = capsys.readouterr().out
    assert "total (n = 6)" in affiche
    assert not any(texte in affiche for texte, _ in PHRASES.values())


def test_final_avec_source_donne_total_et_par_source(tmp_path, capsys):
    jeu = ecrire_scelle(tmp_path / "scelle.csv", avec_source=True)
    exporter(FauxModele(table("p1", "p2")), tmp_path / "m")
    r = main(args_final(tmp_path, tmp_path / "m", jeu))
    assert r["total"]["n"] == 6
    assert r["par_source"]["vecue"]["n"] == 4
    assert r["par_source"]["ia_redigee"]["n"] == 2
    assert r["par_source"]["ia_redigee"]["rappel_question"] == pytest.approx(1.0)
    affiche = capsys.readouterr().out
    assert "vecue (n = 4)" in affiche and "ia_redigee (n = 2)" in affiche


def test_final_hybride_applique_la_regle_d_abord(tmp_path, capsys):
    jeu = ecrire_scelle(tmp_path / "invente.csv", avec_source=True)
    exporter(FauxModele(table("p3", "p4")), tmp_path / "m")  # ne connaît aucune question
    r = main([*args_final(tmp_path, tmp_path / "m", jeu), "--hybride"])
    assert r["hybride"] is True
    assert r["total"]["rappel_question"] == pytest.approx(1.0)
    assert r["total"]["exactitude"] == pytest.approx(1.0)
    assert "hybride" in capsys.readouterr().out


def test_final_hybride_donne_aussi_le_score_du_type_affiche(tmp_path, capsys):
    jeu = tmp_path / "invente.csv"
    jeu.write_text(
        "texte,attendu,source\n"
        "Le bus est parti.,info,vecue\nPose le sac ici.,consigne,vecue\nTu dors ?,question,vecue\n",
        encoding="utf-8",
    )
    faux = {"Le bus est parti.": "consigne", "Pose le sac ici.": "consigne"}
    exporter(FauxModele(faux), tmp_path / "m")
    r = main([*args_final(tmp_path, tmp_path / "m", jeu), "--hybride"])
    assert r["total"]["exactitude"] == pytest.approx(2 / 3)
    assert r["affichage"]["total"]["exactitude"] == pytest.approx(1.0)
    assert r["affichage"]["par_source"]["vecue"]["n"] == 3
    affiche = capsys.readouterr().out
    assert "type affiché, total (n = 3)" in affiche
    assert "bus" not in affiche


def test_final_sans_hybride_garde_le_modele_seul(tmp_path):
    jeu = ecrire_scelle(tmp_path / "invente.csv", avec_source=False)
    exporter(FauxModele(table("p3", "p4")), tmp_path / "m")
    r = main(args_final(tmp_path, tmp_path / "m", jeu))
    assert r["hybride"] is False
    assert "affichage" not in r
    assert r["total"]["rappel_question"] == pytest.approx(0.0)


def test_final_source_inconnue_refusee(tmp_path):
    jeu = tmp_path / "scelle.csv"
    jeu.write_text("texte,attendu,source\nTu viens ?,question,forum\n", encoding="utf-8")
    exporter(FauxModele({}), tmp_path / "m")
    with pytest.raises(ValueError, match="sources inconnues"):
        main(args_final(tmp_path, tmp_path / "m", jeu))


def test_final_marqueur_et_resume_docs(tmp_path):
    jeu = ecrire_scelle(tmp_path / "scelle.csv", avec_source=True)
    sha_modele = exporter(FauxModele(table("p1")), tmp_path / "m")
    r = main(args_final(tmp_path, tmp_path / "m", jeu))
    marqueur = json.loads((tmp_path / "data" / "scelle_ouvert.json").read_text(encoding="utf-8"))
    assert marqueur == r
    assert set(marqueur) >= {"date", "sha256_modele", "sha256_jeu", "total", "par_source"}
    assert marqueur["sha256_modele"] == sha_modele
    assert marqueur["sha256_jeu"] == hashlib.sha256(jeu.read_bytes()).hexdigest()
    resumes = list((tmp_path / "docs" / "resultats").iterdir())
    assert [f.name for f in resumes] == [f"scelle_{r['date'][:10]}_{r['sha256_jeu'][:12]}.json"]
    contenu = resumes[0].read_text(encoding="utf-8")
    assert json.loads(contenu) == r
    assert not any(texte in contenu for texte, _ in PHRASES.values())


def test_final_seconde_ouverture_refusee(tmp_path):
    jeu = ecrire_scelle(tmp_path / "scelle.csv", avec_source=False)
    exporter(FauxModele({}), tmp_path / "m")
    main(args_final(tmp_path, tmp_path / "m", jeu))
    with pytest.raises(SystemExit):
        main(args_final(tmp_path, tmp_path / "m", jeu))


class ModeleEnPanne:
    def predict(self, textes):
        raise RuntimeError("panne simulée")


def test_final_rien_affiche_ni_ecrit_si_le_calcul_echoue(tmp_path, capsys):
    jeu = ecrire_scelle(tmp_path / "scelle.csv", avec_source=True)
    exporter(ModeleEnPanne(), tmp_path / "m")
    with pytest.raises(RuntimeError, match="panne simulée"):
        main(args_final(tmp_path, tmp_path / "m", jeu))
    assert capsys.readouterr().out == ""
    assert not (tmp_path / "data").exists()
    assert not (tmp_path / "docs").exists()


@pytest.mark.parametrize(
    "args",
    [
        ["--final", "--jeu", "x.csv"],
        ["--final", "--modele", "m"],
        ["--final", "--modele", "m", "--jeu", "x.csv", "--challenger", "c"],
    ],
)
def test_final_arguments_refuses(tmp_path, args):
    with pytest.raises(SystemExit):
        main([*args, "--scelle-ouvert", str(tmp_path / "x.json")])
