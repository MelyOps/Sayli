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
BLEU = "rgb(47, 91, 234)"
BOUTONS = ["Oui", "Non", "Je ne sais pas", "Une minute", "Autre…", "Tu peux répéter ?"]
ROUGE = "rgb(180, 35, 24)"  # #B42318, pendant l'enregistrement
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


def analyser(page, cartes, statut=200):
    """Affiche ces cartes : la réponse de l'API est remplacée, le modèle ne sert pas ici."""
    page.unroute("**/analyser")
    page.route("**/analyser", lambda route: route.fulfill(json=cartes, status=statut))
    avant = page.locator(".carte").count()
    page.get_by_label("Ou écrivez une phrase").fill(PHRASE)
    page.get_by_role("button", name="Analyser").click()
    if statut == 200:
        expect(page.locator(".carte")).to_have_count(avant + len(cartes))


def ouvrir(page, onglet):
    page.get_by_role("tab", name=onglet).click()
    expect(page.get_by_role("tabpanel", name=onglet)).to_be_visible()


def verifier_axe(page):
    resultat = axe_sync.Axe().run(page).response
    assert resultat["passes"], "axe n'a contrôlé aucune règle."
    violations = [
        f"{v['id']} ({v['impact']}) : {[n['target'] for n in v['nodes']]}"
        for v in resultat["violations"]
    ]
    assert not violations, "\n".join(violations)


# --- Écouter : la page principale ---


def test_on_peut_analyser_des_l_ouverture(page):
    """La vraie API : une phrase écrite, Entrée, une carte."""
    zone = page.locator("#cartes[aria-live='polite']")
    expect(zone).to_be_empty()  # la zone existe avant les cartes : sinon rien n'est annoncé
    for nom in ("Enregistrer", "Analyser", "Essayer un exemple"):
        expect(page.get_by_role("button", name=nom)).to_be_visible()
    expect(page.get_by_text("Envoyer un fichier audio")).to_be_visible()
    expect(page.get_by_text("L'audio n'est jamais gardé")).to_be_visible()
    champ = page.get_by_label("Ou écrivez une phrase")
    expect(champ).to_be_in_viewport()

    tabuler_jusqu_a(page, champ)
    verifier_focus_visible(champ)
    page.keyboard.type(PHRASE)
    page.keyboard.press("Enter")
    carte = zone.get_by_role("article")
    expect(carte).to_have_count(1)
    expect(carte.locator(".carte-texte")).to_have_text(PHRASE)
    expect(carte.get_by_role("heading", name="Question")).to_be_visible()
    expect(page.locator("#etat")).to_have_text("1 carte.")
    expect(champ).to_have_value("")


def test_essayer_un_exemple_donne_les_quatre_types(page):
    """La vraie API, avec la scène inventée chez le médecin."""
    page.get_by_role("button", name="Essayer un exemple").click()
    etiquettes = page.locator(".etiquette")
    expect(etiquettes).to_have_text(["Discussion", "Info", "Consigne", "Question"])
    expect(page.locator("#resume")).to_have_text("1 question · 1 consigne · 1 info · 1 discussion")
    expect(page.locator("mark")).to_have_count(3)  # la date, l'heure et la salle
    expect(page.locator(".avertissement")).to_have_count(0)  # le jour correspond à la date
    verifier_axe(page)


@pytest.mark.parametrize("jour", range(1, 32))
def test_l_exemple_a_toujours_une_date_juste(page, jour):
    resultat = page.evaluate(
        "j => { const jour = new Date(2026, 11, j);"
        " const r = trouverRendezVous(phraseExemple(jour), jour);"
        " return [r.mauvaisJour, r.avecHeure, r.lieu, r.date > jour, r.date.getDay()]; }",
        jour,
    )
    assert resultat[:4] == [False, True, "salle 3", True]
    assert resultat[4] not in (0, 6)


def test_chaque_type_a_son_nom_son_icone_et_sa_couleur(page):
    analyser(page, CARTES)
    etiquettes = page.locator(".etiquette")
    expect(etiquettes).to_have_text(["Question", "Consigne", "Info", "Discussion"])
    expect(page.locator(".etiquette svg")).to_have_count(4)
    dessins = page.locator(".etiquette use").evaluate_all("l => l.map(u => u.href.baseVal)")
    couleurs = etiquettes.evaluate_all("l => l.map(e => getComputedStyle(e).color)")
    assert len(set(dessins)) == 4 and len(set(couleurs)) == 4


