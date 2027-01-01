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
ROUGE = "rgb(180, 35, 24)"  # #B42318, le bouton micro
# Une carte de chaque type, phrases inventées, comme l'API les renvoie.
CARTES = [
    {"texte": "Tu viens demain ?", "type_affiche": "question", "boutons": BOUTONS},
    {"texte": "Ferme la fenêtre.", "type_affiche": "consigne", "boutons": ["D'accord", "Autre…"]},
    {"texte": "Le bus passe à 9 heures.", "type_affiche": "info", "boutons": ["Ok", "Autre…"]},
    {
        "texte": "Ah ouais, carrément.",
        "type_affiche": "hors_categorie",
        "boutons": ["Haha", "Autre…"],
    },
]
RENDEZ_VOUS = {
    "texte": "Votre rendez-vous est le 14 janvier 2030 à 14 h 30, salle 3.",
    "type_affiche": "info",
    "boutons": ["Merci", "Autre…"],
}
# Une fausse voix française : elle note ce qui est dit, sans aucun son.
FAUSSE_VOIX = """
window.dits = [];
window.vibrations = [];
navigator.vibrate = (motif) => window.vibrations.push(motif);
window.voixLocale = true;
window.SpeechSynthesisUtterance = class { constructor(texte) { this.text = texte; } };
Object.defineProperty(window, "speechSynthesis", { value: {
  getVoices: () => [{ lang: "fr-FR", localService: window.voixLocale }],
  cancel() {},
  speak(enonce) {
    window.dits.push(enonce.text);
    setTimeout(() => { enonce.onstart(); enonce.onend(); }, 0);
  },
} });
"""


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
    onglet.add_init_script(FAUSSE_VOIX)
    onglet.goto(adresse)
    yield onglet
    onglet.close()


def tabuler_jusqu_a(page, cible, maximum=25):
    """Appuie sur Tab jusqu'à la cible : échoue si le clavier ne peut pas l'atteindre."""
    for _ in range(maximum):
        page.keyboard.press("Tab")
        if cible.evaluate("e => e === document.activeElement"):
            return
    pytest.fail(f"Élément impossible à atteindre au clavier en {maximum} appuis sur Tab.")


def verifier_focus_visible(cible):
    assert cible.evaluate("e => getComputedStyle(e).outlineStyle") == "solid"


def analyser_au_clavier(page):
    """Ouvre les réglages, écrit la phrase et l'envoie avec Entrée, sans souris."""
    reglages = page.get_by_role("button", name="Réglages")
    tabuler_jusqu_a(page, reglages)
    verifier_focus_visible(reglages)
    page.keyboard.press("Enter")
    champ = page.get_by_label("Une phrase de la personne")
    tabuler_jusqu_a(page, champ)
    verifier_focus_visible(champ)
    page.keyboard.type(PHRASE)
    with page.expect_response("**/analyser") as reponse:
        page.keyboard.press("Enter")
    assert reponse.value.status == 200


def verifier_axe(page):
    resultat = axe_sync.Axe().run(page).response
    assert resultat["passes"], "axe n'a contrôlé aucune règle."
    violations = [
        f"{v['id']} ({v['impact']}) : {[n['target'] for n in v['nodes']]}"
        for v in resultat["violations"]
    ]
    assert not violations, "\n".join(violations)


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
    reponses = carte.get_by_role("group", name="Réponses possibles")
    expect(reponses.get_by_role("button")).to_have_text(["Oui", "Non", "Je ne sais pas", "Plus…"])
    expect(page.get_by_role("status")).to_have_text("1 carte.")


def test_repondre_au_clavier(page):
    analyser_au_clavier(page)
    boutons = page.locator("#cartes .reponses").get_by_role("button")
    plus = boutons.filter(has_text="Plus…")
    tabuler_jusqu_a(page, plus)
    page.keyboard.press("Enter")
    # Chaque réponse dépliée est atteinte par Tab, avec un focus visible.
    for nom in ("Une minute", "Autre…"):
        bouton = boutons.filter(has_text=nom)
        tabuler_jusqu_a(page, bouton)
        verifier_focus_visible(bouton)
    page.keyboard.press("Shift+Tab")

    # Entrée envoie ma réponse. Le bouton disparaît : le focus passe à ma bulle.
    page.keyboard.press("Enter")
    expect(page.locator(".bulle-texte")).to_have_text("Une minute")
    expect(page.locator(".bulle")).to_be_focused()


