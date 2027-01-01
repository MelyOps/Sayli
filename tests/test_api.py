"""API de Sayli : client de test FastAPI, faux Whisper, faux modèle, phrases inventées.

Aucun appel réseau et aucun vrai modèle : Whisper est remplacé par FauxWhisper,
et le classifieur par la règle provisoire ou par FauxModele.
"""

import hashlib
import io
import json
import logging
import tempfile
import wave
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient
from starlette.formparsers import MultiPartParser

from sayli.api import app as module_app
from sayli.api.app import (
    DUREE_MAX,
    TAILLE_MAX,
    creer_app,
    regle_provisoire_point_d_interrogation,
)
from sayli.api.voix import FREQUENCE, AudioIllisible, Whisper
from sayli.modele.export import EmpreinteInvalide, exporter
from sayli.produit.decoupage import Mot, Segment

PHRASES_INVENTEES = [
    Segment(0.0, 1.5, "Le rendez-vous chez le dentiste est mardi à 14h30."),
    Segment(1.6, 3.0, "Tu prends du thé ou du café ?"),
]


class FauxWhisper:
    """Décode n'importe quels octets en `secondes` de silence et rend des segments fixes."""

    nom_modele = "small"
    dossier = None

    def __init__(self, secondes=3.0, segments=PHRASES_INVENTEES):
        self.secondes = secondes
        self.segments = segments
        self.audios_recus = []

    def decoder(self, audio):
        if audio.startswith(b"PAS_UN_AUDIO"):
            raise AudioIllisible("Audio illisible.")
        self.audios_recus.append(audio)
        return np.zeros(int(self.secondes * FREQUENCE), dtype=np.float32)

    def transcrire(self, echantillons):
        return list(self.segments)


class FauxModele:
    """Un modèle exportable : « consigne » si la phrase commence par « Ferme », sinon « info »."""

    def predict(self, textes):
        return ["consigne" if t.startswith("Ferme") else "info" for t in textes]


def client(**options):
    options.setdefault("whisper", FauxWhisper())
    options.setdefault("garder_actif", False)
    return TestClient(creer_app(**options))


def wav(secondes, frequence=8000):
    """Un vrai fichier WAV de silence, fabriqué en mémoire."""
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as sortie:
        sortie.setnchannels(1)
        sortie.setsampwidth(2)
        sortie.setframerate(frequence)
        sortie.writeframes(b"\x00\x00" * int(secondes * frequence))
    return tampon.getvalue()


# --- /sante et la page ---


def test_sante_modele_charge(tmp_path, monkeypatch, caplog):
    exporter(FauxModele(), tmp_path)
    monkeypatch.setenv("SAYLI_MODELE", str(tmp_path))
    reponse = client().get("/sante")
    assert reponse.status_code == 200
    assert reponse.json() == {
        "statut": "ok",
        "classifieur": "modele",
        "empreinte": hashlib.sha256((tmp_path / "modele.joblib").read_bytes()).hexdigest()[:12],
        "whisper_modele": "small",
        "whisper_dossier": None,
    }
    assert "règle provisoire" not in caplog.text


def test_sante_regle_provisoire_si_sayli_modele_non_defini(monkeypatch, caplog):
    monkeypatch.delenv("SAYLI_MODELE", raising=False)
    reponse = client().get("/sante")
    assert reponse.status_code == 200
    assert reponse.json() == {
        "statut": "ok",
        "classifieur": "regle_provisoire",
        "empreinte": None,
        "whisper_modele": "small",
        "whisper_dossier": None,
    }
    avertissements = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert len(avertissements) == 1
    assert "SAYLI_MODELE non défini : règle provisoire" in avertissements[0]


def test_sante_chemin_whisper_sans_chemin_de_donnees():
    faux = FauxWhisper()
    faux.nom_modele = "/modeles/whisper-small"
    faux.dossier = "/projet/data/whisper"
    sante = client(whisper=faux).get("/sante").json()
    assert sante["whisper_modele"] == "/modeles/whisper-small"
    assert sante["whisper_dossier"] == "masqué"


def test_page_servie_sur_la_racine():
    reponse = client().get("/")
    assert reponse.status_code == 200
    assert 'aria-live="polite"' in reponse.text
    assert 'lang="fr"' in reponse.text
    assert "Enregistrer" in reponse.text
    assert "frame-ancestors 'none'" in reponse.headers["content-security-policy"]


