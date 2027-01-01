"""Les politesses et leurs réponses (T67)."""

import pytest

from sayli.produit.boutons import boutons
from sayli.produit.politesse import politesse
from sayli.produit.type_affiche import type_affiche


@pytest.mark.parametrize(
    ("texte", "premiere"),
    [
        ("Oh merci beaucoup, monsieur !", "De rien"),
        ("Bon, merci et bonne soirée.", "Merci, vous aussi"),
        ("Au revoir et merci !", "Au revoir"),
        ("À jeudi !", "À jeudi"),
        ("Désolé.", "Pas de souci"),
        ("Bonsoir, comment allez-vous ?", "Ça va, et vous ?"),
        ("Bonne année !", "Merci, vous aussi"),
        ("Eh, ça va ou quoi ?", "Ça va, et vous ?"),
        ("Salem !", "Wa aleykoum salam"),
        ("Salam alaykoum mon frère.", "Wa aleykoum salam"),
        ("Salamou alaykoum", "Wa aleykoum salam"),
        ("Ça l'aime, ça va ma sœur ?", "Wa aleykoum salam, ça va, et vous ?"),
        ("Wa aleykoum salam.", "Vous allez bien ?"),
        ("À demain inchallah.", "À demain"),
        ("Allô ?", "Oui, allô ?"),
        ("Tranquille ou quoi mon frère ?", "Ça va, et vous ?"),
        ("Merci, c'est très gentil, hein.", "De rien"),
        ("Allô ouais ça va ?", "Ça va, et vous ?"),
        ("Bonsoir monsieur, désolé de vous déranger.", "Bonjour"),
        ("Je vous remercie d'avance pour votre aide.", "De rien"),
        ("Salam aleykoum", "Wa aleykoum salam"),
    ],
)
def test_reponse_naturelle(texte, premiere):
    assert politesse(texte)[0] == premiere


@pytest.mark.parametrize(
    "texte",
    [
        "Salam aleykoum",
        "Salam alaikum",
        "Salam aleïkoum",
        "Salamaleykoum",
        "Salam malikoum",
        "As-salam aleykoum",
        "Assalamu alaykum",
        "Salamou alaykoum wa rahmatoullah",
    ],
)
def test_salam_s_ecrit_de_plusieurs_facons(texte):
    assert politesse(texte)[0] == "Wa aleykoum salam"


def test_tu_ou_vous():
    assert politesse("Bonne nuit", vous=False)[0] == "Merci, toi aussi"
    assert politesse("Bonjour docteur", vous=False)[0] == "Bonjour"
    assert politesse("Coucou !") == ["Salut", "Salut, ça va ?"]


@pytest.mark.parametrize(
    "texte",
    [
        "Bonjour, je cherche le rayon jardin.",
        "Merci de fermer le portail.",
        "Ça va être long.",
        "Pardon, c'est ma place.",
        "Bonne idée.",
        "Ça l'aime pas trop, ce plat.",
        "Bien.",
        "Oui.",
    ],
)
def test_pas_une_politesse(texte):
    assert politesse(texte) is None


def test_politesse_jamais_montree_en_consigne():
    assert type_affiche("consigne", "Excusez-moi.") == "hors_categorie"
    assert type_affiche("info", "Tu vas bien ?") == "question"


@pytest.mark.parametrize(
    ("texte", "debut"),
    [
        ("Tu prends du riz ou plutôt des pâtes ?", ["Du riz", "Des pâtes"]),
        ("Il y a un bus qui passe par ici ?", ["Oui", "Non"]),
        ("Est-ce que tu sais comment on y va ?", ["Oui", "Non"]),
        ("Mais qui a mangé le gâteau ?", ["Je ne sais pas", "Une minute"]),
        ("Ah mais tu peux quand même me rendre mon livre ?", ["D'accord", "Oui"]),
        ("Et le café, vous pouvez le servir après ?", ["D'accord", "Oui"]),
    ],
)
def test_boutons_des_questions(texte, debut):
    assert boutons("question", texte)[:2] == debut


def test_attends_puis_une_info_n_est_pas_une_demande():
    assert type_affiche("consigne", "Attends, j'ai perdu mon ticket.") == "info"
    assert type_affiche("consigne", "Attends.") == "consigne"
    assert type_affiche("consigne", "Attendez votre tour.") == "consigne"


def test_question_dictee_sans_ponctuation():
    assert type_affiche("info", "Mais pourquoi tu as éteint la lumière") == "question"
    assert type_affiche("info", "Je sais pourquoi il est parti") == "info"