def test_la_page_montre_le_type_affiche_pas_celui_du_modele(page):
    """T67 : le modèle dit « question », mais la carte est montrée comme une info."""
    analyser(page, [{**CARTES[2], "etiquette": "question"}])
    expect(page.locator(".etiquette")).to_have_text("Info")
    expect(page.locator(".bandeau")).to_have_count(0)
    assert page.evaluate("vibrations") == []


def test_repondre_affiche_repondu_et_le_dit(page):
    analyser(page, COMPLETES)
    carte = page.locator(".carte").first
    carte.get_by_role("button", name="Oui", exact=True).click()
    expect(carte.locator(".trace")).to_have_text("Répondu : Oui · dit à voix haute")
    assert page.evaluate("dits") == ["Oui"]
    # Je peux changer d'avis : la carte garde la dernière réponse.
    carte.get_by_role("button", name="Non", exact=True).click()
    expect(carte.locator(".trace")).to_have_text("Répondu : Non · dit à voix haute")
    expect(carte.locator(".choisie")).to_have_text("Non")
    expect(page.locator(".trace:visible")).to_have_count(1)
    verifier_axe(page)


@pytest.mark.parametrize("cas", ["voixLocale = false", "delete window.SpeechSynthesisUtterance"])
def test_sans_voix_dans_l_appareil_la_page_le_dit(page, cas):
    """Une voix en ligne enverrait le texte à un serveur : elle n'est jamais utilisée."""
    page.evaluate(cas)
    analyser(page, COMPLETES[:1])
    page.get_by_role("button", name="Oui", exact=True).click()
    expect(page.locator(".trace")).to_have_text(
        "Répondu : Oui · pas dit : pas de voix française ici"
    )
    page.get_by_role("button", name=VOUS).click()
    expect(page.locator("#avis")).to_contain_text("pas de voix française")
    assert page.evaluate("dits") == []


def test_trois_reponses_puis_plus(page):
    analyser(page, COMPLETES)
    attendues = [
        ["Oui", "Non", "Je ne sais pas"],
        ["D'accord", "Je m'en occupe", "Pas maintenant"],
        ["D'accord", "Je vois", "Ah bon ?"],
    ]
    for rang, noms in enumerate(attendues):
        groupe = page.get_by_role("group", name="Réponses possibles").nth(rang)
        expect(groupe.get_by_role("button")).to_have_text([*noms, "Plus…"])
    plus = groupe.get_by_role("button", name="Plus…")
    expect(plus).to_have_attribute("aria-expanded", "false")
    plus.click()
    expect(groupe.get_by_role("button")).to_have_text(
        [*attendues[2], "Moins", "Ah mince", "Autre…"]
    )
    groupe.get_by_role("button", name="Moins").click()
    expect(groupe.get_by_role("button")).to_have_count(4)


def test_autre_repond_avec_mes_mots_au_clavier(page):
    analyser(page, COMPLETES[:1])
    demandes = []
    page.on("request", lambda demande: demandes.append(demande.url))
    for nom in ("Plus…", "Autre…"):
        bouton = page.get_by_role("button", name=nom)
        tabuler_jusqu_a(page, bouton)
        verifier_focus_visible(bouton)
        page.keyboard.press("Enter")
    expect(page.get_by_label("Votre réponse", exact=True)).to_be_focused()
    page.keyboard.type("Seulement le matin.")
    page.keyboard.press("Enter")
    expect(page.locator(".trace")).to_have_text("Répondu : Seulement le matin. · dit à voix haute")
    assert page.evaluate("dits") == ["Seulement le matin."]
    assert demandes == []  # ma réponse ne part pas au serveur


