"""Mesure de bout en bout (T53) : faux Whisper, faux modèle, phrases et fichiers inventés."""

import csv
import json
from datetime import UTC, datetime
from types import SimpleNamespace

import numpy as np
import pytest

from sayli.api.voix import FREQUENCE, AudioIllisible
from sayli.evaluation import bout_en_bout as be
from sayli.evaluation.gate_candidats import evaluer
from sayli.modele.export import exporter, sha256


class FauxModele:
    """« consigne » si la phrase commence par « Ferme », sinon « info »."""

    def predict(self, textes):
        return ["consigne" if t.startswith("Ferme") else "info" for t in textes]


class FauxWhisper:
    """Le contenu d'un faux audio est sa durée en secondes (b"30").

    Chaque échantillon vaut son temps en secondes : le faux Whisper sait ainsi où commence
    l'extrait reçu, et rend les segments prévus pour ce début. Les segments n'ont qu'un
    champ texte : le script ne doit pas compter sur les autres.
    """

    nom_modele = "faux-small"

    def __init__(self, segments_par_debut=None):
        self.segments_par_debut = segments_par_debut or {}
        self.extraits = []  # (début, fin) en secondes de chaque extrait reçu

    def decoder(self, audio):
        if audio.startswith(b"ILLISIBLE"):
            raise AudioIllisible("Audio illisible.")
        if audio.startswith(b"PLANTE"):
            raise ValueError("Ferme la porte du garage bleu")  # un message avec du texte
        return np.arange(round(float(audio) * FREQUENCE)) / FREQUENCE

    def transcrire(self, echantillons):
        debut = round(float(echantillons[0]), 3)
        self.extraits.append((debut, round(float(echantillons[-1]) + 1 / FREQUENCE, 3)))
        return [SimpleNamespace(texte=t) for t in self.segments_par_debut.get(debut, [])]


def ecrire_csv(chemin, colonnes, lignes):
    with chemin.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.writer(f)
        ecrivain.writerow(colonnes)
        ecrivain.writerows(lignes)


# Phrases inventées. Les id et les noms de fichier sont faits pour être cherchés dans la sortie.
DEV = [
    # id, étiquette, texte humain, fichier, début, fin, segments de Whisper
    (
        "idsecret01",
        "consigne",
        "Ferme la fenêtre du salon.",
        "enregsecretA",
        5.0,
        6.0,
        ["Ferme la fenêtre du salon."],
    ),
    (
        "idsecret02",
        "question",
        "Tu viens demain ?",
        "enregsecretA",
        10.0,
        11.0,
        ["Tu viens deux mains ?"],
    ),  # phrase abîmée, « ? » gardé
    (
        "idsecret03",
        "question",
        "On part quand ?",
        "enregsecretA",
        15.0,
        16.0,
        ["On part quand."],
    ),  # « ? » perdu
    (
        "idsecret04",
        "info",
        "Il pleut depuis ce matin.",
        "enregsecretA",
        20.0,
        21.0,
        [],
    ),  # rien entendu
    (
        "idsecret05",
        "consigne",
        "Ferme la porte, s'il te plaît.",
        "enregsecretB",
        3.0,
        5.0,
        ["Ferme la porte,", " s'il te plaît."],
    ),  # plusieurs segments
    (
        "idsecret06",
        "hors_categorie",
        "Bonjour à toutes et à tous.",
        "enregsecretB",
        0.1,
        1.0,
        ["Bonjour à toutes et à tous."],
    ),  # au bord du début du fichier
    (
        "idsecret07",
        "info",
        "Le bus passe à huit heures.",
        "enregsecretB",
        9.5,
        9.9,
        ["Le bus passe à huit heures."],
    ),  # au bord de la fin du fichier (10 s)
]
SANS_AUDIO = [
    ("idsecret08", "question", "Tu as vu mon carnet ?", None),  # DinG : pas dans mpf.csv
    ("idsecret09", "info", "La cantine est fermée.", "enregabsent"),  # fichier absent
]
SECRETS = (
    [d[0] for d in DEV]
    + [d[2] for d in DEV]
    + [s[0] for s in SANS_AUDIO]
    + [s[2] for s in SANS_AUDIO]
    + ["enregsecret", "enregabsent", "audiossecrets"]
)


