"""Tests de l'augmentation contrefactuelle. Toutes les phrases sont inventées."""

import pytest

from sayli.donnees import contrefactuel as cf
from sayli.modele import entrainer as en

convertir = cf.vouvoiement_vers_tutoiement


@pytest.mark.parametrize(
    ("vous", "tu"),
    [
        ("Vous êtes là ?", "Tu es là ?"),
        ("Vous avez faim ?", "Tu as faim ?"),
        ("Vous pouvez venir demain ?", "Tu peux venir demain ?"),
        ("Vous voulez du thé ?", "Tu veux du thé ?"),
        ("Vous allez au lac ?", "Tu vas au lac ?"),
        ("Vous venez samedi ?", "Tu viens samedi ?"),
        ("Vous faites quoi ?", "Tu fais quoi ?"),
        ("Vous savez nager ?", "Tu sais nager ?"),
        ("Vous prenez le tram ?", "Tu prends le tram ?"),
        ("Vous voyez le phare ?", "Tu vois le phare ?"),
    ],
)
def test_verbes_irreguliers(vous, tu):
    assert convertir(vous) == tu


def test_chaque_verbe_irregulier_de_la_table_est_teste():
    attendu = "es as peux veux vas viens fais sais prends vois".split()
    assert list(cf.IRREGULIERS.values()) == attendu


@pytest.mark.parametrize("infinitif", cf.VERBES_ER)
def test_verbes_en_er(infinitif):
    radical = infinitif.removesuffix("er")
    assert convertir(f"Vous {radical}ez ici ?") == f"Tu {radical}es ici ?"


@pytest.mark.parametrize(
    ("forme", "attendu"),
    [
        ("achetez", "achètes"),
        ("appelez", "appelles"),
        ("envoyez", "envoies"),
        ("essayez", "essaies"),
        ("préférez", "préfères"),
        ("répétez", "répètes"),
    ],
)
def test_verbes_en_er_a_radical_change(forme, attendu):
    assert cf.ER_RADICAL_CHANGE[forme] == attendu
    assert convertir(f"Vous {forme} ça ?") == f"Tu {attendu} ça ?"


@pytest.mark.parametrize(
    ("vous", "tu"),
    [
        # inversion, avec ou sans trait d'union
        ("Voulez-vous une pomme ?", "Veux-tu une pomme ?"),
        ("Avez vous un stylo ?", "As tu un stylo ?"),
        ("Pouvez-vous vous asseoir ?", "Peux-tu t'asseoir ?"),
        # négation et petits mots avant le verbe
        ("Vous n'avez pas froid ?", "Tu n'as pas froid ?"),
        ("Vous n'allez pas au stade ?", "Tu ne vas pas au stade ?"),
        ("Est-ce que vous le voyez ?", "Est-ce que tu le vois ?"),
        # « vous » complément : te ou t'
        ("Je peux vous aider ?", "Je peux t'aider ?"),
        ("Je vous sers une soupe ?", "Je te sers une soupe ?"),
        ("Un thé, s'il vous plaît ?", "Un thé, s'il te plaît ?"),
        # verbes pronominaux
        ("Comment vous appelez-vous ?", "Comment t'appelles-tu ?"),
        ("Vous vous êtes trompé ?", "Tu t'es trompé ?"),
        ("Vous vous en occupez ?", "Tu t'en occupes ?"),
        # possessifs
        ("Vous avez votre valise ?", "Tu as ta valise ?"),
        ("Vous avez votre sac ?", "Tu as ton sac ?"),
        ("C'est votre écharpe ?", "C'est ton écharpe ?"),
        ("Où sont vos gants ?", "Où sont tes gants ?"),
        # « rendez-vous » est un nom : il ne change pas
        ("Vous avez rendez-vous ?", "Tu as rendez-vous ?"),
        # espace insécable avant le « ? » : même normalisation que partout
        ("Vous avez\u00a0soif\u202f?", "Tu as soif ?"),
    ],
)
def test_tournures(vous, tu):
    assert convertir(vous) == tu


