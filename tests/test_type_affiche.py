"""Le type montré sur la carte (T67). Phrases inventées, différentes de celles des essais."""

import pytest
from fastapi.testclient import TestClient

from sayli.api.app import creer_app
from sayli.produit.boutons import boutons
from sayli.produit.decoupage import MOTS_TROP, Segment, compter_mots, decouper, paragraphes
from sayli.produit.type_affiche import type_affiche


@pytest.mark.parametrize(
    "texte",
    [
        "Le train de Lyon aura du retard.",
        "Mon cousin a réparé son vélo hier.",
        "Tu dois avoir faim.",
        "Merci de ta patience.",
        "Il faut dire qu'on était pressés.",
        "Voilà.",
    ],
)
def test_fausse_consigne_montree_en_info(texte):
    assert type_affiche("consigne", texte) == "info"


@pytest.mark.parametrize(
    "texte",
    [
        "Ce soir, sors le chien.",
        "Si tu passes à la mairie, demande le formulaire.",
        "Il faudrait arroser les tomates.",
        "J'aimerais que vous relisiez cette page.",
        "Vous devez composter votre billet.",
    ],
)
def test_vraie_consigne_gardee(texte):
    assert type_affiche("consigne", texte) == "consigne"


@pytest.mark.parametrize("etiquette", ["info", "hors_categorie"])
@pytest.mark.parametrize(
    "texte",
    [
        "Ah non, attends, pose le carton ici.",
        "Et surtout, ne touche pas la plaque.",
        "Bon, faut que tu signes le papier.",
        "Merci de ne pas fumer.",
    ],
)
def test_ordre_clair_montre_en_consigne(etiquette, texte):
    assert type_affiche(etiquette, texte) == "consigne"


@pytest.mark.parametrize(
    "texte",
    [
        "Attends, je cherche mes lunettes.",
        "Laisse tomber, c'est fini.",
        "Ne t'inquiète pas, tout va bien.",
        "Elle rentre, range ses courses et repart.",
        "Il neige.",
    ],
)
def test_pas_d_ordre_l_etiquette_reste(texte):
    assert type_affiche("info", texte) == "info"
    assert type_affiche("hors_categorie", texte) == "hors_categorie"


def test_rendez_vous_n_est_pas_une_question():
    assert type_affiche("question", "Mon rendez-vous est à seize heures.") == "info"
    assert type_affiche("question", "Je voulais savoir si le musée est ouvert.") == "question"
    assert type_affiche("question", "Avez-vous de la monnaie") == "question"


def test_nombre_avant_une_liaison_ne_bloque_pas_la_coupe():
    texte = (
        "écoute je voulais te parler du repas de samedi il faudrait repousser à 13h parce que "
        "le four est en panne et le réparateur passe seulement en fin de matinée chez ma voisine"
    )
    cartes = [c.texte for c in decouper([Segment(0.0, 0.0, texte)])]
    assert cartes[0].endswith("à 13h")
    assert " ".join(cartes) == texte


def test_question_indirecte_et_tiens_moi():
    assert type_affiche("consigne", "Je voulais juste savoir si tu restes.") == "question"
    assert type_affiche("hors_categorie", "Vas-y, tiens moi au courant.") == "consigne"
    assert type_affiche("info", "Tiens, il pleut.") == "info"


def test_derniers_reglages():
    assert type_affiche("consigne", "Tu peux même plus te garer ici.") == "info"
    assert type_affiche("info", "Et toi, va ouvrir la porte.") == "consigne"
    assert type_affiche("info", "Et arrête de courir dans le couloir.") == "consigne"
    assert type_affiche("info", "Non, juste ferme le volet.") == "consigne"
    assert type_affiche("info", "Arrête, c'est trop drôle.") == "info"


def test_question():
    assert type_affiche("info", "Tu as vu le chat ?") == "question"
    assert type_affiche("question", "comment on ouvre ce bocal") == "question"
    assert type_affiche("question", "Vous savez, le quartier a changé.") == "info"
    assert type_affiche("question", "Quelle journée !") == "info"


def test_api_garde_l_etiquette_du_modele_et_propose_un_secours():
    api = TestClient(creer_app(classer=lambda textes: ["consigne"] * len(textes)))
    cartes = api.post("/analyser", json={"texte": "Il neige. Ferme le portail. »"}).json()
    assert [c["texte"] for c in cartes] == ["Il neige.", "Ferme le portail."]
    assert [c["etiquette"] for c in cartes] == ["consigne", "consigne"]
    assert [c["type_affiche"] for c in cartes] == ["info", "consigne"]
    assert "Je m'en occupe" in cartes[0]["boutons"]


def test_question_du_modele_montree_en_info_garde_oui_et_non():
    api = TestClient(creer_app(classer=lambda textes: ["question"] * len(textes)))
    (carte,) = api.post("/analyser", json={"texte": "Vous savez, la salle est fermée."}).json()
    assert carte["etiquette"] == "question"
    assert carte["type_affiche"] == "info"
    assert carte["boutons"][:2] == ["Oui", "Non"]


def test_verbe_repris_avec_pas_donne_oui_non():
    assert boutons("question", "Vous mangez ici ou vous mangez pas ?")[:2] == ["Oui", "Non"]


def test_texte_dicte_sans_ponctuation_coupe_sans_perdre_un_mot():
    texte = (
        "hier je suis allée au marché et il y avait un monde fou du coup j'ai attendu une heure "
        "pour trois tomates mais bon elles étaient belles donc je suis rentrée contente parce que "
        "le soleil revenait"
    )
    cartes = [c.texte for c in decouper([Segment(0.0, 0.0, texte)])]
    assert len(cartes) > 1
    assert " ".join(cartes) == texte
    assert all(compter_mots(c.split()) <= MOTS_TROP for c in cartes)


def test_majuscule_de_la_dictee_ouvre_une_carte_sauf_un_prenom():
    texte = (
        "le facteur est passé et Rachid a signé pour le paquet il était énorme Mais on sait pas "
        "qui l'a envoyé Bon on va demander à Zoé elle connaît tout le monde dans l'immeuble"
    )
    cartes = [c.texte for c in decouper([Segment(0.0, 0.0, texte)])]
    assert [c.split()[0] for c in cartes] == ["le", "Mais", "Bon"]


def test_attends_suivi_d_un_ordre():
    assert type_affiche("info", "Attends donne ton sac") == "consigne"


def test_paragraphes():
    assert paragraphes("Il pleut\nOn rentre  Ferme la porte") == [
        "Il pleut",
        "On rentre",
        "Ferme la porte",
    ]