def debut_extrait(debut):
    return round(max(0.0, debut - be.MARGE), 3)


@pytest.fixture
def dev(tmp_path):
    """Les fichiers du mode DEV, et les arguments qui vont avec."""
    toutes = [(d[0], d[1], d[2]) for d in DEV] + [(s[0], s[1], s[2]) for s in SANS_AUDIO]
    ecrire_csv(tmp_path / "consensus_dev.csv", ["id", "etiquette"], [(i, e) for i, e, _ in toutes])
    ecrire_csv(
        tmp_path / "a_annoter_dev.csv",
        ["id", "source", "texte"],
        [(i, "mpf", t) for i, _, t in toutes],
    )
    lieux = [(d[0], d[3], f"{d[4]:.3f}", f"{d[5]:.3f}") for d in DEV]
    lieux.append((SANS_AUDIO[1][0], SANS_AUDIO[1][3], "1.000", "2.000"))
    ecrire_csv(tmp_path / "mpf.csv", ["id", "fichier", "debut", "fin"], lieux)
    audios = tmp_path / "audiossecrets"
    (audios / "sous").mkdir(parents=True)
    (audios / "enregsecretA.wav").write_bytes(b"30")
    (audios / "sous" / "enregsecretB.ogg").write_bytes(b"10")
    (audios / "enregsecretA.TextGrid").write_bytes(b"pas un audio")
    exporter(FauxModele(), tmp_path / "modele")
    whisper = FauxWhisper({debut_extrait(d[4]): d[6] for d in DEV})
    argv = [
        "--audios", str(audios),
        "--modele", str(tmp_path / "modele"),
        "--consensus", str(tmp_path / "consensus_dev.csv"),
        "--phrases", str(tmp_path / "a_annoter_dev.csv"),
        "--mpf", str(tmp_path / "mpf.csv"),
        "--resultats", str(tmp_path / "resultats"),
    ]  # fmt: skip
    return SimpleNamespace(argv=argv, whisper=whisper, dossier=tmp_path)


def resultat_json(dossier):
    (fichier,) = (dossier / "resultats").glob("bout_en_bout*.json")
    return fichier.read_text(encoding="utf-8")


# --- Briques ---


def test_marge_fixe_de_deux_dixiemes():
    assert be.MARGE == 0.2


def test_bornes_ajoutent_la_marge():
    assert be.bornes(5.0, 6.0, 30 * FREQUENCE) == (4.8 * FREQUENCE, 6.2 * FREQUENCE)


def test_bornes_ne_depassent_pas_le_debut_ni_la_fin():
    assert be.bornes(0.1, 1.0, 10 * FREQUENCE) == (0, 1.2 * FREQUENCE)
    assert be.bornes(9.5, 9.9, 10 * FREQUENCE) == (9.3 * FREQUENCE, 10 * FREQUENCE)


def test_bornes_hors_du_fichier_donnent_un_extrait_vide():
    premier, dernier = be.bornes(50.0, 51.0, 10 * FREQUENCE)
    assert premier == dernier


def test_plusieurs_segments_reunis_en_un_texte():
    whisper = FauxWhisper({0.0: [" Ferme la porte,", "  ", "s'il te plaît. "]})
    assert be.texte_whisper(whisper, np.zeros(10)) == "Ferme la porte, s'il te plaît."


def test_rien_entendu_reste_et_compte_comme_une_erreur():
    predits = be.classer_whisper(["Ferme la porte.", "", "  "], FauxModele())
    assert predits == ["consigne", be.RIEN_ENTENDU, be.RIEN_ENTENDU]
    vrais = ["consigne", "info", "info"]
    assert be.scores(vrais, vrais)["macro_f1"] == pytest.approx(0.5)  # 2 classes sur 4
    assert be.scores(vrais, predits)["macro_f1"] == pytest.approx(0.25)  # « info » oubliée
    assert be.accord(["consigne", "info", "info"], predits) == pytest.approx(1 / 3)


