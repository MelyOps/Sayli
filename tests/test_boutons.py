"""Tests des règles de boutons. Toutes les phrases sont inventées."""

import re

import pytest

from sayli.produit.boutons import (
    AUTRE,
    boutons,
    choix_x_ou_y,
    politesse,
    registre,
    sous_type_question,
)

TU = "Tu peux répéter ?"
VOUS = "Vous pouvez répéter ?"

INFO_TU = ["Sérieux ?", "Oh non", "Haha", "Ok", AUTRE, TU]
INFO_VOUS = ["Ah bon ?", "Ah mince", "Je vois", "D'accord", AUTRE, VOUS]

QUESTIONS_FERMEES = [
    "Tu as rangé ton vélo ?",
    "Tu viens ce soir ?",
    "Tu as fini tes devoirs ?",
    "Il reste du pain ?",
    "C'est bon pour toi ?",
    "Tu as eu le message ?",
    "On se voit samedi ?",
    "Tu veux quelque chose à boire ?",  # « quelque » n'est pas « quel »
    "Vous avez reçu le colis ?",
    "Ça te va ?",
]

QUESTIONS_OUVERTES = [
    "Quand est-ce que tu rentres ?",
    "Qui a pris mon parapluie ?",
    "Où est la boîte à biscuits ?",
    "Combien de chaises faut-il ?",
    "Quelle couleur tu veux pour la cuisine ?",
    "Lequel tu préfères ?",
    "Pourquoi le magasin est fermé ?",
    "Comment tu es venu ?",
    "Où tu as garé la voiture ?",
    "Quand partez-vous ?",
]

QUESTIONS_X_OU_Y = [
    ("Tu veux du thé ou du café ?", ("Du thé", "Du café")),
    ("Vous préférez payer par carte ou en espèces ?", ("Par carte", "En espèces")),
    ("Tu pars aujourd'hui ou demain ?", ("Aujourd'hui", "Demain")),
    ("Vous préférez le matin ou l'après-midi ?", ("Le matin", "L'après-midi")),
    ("On prend le bus ou le train ?", ("Le bus", "Le train")),
    ("Tu veux la rouge ou la bleue ?", ("La rouge", "La bleue")),
    ("Qui veut de la soupe ou de la salade ?", ("De la soupe", "De la salade")),
    ("Tu préfères chaud ou froid ?", ("Chaud", "Froid")),
    ("Vous voulez un sac ou une boîte ?", ("Un sac", "Une boîte")),
    ("Tu as pris le grand ou le petit ?", ("Le grand", "Le petit")),
    # Une virgule collée à « ou » ne fait pas une liste.
    ("Tu veux du thé, ou du café ?", ("Du thé", "Du café")),
    # Une virgule plus tôt, avec un sujet entre elle et « ou », non plus.
    ("Et sinon, tu veux du thé ou du café ?", ("Du thé", "Du café")),
    # Même forme des deux côtés (T66) : les deux articles, ou aucun.
    (
        "Tu préfères la tarte aux pommes ou la tarte salée ?",
        ("La tarte aux pommes", "La tarte salée"),
    ),
    ("Tarte aux pommes ou la tarte salée ?", ("Tarte aux pommes", "Tarte salée")),
    ("Tu veux la soupe ou le gros gratin doré ?", ("La soupe", "Le gros gratin doré")),
    ("Vous préférez jeudi ou le vendredi ?", ("Jeudi", "Vendredi")),
    ("Tu prends le bus ou tramway ?", ("Bus", "Tramway")),
    ("Tu veux de la soupe ou du pain ?", ("De la soupe", "Du pain")),
    ("Tu veux de l’eau ou du jus ?", ("De l’eau", "Du jus")),
    # Une demande polie avec deux choix garde les deux choix.
    ("Tu peux prendre le seau ou la pelle ?", ("Le seau", "La pelle")),
]