def test_axe_aucune_violation(page):
    verifier_axe(page)  # page d'accueil

    analyser_au_clavier(page)
    premier = page.locator("#cartes").get_by_role("button").first
    expect(premier).to_be_visible()
    verifier_axe(page)  # page avec une carte

    tabuler_jusqu_a(page, premier)
    page.keyboard.press("Enter")
    expect(page.locator(".bulle-mention")).to_be_visible()
    verifier_axe(page)  # avec ma réponse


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
    ecoute = page.locator("header #ecoute")
    micro = page.locator("#enregistrer")
    expect(niveau).to_be_hidden()
    expect(temps).to_be_hidden()
    expect(micro).to_have_css("background-color", ROUGE)
    expect(micro.locator(".icone-stop")).to_be_hidden()

    page.get_by_role("button", name="Écouter").click()
    expect(micro).to_have_text("Arrêter")
    expect(micro).to_have_css("background-color", ROUGE)
    expect(micro.locator(".icone-stop")).to_be_visible()
    expect(temps).to_have_text(re.compile(r"^0:0[1-9]$"))  # le temps avance
    expect(ecoute).to_contain_text("J'écoute ·")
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
    expect(micro).to_have_text("Écouter")
    expect(micro.locator(".icone-stop")).to_be_hidden()
    expect(etat).to_contain_text("Je n'ai rien entendu.")


# --- Design : types, attente, erreurs, mode sombre, petit écran ---


def analyser(page, cartes, statut=200):
    """Affiche ces cartes : la réponse de l'API est remplacée, le modèle ne sert pas ici."""
    page.unroute("**/analyser")
    page.route("**/analyser", lambda route: route.fulfill(json=cartes, status=statut))
    page.get_by_role("button", name="Réglages").click()
    page.get_by_label("Une phrase de la personne").fill(PHRASE)
    page.get_by_role("button", name="Analyser").click()


def test_chaque_type_a_son_nom_sa_couleur_et_sa_bordure(page):
    analyser(page, CARTES)
    noms = page.locator(".carte-etiquette")
    expect(noms).to_have_text(["Question", "Consigne", "Info", "Discussion"])
    assert page.locator(".carte").last.get_attribute("data-type") == "hors_categorie"

    styles = page.locator(".carte").evaluate_all(
        "cartes => cartes.map(c => [getComputedStyle(c).borderLeftStyle,"
        " getComputedStyle(c).borderLeftColor])"
    )
    assert [bordure for bordure, _ in styles] == ["solid", "double", "dashed", "dotted"]
    assert len({couleur for _, couleur in styles}) == 4


def test_la_page_montre_le_type_affiche_pas_celui_du_modele(page):
    """T67 : le modèle dit « question », mais la carte est montrée comme une info."""
    analyser(page, [{**CARTES[2], "etiquette": "question"}])
    carte = page.locator(".carte")
    expect(carte.locator(".carte-etiquette")).to_have_text("Info")
    expect(carte.locator(".bandeau")).to_have_count(0)
    assert page.evaluate("vibrations") == []


def test_message_d_attente_puis_rien_entendu(page):
    en_attente = []
    page.route("**/analyser", en_attente.append)  # la réponse attend qu'on la donne
    page.get_by_role("button", name="Réglages").click()
    page.get_by_label("Une phrase de la personne").fill(PHRASE)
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


def position_stable(page):
    """Attend que la page ait fini de défiler, puis renvoie sa position.

    Pas de wait_for_function : il passe par eval, que la CSP de Sayli interdit.
    """
    avant = None
    for _ in range(50):
        position = page.evaluate("scrollY")
        if position == avant:
            return position
        avant = position
        page.wait_for_timeout(100)
    pytest.fail("La page défile encore après 5 secondes.")


