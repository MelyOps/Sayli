"""Test de bout en bout de la page : vrai navigateur (Playwright) et contrôle axe.

L'API tourne pour de vrai sur un port libre, avec un faux modèle et un faux Whisper :
aucun modèle chargé, aucun micro, une phrase inventée envoyée par /analyser.

Sans playwright, sans le paquet axe ou sans Chromium, ces tests sont ignorés en local.
En CI (job a11y), l'absence de Chromium est une erreur : un contrôle ignoré ne protège rien.
axe ne détecte qu'une partie des problèmes : il ne remplace pas l'audit manuel.
"""

import os
import socket
import threading
import time

import pytest
import uvicorn

from sayli.api.app import creer_app
from sayli.modele import hybride

playwright_sync = pytest.importorskip("playwright.sync_api")
axe_sync = pytest.importorskip("axe_playwright_python.sync_playwright")
expect = playwright_sync.expect

PHRASE = "Tu viens demain ?"
BOUTONS = ["Oui", "Non", "Je ne sais pas", "Une minute", "Autre…", "Tu peux répéter ?"]
IMPACTS_BLOQUANTS = {"serious", "critical"}


class FauxModele:
    """Répond toujours « info » : la question vient de la règle « ? », comme en production."""

    def predict(self, textes):
        return ["info" for _ in textes]


class FauxWhisper:
    """Ces tests passent par le texte : tout appel à Whisper est une erreur."""

    nom_modele = "faux"
    dossier = None

    def decoder(self, audio):
        raise AssertionError("Whisper ne doit pas être appelé.")

    def transcrire(self, echantillons):
        raise AssertionError("Whisper ne doit pas être appelé.")


@pytest.fixture(scope="module")
def adresse():
    """Lance l'API dans un fil d'exécution, sur un port libre choisi par le système."""
    application = creer_app(
        whisper=FauxWhisper(),
        classer=lambda textes: hybride.classer(textes, FauxModele()),
        garder_actif=False,
    )
    prise = socket.socket()
    prise.bind(("127.0.0.1", 0))
    serveur = uvicorn.Server(uvicorn.Config(application, log_level="warning"))
    fil = threading.Thread(target=serveur.run, kwargs={"sockets": [prise]}, daemon=True)
    fil.start()
    limite = time.monotonic() + 10
    while not serveur.started:
        assert fil.is_alive() and time.monotonic() < limite, "L'API n'a pas démarré."
        time.sleep(0.05)
    yield f"http://127.0.0.1:{prise.getsockname()[1]}"
    serveur.should_exit = True
    fil.join(timeout=10)
    prise.close()


@pytest.fixture(scope="module")
def navigateur():
    with playwright_sync.sync_playwright() as p:
        try:
            chromium = p.chromium.launch()
        except playwright_sync.Error as erreur:
            if "Executable doesn't exist" in str(erreur) and not os.environ.get("CI"):
                pytest.skip("Chromium absent : playwright install chromium")
            raise
        yield chromium
        chromium.close()


@pytest.fixture
def page(navigateur, adresse):
    onglet = navigateur.new_page(locale="fr-FR")
    onglet.goto(adresse)
    yield onglet
    onglet.close()


def tabuler_jusqu_a(page, cible, maximum=15):
    """Appuie sur Tab jusqu'à la cible : échoue si le clavier ne peut pas l'atteindre."""
    for _ in range(maximum):
        page.keyboard.press("Tab")
        if cible.evaluate("e => e === document.activeElement"):
            return
    pytest.fail(f"Élément impossible à atteindre au clavier en {maximum} appuis sur Tab.")


def verifier_focus_visible(cible):
    assert cible.evaluate("e => getComputedStyle(e).outlineStyle") == "solid"


def analyser_au_clavier(page):
    """Va au champ texte, écrit la phrase et l'envoie avec Entrée, sans souris."""
    champ = page.get_by_label("Ou écrivez une phrase")
    tabuler_jusqu_a(page, champ)
    verifier_focus_visible(champ)
    page.keyboard.type(PHRASE)
    with page.expect_response("**/analyser") as reponse:
        page.keyboard.press("Enter")
    assert reponse.value.status == 200


def verifier_axe(page):
    resultat = axe_sync.Axe().run(page).response
    assert resultat["passes"], "axe n'a contrôlé aucune règle."
    graves = [
        f"{v['id']} ({v['impact']}) : {[n['target'] for n in v['nodes']]}"
        for v in resultat["violations"]
        if v["impact"] in IMPACTS_BLOQUANTS
    ]
    assert not graves, "\n".join(graves)