def test_alerte_question(page):
    page.emulate_media(reduced_motion="reduce")
    analyser(page, COMPLETES[1:])
    assert page.evaluate("vibrations") == []
    analyser(page, COMPLETES[:1])
    carte = page.locator(".carte").first  # les nouvelles cartes sont au début
    halo = re.compile(r"rgba\(47, 91, 234")
    expect(carte.locator(".bandeau")).to_have_text("On vous pose une question")
    expect(page.locator("[aria-live='assertive']")).to_have_text("On vous pose une question.")
    assert page.evaluate("vibrations") == [[120, 60, 120]]
    expect(carte).to_have_css("box-shadow", halo)
    expect(carte).to_have_css("animation-name", "none")
    page.emulate_media(reduced_motion="no-preference")
    expect(carte).to_have_css("animation-name", "halo")

    carte.get_by_role("button", name="Oui", exact=True).click()
    expect(carte).not_to_have_css("box-shadow", halo)
    expect(carte.locator(".bandeau")).to_have_count(0)


def test_resume_et_effacer(page):
    analyser(page, [COMPLETES[0], COMPLETES[0], COMPLETES[1], RENDEZ_VOUS])
    expect(page.locator("#resume")).to_have_text("2 questions · 1 consigne · 1 info")
    effacer = page.get_by_role("button", name="Effacer")
    page.once("dialog", lambda d: d.dismiss())
    effacer.click()
    expect(page.locator(".carte")).to_have_count(4)
    page.once("dialog", lambda d: d.accept())
    effacer.click()
    expect(page.locator(".carte")).to_have_count(0)
    expect(effacer).to_be_hidden()
    expect(page.locator("#aucune-carte")).to_be_visible()
    expect(page.get_by_role("tab", name="Rendez-vous")).to_have_text("Rendez-vous")


def test_repeter_est_un_seul_bouton_flottant(page):
    analyser(page, COMPLETES)
    repeter = page.get_by_role("button", name=VOUS)
    expect(repeter).to_have_count(1)
    expect(repeter).to_have_css("position", "fixed")
    repeter.click()
    expect(page.locator("#avis")).to_have_text(f"Dit à voix haute : {VOUS}")
    assert page.evaluate("dits") == [VOUS]
    analyser(page, [CARTES[0]])  # au « tu », le bouton suit la dernière carte
    expect(page.locator("#repeter")).to_have_text("Tu peux répéter ?")


def test_sur_telephone_la_page_va_aux_cartes(page):
    page.set_viewport_size({"width": 390, "height": 700})
    page.emulate_media(reduced_motion="reduce")
    analyser(page, COMPLETES)
    expect(page.get_by_role("heading", name="Cartes", exact=True)).to_be_in_viewport()
    expect(page.locator(".carte-texte").first).to_be_in_viewport()


def test_grille_de_une_a_trois_colonnes(page):
    analyser(page, COMPLETES)
    for largeur, colonnes in ((1440, 3), (900, 2), (390, 1)):
        page.set_viewport_size({"width": largeur, "height": 900})
        gauches = {c.bounding_box()["x"] for c in page.locator(".carte").all()}
        assert len(gauches) == colonnes, largeur


def test_message_d_attente_puis_rien_entendu(page):
    en_attente = []
    page.route("**/analyser", en_attente.append)  # la réponse attend qu'on la donne
    page.get_by_label("Ou écrivez une phrase").fill(PHRASE)
    with page.expect_request("**/analyser"):
        page.get_by_role("button", name="Analyser").click()
    etat = page.locator("#etat")
    expect(etat).to_have_text("Analyse en cours…")
    expect(etat).to_be_visible()
    en_attente[0].fulfill(json=[])
    expect(etat).to_contain_text("Je n'ai rien entendu.")


def test_erreur_claire_et_polie(page):
    analyser(page, {}, statut=500)
    expect(page.locator("#etat")).to_have_text(
        "Désolé, une erreur est survenue (500). Réessayez dans un instant."
    )
    expect(page.get_by_label("Ou écrivez une phrase")).to_have_value(PHRASE)  # rien n'est perdu
    verifier_axe(page)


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
    expect(page.locator("#etat")).to_have_text(
        "Je n'ai rien entendu. Vérifiez le micro, puis réessayez."
    )
    expect(page.locator("#cartes")).to_be_empty()


def test_micro_muet_signale_pendant_l_enregistrement(page):
    page.route("**/transcrire", lambda route: route.fulfill(json=[]))
    page.evaluate(FAUX_MICRO)
    etat = page.locator("#etat")
    niveau = page.locator("#niveau")
    temps = page.get_by_role("timer", name="Temps écoulé")
    ecoute = page.locator("#ecoute")
    micro = page.locator("#enregistrer")
    expect(niveau).to_be_hidden()
    expect(temps).to_be_hidden()
    expect(micro).to_have_css("background-color", BLEU)
    expect(micro.locator(".icone-stop")).to_be_hidden()

    page.get_by_role("button", name="Enregistrer").click()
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
    expect(micro).to_have_text("Enregistrer")
    expect(micro.locator(".icone-stop")).to_be_hidden()
    expect(etat).to_contain_text("Je n'ai rien entendu.")


