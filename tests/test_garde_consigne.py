"""Garde-fou contre les fausses consignes (T66). Toutes les phrases sont inventées."""

import numpy as np
import pytest
from fastapi.testclient import TestClient

from sayli.api.app import creer_app
from sayli.modele.export import exporter
from sayli.modele.garde_consigne import enlever_marqueurs
from sayli.modele.hybride import ModeleHybride, classer

ETIQUETTES = ["consigne", "hors_categorie", "info", "question"]


class ModeleFixe:
    """Répond toujours la même étiquette ; probabilités fixes ; note les textes reçus."""

    classes_ = np.array(ETIQUETTES)

    def __init__(self, etiquette, info=0.2, hors=0.1):
        self.etiquette, self.info, self.hors = etiquette, info, hors
        self.recus = []

    def predict(self, textes):
        self.recus.extend(textes)
        return np.array([self.etiquette] * len(textes))

    def predict_proba(self, textes):
        reste = 1 - self.info - self.hors
        return np.array([[reste, self.hors, self.info, 0.0]] * len(textes))


VRAIES_CONSIGNES = [
    "Range tes affaires avant le dîner.",
    "Prends ton parapluie.",
    "Éteins la radio.",
    "Eteins le four.",  # sans accent
    "Repasse ta chemise blanche.",
    "Fermez le portail derrière vous.",
    "Signez en bas de la page.",
    "Ne courez pas dans l'escalier.",
    "Ne touche pas au four !",
    "N'ouvre pas ce courrier.",
    "Touche pas à la peinture.",
    "Veuillez patienter dans le couloir.",
    "N'oubliez pas votre carnet.",
    "Surtout, n'oublie pas le pain.",
    "Il faut que tu passes à la banque.",
    "Il faut que vous remplissiez ce papier.",
    "Il faut arroser les plantes.",
    "Faut sortir le chien.",
    "Vous devez prendre un ticket.",
    "Tu dois rappeler le garage.",
    "Tu peux poser le carton ici.",
    "Merci de parler moins fort !",
    "Un peu de silence, s'il vous plaît !",
    "Pensez à couper l'eau.",
    "Attends, écoute la suite.",
    "Tiens-moi la porte.",
    "Tiens la rampe.",
    "Bon, alors, rangeons les chaises.",
    "Du coup, assieds-toi là.",
    "Dépêche-toi !",
]

JAMAIS_CONSIGNES = [
    "Je pars au marché.",
    "J'ai froid et il faut encore rentrer le bois !",
    "Je pense à toi.",
    "Mon frère pense à tout.",
    "On mange à midi.",
    "On va voir comment ça se passe.",
    "Il reste deux places dans le car.",
    "Il reste seulement un gâteau.",
    "Le café est encore chaud.",
    "Le premier étage est fermé jusqu'à lundi.",
    "La boulangerie est en travaux.",
    "Les clés sont sur la table.",
    "Un joli moment en famille.",
    "Une grande maison avec un jardin.",
    "C'est la fin du film.",
    "Elle le sait déjà.",
    "Nous rentrons ce soir.",
    "Rendez-vous à midi devant la mairie.",
    "Entre nous, la soupe était froide.",
    "Du coup, je reste ici.",
    "Moi, personnellement, j'aime la pluie.",
    "Bon ben, on verra.",
    "N'importe quoi.",
]

INFOS_AVEC_IMPERATIF = [
    "Oh regarde, il neige !",
    "Écoute, je suis fatiguée.",
    "Attends, il y a quelqu'un.",
    "Tiens, voilà le facteur qui passe.",
    "Imagine, ils ont tout repeint.",
]

REACTIONS = [
    "Exactement.",
    "C'est ça.",
    "C’est ça !",
    "Carrément !",
    "Grave.",
    "Voilà.",
    "Pas faux.",
    "Ah bon.",
    "OK.",
    "D'accord.",
    "Ouais ouais.",
    "Oui.",
    "Non, non, non !",
    "Mince alors !",
    "Ah ouais, d’accord.",
    "Bon ben voilà.",
    "Euh...",
]

EXCLAMATIONS = [
    "Quel vacarme !",
    "Quelle drôle d'idée !",
    "Oh, quelle marche !",  # « marche » est ici un nom
    "Une journée magnifique !",
    "Bravo !",
    "Trop bien !",
]

EXCLAMATIONS_AVEC_VERBE = [
    "Le train arrive !",
    "Les voisins dorment !",
    "Quelle chance il a !",
    "La porte était ouverte !",
    "Ferme la porte !",
]


@pytest.mark.parametrize("texte", VRAIES_CONSIGNES)
def test_vraie_consigne_reste_consigne(texte):
    assert classer([texte], ModeleFixe("consigne"), regles=True) == ["consigne"]


