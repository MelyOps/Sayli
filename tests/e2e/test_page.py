"""Test de bout en bout de la page : vrai navigateur (Playwright) et contrôle axe.

L'API tourne pour de vrai sur un port libre, avec un faux modèle et un faux Whisper :
aucun modèle chargé, aucun micro, une phrase inventée envoyée par /analyser.

Sans playwright, sans le paquet axe ou sans Chromium, ces tests sont ignorés en local.
En CI (job a11y), l'absence de Chromium est une erreur : un contrôle ignoré ne protège rien.
axe ne détecte qu'une partie des problèmes : il ne remplace pas l'audit manuel.
"""

import os
import re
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
BLEU = "rgb(29, 79, 163)"  # --bleu en clair
ROUGE = "rgb(180, 35, 24)"  # #B42318, pendant l'enregistrement
# Une carte de chaque type, phrases inventées, comme l'API les renvoie.
CARTES = [
    {"texte": "Tu viens demain ?", "etiquette": "question", "boutons": BOUTONS},
    {"texte": "Ferme la fenêtre.", "etiquette": "consigne", "boutons": ["D'accord", "Autre…"]},
    {"texte": "Le bus passe à 9 heures.", "etiquette": "info", "boutons": ["Ok", "Autre…"]},
    {"texte": "Ah ouais, carrément.", "etiquette": "hors_categorie", "boutons": ["Haha", "Autre…"]},
]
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
    """Ouvre le champ texte, écrit la phrase et l'envoie avec Entrée, sans souris."""
    ecrire = page.get_by_role("button", name="Écrire une phrase")
    tabuler_jusqu_a(page, ecrire)
    verifier_focus_visible(ecrire)
    page.keyboard.press("Enter")
    champ = page.get_by_label("Votre phrase")
    expect(champ).to_be_focused()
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
    expect(carte.locator(".carte-etiquette")).to_have_text("Question")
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
    temps = page.get_by_role("timer", name="Temps écoulé")
    micro = page.locator("#enregistrer")
    expect(niveau).to_be_hidden()
    expect(temps).to_be_hidden()
    expect(micro).to_have_css("background-color", BLEU)

    page.get_by_role("button", name="Enregistrer").click()
    expect(micro).to_have_text("Arrêter")
    expect(micro).to_have_css("background-color", ROUGE)
    expect(micro.locator(".icone-stop")).to_be_visible()
    expect(temps).to_have_text(re.compile(r"^0:0[1-9]$"))  # le temps avance
    # Un seul état annoncé : le nom du bouton change, sans aria-pressed en plus.
    assert micro.get_attribute("aria-pressed") is None
    expect(niveau).to_have_text("Micro : pas de son.")
    expect(etat).to_contain_text("Enregistrement en cours")  # pas d'alerte avant 3 secondes
    expect(etat).to_have_text("Le micro ne capte rien.", timeout=10_000)
    # Le niveau et le temps changent sans arrêt : ils ne doivent pas être dans une zone annoncée.
    for mouvant in (niveau, temps):
        assert (
            mouvant.evaluate("e => e.closest('[aria-live], [role=status], [role=alert]')") is None
        )
    verifier_axe(page)

    page.evaluate("window.volume.gain.value = 0.5")
    expect(niveau).to_have_text("Micro : du son arrive.")
    expect(etat).to_contain_text("Enregistrement en cours")

    page.get_by_role("button", name="Arrêter").click()
    expect(niveau).to_be_hidden()
    expect(temps).to_be_hidden()
    expect(micro).to_have_text("Enregistrer")
    expect(micro).to_have_css("background-color", BLEU)
    expect(etat).to_contain_text("Je n'ai rien entendu.")


# --- Design : types, attente, erreurs, mode sombre, petit écran ---


def analyser(page, cartes, statut=200):
    """Affiche ces cartes : la réponse de l'API est remplacée, le modèle ne sert pas ici."""
    page.route("**/analyser", lambda route: route.fulfill(json=cartes, status=statut))
    page.get_by_role("button", name="Écrire une phrase").click()
    page.get_by_label("Votre phrase").fill(PHRASE)
    page.get_by_role("button", name="Analyser").click()


