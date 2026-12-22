"""Tests des règles de boutons. Toutes les phrases sont inventées."""

import pytest

from sayli.produit.boutons import boutons, choix_x_ou_y, registre, sous_type_question

TU = "Tu peux répéter ?"
VOUS = "Vous pouvez répéter ?"


# --- Les 3 sous-types de question ---


def test_question_fermee():
    texte = "Tu as rangé ton vélo ?"
    assert sous_type_question(texte) == "fermee"
    assert boutons("question", texte) == ["Oui", "Non", "Je ne sais pas", "Une minute", TU]


def test_question_ouverte():
    texte = "Quand est-ce que tu rentres ?"
    assert sous_type_question(texte) == "ouverte"
    assert boutons("question", texte) == ["Je ne sais pas", "Une minute", TU, "Autre…"]


@pytest.mark.parametrize(
    "texte",
    [
        "Qui a pris mon parapluie ?",
        "Où est la boîte à biscuits ?",
        "Combien de chaises faut-il ?",
        "Quelle couleur tu veux pour la cuisine ?",
        "Lequel tu préfères ?",
    ],
)
def test_mots_interrogatifs(texte):
    assert sous_type_question(texte) == "ouverte"


def test_mot_interrogatif_dans_un_mot_plus_long_ne_compte_pas():
    # « quelque » contient « quel » mais n'est pas un mot interrogatif.
    assert sous_type_question("Tu veux quelque chose à boire ?") == "fermee"


def test_question_x_ou_y():
    texte = "Tu veux du thé ou du café ?"
    assert sous_type_question(texte) == "x_ou_y"
    assert boutons("question", texte) == ["Du thé", "Du café", "Je ne sais pas", "Une minute", TU]


def test_x_ou_y_passe_avant_mot_interrogatif():
    assert sous_type_question("Qui veut de la soupe ou de la salade ?") == "x_ou_y"


def test_ou_avec_accent_n_est_pas_x_ou_y():
    assert sous_type_question("Où tu as garé la voiture ?") == "ouverte"


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("Vous préférez payer par carte ou en espèces ?", ("Par carte", "En espèces")),
        ("Tu veux du thé ou du café ?", ("Du thé", "Du café")),
        ("Tu pars aujourd'hui ou demain ?", ("Aujourd'hui", "Demain")),
        ("Tu viens, oui ou non ?", ("Oui", "Non")),
    ],
)
def test_choix_x_ou_y_courts(texte, attendu):
    assert choix_x_ou_y(texte) == attendu


# --- Consigne, info, hors_categorie ---


def test_consigne():
    assert boutons("consigne", "Ferme la fenêtre en partant.") == [
        "D'accord",
        "Je m'en occupe",
        "Pas maintenant",
        TU,
    ]


def test_info():
    assert boutons("info", "Le bus passe à huit heures.") == ["Compris", "Merci", TU]


def test_hors_categorie():
    assert boutons("hors_categorie", "Ah bah tiens.") == [TU]


def test_etiquette_inconnue():
    with pytest.raises(ValueError, match="inconnue"):
        boutons("questoin", "Tu viens ?")


# --- Tu / vous ---


@pytest.mark.parametrize(
    "texte",
    [
        "Vous avez reçu le colis ?",
        "Votre train part à midi.",
        "Rangez vos chaussures.",
        "Pouvez-vous fermer la porte ?",
        "VOUS ÊTES EN AVANCE.",
    ],
)
def test_registre_vous(texte):
    assert registre(texte) == "vous"


@pytest.mark.parametrize(
    "texte",
    [
        "Tu as vu le chat ?",
        "Tu as rendez-vous chez le dentiste ?",  # « vous » dans un mot plus long
        "Tu connais les Vosges ?",  # « vos » dans un mot plus long
        "On a vousvoyé le voisin par erreur.",  # « vous » collé à d'autres lettres
    ],
)
def test_registre_tu(texte):
    assert registre(texte) == "tu"


def test_repeter_au_vouvoiement():
    assert boutons("consigne", "Signez votre formulaire.")[-1] == VOUS
    assert boutons("info", "Vous êtes inscrite.")[-1] == VOUS
    assert boutons("hors_categorie", "Ben vous savez.") == [VOUS]
    assert boutons("question", "Vous avez faim ?")[-1] == VOUS
    assert boutons("question", "Quand partez-vous ?")[2] == VOUS