def test_ma_voix_ne_revient_pas_dans_l_enregistrement(page):
    """Pendant que l'appareil parle, le micro est en pause, puis il reprend."""
    page.evaluate(FAUX_MICRO)
    page.evaluate("speechSynthesis.speak = (enonce) => { window.enonce = enonce; }")
    page.get_by_role("button", name="Enregistrer").click()
    expect(page.locator("#enregistrer")).to_have_text("Arrêter")
    page.get_by_role("button", name=VOUS).click()
    page.evaluate("enonce.onstart()")
    assert page.evaluate("enregistreur.state") == "paused"
    page.evaluate("enonce.onend()")
    assert page.evaluate("enregistreur.state") == "recording"


# --- Onglets ---


def test_onglets_au_clavier(page):
    onglets = page.get_by_role("tablist").get_by_role("tab")
    expect(onglets).to_have_text(["Écouter", "Mes phrases", "Rendez-vous", "À faire"])
    tabuler_jusqu_a(page, onglets.first)
    verifier_focus_visible(onglets.first)
    for touche, rang in (("ArrowRight", 1), ("End", 3), ("ArrowRight", 0), ("ArrowLeft", 3)):
        page.keyboard.press(touche)
        expect(onglets.nth(rang)).to_be_focused()
        expect(onglets.nth(rang)).to_have_attribute("aria-selected", "true")
        expect(page.get_by_role("tab", selected=True)).to_have_count(1)
        expect(page.get_by_role("tabpanel")).to_have_count(1)  # un seul panneau visible
    page.keyboard.press("Home")
    expect(page.get_by_role("tabpanel", name="Écouter")).to_be_visible()
    page.keyboard.press("Tab")  # Tab quitte les onglets et entre dans le panneau
    expect(page.get_by_role("button", name="Enregistrer")).to_be_focused()


# --- Rendez-vous et calendrier ---


def test_le_calendrier_et_l_onglet_rendez_vous(page):
    analyser(page, [RENDEZ_VOUS, CARTES[2]])
    carte = page.locator(".carte").first
    expect(carte.locator(".carte-texte")).to_have_text(RENDEZ_VOUS["texte"])  # jamais réécrit
    expect(carte.locator("mark")).to_have_text(["14 janvier 2030", "14 h 30", "salle 3"])
    expect(carte).to_contain_text("lundi 14 janvier 2030 à 14 h 30")
    calendrier = page.get_by_role("button", name="Ajouter au calendrier")
    expect(calendrier).to_have_count(1)  # une heure sans date : pas de bouton

    with page.expect_download() as telechargement:
        calendrier.click()
    expect(carte.get_by_role("button", name="Ajouté ✓")).to_be_disabled()
    assert telechargement.value.suggested_filename.endswith(".ics")
    contenu = telechargement.value.path().read_bytes().decode("utf-8")
    assert all(len(ligne.encode()) <= 75 for ligne in contenu.split("\r\n"))
    assert "DTSTART:20300114T143000\r\n" in contenu
    assert "LOCATION:salle 3\r\n" in contenu
    assert "SUMMARY:Votre rendez-vous est le 14 janvier 2030" in contenu

    expect(page.get_by_role("tab", name="Rendez-vous")).to_have_text("Rendez-vous · 1")
    ouvrir(page, "Rendez-vous")
    ligne = page.locator("#liste-rdv li")
    expect(ligne).to_have_count(1)
    for morceau in ("Lundi 14 janvier 2030", "14 h 30", "Salle 3", RENDEZ_VOUS["texte"]):
        expect(ligne).to_contain_text(morceau)
    expect(ligne.get_by_role("button", name="Ajouté ✓")).to_be_disabled()
    verifier_axe(page)