def test_carte_question_dans_la_zone_aria_live(page):
    # La zone existe, vide, avant l'envoi : sinon un lecteur d'écran n'annonce rien.
    zone = page.locator("#cartes[aria-live='polite']")
    expect(zone).to_have_count(1)
    expect(zone).to_be_empty()

    analyser_au_clavier(page)

    carte = zone.get_by_role("article")
    expect(carte).to_have_count(1)
    expect(carte.locator(".carte-texte")).to_have_text(PHRASE)
    expect(carte.locator(".carte-etiquette")).to_have_text("Type : question")
    expect(carte.get_by_role("group", name="Réponses possibles")).to_be_visible()
    expect(carte.get_by_role("button")).to_have_text(BOUTONS)
    expect(page.get_by_role("status")).to_have_text("1 carte.")


def test_repondre_au_clavier(page):
    analyser_au_clavier(page)
    boutons = page.locator("#cartes").get_by_role("button")
    expect(boutons).to_have_count(len(BOUTONS))

    # Chaque bouton de réponse est atteint par Tab, avec un focus visible.
    for bouton in boutons.all():
        tabuler_jusqu_a(page, bouton)
        verifier_focus_visible(bouton)

    # Entrée affiche la réponse choisie en grand, Échap ferme et rend le focus au bouton.
    dialogue = page.get_by_role("dialog")
    page.keyboard.press("Enter")
    expect(dialogue).to_be_visible()
    expect(page.locator("#reponse-texte")).to_have_text(BOUTONS[-1])
    expect(page.get_by_role("button", name="Fermer")).to_be_focused()
    page.keyboard.press("Escape")
    expect(dialogue).to_be_hidden()
    expect(boutons.last).to_be_focused()


def test_axe_aucune_violation_grave(page):
    verifier_axe(page)  # page d'accueil

    analyser_au_clavier(page)
    premier = page.locator("#cartes").get_by_role("button").first
    expect(premier).to_be_visible()
    verifier_axe(page)  # page avec une carte

    tabuler_jusqu_a(page, premier)
    page.keyboard.press("Enter")
    expect(page.get_by_role("dialog")).to_be_visible()
    verifier_axe(page)  # fenêtre de réponse ouverte


# --- T55 : dire quand on n'a rien entendu ---

# Un faux micro, réglé par window.volume : 0 = coupé. Aucun vrai son n'est enregistré.
FAUX_MICRO = """
navigator.mediaDevices.getUserMedia = async () => {
  const contexte = new AudioContext();
  const note = contexte.createOscillator();
  window.volume = contexte.createGain();
  window.volume.gain.value = 0;
  const sortie = contexte.createMediaStreamDestination();
  note.connect(window.volume).connect(sortie);
  note.start();
  return sortie.stream;
};
"""


def test_rien_entendu(page):
    page.route("**/transcrire", lambda route: route.fulfill(json=[]))
    page.locator("#fichier").set_input_files(
        {"name": "muet.wav", "mimeType": "audio/wav", "buffer": b"faux audio"}
    )
    expect(page.get_by_role("status")).to_have_text(
        "Je n'ai rien entendu. Vérifiez le micro, puis réessayez."
    )
    expect(page.locator("#cartes")).to_be_empty()


def test_micro_muet_signale_pendant_l_enregistrement(page):
    page.route("**/transcrire", lambda route: route.fulfill(json=[]))
    page.evaluate(FAUX_MICRO)
    etat = page.get_by_role("status")
    niveau = page.locator("#niveau")
    expect(niveau).to_be_hidden()

    page.get_by_role("button", name="Enregistrer").click()
    expect(niveau).to_have_text("Micro : pas de son.")
    expect(etat).to_contain_text("Enregistrement en cours")  # pas d'alerte avant 3 secondes
    expect(etat).to_have_text("Le micro ne capte rien.", timeout=10_000)
    # Le niveau change souvent : il ne doit pas être dans une zone annoncée.
    assert niveau.evaluate("e => e.closest('[aria-live], [role=status], [role=alert]')") is None
    verifier_axe(page)

    page.evaluate("window.volume.gain.value = 0.5")
    expect(niveau).to_have_text("Micro : du son arrive.")
    expect(etat).to_contain_text("Enregistrement en cours")

    page.get_by_role("button", name="Arrêter").click()
    expect(niveau).to_be_hidden()
    expect(etat).to_contain_text("Je n'ai rien entendu.")