@pytest.mark.parametrize(
    "texte",
    [
        "Vous lisez le journal ?",  # verbe hors de la table
        "Vous pourriez venir ?",  # temps hors de la table
        "Vous avez faim et vous buvez quoi ?",  # un seul des deux verbes est connu
        "Je viens avec vous ?",  # il faudrait « toi »
        "Et vous ?",
        "Vous êtes prêts ?",  # plusieurs personnes
        "Vous êtes toujours ouverts ?",
        "Êtes-vous prêts ?",
        "Vous pouvez être prêts ?",
        "Vous restez seuls ?",
        "Vous avez été surpris ?",
        "Je vous ai vus hier ?",
        "Vous venez tous ?",
        "Vous avez-vous un chat ?",  # phrase mal formée
        "Vous avez votre parapente ?",  # genre inconnu
        "Dites-moi si vous venez ?",  # impératif
        "Occupez-vous du chat",  # ordre possible : « occupe-toi »
        "Il fait beau ?",  # aucun vouvoiement : rien à changer
        "Tu as un rendez-vous ?",
        "",
    ],
)
def test_forme_inconnue_ou_doute_donne_none(texte):
    assert convertir(texte) is None


# --- Copies et entraînement ---

OBJETS = "pain riz lait sel miel thé beurre fromage raisin melon citron poivre".split()
QUESTIONS = [f"Vous avez du {o} ?" for o in OBJETS] + [f"Vous voulez du {o} ?" for o in OBJETS]


def exemples_inventes():
    autres = [(f"le {o} est rangé.", "info") for o in OBJETS]
    autres += [(f"range le {o}.", "consigne") for o in OBJETS]
    autres += [("Vous avez du chocolat blanc ?", "question")]  # hors MIAM : jamais copiée
    return [(q, "question") for q in QUESTIONS] + autres


def test_30_pour_cent_sans_point_et_comptes():
    copies, comptes = cf.creer_copies([*QUESTIONS, "Vous lisez ?", "Il pleut ?"], set(), 2026)
    assert comptes == {
        "copies": 24,
        "rejetees": 1,
        "sans_vouvoiement": 1,
        "doublons": 0,
        "sans_point": round(0.30 * 24),
    }
    assert sum(not c.endswith("?") for c in copies) == comptes["sans_point"]
    assert all(c == c.strip() for c in copies)


def test_meme_graine_memes_copies():
    assert cf.creer_copies(QUESTIONS, set(), 2026) == cf.creer_copies(QUESTIONS, set(), 2026)
    assert cf.creer_copies(QUESTIONS, set(), 2026) != cf.creer_copies(QUESTIONS, set(), 7)


def test_une_copie_deja_presente_est_ecartee():
    copies, comptes = cf.creer_copies(["Vous avez du pain ?"], {"tu as du pain ?"}, 2026, 0.0)
    assert copies == []
    assert comptes["doublons"] == 1


def test_les_copies_ne_touchent_jamais_la_validation():
    exemples = exemples_inventes()
    train, validation = en.decouper(exemples)
    copies, comptes = en.copies_contrefactuelles(train, validation, set(QUESTIONS))
    textes_copies = {t.rstrip(" ?") for t, _ in copies}

    # aucune copie en validation, et aucune copie d'une question de validation
    assert not textes_copies & {t.rstrip(" ?") for t, _ in validation}
    de_validation = [convertir(t) for t, e in validation if e == "question"]
    assert de_validation  # le test aurait sinon rien à vérifier
    assert not textes_copies & {t.rstrip(" ?") for t in de_validation if t}

    # seules les questions de MIAM sont copiées
    assert "Tu as du chocolat blanc" not in textes_copies
    assert comptes["copies"] == len(copies) == sum(t in QUESTIONS for t, _ in train)
    assert {e for _, e in copies} == {"question"}


def test_la_validation_est_la_meme_avec_et_sans_copies():
    exemples = exemples_inventes()
    sans = en.entrainer(exemples)
    avec = en.entrainer(exemples, questions_miam=set(QUESTIONS))
    assert avec["n_validation"] == sans["n_validation"]
    assert avec["n_train"] == sans["n_train"] + avec["contrefactuel"]["copies"]
    assert "contrefactuel" not in sans