def test_scores_comme_evaluer_de_la_gate():
    vrais = ["question", "consigne", "info", "hors_categorie"] * 3
    predits = ["question", "info", "info", "info"] * 3
    attendu = evaluer(vrais, predits)
    obtenu = be.scores(vrais, predits)
    assert obtenu["macro_f1"] == pytest.approx(attendu["macro_f1"])
    assert obtenu["rappel_question"] == pytest.approx(attendu["rappel_question"])


def test_rien_entendu_n_ajoute_pas_de_fausse_alarme():
    """Un oubli de la vraie classe seulement : la F1 des autres classes ne bouge pas."""
    vrais = ["question", "info"]
    assert be.scores(vrais, ["question", be.RIEN_ENTENDU])["rappel_question"] == 1.0
    assert be.scores(vrais, ["question", be.RIEN_ENTENDU])["macro_f1"] == pytest.approx(0.25)


# --- Mode DEV ---


def test_dev_de_bout_en_bout(dev, capsys):
    r = be.main(dev.argv, whisper=dev.whisper)
    assert r["mode"] == "dev"
    assert r["phrases_mesurees"] == 7
    assert r["sans_audio"] == {"hors_mpf": 1, "fichier_absent": 1, "hors_du_fichier": 0}
    assert r["audio_illisible"] == 0
    assert r["rien_entendu"] == 1
    assert r["marge_secondes"] == 0.2
    assert r["whisper"] == "faux-small"
    # Humain : tout juste sauf « Le bus… » et « Il pleut… », bien en info ; Whisper : 2 erreurs.
    assert r["texte_humain"]["rappel_question"] == 1.0
    assert r["texte_whisper"]["rappel_question"] == 0.5  # le « ? » perdu
    assert r["texte_whisper"]["macro_f1"] < r["texte_humain"]["macro_f1"]
    assert r["ecart_whisper_moins_humain"]["ecart"] < 0
    assert r["points_interrogation"] == {"questions_reference": 2, "rappel": 0.5, "precision": 1.0}
    assert r["meme_etiquette"] == pytest.approx(5 / 7)
    assert 0 < r["wer"] < 1
    assert be.LIMITE in capsys.readouterr().out


def test_dev_marge_au_bord_du_fichier(dev):
    be.main(dev.argv, whisper=dev.whisper)
    extraits = set(dev.whisper.extraits)
    assert (4.8, 6.2) in extraits  # marge des deux côtés
    assert (0.0, 1.2) in extraits  # coupé au début du fichier
    assert (9.3, 10.0) in extraits  # coupé à la fin du fichier


def test_dev_decode_chaque_fichier_une_fois(dev, monkeypatch):
    lus = []
    decoder = dev.whisper.decoder
    monkeypatch.setattr(dev.whisper, "decoder", lambda a: lus.append(a) or decoder(a))
    be.main(dev.argv, whisper=dev.whisper)
    assert sorted(lus) == [b"10", b"30"]


def test_dev_aucun_texte_id_ni_nom_de_fichier_dans_la_sortie(dev, capsys):
    be.main(dev.argv, whisper=dev.whisper)
    sortie = capsys.readouterr()
    textes = sortie.out + sortie.err + resultat_json(dev.dossier)
    for secret in SECRETS:
        assert secret not in textes, secret
    for mots in ("Ferme", "pleut", "demain", "Bonjour"):
        assert mots not in textes


def test_dev_audio_illisible_compte_a_part(dev, capsys):
    (dev.dossier / "audiossecrets" / "enregsecretA.wav").write_bytes(b"ILLISIBLE")
    r = be.main(dev.argv, whisper=dev.whisper)
    assert r["audio_illisible"] == 4
    assert r["sans_audio"] == {"hors_mpf": 1, "fichier_absent": 1, "hors_du_fichier": 0}
    assert r["phrases_mesurees"] == 3
    assert json.loads(resultat_json(dev.dossier))["audio_illisible"] == 4
    sortie = capsys.readouterr().out
    assert "audio illisible : 4" in sortie
    assert "Attention : 4 phrases ont un audio illisible." in sortie