def test_le_fil_descend_sauf_si_on_est_remontee_lire(page):
    page.emulate_media(reduced_motion="reduce")
    page.set_viewport_size({"width": 390, "height": 700})
    analyser(page, CARTES)
    cartes = page.locator(".carte")
    suite = page.get_by_role("button", name="Voir la suite")
    expect(cartes.last).to_be_in_viewport(ratio=0.9)
    analyser(page, CARTES)  # rouvrir un panneau ne fait pas remonter la page
    expect(cartes).to_have_count(8)
    expect(cartes.last).to_be_in_viewport(ratio=0.9)
    expect(suite).to_be_hidden()

    page.mouse.move(200, 300)
    page.mouse.wheel(0, -500)
    expect(cartes.last).not_to_be_in_viewport()
    avant = position_stable(page)
    analyser(page, [RENDEZ_VOUS])
    expect(suite).to_be_visible()
    assert page.evaluate("scrollY") == avant
    suite.click()
    expect(cartes.last).to_be_in_viewport(ratio=0.9)
    expect(suite).to_be_hidden()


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

    # axe contrôle aussi les contrastes : accueil, cartes, puis chaque fenêtre.
    verifier_axe(page)
    analyser(page, CARTES)
    expect(page.locator(".carte")).to_have_count(4)
    verifier_axe(page)
    for ouvrir in ("Mes phrases…", "À faire", "Réglages", "Montrer"):
        page.get_by_role("button", name=ouvrir, exact=True).click()
        expect(page.get_by_role("dialog")).to_be_visible()
        verifier_axe(page)
        page.keyboard.press("Escape")


@pytest.mark.parametrize("largeur", [320, 640])  # 640 : un écran de 1280 zoomé à 200 %
def test_pas_de_defilement_horizontal(page, largeur):
    page.set_viewport_size({"width": largeur, "height": 640})
    longue = {**CARTES[0], "texte": "Anticonstitutionnellement" * 3}
    analyser(page, [longue, RENDEZ_VOUS, *CARTES])
    expect(page.locator(".carte")).to_have_count(6)
    deborde = "document.documentElement.scrollWidth > document.documentElement.clientWidth"
    assert not page.evaluate(deborde)
    for bouton in page.locator("button:visible, .bouton:visible").all():
        boite = bouton.bounding_box()
        assert boite["height"] >= 44 and boite["width"] >= 44

    for ouvrir in ("Mes phrases…", "À faire", "Réglages", "Montrer"):
        page.get_by_role("button", name=ouvrir, exact=True).click()
        dialogue = page.get_by_role("dialog")
        expect(dialogue).to_be_visible()
        assert not dialogue.evaluate("e => e.scrollWidth > e.clientWidth")
        page.keyboard.press("Escape")


def test_police_servie_par_sayli(page):
    demandes = []
    page.on("request", lambda demande: demandes.append(demande.url))
    page.reload()
    page.evaluate("document.fonts.ready.then(() => true)")
    assert page.evaluate("document.fonts.check('20px \"Atkinson Hyperlegible\"')")
    origine = page.evaluate("location.origin")
    assert all(url.startswith(origine) for url in demandes), demandes
    assert any(url.endswith(".woff2") for url in demandes)


# --- La conversation : répondre, dire, montrer, garder dans le téléphone ---


def test_ma_reponse_est_une_bulle_a_droite_dite_a_voix_haute(page):
    analyser(page, CARTES[:1])
    page.get_by_role("button", name="Oui", exact=True).click()
    bulle = page.locator(".bulle")
    expect(bulle.locator(".bulle-texte")).to_have_text("Oui")
    expect(bulle.locator(".bulle-mention")).to_have_text("dit à voix haute")
    assert page.evaluate("dits") == ["Oui"]
    carte, reponse = page.locator(".carte").bounding_box(), bulle.bounding_box()
    assert reponse["x"] > carte["x"]
    fil = page.locator("#cartes").bounding_box()
    assert reponse["x"] + reponse["width"] == pytest.approx(fil["x"] + fil["width"], abs=1)


def test_voix_coupee_et_reglage_memorise(page):
    page.get_by_role("button", name="Réglages").click()
    page.get_by_label("Dire mes réponses à voix haute").uncheck()
    page.reload()
    analyser(page, CARTES[:1])
    page.get_by_role("button", name="Oui", exact=True).click()
    expect(page.locator(".bulle-texte")).to_have_text("Oui")
    expect(page.locator(".bulle-mention")).to_have_count(0)
    assert page.evaluate("dits") == []