QUESTIONS_OUI_OU_NON = [
    "Et t'as pris les clés ou pas ?",
    "T'as compris ou pas ?",
    "Tu viens dimanche ou pas ?",
    "Tu viens, oui ou non ?",
    "Vous restez ou pas ?",
    "On y va ou non ?",
    "C'est fini ou pas ?",
    "Tu l'as lu, oui ou non ?",
    "Il pleut ou pas ?",
    "Vous êtes d'accord ou non ?",
    "Tu viens ou quoi ?",
]

# « ou » avec un sujet, ou des choix trop longs : pas de choix, question ouverte.
QUESTIONS_OU_SANS_CHOIX = [
    "T'as faim ou on ne mange pas ?",
    "Tu viens ou tu restes ?",
    "Tu restes ou tu pars ?",
    "Je réserve ou c'est trop tard ?",
    "Tu m'appelles ou je t'appelle ?",
    "On sort ou il fait trop froid ?",
    "Tu préfères qu'on aille au cinéma ce soir ou qu'on reste regarder un film ?",
    "Elle arrive ou elle a raté le bus ?",
    "Vous signez ici ou vous voulez relire ?",
    "J'ouvre la fenêtre ou t'as froid ?",
    "On attend encore un peu ou on commence sans lui ?",
    "Tu viens dimanche ou ça dépend ?",
    "Ils restent ou ils partent ?",
    "On rentre ou nous attendons encore ?",
    # X est coupé au nombre de mots de Y : « On mange ici » contient un sujet.
    "On mange ici ou à la maison ?",
]

# Trois choix ou plus : on ne cache jamais un choix, la question devient ouverte.
LISTES_DE_CHOIX = [
    "Tu veux du thé, du café ou du jus ?",
    "Tu veux un thé, un café noir ou un jus ?",
    "Vous préférez lundi, mardi ou jeudi ?",
    "On prend le bus, le métro ou le vélo ?",
    "Tu veux rouge, vert, bleu ou jaune ?",
    "Vous payez par carte, en espèces ou par chèque ?",
    "Tu manges des pâtes, du riz ou de la soupe ?",
    "Vous voulez un sac, une boîte ou rien ?",
    "Tu pars à huit heures, à neuf heures ou plus tard ?",
    "Pour le dessert, une glace, un fruit ou un yaourt ?",
]

CONSIGNES = [
    "Ferme la fenêtre en partant.",
    "Range tes chaussures.",
    "Signez votre formulaire.",
    "Éteins la lumière.",
    "Attendez ici, s'il vous plaît.",
    "Mets ton manteau.",
    "Rappelle-moi ce soir, je t'attends.",
    "Prenez un ticket à l'entrée.",
    "Sors la poubelle, toi.",
    "Remplissez ce papier.",
]

# Au moins un mot de tutoiement : la carte est en tu.
INFOS_TU = [
    "Ton bus passe à huit heures.",
    "Je t'ai trouvé un nouvel appartement.",
    "Ton chat a encore cassé un verre.",
    "Ta sœur arrive ce soir.",
    "Il y avait un monde fou au marché, tu sais.",
    "J'ai raté mon train à cause de toi.",
    "Ton gâteau est dans le four.",
    "Ton colis est arrivé.",
    "On a gagné le match grâce à tes passes.",
    "Ta boulangerie a fermé.",
]

INFOS_VOUS = [
    "Vous êtes inscrite.",
    "Votre dossier est complet.",
    "Votre commande est prête.",
    "Vos lunettes sont sur la table.",
    "Vous avez gagné un bon d'achat.",
    "Votre carte est arrivée à l'accueil.",
    "Vous êtes le prochain.",
    "Votre train a du retard.",
    "Vos résultats sont arrivés.",
    "Vous avez un message à l'accueil.",
]

# Ni tu ni vous, et pas d'autre carte : vous par défaut.
INFOS_SANS_REGISTRE = [
    "Le docteur a vingt minutes de retard.",
    "Le bus passe à huit heures.",
    "La salle d'attente est pleine.",
    "Il pleut beaucoup.",
    "Le magasin a fermé.",
    "Le train est à quai.",
    "La réunion est finie.",
    "Le café est prêt.",
    "Il reste deux places.",
    "La porte est ouverte.",
]