def test_dev_phrase_apres_la_fin_du_fichier_comptee_sans_audio(dev, capsys):
    """Fichier A coupé à 12 s : les phrases de 15 à 16 s et de 20 à 21 s n'ont pas de son."""
    (dev.dossier / "audiossecrets" / "enregsecretA.wav").write_bytes(b"12")
    r = be.main(dev.argv, whisper=dev.whisper)
    assert r["sans_audio"] == {"hors_mpf": 1, "fichier_absent": 1, "hors_du_fichier": 2}
    assert r["phrases_mesurees"] == 5
    assert r["rien_entendu"] == 0  # la phrase sans réponse de Whisper était à 20 s
    assert json.loads(resultat_json(dev.dossier))["sans_audio"]["hors_du_fichier"] == 2
    assert "hors_du_fichier 2" in capsys.readouterr().out


def test_dev_seule_la_marge_depasse_phrase_mesuree(dev):
    """Fichier A coupé à 16,1 s : la phrase de 15 à 16 s finit avant, sa marge non."""
    (dev.dossier / "audiossecrets" / "enregsecretA.wav").write_bytes(b"16.1")
    r = be.main(dev.argv, whisper=dev.whisper)
    assert r["sans_audio"]["hors_du_fichier"] == 1  # seulement celle de 20 à 21 s
    assert r["phrases_mesurees"] == 6
    assert (14.8, 16.1) in dev.whisper.extraits  # marge coupée à la fin du fichier


def test_dev_erreur_inattendue_sans_son_message(dev, capsys):
    (dev.dossier / "audiossecrets" / "enregsecretA.wav").write_bytes(b"PLANTE")
    with pytest.raises(SystemExit) as fin:
        be.main(dev.argv, whisper=dev.whisper)
    assert fin.value.code == 1
    sortie = capsys.readouterr()
    assert "ValueError" in sortie.err
    assert "garage" not in sortie.out + sortie.err


def test_dev_ids_incoherents_sans_nom_de_fichier(dev, capsys):
    with (dev.dossier / "consensus_dev.csv").open("a", encoding="utf-8") as f:
        f.write("idsecret99,info\n")
    with pytest.raises(SystemExit) as fin:
        be.main(dev.argv, whisper=dev.whisper)
    message = str(fin.value.code)
    assert "1 id" in message
    assert "idsecret99" not in message
    assert "consensus_dev" not in message


# --- Refus ---


@pytest.mark.parametrize("option", ["--audios", "--modele", "--consensus", "--mpf", "--resultats"])
def test_chemin_scelle_refuse(dev, option):
    argv = list(dev.argv)
    argv[argv.index(option) + 1] = str(dev.dossier / "jeu_scelle" / "x")
    with pytest.raises(SystemExit, match="scellé"):
        be.main(argv, whisper=dev.whisper)
    assert dev.whisper.extraits == []


def test_dossier_scelle_refuse(tmp_path):
    exporter(FauxModele(), tmp_path / "modele")
    argv = ["--dossier", str(tmp_path / "scelle"), "--modele", str(tmp_path / "modele")]
    with pytest.raises(SystemExit, match="scellé"):
        be.main([*argv, "--resultats", str(tmp_path / "r")], whisper=FauxWhisper())


def test_ne_remplace_jamais_un_resultat(dev):
    be.main(dev.argv, whisper=dev.whisper)
    avant = resultat_json(dev.dossier)
    with pytest.raises(SystemExit, match="jamais écrasé"):
        be.main(dev.argv, whisper=FauxWhisper())
    assert resultat_json(dev.dossier) == avant


# --- Mode --dossier (nos audios inventés) ---


@pytest.fixture
def dossier(tmp_path):
    audios = tmp_path / "audios"
    audios.mkdir()
    (audios / "reference.tsv").write_text(
        "01\tTu as fini tes devoirs ?\n02\tFerme le robinet.\n03\tIl fait froid.\n",
        encoding="utf-8",
    )
    for numero in ("01", "02"):
        (audios / f"{numero}.ogg").write_bytes(b"3")
    exporter(FauxModele(), tmp_path / "modele")
    whisper = FauxWhisper({0.0: ["Tu as fini tes devoirs."]})  # même texte pour les 2 audios
    argv = ["--dossier", str(audios), "--modele", str(tmp_path / "modele")]
    argv += ["--resultats", str(tmp_path / "resultats")]
    return SimpleNamespace(argv=argv, whisper=whisper, audios=audios, dossier=tmp_path)


