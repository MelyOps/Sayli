"""Tests de DailyDialog : faux traducteur, phrases inventées, aucun réseau."""

import csv
import sys
import zipfile
from collections import Counter

import pytest

from sayli.donnees import dailydialog as dd

INFORM, QUESTION, DIRECTIVE, COMMISSIVE = 1, 2, 3, 4


class FauxTraducteur:
    """Ajoute « [fr] » devant chaque phrase et garde tout le reste, « ? » compris."""

    def __init__(self):
        self.envoyees: list[str] = []
        self.lots = 0

    def __call__(self, lot: list[str]) -> list[str]:
        self.envoyees += lot
        self.lots += 1
        return [f"[fr] {t}" for t in lot]


def dialogue(id_, *repliques):
    """repliques : couples (texte inventé, acte)."""
    return {
        "id": id_,
        "utterances": [t for t, _ in repliques],
        "acts": [a for _, a in repliques],
    }


def test_correspondance_des_actes():
    assert dd.etiquette(INFORM, "The bakery opens at seven.") == "info"
    assert dd.etiquette(QUESTION, "Did you feed the cat?") == "question"
    assert dd.etiquette(DIRECTIVE, "Close the window.") == "consigne"
    assert dd.etiquette(DIRECTIVE, "Could you close the window?") == "question"
    assert dd.etiquette(COMMISSIVE, "I will call you tomorrow.") is None


def test_nettoyage_de_la_ponctuation():
    assert dd.nettoyer("I ’ m at the station , sorry .") == "I'm at the station, sorry."
    assert dd.nettoyer("Is it raining ? ") == "Is it raining?"


def test_une_seule_phrase():
    assert dd.une_phrase("Pass me the salt, please.")
    assert dd.une_phrase("Where is the bus stop?")
    assert not dd.une_phrase("Hello. Where is the bus stop?")
    assert not dd.une_phrase("Sit down! The film starts now.")
    assert not dd.une_phrase("")


def test_repliques_garde_une_phrase_et_ecarte_les_promesses():
    lignes = dd.repliques(
        [
            dialogue(
                "train_0",
                ("The museum is closed on Monday .", INFORM),
                ("Really ? What time does it open ?", QUESTION),  # deux phrases
                ("Buy two tickets .", DIRECTIVE),
                ("Can you buy two tickets ?", DIRECTIVE),
                ("I promise I ’ ll be on time .", COMMISSIVE),
            )
        ]
    )
    assert [(ligne["id"], ligne["etiquette"]) for ligne in lignes] == [
        ("train_0_0", "info"),
        ("train_0_2", "consigne"),
        ("train_0_3", "question"),
    ]
    assert lignes[0]["texte"] == "The museum is closed on Monday."


def test_dedoublonner_ecarte_les_etiquettes_contradictoires():
    lignes = [
        {"id": "a", "texte": "Okay.", "etiquette": "info"},
        {"id": "b", "texte": "okay.", "etiquette": "consigne"},
        {"id": "c", "texte": "See you soon.", "etiquette": "info"},
        {"id": "d", "texte": "See you soon.", "etiquette": "info"},
    ]
    assert [ligne["id"] for ligne in dd.dedoublonner(lignes)] == ["c"]


def faux_corpus(par_etiquette: dict[str, int]) -> list[dict[str, str]]:
    return [
        {"id": f"{etiq}_{i:04d}", "texte": f"Invented sentence {etiq} {i}.", "etiquette": etiq}
        for etiq, nombre in par_etiquette.items()
        for i in range(nombre)
    ]


def test_equilibre_au_plus_n_sur_3_par_etiquette():
    lignes = faux_corpus({"info": 500, "question": 300, "consigne": 40})
    choisies = dd.equilibrer(lignes, n=300, graine=2026)
    compte = Counter(c["etiquette"] for c in choisies)
    assert compte == {"info": 100, "question": 100, "consigne": 40}


def test_equilibre_reproductible():
    lignes = faux_corpus({"info": 50, "question": 50, "consigne": 50})
    assert dd.equilibrer(lignes, 30, 2026) == dd.equilibrer(list(reversed(lignes)), 30, 2026)
    assert dd.equilibrer(lignes, 30, 2026) != dd.equilibrer(lignes, 30, 7)