INFOS_PRATIQUES = [
    ("La piscine est fermée demain, tu sais.", "tu"),
    ("Prévois un parapluie pour ta sortie.", "tu"),
    ("Il y a des travaux dans ta rue.", "tu"),
    ("Tu as rendez-vous demain.", "tu"),
    ("Prévoyez votre pièce d'identité.", "vous"),
    ("Vous aurez la réponse demain.", "vous"),
    ("Des travaux bloquent votre entrée.", "vous"),
    ("Demain, le bus ne passe pas.", "vous"),  # sans registre : vous par défaut
    ("Prévois de l'eau, tu auras chaud.", "tu"),
    ("Votre rendez-vous est déplacé à demain.", "vous"),
]

HORS_CATEGORIE = [
    "Ah bah tiens.",
    "Euh bon bref.",
    "[rires]",
    "Mouais.",
    "Bon ben voilà quoi.",
    "Ah ouais, carrément.",
    "Ben vous savez.",
    "Hum hum.",
    "Bref, enfin, tu vois.",
    "Oh là là.",
]

SAIS_QUOI = [
    "Tu sais quoi ?",
    "Et tu sais quoi ?",
    "Bon, tu sais quoi ?",
    "Vous savez quoi ?",
    "Et vous savez quoi ?",
    "Hé, tu sais quoi ?",
    "Mais tu sais quoi ?",
    "Tu sais quoi !",
    "Alors, vous savez quoi ?",
    "Eh ben tu sais quoi ?",
]

# « quoi » ne termine pas la phrase : une vraie question ouverte.
SAIS_QUOI_SUIVI = [
    "Tu sais quoi faire ce soir ?",
    "Vous savez quoi apporter ?",
    "Tu sais quoi répondre ?",
]

SAIS_OU = [
    "Tu sais où sont les clés ?",
    "Tu sais où il habite ?",
    "Vous savez où est la poste ?",
    "Tu sais où j'ai mis mon sac ?",
    "Tu sais où on mange ce soir ?",
    "Vous savez où se trouve l'accueil ?",
    "Tu sais où il l'avait caché ?",
    "Tu sais où elle travaille ?",
    "Vous savez où je peux me garer ?",
    "Tu sais où ils vont ?",
]

POLITESSES = [
    ("Bonjour.", ["Bonjour", "Bonjour, vous allez bien ?"]),
    ("Bonjour madame !", ["Bonjour", "Bonjour, vous allez bien ?"]),
    ("Bonjour à tous.", ["Bonjour", "Bonjour, vous allez bien ?"]),
    ("Bonsoir monsieur.", ["Bonsoir", "Bonsoir, vous allez bien ?"]),
    ("Salut !", ["Salut", "Salut, ça va ?"]),
    ("Coucou", ["Salut", "Salut, ça va ?"]),
    ("Au revoir.", ["Au revoir", "Bonne journée"]),
    ("Bonne journée, madame.", ["Merci, vous aussi", "Bonne journée", "Au revoir"]),
    ("Merci.", ["De rien", "Avec plaisir"]),
    ("Merci beaucoup !", ["De rien", "Avec plaisir"]),
    ("Bonjour, tout le monde.", ["Bonjour", "Bonjour, vous allez bien ?"]),
    ("Bonsoir tout le monde !", ["Bonsoir", "Bonsoir, vous allez bien ?"]),
    ("Salut tout le monde", ["Salut", "Salut, ça va ?"]),
    ("Merci beaucoup tout le monde !", ["De rien", "Avec plaisir"]),
    ("Au revoir tout le monde.", ["Au revoir", "Bonne journée"]),
]