@pytest.mark.parametrize("cas", ["voixLocale = false", "delete window.SpeechSynthesisUtterance"])
def test_sans_voix_dans_l_appareil_la_bulle_suffit(page, cas):
    """Une voix en ligne enverrait le texte à un serveur : elle n'est jamais utilisée."""
    page.evaluate(cas)
    analyser(page, CARTES[:1])
    page.get_by_role("button", name="Oui", exact=True).click()
    expect(page.locator(".bulle-texte")).to_have_text("Oui")
    assert page.evaluate("dits") == []


def test_ecrire_et_autre_disent_mon_message(page):
    analyser(page, CARTES[:1])
    demandes = []
    page.on("request", lambda demande: demandes.append(demande.url))
    page.get_by_role("button", name="Plus…").click()
    page.get_by_role("button", name="Autre…").click()
    champ = page.get_by_label("Votre message")
    expect(champ).to_be_focused()
    champ.fill("Je viens avec ma sœur.")
    page.keyboard.press("Enter")
    expect(page.locator(".bulle-texte")).to_have_text("Je viens avec ma sœur.")
    expect(page.locator(".bulle-mention")).to_be_visible()
    assert page.evaluate("dits") == ["Je viens avec ma sœur."]
    assert demandes == []  # mon message ne part pas au serveur
    expect(page.locator(".carte")).to_have_class(re.compile("repondue"))


def test_alerte_question(page):
    page.emulate_media(reduced_motion="reduce")
    analyser(page, CARTES[1:2])
    expect(page.locator(".carte")).to_have_count(1)
    assert page.evaluate("vibrations") == []

    analyser(page, CARTES[:1])
    carte = page.locator(".carte").last
    expect(carte.locator(".bandeau")).to_have_text("On vous pose une question")
    expect(page.locator("[aria-live='assertive']")).to_have_text("On vous pose une question.")
    assert page.evaluate("vibrations") == [[120, 60, 120]]
    expect(carte).to_have_css("animation-name", "none")
    halo = re.compile(r"rgba\(47, 91, 234")
    expect(carte).to_have_css("box-shadow", halo)
    page.emulate_media(reduced_motion="no-preference")
    expect(carte).to_have_css("animation-name", "halo")

    carte.get_by_role("button", name="Oui", exact=True).click()
    expect(carte).not_to_have_css("box-shadow", halo)  # le halo s'éteint quand on a répondu


def test_infos_cles_et_calendrier(page):
    analyser(page, [RENDEZ_VOUS, CARTES[2]])
    carte = page.locator(".carte").first
    expect(carte.locator(".carte-texte")).to_have_text(RENDEZ_VOUS["texte"])  # jamais réécrit
    expect(carte.locator("mark")).to_have_text(["14 janvier 2030", "14 h 30", "salle 3"])
    expect(carte).to_contain_text("lundi 14 janvier 2030 à 14 h 30")
    expect(carte.locator(".avertissement")).to_have_count(0)  # aucun jour écrit, rien à signaler
    # Une heure sans date : pas de bouton calendrier.
    calendrier = page.get_by_role("button", name="Ajouter au calendrier")
    expect(calendrier).to_have_count(1)

    with page.expect_download() as telechargement:
        calendrier.click()
    assert telechargement.value.suggested_filename.endswith(".ics")
    fini = carte.get_by_role("button", name="Ajouté ✓")
    expect(fini).to_be_disabled()
    contenu = telechargement.value.path().read_bytes().decode("utf-8")
    assert all(len(ligne.encode()) <= 75 for ligne in contenu.split("\r\n"))
    assert "DTSTART:20300114T143000\r\n" in contenu
    assert "SUMMARY:Votre rendez-vous est le 14 janvier 2030" in contenu


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [  # comme si on était le vendredi 1er janvier 2027
        ("Revenez mardi 14 h 30.", "mardi 5 janvier 2027 à 14 h 30"),
        ("Revenez mardi 12 à 9h.", "mardi 12 janvier 2027 à 9 h 00"),
        ("Demain à 8 heures et demie.", "samedi 2 janvier 2027 à 8 h 30"),
        ("Le 05/02 à 14:05.", "vendredi 5 février 2027 à 14 h 05"),
        ("Le 3 août à 3 heures de l'après-midi.", "mardi 3 août 2027 à 15 h 00"),
        ("Prenez-le dans 2 heures, puis lundi.", "lundi 4 janvier 2027"),
        ("Mardi, le 12 janvier.", "mardi 12 janvier 2027"),
        ("Le 1er mars.", "lundi 1er mars 2027"),
        ("Prenez 1/2 comprimé.", None),
        ("Il est passé mardi dernier.", None),
        ("Le 31 février.", None),
        ("Le surlendemain.", None),
    ],
)
def test_dates_comprises(page, texte, attendu):
    resultat = page.evaluate(
        "t => { const r = trouverRendezVous(t, new Date(2027, 0, 1, 15));"
        " return r && direRendezVous(r); }",
        texte,
    )
    assert resultat == attendu


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [  # comme si on était le vendredi 1er janvier 2027
        ("Mardi 14 janvier à 14 h 30.", "Attention : le 14 janvier 2027 est un jeudi."),
        ("Lundi 14/01.", "Attention : le 14 janvier 2027 est un jeudi."),
        ("Mardi 1er avril.", "Attention : le 1er avril 2027 est un jeudi."),
        ("Jeudi 14 janvier à 14 h 30.", None),
        ("Le 14 janvier.", None),
        ("Mardi à 9 h.", None),
    ],
)
def test_jour_ecrit_qui_ne_correspond_pas(page, texte, attendu):
    resultat = page.evaluate(
        "t => avertirMauvaisJour(trouverRendezVous(t, new Date(2027, 0, 1, 15)))", texte
    )
    assert resultat == attendu


