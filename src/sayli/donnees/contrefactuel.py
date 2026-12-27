"""Augmentation contrefactuelle : copier les questions en « vous » au tutoiement (T45).

Presque toutes les questions de MIAM contiennent « vous » : le modèle apprend le raccourci
« vous = question ». On lui montre donc les mêmes questions avec « tu », même étiquette.

Règle de prudence : une copie mal conjuguée apprendrait du faux français. Au moindre doute
(verbe hors de la table, genre inconnu, pluriel visible...), la fonction renvoie None et la
phrase n'est pas copiée. Ce module n'ouvre aucun fichier et n'affiche rien.
"""

import random
import re

from sayli.texte import normaliser

PART_SANS_POINT = 0.30

# Présent de l'indicatif : forme en « vous » -> forme en « tu ».
IRREGULIERS = {
    "êtes": "es",  # être
    "avez": "as",  # avoir
    "pouvez": "peux",  # pouvoir
    "voulez": "veux",  # vouloir
    "allez": "vas",  # aller
    "venez": "viens",  # venir
    "faites": "fais",  # faire
    "savez": "sais",  # savoir
    "prenez": "prends",  # prendre
    "voyez": "vois",  # voir
}

# Verbes en -er réguliers : « parlez » -> « parles ». La liste est explicite, car la
# terminaison ne suffit pas : « lisez » ou « mettez » ne sont pas des verbes en -er.
VERBES_ER = (
    "aider aimer ajouter arriver chercher commencer compter continuer demander donner "
    "écouter entrer expliquer fermer habiter jouer laisser manger marcher montrer "
    "occuper oublier parler passer penser porter poser préparer proposer quitter "
    "raconter regarder rencontrer rentrer rester retourner travailler trouver utiliser "
    "vérifier visiter"
).split()

# Verbes en -er dont le radical change avec « tu ».
ER_RADICAL_CHANGE = {
    "achetez": "achètes",
    "appelez": "appelles",
    "envoyez": "envoies",
    "essayez": "essaies",
    "préférez": "préfères",
    "répétez": "répètes",
}

FORMES_ER = {f"{v[:-2]}ez": f"{v[:-2]}es" for v in VERBES_ER} | ER_RADICAL_CHANGE
FORMES = IRREGULIERS | FORMES_ER

# « votre » -> « ton » ou « ta » : il faut le genre du mot suivant. Devant une voyelle, c'est
# toujours « ton » (ton adresse). Un mot absent de ces listes fait rejeter la phrase.
MASCULINS = set(
    "bureau café chef choix code collègue compte dossier fils frère jardin jeu métier mari "
    "message nom numéro père petit premier prénom problème projet rendez-vous repas sac "
    "téléphone train travail vélo village voisin".split()
)
FEMININES = set(
    "chambre clé commande date demande famille femme fille fin journée liste machine maison "
    "mère mission petite place porte première question réponse rue santé sœur table tâche "
    "valise ville voisine voiture".split()
)

VOYELLES = tuple("aàâeéèêëiîïoôuùûœ")
SUJETS = {"je", "j'", "il", "elle", "on", "nous", "ils", "elles", "qui", "ça", "cela"}
# Petits mots possibles entre « vous » et son verbe : « vous ne le voyez pas ».
CLITIQUES = {"ne", "n'", "me", "m'", "le", "la", "l'", "les", "nous", "lui", "leur", "en", "y"}
COMPLEMENTS = {"le", "la", "l'", "les", "en", "y"}
# Après ces mots, « vous » deviendrait « toi » : « avec vous ».
AVANT_TOI = {"avec", "chez", "entre", "selon", "par", "devant", "derrière", "et", "ou"}
PAS_INFINITIFS = {"hier", "quatre", "votre", "notre", "autre", "contre", "entre", "derrière"}
AUXILIAIRES = {"ai", "a", "avons", "ont", "avait", "avais", "avaient", "aura", "auront"}
# Le « vous » s'adresse à plusieurs personnes : « tu » serait faux.
PLURIELS = {"tous", "toutes", "ensemble", "messieurs", "mesdames", "combien"}
# Après ces mots, l'adjectif s'accorde avec « vous » : « êtes prêts », « restez seuls ».
ETATS = {"êtes", "être", "été", "restez", "rester"}
ADVERBES = set("pas plus jamais toujours déjà encore bien très trop vraiment aussi été".split())
INVARIABLES = {"dans", "sous", "vers", "près", "depuis", "français", "anglais"}
MOTS_EN_EZ = {"chez", "assez", "nez", "rez"}