DEMANDES_POLIES = [
    "Tu peux baisser la musique ?",
    "Vous pouvez m'ouvrir le portail ?",
    "Peux-tu me prêter un stylo ?",
    "Pouvez-vous patienter ici ?",
    "Pourriez-vous nous envoyer la facture ?",
    "Vous pouvez me l'écrire ?",
    "Tu peux me dire où tu ranges les verres ?",
    "Tu m'attends, s'il te plaît ?",
    "Votre nom, s’il vous plaît ?",
    "Vous signez là, s'il vous plait ?",  # sans accent circonflexe
]

# La réponse reste Oui / Non : une permission, ou « tu peux » sans verbe.
PERMISSIONS = [
    "Je peux ouvrir la fenêtre ?",
    "On peut s'asseoir ici ?",
    "Je peux entrer, s'il vous plaît ?",
    "On peut commencer, s'il te plaît ?",
    "Tu peux ?",
    "Vous pouvez demain ?",
]

TOUTES = (
    [("question", t) for t in QUESTIONS_FERMEES + QUESTIONS_OUVERTES]
    + [("question", t) for t, _ in QUESTIONS_X_OU_Y]
    + [("question", t) for t in QUESTIONS_OUI_OU_NON + QUESTIONS_OU_SANS_CHOIX]
    + [("question", t) for t in DEMANDES_POLIES + PERMISSIONS]
    + [("question", t) for t in LISTES_DE_CHOIX + SAIS_QUOI + SAIS_QUOI_SUIVI + SAIS_OU]
    + [("consigne", t) for t in CONSIGNES]
    + [("info", t) for t in INFOS_TU + INFOS_VOUS + INFOS_SANS_REGISTRE]
    + [("info", t) for t, _ in INFOS_PRATIQUES]
    + [("hors_categorie", t) for t in HORS_CATEGORIE]
    + [("info", t) for t, _ in POLITESSES]
)


def repeter(texte, contexte=""):
    return VOUS if registre(texte, contexte) == "vous" else TU


# --- Règles communes à toutes les cartes ---


@pytest.mark.parametrize(("etiquette", "texte"), TOUTES)
def test_autre_puis_repeter_en_dernier(etiquette, texte):
    liste = boutons(etiquette, texte)
    assert liste[-1] == repeter(texte)
    assert liste[-2] == "Autre…"  # texte exact attendu par app.js
    assert liste.count("Autre…") == 1


@pytest.mark.parametrize(("etiquette", "texte"), TOUTES)
def test_aucun_emoji(etiquette, texte):
    for libelle in boutons(etiquette, texte):
        assert not re.search(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]", libelle), libelle


# --- Questions ---


@pytest.mark.parametrize("texte", QUESTIONS_FERMEES)
def test_question_fermee(texte):
    assert sous_type_question(texte) == "fermee"
    assert boutons("question", texte) == [
        "Oui",
        "Non",
        "Je ne sais pas",
        "Une minute",
        AUTRE,
        repeter(texte),
    ]


@pytest.mark.parametrize("texte", QUESTIONS_OUVERTES)
def test_question_ouverte(texte):
    assert sous_type_question(texte) == "ouverte"
    assert boutons("question", texte) == ["Je ne sais pas", "Une minute", AUTRE, repeter(texte)]


@pytest.mark.parametrize(("texte", "attendu"), QUESTIONS_X_OU_Y)
def test_question_x_ou_y(texte, attendu):
    assert sous_type_question(texte) == "x_ou_y"
    assert choix_x_ou_y(texte) == attendu
    assert boutons("question", texte) == [
        *attendu,
        "Je ne sais pas",
        "Une minute",
        AUTRE,
        repeter(texte),
    ]


@pytest.mark.parametrize("texte", QUESTIONS_OU_SANS_CHOIX)
def test_ou_sans_choix_valide_devient_ouverte(texte):
    assert sous_type_question(texte) == "ouverte"
    assert boutons("question", texte) == ["Je ne sais pas", "Une minute", AUTRE, repeter(texte)]


@pytest.mark.parametrize("texte", LISTES_DE_CHOIX)
def test_liste_de_trois_choix_ou_plus_devient_ouverte(texte):
    assert sous_type_question(texte) == "ouverte"
    assert boutons("question", texte) == ["Je ne sais pas", "Une minute", AUTRE, repeter(texte)]