def test_chaque_type_a_son_nom_sa_couleur_et_sa_bordure(page):
    analyser(page, CARTES)
    # L'accent est affiché ; l'étiquette interne reste hors_categorie.
    noms = page.locator(".carte-etiquette")
    expect(noms).to_have_text(["Question", "Consigne", "Info", "Hors catégorie"])
    assert page.locator(".carte").last.get_attribute("data-type") == "hors_categorie"

    styles = page.locator(".carte").evaluate_all(
        "cartes => cartes.map(c => [getComputedStyle(c).borderTopStyle,"
        " getComputedStyle(c).borderTopColor])"
    )
    assert [bordure for bordure, _ in styles] == ["solid", "double", "dashed", "dotted"]
    assert len({couleur for _, couleur in styles}) == 4
    assert noms.first.evaluate("e => getComputedStyle(e).fontSize") == "24px"


def test_message_d_attente_puis_rien_entendu(page):
    en_attente = []
    page.route("**/analyser", en_attente.append)  # la réponse attend qu'on la donne
    page.get_by_role("button", name="Écrire une phrase").click()
    page.get_by_label("Votre phrase").fill(PHRASE)
    with page.expect_request("**/analyser"):
        page.get_by_role("button", name="Analyser").click()
    etat = page.get_by_role("status")
    expect(etat).to_have_text("Analyse en cours…")
    expect(etat).to_be_visible()
    en_attente[0].fulfill(json=[])
    expect(etat).to_contain_text("Je n'ai rien entendu.")


def test_erreur_claire_et_polie(page):
    analyser(page, {}, statut=500)
    etat = page.get_by_role("status")
    expect(etat).to_have_text("Désolé, une erreur est survenue (500). Réessayez dans un instant.")
    verifier_axe(page)


def test_defilement_sauf_si_moins_d_animations(page):
    page.set_viewport_size({"width": 800, "height": 500})
    page.emulate_media(reduced_motion="reduce")
    analyser(page, CARTES)
    expect(page.locator(".carte")).to_have_count(4)
    page.wait_for_timeout(300)
    avant = page.evaluate("scrollY")
    expect(page.locator(".carte").first).not_to_be_in_viewport(ratio=0.9)

    page.emulate_media(reduced_motion="no-preference")
    page.get_by_role("button", name="Analyser").click()
    expect(page.locator(".carte").first).to_be_in_viewport(ratio=0.9)
    assert page.evaluate("scrollY") > avant


def test_mode_sombre(page):
    def couleurs():
        return page.evaluate(
            "() => ['--fond', '--surface', '--texte', '--bleu', '--question', '--consigne',"
            " '--info', '--hors-categorie'].map(nom =>"
            " getComputedStyle(document.documentElement).getPropertyValue(nom).trim())"
        )

    clair = couleurs()
    page.emulate_media(color_scheme="dark")
    sombre = couleurs()
    assert all(clair) and all(sombre)
    assert all(c != s for c, s in zip(clair, sombre, strict=True))
    expect(page.locator("body")).to_have_css("background-color", "rgb(15, 23, 34)")

    # axe contrôle aussi les contrastes : accueil et cartes, puis « Autre… » ouvert.
    verifier_axe(page)
    analyser(page, CARTES)
    expect(page.locator(".carte")).to_have_count(4)
    verifier_axe(page)
    page.get_by_role("button", name="Autre…").first.click()
    expect(page.get_by_role("dialog", name="Votre réponse")).to_be_visible()
    verifier_axe(page)


@pytest.mark.parametrize("largeur", [320, 640])  # 640 : un écran de 1280 zoomé à 200 %
def test_pas_de_defilement_horizontal(page, largeur):
    page.set_viewport_size({"width": largeur, "height": 640})
    longue = {**CARTES[0], "texte": "Anticonstitutionnellement" * 3}
    analyser(page, [longue, *CARTES])
    expect(page.locator(".carte")).to_have_count(5)
    deborde = "document.documentElement.scrollWidth > document.documentElement.clientWidth"
    assert not page.evaluate(deborde)
    for bouton in page.locator("button:visible, .bouton:visible").all():
        assert bouton.bounding_box()["height"] >= 60

    page.get_by_role("button", name="Je ne sais pas").first.click()
    dialogue = page.get_by_role("dialog")
    expect(dialogue).to_be_visible()
    assert not dialogue.evaluate("e => e.scrollWidth > e.clientWidth")


def test_police_servie_par_sayli(page):
    demandes = []
    page.on("request", lambda demande: demandes.append(demande.url))
    page.reload()
    page.evaluate("document.fonts.ready.then(() => true)")
    assert page.evaluate("document.fonts.check('20px \"Atkinson Hyperlegible\"')")
    origine = page.evaluate("location.origin")
    assert all(url.startswith(origine) for url in demandes), demandes
    assert any(url.endswith(".woff2") for url in demandes)