@pytest.mark.parametrize("texte", JAMAIS_CONSIGNES)
@pytest.mark.parametrize(
    ("info", "hors", "attendu"),
    [(0.3, 0.1, "info"), (0.1, 0.3, "hors_categorie"), (0.2, 0.2, "info")],
)
def test_sans_signe_de_demande_jamais_consigne(texte, info, hors, attendu):
    assert classer([texte], ModeleFixe("consigne", info, hors), regles=True) == [attendu]


@pytest.mark.parametrize("texte", INFOS_AVEC_IMPERATIF + VRAIES_CONSIGNES + JAMAIS_CONSIGNES)
@pytest.mark.parametrize("etiquette", ["info", "hors_categorie", "question"])
def test_le_garde_fou_n_ajoute_jamais_de_consigne(texte, etiquette):
    assert classer([texte], ModeleFixe(etiquette), regles=True) == [etiquette]


@pytest.mark.parametrize("texte", REACTIONS + EXCLAMATIONS)
@pytest.mark.parametrize("etiquette", ["consigne", "info", "question"])
def test_reactions_et_exclamations_hors_categorie(texte, etiquette):
    modele = ModeleFixe(etiquette)
    assert classer([texte], modele, regles=True) == ["hors_categorie"]
    assert modele.recus == []


@pytest.mark.parametrize("texte", EXCLAMATIONS_AVEC_VERBE + ["Oui, je viens.", "Tu viens ?!"])
def test_pas_une_simple_reaction_laisse_au_modele(texte):
    assert classer([texte], ModeleFixe("info"), regles=True) == ["info"]


@pytest.mark.parametrize("etiquette", ETIQUETTES)
@pytest.mark.parametrize("texte", ["Ah bon ?", "Ok ?", "Du coup, tu viens ?", "Quel bruit ?"])
def test_point_d_interrogation_jamais_change(texte, etiquette):
    modele = ModeleFixe(etiquette)
    assert classer([texte], modele, regles=True) == ["question"]
    assert modele.recus == []


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("Du coup, on part à midi.", "on part à midi."),
        ("Ok, donc, euh... le bus passe.", "le bus passe."),
        ("Ah non, franchement, il pleut.", "il pleut."),
        ("Tiens, le facteur.", "le facteur."),
        ("Tiens il pleut.", "il pleut."),
        ("Par contre, moi, je reste.", "je reste."),
        ("BREF, il pleut.", "il pleut."),
        # Pas des marqueurs :
        ("Tiens la porte.", "Tiens la porte."),
        ("Tiens bon.", "Tiens bon."),
        ("Moi-même je doute.", "Moi-même je doute."),
        ("Bonne idée.", "Bonne idée."),
        ("Il pleut, du coup.", "Il pleut, du coup."),
        ("Bon ben voilà.", "Bon ben voilà."),  # il ne resterait rien
        ("Ok (?)", "Ok (?)"),
    ],
)
def test_enlever_marqueurs(texte, attendu):
    assert enlever_marqueurs(texte) == attendu


def test_le_modele_recoit_le_texte_sans_marqueurs_mais_l_affichage_ne_change_pas(monkeypatch):
    modele = ModeleFixe("info")
    application = creer_app(garder_actif=False)
    client = TestClient(application)
    application.state.classer = lambda textes: classer(textes, modele, regles=True)
    texte = "Du coup, le bus passe à midi."
    (carte,) = client.post("/analyser", json={"texte": texte}).json()
    assert carte["texte"] == texte
    assert modele.recus == ["le bus passe à midi."]


def test_ordre_garde_avec_des_cartes_melangees():
    textes = ["Il pleut.", "Tu viens ?", "Voilà.", "Range ta chambre.", "Quel bazar !"]
    attendu = ["info", "question", "hors_categorie", "consigne", "hors_categorie"]
    assert ModeleHybride(ModeleFixe("consigne"), regles=True).predict(textes) == attendu
    assert classer([], ModeleFixe("consigne"), regles=True) == []


# --- Désactivé par défaut : la production ne change pas ---


def test_desactive_par_defaut():
    textes = ["Du coup, je reste ici.", "Voilà.", "Quel vacarme !"]
    modele = ModeleFixe("consigne")
    assert classer(textes, modele) == ["consigne"] * 3
    assert modele.recus == textes
    assert ModeleHybride(ModeleFixe("consigne")).predict(textes) == ["consigne"] * 3


def test_api_sans_les_regles(tmp_path, monkeypatch):
    exporter(ModeleFixe("consigne"), tmp_path)
    monkeypatch.setenv("SAYLI_MODELE", str(tmp_path))
    client = TestClient(creer_app(garder_actif=False))
    (carte,) = client.post("/analyser", json={"texte": "Je pars au marché."}).json()
    assert carte["etiquette"] == "consigne"