def test_traduction_par_lots_et_doublons_envoyes_une_fois():
    faux = FauxTraducteur()
    textes = ["Sit down.", "Are you cold?", "Sit down.", "It is late.", "Hurry up."]
    traductions, envoyees, caracteres = dd.traduire(textes, faux, {}, taille_lot=2)
    assert traductions[0] == "[fr] Sit down." == traductions[2]
    assert envoyees == 4
    assert faux.lots == 2
    assert caracteres == sum(len(t) for t in dict.fromkeys(textes))


def test_cache_une_phrase_deja_traduite_n_est_jamais_renvoyee(tmp_path):
    chemin = tmp_path / "cache.json"
    premier = FauxTraducteur()
    dd.traduire(["Take your coat.", "Is the shop open?"], premier, {}, chemin)
    assert dd.lire_cache(chemin)["Take your coat."] == "[fr] Take your coat."

    second = FauxTraducteur()
    _, envoyees, caracteres = dd.traduire(
        ["Take your coat.", "Is the shop open?", "The tea is ready."],
        second,
        dd.lire_cache(chemin),
        chemin,
    )
    assert second.envoyees == ["The tea is ready."]
    assert (envoyees, caracteres) == (1, len("The tea is ready."))


def test_traducteur_qui_perd_une_phrase_est_refuse():
    with pytest.raises(RuntimeError):
        dd.traduire(["One.", "Two."], lambda lot: lot[:1], {})


def test_executer_de_bout_en_bout(tmp_path):
    dialogues = [
        dialogue(
            "train_0",
            ("Is the pharmacy open ?", QUESTION),
            ("It closes at noon .", INFORM),
            ("Could you wait for me ?", DIRECTIVE),
            ("Wait for me here .", DIRECTIVE),
            ("I ’ ll bring the cake .", COMMISSIVE),
        )
    ]
    faux = FauxTraducteur()
    stats = dd.executer(dialogues, faux, tmp_path, n=30, graine=2026)

    assert stats["par_etiquette"] == {"consigne": 1, "info": 1, "question": 2}
    assert stats["questions_avant"] == stats["questions_apres"] == 2
    assert stats["phrases_envoyees"] == 4

    with (tmp_path / "dailydialog_fr.csv").open(encoding="utf-8", newline="") as f:
        lignes = list(csv.DictReader(f))
    assert list(lignes[0]) == ["id", "texte", "etiquette"]
    assert {ligne["texte"] for ligne in lignes if ligne["etiquette"] == "question"} == {
        "[fr] Is the pharmacy open?",
        "[fr] Could you wait for me?",
    }

    encore = FauxTraducteur()
    stats = dd.executer(dialogues, encore, tmp_path, n=30, graine=2026)
    assert encore.envoyees == []
    assert (stats["phrases_envoyees"], stats["depuis_cache"]) == (0, 4)


def test_lire_zip_au_format_de_roskon(tmp_path):
    chemin = tmp_path / "train.zip"
    with zipfile.ZipFile(chemin, "w") as archive:
        archive.writestr(
            "train/dialogues_train.txt",
            "Hi , Sam . __eou__ Are you free ? __eou__\nSit down . __eou__\n",
        )
        archive.writestr("train/dialogues_act_train.txt", "1 2\n3\n")
        archive.writestr("train/dialogues_emotion_train.txt", "0 0\n0\n")
    dialogues = dd.lire_zip(chemin, "train")
    assert dialogues == [
        {"id": "train_0", "acts": [1, 2], "utterances": ["Hi , Sam .", "Are you free ?"]},
        {"id": "train_1", "acts": [3], "utterances": ["Sit down ."]},
    ]


def test_sans_cle_message_clair_et_arret(monkeypatch):
    monkeypatch.delenv("DEEPL_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="DEEPL_API_KEY"):
        dd.cle_deepl()
    monkeypatch.setenv("DEEPL_API_KEY", "   ")
    with pytest.raises(SystemExit, match="DEEPL_API_KEY"):
        dd.cle_deepl()


def test_sans_module_deepl_message_clair_et_arret(monkeypatch):
    monkeypatch.setitem(sys.modules, "deepl", None)  # « import deepl » échoue
    with pytest.raises(SystemExit, match="requirements-dev.txt"):
        dd.traducteur_deepl("fausse-cle")