@pytest.mark.parametrize(
    "fichier",
    [
        "app.js",
        "style.css",
        "infos.js",
        "theme.js",
        "favicon.svg",
        "fonts/AtkinsonHyperlegible-Regular.woff2",
        "fonts/AtkinsonHyperlegible-Bold.woff2",
        "fonts/OFL.txt",
    ],
)
def test_fichiers_de_la_page_servis(fichier):
    assert client().get(f"/static/{fichier}").status_code == 200


def test_page_sans_innerhtml():
    """Le texte des cartes est inséré avec textContent : pas d'injection de HTML."""
    assert "innerHTML" not in client().get("/static/app.js").text


# --- /analyser ---


def test_analyser_question_fermee():
    reponse = client().post("/analyser", json={"texte": "Tu viens ce soir ?"})
    assert reponse.status_code == 200
    assert reponse.json() == [
        {
            "texte": "Tu viens ce soir ?",
            "etiquette": "question",
            "type_affiche": "question",
            "boutons": [
                "Oui",
                "Non",
                "Je ne sais pas",
                "Une minute",
                "Autre…",
                "Tu peux répéter ?",
            ],
        }
    ]


def test_analyser_plusieurs_phrases_une_carte_chacune():
    texte = "Vous avez rendez-vous demain. Vous préférez le matin ou l'après-midi ?"
    cartes = client().post("/analyser", json={"texte": texte}).json()
    assert [c["texte"] for c in cartes] == [
        "Vous avez rendez-vous demain.",
        "Vous préférez le matin ou l'après-midi ?",
    ]
    assert [c["etiquette"] for c in cartes] == ["info", "question"]
    # Info pratique (« demain ») au vouvoiement.
    assert cartes[0]["boutons"] == [
        "Ah bon ?",
        "Ah mince",
        "Je vois",
        "Merci de me prévenir",
        "Autre…",
        "Vous pouvez répéter ?",
    ]
    assert cartes[1]["boutons"][:2] == ["Le matin", "L'après-midi"]


def test_analyser_registre_de_tout_l_enregistrement():
    # La 2e et la 3e carte n'ont ni tu ni vous : elles prennent le tu des autres cartes.
    texte = "Tu viens ce soir ? Le bus est en retard. Merci."
    cartes = client().post("/analyser", json={"texte": texte}).json()
    assert [c["texte"] for c in cartes] == ["Tu viens ce soir ?", "Le bus est en retard.", "Merci."]
    assert cartes[1]["boutons"] == [
        "Sérieux ?",
        "Oh non",
        "Haha",
        "Ok",
        "Autre…",
        "Tu peux répéter ?",
    ]
    assert cartes[2]["boutons"] == ["De rien", "Avec plaisir", "Autre…", "Tu peux répéter ?"]


def test_analyser_sans_tu_ni_vous_donne_vous():
    texte = "Bonjour madame. Le docteur a vingt minutes de retard."
    cartes = client().post("/analyser", json={"texte": texte}).json()
    assert cartes[0]["boutons"] == [
        "Bonjour",
        "Bonjour, vous allez bien ?",
        "Autre…",
        "Vous pouvez répéter ?",
    ]
    assert cartes[1]["boutons"] == [
        "Ah bon ?",
        "Ah mince",
        "Je vois",
        "D'accord",
        "Autre…",
        "Vous pouvez répéter ?",
    ]


@pytest.mark.parametrize(
    "phrase",
    [
        "Prenez 2 comprimés de 500 mg à 8h.",
        "Le train part le 03/01 à 14h05.",
        "Il faut 1,5 ml de sirop matin et soir.",
        "Rendez-vous le jeudi 14 janvier à 9 h 30.",
    ],
)
def test_heures_dates_et_doses_telles_quelles(phrase):
    cartes = client().post("/analyser", json={"texte": phrase}).json()
    assert [c["texte"] for c in cartes] == [phrase]


def test_sayli_propose_des_boutons_sans_choisir():
    """Chaque carte rend la liste des choix ; aucune réponse n'est choisie à sa place."""
    for carte in client().post("/analyser", json={"texte": "Tu viens ce soir ?"}).json():
        assert set(carte) == {"texte", "etiquette", "type_affiche", "boutons"}
        assert len(carte["boutons"]) >= 2