@pytest.mark.parametrize("texte", QUESTIONS_OUI_OU_NON)
def test_ou_pas_ou_non_ou_quoi_donnent_oui_et_non(texte):
    assert sous_type_question(texte) == "fermee"
    assert boutons("question", texte)[:2] == ["Oui", "Non"]


def test_t_as_faim_n_est_jamais_propose():
    liste = boutons("question", "T'as faim ou on ne mange pas ?")
    assert not any("faim" in libelle.lower() for libelle in liste)


def test_the_ou_cafe_garde_les_deux_choix():
    assert boutons("question", "Tu veux du thé ou du café ?")[:2] == ["Du thé", "Du café"]


def test_ou_avec_accent_n_est_pas_x_ou_y():
    assert sous_type_question("Où tu as garé la voiture ?") == "ouverte"


@pytest.mark.parametrize("texte", SAIS_QUOI)
def test_tu_sais_quoi(texte):
    assert sous_type_question(texte) == "sais_quoi"
    attendu = "Dites-moi" if registre(texte) == "vous" else "Dis-moi"
    assert boutons("question", texte) == ["Non, quoi ?", attendu, AUTRE, repeter(texte)]


@pytest.mark.parametrize("texte", SAIS_QUOI_SUIVI)
def test_tu_sais_quoi_suivi_d_un_verbe_est_ouverte(texte):
    assert sous_type_question(texte) == "ouverte"


@pytest.mark.parametrize("texte", SAIS_OU)
def test_tu_sais_ou(texte):
    assert boutons("question", texte) == [
        "Oui",
        "Non, où ?",
        "Aucune idée",
        AUTRE,
        repeter(texte),
    ]


@pytest.mark.parametrize("texte", DEMANDES_POLIES)
def test_demande_polie_en_question(texte):
    assert sous_type_question(texte) == "demande_polie"
    assert boutons("question", texte) == [
        "D'accord",
        "Oui",
        "Non",
        "Une minute",
        AUTRE,
        repeter(texte),
    ]


@pytest.mark.parametrize("texte", PERMISSIONS)
def test_permission_garde_oui_et_non(texte):
    assert boutons("question", texte)[:3] == ["Oui", "Non", "Je ne sais pas"]


def test_s_il_vous_plait_ne_change_pas_une_question_ouverte():
    texte = "Où est la pharmacie, s'il vous plaît ?"
    assert boutons("question", texte)[:2] == ["Je ne sais pas", "Une minute"]


def test_tout_le_monde_dans_une_phrase_n_est_pas_une_politesse():
    assert politesse("Tout le monde est arrivé.") is None
    assert politesse("Bonjour, tout le monde est là.") is None


# --- Consigne, info, hors_categorie ---


@pytest.mark.parametrize("texte", CONSIGNES)
def test_consigne(texte):
    assert boutons("consigne", texte) == [
        "D'accord",
        "Je m'en occupe",
        "Pas maintenant",
        AUTRE,
        repeter(texte),
    ]


@pytest.mark.parametrize("texte", INFOS_TU)
def test_info_tu(texte):
    assert boutons("info", texte) == INFO_TU


@pytest.mark.parametrize("texte", INFOS_VOUS + INFOS_SANS_REGISTRE)
def test_info_vous(texte):
    assert boutons("info", texte) == INFO_VOUS


def test_retard_du_docteur_seul_sans_haha():
    liste = boutons("info", "Le docteur a vingt minutes de retard.")
    assert liste == INFO_VOUS
    assert "Haha" not in liste


@pytest.mark.parametrize(("texte", "registre_attendu"), INFOS_PRATIQUES)
def test_info_pratique_remercie_d_avoir_prevenu(texte, registre_attendu):
    assert registre(texte) == registre_attendu
    attendu = list(INFO_VOUS if registre_attendu == "vous" else INFO_TU)
    attendu[3] = "Merci de me prévenir"  # à la place de Ok ou D'accord
    assert boutons("info", texte) == attendu