def test_avertissement_affiche_et_calendrier_utilisable(page):
    # Le 14 janvier 2030 est un lundi.
    texte = "Votre rendez-vous est mardi 14 janvier 2030 à 14 h 30."
    analyser(page, [{**RENDEZ_VOUS, "texte": texte}])
    expect(page.locator(".avertissement")).to_have_text(
        "Attention : le 14 janvier 2030 est un lundi."
    )
    verifier_axe(page)
    with page.expect_download():
        page.get_by_role("button", name="Ajouter au calendrier").click()


def test_consigne_ajoutee_a_ma_liste(page):
    analyser(page, CARTES)
    ajouter = page.get_by_role("button", name="Ajouter à ma liste")
    expect(ajouter).to_have_count(1)  # seulement sur la consigne
    ajouter.click()
    expect(page.get_by_role("button", name="Ajouté ✓")).to_be_disabled()
    page.reload()  # la liste reste, la conversation non
    expect(page.locator(".carte")).to_have_count(0)
    gardes = page.evaluate("JSON.stringify(localStorage)")
    assert "Ferme la fenêtre." in gardes and CARTES[0]["texte"] not in gardes

    page.get_by_role("button", name="À faire 1").click()
    coche = page.get_by_role("checkbox", name="Ferme la fenêtre.")
    coche.check()
    expect(page.locator("#nombre-afaire")).to_be_hidden()
    verifier_axe(page)
    page.reload()
    page.get_by_role("button", name="À faire").click()
    expect(coche).to_be_checked()
    page.get_by_role("button", name="Supprimer : Ferme la fenêtre.").click()
    expect(coche).to_have_count(0)
    assert page.evaluate("localStorage.getItem('sayli.afaire')") == "[]"


def test_mes_phrases_ajouter_dire_supprimer(page):
    puces = page.locator("#puces").get_by_role("button")
    expect(puces).to_have_count(4)  # 3 phrases et « Mes phrases… »
    puces.last.click()
    page.get_by_label("Nouvelle phrase").fill("J'ai rendez-vous avec le médecin.")
    page.get_by_role("button", name="Ajouter une phrase").click()
    page.reload()
    page.get_by_role("button", name="Mes phrases…").click()
    lignes = page.locator("#liste-phrases li")
    expect(lignes).to_have_count(4)
    page.get_by_role("button", name="Dire à voix haute : J'ai rendez-vous").click()
    expect(page.locator(".bulle-texte")).to_have_text("J'ai rendez-vous avec le médecin.")
    assert page.evaluate("dits") == ["J'ai rendez-vous avec le médecin."]

    page.get_by_role("button", name="Mes phrases…").click()
    page.get_by_role("button", name="Supprimer : Je suis sourde").click()
    expect(lignes).to_have_count(3)
    page.keyboard.press("Escape")
    expect(puces.nth(2)).to_have_text("J'ai rendez-vous avec le médecin.")