@pytest.mark.parametrize("texte", ["", "a" * 5001])
def test_analyser_refuse_texte_vide_ou_trop_long(texte):
    assert client().post("/analyser", json={"texte": texte}).status_code == 422


def test_regle_provisoire():
    assert regle_provisoire_point_d_interrogation(["On y va ?", "Il pleut.", "Ferme la porte"]) == [
        "question",
        "info",
        "info",
    ]


# --- Classification par le modèle exporté (SAYLI_MODELE) ---


def test_modele_exporte_utilise_si_sayli_modele(tmp_path, monkeypatch):
    exporter(FauxModele(), tmp_path / "modele")
    monkeypatch.setenv("SAYLI_MODELE", str(tmp_path / "modele"))
    cartes = client().post("/analyser", json={"texte": "Ferme la fenêtre. Il fait beau."}).json()
    assert [c["etiquette"] for c in cartes] == ["consigne", "info"]
    assert cartes[0]["boutons"][0] == "D'accord"


@pytest.mark.parametrize("cas", ["dossier inexistant", "dossier vide", "variable vide"])
def test_modele_absent_demarrage_refuse(cas, tmp_path, monkeypatch, caplog):
    """SAYLI_MODELE défini sans modèle : pas de repli, l'API ne démarre pas."""
    monkeypatch.chdir(tmp_path)  # « variable vide » désigne le dossier courant, vide ici
    dossiers = {
        "dossier inexistant": str(tmp_path / "inexistant"),
        "dossier vide": str(tmp_path),
        "variable vide": "",
    }
    monkeypatch.setenv("SAYLI_MODELE", dossiers[cas])
    with pytest.raises(FileNotFoundError):
        creer_app(whisper=FauxWhisper())
    assert "DÉMARRAGE REFUSÉ" in caplog.text
    assert "modèle est absent" in caplog.text


def test_empreinte_invalide_demarrage_refuse(tmp_path, monkeypatch, caplog):
    """Fichier modifié : l'API ne démarre pas, et joblib.load n'est jamais appelé."""
    exporter(FauxModele(), tmp_path)
    with (tmp_path / "modele.joblib").open("ab") as f:
        f.write(b"\x00")
    ouvertures = []
    monkeypatch.setattr("sayli.modele.export.joblib.load", ouvertures.append)
    monkeypatch.setenv("SAYLI_MODELE", str(tmp_path))
    with pytest.raises(EmpreinteInvalide):
        creer_app(whisper=FauxWhisper())
    assert ouvertures == []
    assert "DÉMARRAGE REFUSÉ" in caplog.text
    assert "empreinte du modèle invalide" in caplog.text


def test_etiquette_inconnue_du_modele_refusee():
    test = TestClient(
        creer_app(whisper=FauxWhisper(), classer=lambda t: ["salutation"] * len(t)),
        raise_server_exceptions=False,
    )
    assert test.post("/analyser", json={"texte": "Bonjour."}).status_code == 500


# --- /transcrire ---


def test_transcrire_rend_les_cartes():
    faux = FauxWhisper()
    reponse = client(whisper=faux).post(
        "/transcrire", files={"fichier": ("essai.webm", b"octets audio", "audio/webm")}
    )
    assert reponse.status_code == 200
    cartes = reponse.json()
    assert [c["texte"] for c in cartes] == [s.texte for s in PHRASES_INVENTEES]
    assert [c["etiquette"] for c in cartes] == ["info", "question"]
    assert cartes[1]["boutons"][:2] == ["Du thé", "Du café"]
    assert faux.audios_recus == [b"octets audio"]


def test_transcrire_rien_entendu_rend_une_liste_vide(capsys):
    """T55 : aucune carte, et aucune ligne de mesures. La page affiche alors son message."""
    reponse = client(whisper=FauxWhisper(segments=[])).post(
        "/transcrire", files={"fichier": ("muet.webm", b"octets audio", "audio/webm")}
    )
    assert reponse.status_code == 200
    assert reponse.json() == []
    assert capsys.readouterr().out == ""


def test_transcrire_refuse_fichier_trop_gros():
    faux = FauxWhisper()
    trop_gros = b"\x00" * (TAILLE_MAX + 1)
    reponse = client(whisper=faux).post(
        "/transcrire", files={"fichier": ("gros.wav", trop_gros, "audio/wav")}
    )
    assert reponse.status_code == 413
    assert faux.audios_recus == []  # jamais décodé