def test_info_pratique_seulement_pour_les_infos():
    assert "Merci de me prévenir" not in boutons("hors_categorie", "Euh demain bref.")


@pytest.mark.parametrize("texte", HORS_CATEGORIE)
def test_hors_categorie(texte):
    attendu = INFO_VOUS if registre(texte) == "vous" else INFO_TU
    assert boutons("hors_categorie", texte) == attendu


def test_etiquette_inconnue():
    with pytest.raises(ValueError, match="inconnue"):
        boutons("questoin", "Tu viens ?")


# --- Politesses ---


@pytest.mark.parametrize(("texte", "attendu"), POLITESSES)
@pytest.mark.parametrize("etiquette", ["info", "consigne", "hors_categorie"])
def test_politesse_seule(etiquette, texte, attendu):
    assert boutons(etiquette, texte) == [*attendu, AUTRE, repeter(texte)]


def test_politesse_avec_une_demande_garde_ses_boutons():
    texte = "Bonjour, votre carte s'il vous plaît."
    assert boutons("consigne", texte) == [
        "D'accord",
        "Je m'en occupe",
        "Pas maintenant",
        AUTRE,
        VOUS,
    ]


def test_politesse_en_question_garde_ses_reponses():
    assert boutons("question", "Bonjour ?")[0] == "Bonjour"


# --- Tu / vous ---


@pytest.mark.parametrize(
    "texte",
    [
        "Vous avez reçu le colis ?",
        "Votre train part à midi.",
        "Rangez vos chaussures.",
        "Pouvez-vous fermer la porte ?",
        "VOUS ÊTES EN AVANCE.",
        "Fermez la porte.",  # ni tu ni vous : vous par défaut
        "Le docteur a vingt minutes de retard.",
    ],
)
def test_registre_vous(texte):
    assert registre(texte) == "vous"


@pytest.mark.parametrize(
    "texte",
    [
        "Tu as vu le chat ?",
        "Tu as rendez-vous chez le dentiste ?",  # « vous » dans un mot plus long
        "Tu as rendez-vous demain.",
        "Tu connais les Vosges ?",  # « vos » dans un mot plus long
        "Tu as vousvoyé le voisin par erreur.",  # « vous » collé à d'autres lettres
        "T'as vu ?",
        "Je te le donne.",
        "C'est pour toi.",
        "Tes clés sont là.",
    ],
)
def test_registre_tu(texte):
    assert registre(texte) == "tu"


def test_le_registre_le_plus_frequent_gagne():
    # Un seul « vous » contre deux mots de tutoiement (tu, ta) : tu.
    assert registre("Tu peux dire à ta sœur que vous partez ?") == "tu"
    assert registre("Vous direz à votre frère que tu passes ?") == "vous"


def test_carte_sans_registre_prend_celui_de_l_enregistrement():
    contexte = "Tu viens ce soir ? Le bus est en retard. Ton frère arrive."
    assert registre("Le bus est en retard.", contexte) == "tu"
    assert boutons("info", "Le bus est en retard.", contexte) == INFO_TU


def test_egalite_dans_la_carte_puis_contexte():
    contexte = "Vous êtes là ? Tu viens et vous partez. Votre taxi arrive."
    assert registre("Tu viens et vous partez.", contexte) == "vous"


def test_aucun_registre_nulle_part_donne_vous():
    assert registre("Le bus est en retard.", "Le bus est en retard. Il pleut.") == "vous"


def test_repeter_au_vouvoiement():
    assert boutons("consigne", "Signez votre formulaire.")[-1] == VOUS
    assert boutons("info", "Vous êtes inscrite.")[-1] == VOUS
    assert boutons("hors_categorie", "Ben vous savez.")[-1] == VOUS
    assert boutons("question", "Vous avez faim ?")[-1] == VOUS
    assert boutons("question", "Quand partez-vous ?")[-1] == VOUS