def test_montrer_puis_ajouter_la_reponse_ecrite(page):
    page.emulate_media(color_scheme="dark")
    page.get_by_role("button", name="Mes phrases…").click()
    page.get_by_role("button", name="Montrer : Parlez plus lentement").click()
    ecran = page.get_by_role("dialog", name="Parlez plus lentement")
    expect(ecran).to_have_css("background-color", "rgb(255, 255, 255)")  # blanc, même en sombre
    phrase = page.locator("#phrase-montree")
    expect(phrase).to_have_css("font-size", "40px")
    page.get_by_role("button", name="Agrandir la phrase").click()
    expect(phrase).to_have_css("font-size", "52px")
    page.get_by_role("button", name="Dire à voix haute", exact=True).click()
    expect(ecran.get_by_role("status")).to_have_text("Dit à voix haute")

    page.get_by_label("À vous : écrivez votre réponse ici").fill("Le docteur arrive.")
    verifier_axe(page)
    page.get_by_role("button", name="Ajouter à la conversation").click()
    expect(ecran).to_be_hidden()
    carte = page.locator(".carte")
    expect(carte.locator(".carte-etiquette")).to_have_text("Écrit par la personne")
    expect(carte.locator(".carte-texte")).to_have_text("Le docteur arrive.")
    verifier_axe(page)


def test_montrer_ma_derniere_reponse(page):
    page.locator("#puces").get_by_role("button").nth(1).click()
    page.get_by_role("button", name="Montrer", exact=True).click()
    expect(page.locator("#phrase-montree")).to_have_text("Parlez plus lentement, s'il vous plaît")
    page.get_by_role("button", name="Fermer").click()
    expect(page.get_by_role("dialog")).to_be_hidden()


def test_ma_voix_ne_revient_pas_dans_l_enregistrement(page):
    """Pendant que le téléphone parle, le micro est en pause, puis il reprend."""
    page.evaluate(FAUX_MICRO)
    page.evaluate("speechSynthesis.speak = (enonce) => { window.enonce = enonce; }")
    page.get_by_role("button", name="Écouter").click()
    expect(page.locator("#enregistrer")).to_have_text("Arrêter")
    page.locator("#puces").get_by_role("button").first.click()
    page.evaluate("enonce.onstart()")
    assert page.evaluate("enregistreur.state") == "paused"
    page.evaluate("enonce.onend()")
    assert page.evaluate("enregistreur.state") == "recording"


def test_taille_du_texte_memorisee(page):
    page.set_viewport_size({"width": 390, "height": 844})
    taille = "parseFloat(getComputedStyle(document.documentElement).fontSize)"
    assert page.evaluate(taille) == 20
    page.get_by_role("button", name="Réglages").click()
    page.get_by_role("button", name="Texte plus petit").click()
    assert page.evaluate(taille) == 18
    for _ in range(6):
        page.get_by_role("button", name="Texte plus grand").click()
    page.reload()
    assert page.evaluate(taille) == 32
    analyser(page, [RENDEZ_VOUS, *CARTES])
    assert not page.evaluate(
        "document.documentElement.scrollWidth > document.documentElement.clientWidth"
    )


# --- Comme une messagerie : peu de boutons, et des cartes courtes après la réponse ---

VOUS = "Vous pouvez répéter ?"
COMPLETES = [
    {
        "texte": "Vous avez mal depuis hier ?",
        "type_affiche": "question",
        "boutons": ["Oui", "Non", "Je ne sais pas", "Une minute", "Autre…", VOUS],
    },
    {
        "texte": "Retirez votre manteau.",
        "type_affiche": "consigne",
        "boutons": ["D'accord", "Je m'en occupe", "Pas maintenant", "Autre…", VOUS],
    },
    {
        "texte": "Le docteur a du retard.",
        "type_affiche": "info",
        "boutons": ["Ah bon ?", "Ah mince", "Je vois", "D'accord", "Autre…", VOUS],
    },
]