MOT = re.compile(r"(\s*)([^\W\d_]+(?:-[^\W\d_]+)*['’]?|\S)")
POINT_FINAL = re.compile(r"\s*\?+$")


def _decouper(texte: str) -> tuple[list[str], list[str]]:
    """Les espaces avant chaque mot (ou signe), et les mots."""
    paires = MOT.findall(normaliser(texte))
    return [e for e, _ in paires], [m for _, m in paires]


def _minuscules(mots: list[str]) -> list[str]:
    return [m.lower().replace("’", "'") for m in mots]


def contient_vouvoiement(texte: str) -> bool:
    """Vrai si la phrase contient vous, votre ou vos (le nom « rendez-vous » ne compte pas)."""
    mots = _minuscules(_decouper(texte)[1])
    return any(
        m != "rendez-vous" and {"vous", "votre", "vos", "vôtre", "vôtres"} & set(m.split("-"))
        for m in mots
    )


def _sauter(mots: list[str], i: int, a_sauter: set[str]) -> int:
    while i < len(mots) and mots[i] in a_sauter:
        i += 1
    return i


def _pluriel_visible(mots: list[str], i: int) -> bool:
    """« (êtes) prêts », « (êtes) toujours ouverts » : l'accord montre plusieurs personnes."""
    i = _sauter(mots, i, ADVERBES | {"vous"})
    return i < len(mots) and mots[i].endswith(("s", "x")) and mots[i] not in INVARIABLES


def _est_infinitif(mot: str) -> bool:
    return len(mot) > 3 and mot.endswith(("er", "ir", "re")) and mot not in PAS_INFINITIFS


def _role(mots: list[str], i: int, verbes_pris: set[int]) -> tuple[str, int] | None:
    """Rôle du « vous » en position i : (« sujet », place du verbe), (« objet », i) ou None."""
    if i > 0 and mots[i - 1] in FORMES and i - 1 not in verbes_pris:
        return "sujet", i - 1  # « avez vous » écrit sans trait d'union
    verbe = _sauter(mots, i + 1, CLITIQUES | {"vous"})
    if verbe < len(mots) and mots[verbe] in FORMES:
        return "sujet", verbe
    if verbe < len(mots) and mots[verbe].removesuffix("-vous") in FORMES_ER:
        return "objet", i  # « comment vous appelez-vous »
    avant = mots[i - 1] if i > 0 else ""
    suite = _sauter(mots, i + 1, COMPLEMENTS)
    if suite < len(mots) and _est_infinitif(mots[suite]) and avant not in AVANT_TOI:
        return "objet", i  # « pour vous aider »
    if avant in {"ne", "n'"} and i > 1:
        avant = mots[i - 2]
    if avant in SUJETS and i + 1 < len(mots) and mots[i + 1][0].isalpha():
        return "objet", i  # « je vous écoute »
    return None


def _possessif(suivant: str) -> str | None:
    if suivant.startswith(VOYELLES) and not suivant.startswith("onz"):
        return "ton"
    if suivant in MASCULINS:
        return "ton"
    if suivant in FEMININES:
        return "ta"
    return None


def _casse(modele: str, mot: str) -> str:
    """Garde la majuscule du mot d'origine."""
    if len(modele) > 1 and modele.isupper():
        return mot.upper()
    return mot[0].upper() + mot[1:] if modele[0].isupper() else mot