def test_transcrire_accepte_exactement_10_mo():
    pile = b"\x00" * TAILLE_MAX
    reponse = client().post("/transcrire", files={"fichier": ("pile.wav", pile, "audio/wav")})
    assert reponse.status_code == 200


@pytest.fixture
def passages_sur_disque(monkeypatch):
    """Note chaque fois qu'un envoi passe de la mémoire à un vrai fichier temporaire."""
    passages = []
    vrai_rollover = tempfile.SpooledTemporaryFile.rollover

    def rollover(fichier):
        passages.append(fichier)
        vrai_rollover(fichier)

    monkeypatch.setattr(tempfile.SpooledTemporaryFile, "rollover", rollover)
    return passages


@pytest.mark.parametrize("taille", [3 * 1024 * 1024, TAILLE_MAX])
def test_audio_accepte_jamais_ecrit_sur_le_disque(taille, passages_sur_disque):
    """T61 : 3 Mo, puis exactement la limite de 10 Mo."""
    faux = FauxWhisper()
    reponse = client(whisper=faux).post(
        "/transcrire", files={"fichier": ("essai.wav", b"\x00" * taille, "audio/wav")}
    )
    assert reponse.status_code == 200
    assert [len(audio) for audio in faux.audios_recus] == [taille]
    assert passages_sur_disque == []


def test_le_controle_du_disque_voit_bien_un_fichier(passages_sur_disque, monkeypatch):
    """Contre-épreuve : avec le seuil par défaut de Starlette, 3 Mo passent par le disque."""
    monkeypatch.setattr(MultiPartParser, "spool_max_size", 1024 * 1024)
    trois_mo = b"\x00" * (3 * 1024 * 1024)
    client().post("/transcrire", files={"fichier": ("essai.wav", trois_mo, "audio/wav")})
    assert len(passages_sur_disque) == 1


def test_transcrire_refuse_audio_trop_long():
    reponse = client(whisper=FauxWhisper(secondes=DUREE_MAX + 1)).post(
        "/transcrire", files={"fichier": ("long.webm", b"audio", "audio/webm")}
    )
    assert reponse.status_code == 413
    assert "2 minutes" in reponse.json()["detail"]


def test_transcrire_refuse_audio_illisible_et_vide():
    test = client()
    illisible = test.post(
        "/transcrire", files={"fichier": ("x.webm", b"PAS_UN_AUDIO", "audio/webm")}
    )
    vide = test.post("/transcrire", files={"fichier": ("x.webm", b"", "audio/webm")})
    assert illisible.status_code == 400
    assert vide.status_code == 400


def test_transcrire_sans_fichier():
    assert client().post("/transcrire").status_code == 422


def test_ni_audio_ni_texte_dans_les_logs(caplog):
    caplog.set_level(logging.DEBUG)
    test = client()
    test.post("/transcrire", files={"fichier": ("essai.webm", b"octets audio", "audio/webm")})
    test.post("/analyser", json={"texte": "Tu viens ce soir ?"})
    for phrase in [*(s.texte for s in PHRASES_INVENTEES), "Tu viens ce soir ?", "octets audio"]:
        assert phrase not in caplog.text


def test_une_ligne_de_mesures_par_carte_et_aucun_texte(capsys, caplog):
    """Dérive (T48) : trois mesures par carte sur la sortie standard, et aucun mot du texte."""
    caplog.set_level(logging.DEBUG)
    test = client()
    test.post("/analyser", json={"texte": "Zorglub mange. Tu connais Zorglub ?"})
    test.post("/transcrire", files={"fichier": ("essai.webm", b"octets audio", "audio/webm")})
    sortie = capsys.readouterr()
    assert [json.loads(ligne) for ligne in sortie.out.splitlines()] == [
        {"etiquette": "info", "longueur": "1-3", "regle": False},
        {"etiquette": "question", "longueur": "1-3", "regle": True},
        {"etiquette": "info", "longueur": "9-15", "regle": False},
        {"etiquette": "question", "longueur": "4-8", "regle": True},
    ]
    tout = (sortie.out + sortie.err + caplog.text).lower()
    for mot in ("zorglub", "mange", "connais", "dentiste", "mardi", "14h30", "café"):
        assert mot not in tout


# --- Le vrai décodage (PyAV, sans modèle Whisper) ---


def test_vrai_decodeur_en_memoire():
    echantillons = Whisper().decoder(wav(1.0))
    assert abs(len(echantillons) - FREQUENCE) < FREQUENCE * 0.01