def test_dossier_sans_etiquettes_pas_de_macro_f1(dossier, capsys):
    r = be.main(dossier.argv, whisper=dossier.whisper)
    assert r["mode"] == "dossier"
    assert r["phrases_mesurees"] == 2
    assert r["sans_audio"] == {"fichier_absent": 1}
    assert r["audio_illisible"] == 0
    assert "texte_humain" not in r and "ecart_whisper_moins_humain" not in r
    # 01 : question puis info ; 02 : consigne puis info.
    assert r["meme_etiquette"] == 0.0
    assert r["marge_secondes"] is None
    assert "pas de macro-F1" in capsys.readouterr().out


def test_dossier_avec_etiquettes(dossier):
    (dossier.audios / "etiquettes.tsv").write_text(
        "01\tquestion\n02\tconsigne\n03\tinfo\n", encoding="utf-8"
    )
    r = be.main(dossier.argv, whisper=dossier.whisper)
    assert r["texte_humain"]["macro_f1"] > r["texte_whisper"]["macro_f1"]
    assert r["texte_whisper"]["rappel_question"] == 0.0


def test_dossier_etiquette_inconnue_refusee(dossier):
    (dossier.audios / "etiquettes.tsv").write_text(
        "01\tquestoin\n02\tconsigne\n03\tinfo\n", encoding="utf-8"
    )
    with pytest.raises(SystemExit, match="1 étiquettes inconnues"):
        be.main(dossier.argv, whisper=dossier.whisper)


def test_dossier_aucun_texte_dans_la_sortie(dossier, capsys):
    be.main(dossier.argv, whisper=dossier.whisper)
    sortie = capsys.readouterr()
    textes = sortie.out + sortie.err + resultat_json(dossier.dossier)
    for mots in ("devoirs", "robinet", "froid"):
        assert mots not in textes
    json.loads(resultat_json(dossier.dossier))


def test_dossier_audio_illisible_compte_a_part(dossier, capsys):
    (dossier.audios / "02.ogg").write_bytes(b"ILLISIBLE")
    r = be.main(dossier.argv, whisper=dossier.whisper)
    assert r["audio_illisible"] == 1
    assert r["sans_audio"] == {"fichier_absent": 1}
    assert r["phrases_mesurees"] == 1
    assert json.loads(resultat_json(dossier.dossier))["audio_illisible"] == 1
    assert "audio illisible : 1" in capsys.readouterr().out


def test_dossier_nom_du_resultat_par_empreinte_de_reference(dossier):
    be.main(dossier.argv, whisper=dossier.whisper)
    autre = dossier.dossier / "autres_audios"
    autre.mkdir()
    (autre / "reference.tsv").write_text("01\tOn mange à quelle heure ?\n", encoding="utf-8")
    (autre / "01.ogg").write_bytes(b"3")
    argv = list(dossier.argv)
    argv[argv.index("--dossier") + 1] = str(autre)
    be.main(argv, whisper=dossier.whisper)

    noms = sorted(f.name for f in (dossier.dossier / "resultats").iterdir())
    assert len(noms) == 2
    date = datetime.now(UTC).strftime("%Y-%m-%d")
    for chemin in (dossier.audios, autre):
        empreinte = sha256(chemin / "reference.tsv")[:12]
        assert f"bout_en_bout_dossier_{date}_{empreinte}.json" in noms
    assert not any("audios" in nom for nom in noms)


def test_dossier_meme_reference_le_meme_jour_refuse(dossier):
    be.main(dossier.argv, whisper=dossier.whisper)
    with pytest.raises(SystemExit, match="jamais écrasé"):
        be.main(dossier.argv, whisper=dossier.whisper)