def vouvoiement_vers_tutoiement(texte: str) -> str | None:
    """La phrase au tutoiement, ou None si elle n'est pas convertible à coup sûr.

    None aussi quand il n'y a aucun vouvoiement : la copie serait identique à l'original.
    """
    if not contient_vouvoiement(texte):
        return None
    espaces, originaux = _decouper(texte)
    mots = _minuscules(originaux)
    if PLURIELS & set(mots):
        return None
    for i, mot in enumerate(mots):
        if mot.removesuffix("-vous") in ETATS and _pluriel_visible(mots, i + 1):
            return None

    nouveaux: dict[int, str] = {}
    verbes_pris: set[int] = set()
    objets: set[int] = set()

    for i, mot in enumerate(mots):
        if mot.endswith("-vous") and mot != "rendez-vous":
            verbe = mot.removesuffix("-vous")
            # Sans « ? », « occupez-vous » peut être un ordre : « occupe-toi ».
            if verbe not in FORMES or (verbe in FORMES_ER and mots[-1] != "?"):
                return None
            nouveaux[i] = f"{FORMES[verbe]}-tu"
        elif mot == "vous" and i not in objets:
            role = _role(mots, i, verbes_pris)
            if role is None:
                return None
            if role[0] == "objet":
                objets.add(i)
                if i + 1 < len(mots) and mots[i + 1] in AUXILIAIRES:
                    if _pluriel_visible(mots, i + 2):  # « je vous ai vus »
                        return None
                continue
            verbe = role[1]
            verbes_pris.add(verbe)
            nouveaux[i] = "tu"
            nouveaux[verbe] = FORMES[mots[verbe]]
            objets.update(k for k in range(i + 1, verbe) if mots[k] == "vous")
            if mots[verbe] == "allez" and mots[verbe - 1].endswith("'"):
                if mots[verbe - 1] != "n'":
                    return None
                nouveaux[verbe - 1] = "ne"  # « n'allez » -> « ne vas »
                espaces[verbe] = " "
        elif mot == "votre":
            possessif = _possessif(mots[i + 1]) if i + 1 < len(mots) else None
            if possessif is None:
                return None
            nouveaux[i] = possessif
        elif mot == "vos":
            nouveaux[i] = "tes"

    # Tout ce qui reste au vouvoiement fait rejeter la phrase (verbe inconnu, impératif...).
    for i, mot in enumerate(mots):
        if i in nouveaux or i in objets or mot == "rendez-vous":
            continue
        for partie in mot.split("-"):
            if partie in {"vous", "vôtre", "vôtres", "dites", *FORMES}:
                return None
            if partie.endswith("ez") and partie not in MOTS_EN_EZ:
                return None

    # « te » en dernier : il devient « t' » selon le mot suivant, une fois converti.
    for i in sorted(objets):
        suivant = nouveaux.get(i + 1, mots[i + 1])
        if suivant.startswith("h") and not suivant.startswith("hab"):
            return None  # h muet ou aspiré : on ne devine pas
        if suivant == "y" or suivant.startswith((*VOYELLES, "h")):
            nouveaux[i] = "t'"
            espaces[i + 1] = ""
        else:
            nouveaux[i] = "te"

    return "".join(
        espace + (_casse(original, nouveaux[i]) if i in nouveaux else original)
        for i, (espace, original) in enumerate(zip(espaces, originaux, strict=True))
    )


def creer_copies(
    questions: list[str],
    interdits: set[str],
    graine: int,
    part_sans_point: float = PART_SANS_POINT,
) -> tuple[list[str], dict[str, int]]:
    """Copies au tutoiement, dont une part sans « ? » final, et les comptes.

    `interdits` : textes en minuscules qui existent déjà (entraînement et validation). Une
    copie identique à l'un d'eux est écartée. Même graine et mêmes questions = mêmes copies.
    """
    comptes = {"copies": 0, "rejetees": 0, "sans_vouvoiement": 0, "doublons": 0, "sans_point": 0}
    converties = []
    for question in questions:
        if not contient_vouvoiement(question):
            comptes["sans_vouvoiement"] += 1
            continue
        copie = vouvoiement_vers_tutoiement(question)
        if copie is None:
            comptes["rejetees"] += 1
        else:
            converties.append(copie)

    avec_point = [i for i, c in enumerate(converties) if c.endswith("?")]
    tirage = random.Random(graine)  # noqa: S311 (tirage reproductible, pas de sécurité)
    for i in tirage.sample(avec_point, round(part_sans_point * len(avec_point))):
        converties[i] = POINT_FINAL.sub("", converties[i])

    vus = set(interdits)
    copies = []
    for copie in converties:
        if not copie or copie.lower() in vus:
            comptes["doublons"] += 1
            continue
        vus.add(copie.lower())
        copies.append(copie)
    comptes["copies"] = len(copies)
    comptes["sans_point"] = sum(not c.endswith("?") for c in copies)
    return copies, comptes