def test_ajouter_depuis_l_onglet_rendez_vous(page):
    ouvrir(page, "Rendez-vous")
    expect(page.get_by_text("Aucune date pour le moment.")).to_be_visible()
    ouvrir(page, "Écouter")
    plus_tot = {**RENDEZ_VOUS, "texte": "Revenez le 3 janvier 2030."}
    analyser(page, [RENDEZ_VOUS, plus_tot])
    ouvrir(page, "Rendez-vous")
    dates = page.locator("#liste-rdv h3")
    expect(dates).to_have_text(["Jeudi 3 janvier 2030", "Lundi 14 janvier 2030"])
    with page.expect_download():
        page.get_by_role("button", name="Ajouter au calendrier").first.click()
    ouvrir(page, "Écouter")  # la carte le sait aussi
    expect(page.locator(".carte").last.get_by_role("button", name="Ajouté ✓")).to_be_visible()
    # Rien de la conversation n'est stocké.
    assert "janvier" not in page.evaluate("JSON.stringify(localStorage)")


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
    attention = "Attention : le 14 janvier 2030 est un lundi."
    expect(page.locator(".carte .avertissement")).to_have_text(attention)
    verifier_axe(page)
    with page.expect_download():
        page.get_by_role("button", name="Ajouter au calendrier").click()
    ouvrir(page, "Rendez-vous")
    expect(page.locator("#liste-rdv .avertissement")).to_have_text(attention)


# --- À faire ---


def test_consigne_ajoutee_a_ma_liste(page):
    analyser(page, CARTES)
    ajouter = page.get_by_role("button", name="Ajouter à ma liste")
    expect(ajouter).to_have_count(1)  # seulement sur la consigne
    ajouter.click()
    expect(page.get_by_role("button", name="Ajouté ✓")).to_be_disabled()
    page.reload()  # la liste reste, les cartes non
    expect(page.locator(".carte")).to_have_count(0)
    gardes = page.evaluate("JSON.stringify(localStorage)")
    assert "Ferme la fenêtre." in gardes and CARTES[0]["texte"] not in gardes

    onglet = page.get_by_role("tab", name="À faire")
    expect(onglet).to_have_text("À faire · 1")
    ouvrir(page, "À faire")
    coche = page.get_by_role("checkbox", name="Ferme la fenêtre.")
    coche.check()
    expect(onglet).to_have_text("À faire")
    verifier_axe(page)
    page.reload()
    ouvrir(page, "À faire")
    expect(coche).to_be_checked()
    page.get_by_role("button", name="Supprimer : Ferme la fenêtre.").click()
    expect(coche).to_have_count(0)
    expect(page.get_by_text("Rien à faire.")).to_be_visible()
    assert page.evaluate("localStorage.getItem('sayli.afaire')") == "[]"


# --- Mes phrases et Montrer ---


def test_mes_phrases_ajouter_dire_supprimer(page):
    ouvrir(page, "Mes phrases")
    lignes = page.locator("#liste-phrases li")
    expect(lignes).to_have_count(3)
    page.get_by_label("Nouvelle phrase").fill("J'ai rendez-vous avec le médecin.")
    page.get_by_role("button", name="Ajouter une phrase").click()
    page.reload()
    ouvrir(page, "Mes phrases")
    expect(lignes).to_have_count(4)
    page.get_by_role("button", name="Dire : J'ai rendez-vous").click()
    expect(page.locator("#avis")).to_have_text(
        "Dit à voix haute : J'ai rendez-vous avec le médecin."
    )
    assert page.evaluate("dits") == ["J'ai rendez-vous avec le médecin."]
    page.get_by_role("button", name="Supprimer : J'ai rendez-vous").click()
    page.get_by_role("button", name="Supprimer : Je suis sourde").click()
    page.reload()
    ouvrir(page, "Mes phrases")
    expect(lignes).to_have_count(2)


def test_ecrire_et_dire(page):
    ouvrir(page, "Mes phrases")
    page.get_by_label("Votre phrase").fill("Je viens avec ma sœur.")
    page.get_by_role("button", name="Dire", exact=True).click()
    expect(page.locator("#avis")).to_contain_text("Je viens avec ma sœur.")
    assert page.evaluate("dits") == ["Je viens avec ma sœur."]