def test_vrai_decodeur_refuse_ce_qui_nest_pas_un_audio():
    with pytest.raises(AudioIllisible):
        Whisper().decoder(b"ceci n'est pas un audio")


def test_audio_de_plus_de_2_minutes_refuse_avec_le_vrai_decodeur():
    faux = FauxWhisper()
    faux.decoder = Whisper().decoder
    reponse = client(whisper=faux).post(
        "/transcrire", files={"fichier": ("long.wav", wav(DUREE_MAX + 5), "audio/wav")}
    )
    assert reponse.status_code == 413


def test_whisper_regle_t29(monkeypatch):
    """small, sans VAD, sans contexte, en français : on vérifie les arguments passés."""
    appels = {}

    class FauxModeleWhisper:
        def __init__(self, nom, **options):
            appels["nom"] = nom
            appels["options"] = options

        def transcribe(self, audio, **options):
            appels["transcribe"] = options
            segment = SimpleNamespace(
                start=0.0,
                end=1.0,
                text=" On y va ?",
                no_speech_prob=0.1,
                avg_logprob=-0.3,
                words=[
                    SimpleNamespace(start=0.0, end=0.2, word=" On"),
                    SimpleNamespace(start=0.2, end=0.3, word=" y"),
                    SimpleNamespace(start=0.3, end=1.0, word=" va ?"),
                ],
            )
            return iter([segment]), None

    monkeypatch.delenv("SAYLI_WHISPER_MODELE", raising=False)
    monkeypatch.setattr("faster_whisper.WhisperModel", FauxModeleWhisper)
    # Du son, et pas des zéros : sur un audio muet, Whisper n'est pas lancé (T55).
    segments = Whisper().transcrire(np.tile([0.1, -0.1], FREQUENCE // 2))
    mots = (Mot(0.0, 0.2, " On"), Mot(0.2, 0.3, " y"), Mot(0.3, 1.0, " va ?"))
    assert segments == [Segment(0.0, 1.0, " On y va ?", mots)]
    assert appels["nom"] == "small"
    assert appels["options"]["device"] == "cpu"
    assert appels["transcribe"] == {
        "language": "fr",
        "vad_filter": False,
        "condition_on_previous_text": False,
        "word_timestamps": True,  # T57 : pour couper sur les vraies pauses
    }


# --- Garder ---


@pytest.fixture
def client_garder(tmp_path, monkeypatch):
    monkeypatch.setenv("SAYLI_GARDER", str(tmp_path / "garder.json"))
    return TestClient(creer_app(whisper=FauxWhisper()))


def test_garder_desactive_sans_sayli_garder(monkeypatch):
    monkeypatch.delenv("SAYLI_GARDER", raising=False)
    test = TestClient(creer_app(whisper=FauxWhisper()))
    assert test.get("/garder").status_code == 404
    reponse = test.post("/garder", json={"texte": "Il pleut.", "etiquette": "info"})
    assert reponse.status_code == 404


def test_garder_lister_supprimer(client_garder):
    premiere = client_garder.post(
        "/garder", json={"texte": "Le rendez-vous est jeudi à 14h.", "etiquette": "info"}
    )
    assert premiere.status_code == 201
    client_garder.post("/garder", json={"texte": "Appelle le garage.", "etiquette": "consigne"})
    cartes = client_garder.get("/garder").json()
    assert [c["texte"] for c in cartes] == ["Appelle le garage.", "Le rendez-vous est jeudi à 14h."]
    assert set(cartes[0]) == {"id", "texte", "etiquette", "date"}

    assert client_garder.delete(f"/garder/{premiere.json()['id']}").status_code == 204
    assert len(client_garder.get("/garder").json()) == 1
    assert client_garder.delete("/garder/inconnu").status_code == 404


def test_garder_tout_effacer(client_garder):
    client_garder.post("/garder", json={"texte": "Il pleut.", "etiquette": "info"})
    assert client_garder.delete("/garder").status_code == 204
    assert client_garder.get("/garder").json() == []


def test_garder_refuse_etiquette_inconnue(client_garder):
    reponse = client_garder.post("/garder", json={"texte": "Salut.", "etiquette": "salutation"})
    assert reponse.status_code == 422


def test_application_par_defaut_importable():
    assert module_app.app.title == "Sayli"