def test_trois_puces_sur_une_ligne_et_plus(page):
    page.set_viewport_size({"width": 390, "height": 844})
    analyser(page, COMPLETES)
    expect(page.locator(".carte")).to_have_count(3)
    attendues = [
        ["Oui", "Non", "Je ne sais pas"],
        ["D'accord", "Je m'en occupe", "Pas maintenant"],
        ["D'accord", "Je vois", "Ah bon ?"],
    ]
    for carte, noms in zip(page.locator(".carte").all(), attendues, strict=True):
        boutons = carte.locator(".reponses").get_by_role("button")
        expect(boutons).to_have_text([*noms, "Plus…"])
        assert len({b.bounding_box()["y"] for b in boutons.all()[:3]}) == 1  # une seule ligne

    info = page.locator(".carte").last
    plus = info.get_by_role("button", name="Plus…")
    expect(plus).to_have_attribute("aria-expanded", "false")
    plus.click()
    visibles = info.locator(".reponses").get_by_role("button")
    expect(visibles).to_have_text([*attendues[2], "Moins", "Ah mince", "Autre…"])
    verifier_axe(page)
    info.get_by_role("button", name="Moins").click()
    expect(visibles).to_have_count(4)


def test_la_carte_se_compacte_quand_je_reponds(page):
    analyser(page, COMPLETES)
    expect(page.locator(".carte")).to_have_count(3)
    question, consigne, info = page.locator(".carte").all()
    avant = question.bounding_box()["height"]
    question.get_by_role("button", name="Oui", exact=True).click()
    expect(question.get_by_role("button")).to_have_count(0)
    expect(question.locator(":scope > *")).to_have_count(2)  # l'étiquette et le texte
    assert question.bounding_box()["height"] < avant
    # Ma bulle est juste sous la carte, même si d'autres cartes suivent.
    expect(page.locator(".carte + .bulle")).to_have_count(1)
    ordre = page.locator("#cartes > *").evaluate_all("l => l.map(e => e.classList[0])")
    assert ordre == ["carte", "bulle", "carte", "carte"]
    # Les cartes sans réponse gardent leurs boutons.
    for carte in (consigne, info):
        expect(carte.get_by_role("button", name="Plus…")).to_be_visible()
    verifier_axe(page)


def test_repeter_est_dans_la_barre_du_bas(page):
    analyser(page, COMPLETES)
    repeter = page.get_by_role("button", name=VOUS)
    expect(repeter).to_have_count(1)  # plus sur les cartes
    expect(page.locator(".barre").get_by_role("button", name=VOUS)).to_be_visible()
    repeter.click()
    derniere = page.locator(".carte").last
    expect(derniere.get_by_role("button")).to_have_count(0)
    expect(page.locator(".carte").first.get_by_role("button", name="Plus…")).to_be_visible()
    expect(page.locator("#cartes > *").last.locator(".bulle-texte")).to_have_text(VOUS)
    expect(page.locator(".bulle-mention")).to_have_text("dit à voix haute")
    assert page.evaluate("dits") == [VOUS]

    # Une deuxième fois : la carte a déjà sa réponse, la bulle va à la fin.
    repeter.click()
    expect(page.locator(".bulle")).to_have_count(2)
    # Au « tu », le bouton suit la dernière carte.
    analyser(page, [{**CARTES[0], "boutons": BOUTONS}])
    expect(page.locator("#repeter")).to_have_text("Tu peux répéter ?")


def test_bas_de_page_discret(page):
    page.set_viewport_size({"width": 390, "height": 844})
    analyser(page, COMPLETES)
    etat = page.get_by_role("status")
    expect(etat).to_have_text("3 cartes.")  # lu par le lecteur d'écran…
    assert etat.bounding_box()["height"] <= 1  # …mais pas affiché
    assert page.locator(".barre").bounding_box()["height"] < 150

    puces = page.locator("#puces")
    expect(puces).to_have_css("scrollbar-width", "none")
    derniere = puces.get_by_role("button").last
    expect(derniere).not_to_be_in_viewport()
    tabuler_jusqu_a(page, derniere, maximum=40)
    expect(derniere).to_be_in_viewport(ratio=0.9)  # le clavier fait défiler
    puces.evaluate("e => { e.scrollLeft = 0; }")
    puces.hover()
    page.mouse.wheel(0, 2000)
    expect(derniere).to_be_in_viewport(ratio=0.9)  # la molette aussi


def test_colonne_centree_sur_ordinateur(page):
    page.set_viewport_size({"width": 1280, "height": 800})
    boite = page.locator("body").bounding_box()
    assert boite["width"] == 640
    assert boite["x"] == pytest.approx((1280 - 640) / 2, abs=10)