def test_montrer_puis_ajouter_la_reponse_ecrite(page):
    page.emulate_media(color_scheme="dark")
    ouvrir(page, "Mes phrases")
    page.get_by_role("button", name="Montrer : Parlez plus lentement").click()
    ecran = page.get_by_role("dialog", name="Parlez plus lentement")
    expect(ecran).to_have_css("background-color", "rgb(255, 255, 255)")  # blanc, même en sombre
    taille = page.locator("#phrase-montree").evaluate(
        "e => parseFloat(getComputedStyle(e).fontSize)"
    )
    assert taille >= 40
    page.keyboard.press("Escape")
    expect(ecran).to_be_hidden()
    page.get_by_role("button", name="Montrer : Parlez plus lentement").click()
    page.get_by_label("À vous : écrivez votre réponse ici").fill("Le docteur arrive.")
    verifier_axe(page)
    page.get_by_role("button", name="Ajouter aux cartes").click()
    expect(ecran).to_be_hidden()
    expect(page.get_by_role("tab", name="Écouter")).to_have_attribute("aria-selected", "true")
    carte = page.locator(".carte")
    expect(carte.locator(".etiquette")).to_have_text("Écrit par la personne")
    expect(carte.locator(".carte-texte")).to_have_text("Le docteur arrive.")
    verifier_axe(page)


# --- Affichage : clair ou sombre, taille, petits écrans ---


def test_clair_ou_sombre_change_et_se_memorise(page):
    fond = page.locator("body")
    clair, sombre = "rgb(244, 246, 251)", "rgb(15, 21, 34)"
    expect(fond).to_have_css("background-color", clair)
    page.emulate_media(color_scheme="dark")  # sans choix, la page suit le système
    expect(fond).to_have_css("background-color", sombre)
    page.get_by_role("button", name="Passer en mode clair").click()
    expect(fond).to_have_css("background-color", clair)
    page.reload()  # mon choix passe avant le système, et il est gardé
    expect(fond).to_have_css("background-color", clair)
    page.get_by_role("button", name="Passer en mode sombre").click()
    page.emulate_media(color_scheme="light")
    page.reload()
    expect(fond).to_have_css("background-color", sombre)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_axe_dans_chaque_onglet(page, theme):
    page.emulate_media(color_scheme=theme, reduced_motion="reduce")
    verifier_axe(page)  # page vide
    analyser(page, [*COMPLETES, RENDEZ_VOUS, *CARTES])
    page.get_by_role("button", name="Ajouter à ma liste").first.click()
    for onglet in ("Mes phrases", "Rendez-vous", "À faire", "Écouter"):
        ouvrir(page, onglet)
        verifier_axe(page)


@pytest.mark.parametrize(("largeur", "taille"), [(320, 112.5), (390, 200), (640, 112.5)])
def test_pas_de_defilement_horizontal(page, largeur, taille):
    page.evaluate("t => localStorage.setItem('sayli.taille', t)", str(taille))
    page.reload()
    page.set_viewport_size({"width": largeur, "height": 800})
    longue = {**COMPLETES[0], "texte": "Anticonstitutionnellement" * 3}
    analyser(page, [longue, *COMPLETES, RENDEZ_VOUS])
    page.get_by_role("button", name="Ajouter à ma liste").click()
    for onglet in ("Mes phrases", "Rendez-vous", "À faire", "Écouter"):
        ouvrir(page, onglet)
        assert not page.evaluate(
            "document.documentElement.scrollWidth > document.documentElement.clientWidth"
        ), onglet
        for bouton in page.locator("button:visible, .bouton:visible").all():
            boite = bouton.bounding_box()
            assert boite["height"] >= 44 and boite["width"] >= 44


def test_taille_du_texte_memorisee(page):
    html = page.locator("html")
    expect(html).to_have_css("font-size", "18px")
    page.get_by_role("button", name="A−").click()
    expect(html).to_have_css("font-size", "16px")
    for _ in range(6):
        page.get_by_role("button", name="A+").click()
    page.reload()
    expect(html).to_have_css("font-size", "32px")


def test_police_servie_par_sayli(page):
    demandes = []
    page.on("request", lambda demande: demandes.append(demande.url))
    page.reload()
    page.evaluate("document.fonts.ready.then(() => true)")
    assert page.evaluate("document.fonts.check('20px \"Atkinson Hyperlegible\"')")
    origine = page.evaluate("location.origin")
    assert all(url.startswith(origine) for url in demandes), demandes
    assert any(url.endswith(".woff2") for url in demandes)
