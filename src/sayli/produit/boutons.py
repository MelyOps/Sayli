"""Boutons de réponse d'une carte, choisis par des règles fixes (pas par un modèle).

Une carte a une étiquette (question, consigne, info, hors_categorie) et un texte.
Sayli ne répond jamais à la place de la personne : elle propose des boutons.
Le bouton « Répéter » suit le registre du texte : tutoiement ou vouvoiement.
"""

import re

MOTS_INTERROGATIFS = (
    "qui",
    "quoi",
    "où",
    "quand",
    "comment",
    "combien",
    "pourquoi",
    "quel",
    "quelle",
    "quels",
    "quelles",
    "lequel",
)

# Mot entier : pas collé à une autre lettre. « Vosges » ne compte donc pas pour « vos ».
_INTERROGATIF = re.compile(r"\b(" + "|".join(MOTS_INTERROGATIFS) + r")\b", re.IGNORECASE)
_VOUVOIEMENT = re.compile(r"\b(vous|votre|vos)\b", re.IGNORECASE)
# « rendez-vous » est un nom : il ne dit rien du registre (« Tu as rendez-vous ? »).
_RENDEZ_VOUS = re.compile(r"\brendez-vous\b", re.IGNORECASE)

_SEPARATEUR_X_OU_Y = " ou "


def sous_type_question(texte: str) -> str:
    """Renvoie "x_ou_y", "ouverte" ou "fermee"."""
    if _SEPARATEUR_X_OU_Y in texte.lower():
        return "x_ou_y"
    if _INTERROGATIF.search(texte):
        return "ouverte"
    return "fermee"


def _majuscule(mots: str) -> str:
    return mots[:1].upper() + mots[1:]


def choix_x_ou_y(texte: str) -> tuple[str, str]:
    """X et Y autour du dernier " ou ", courts pour tenir sur un bouton.

    Y = ce qui suit " ou ", sans la ponctuation finale.
    X = autant de mots que Y, juste avant " ou ", sans virgule éventuelle.
    Les deux commencent par une majuscule.
    Exemple : "Tu veux du thé ou du café ?" -> ("Du thé", "Du café").
    """
    position = texte.lower().rindex(_SEPARATEUR_X_OU_Y)
    avant = texte[:position].strip().rstrip(",").strip()
    y = texte[position + len(_SEPARATEUR_X_OU_Y) :].strip().rstrip("?!. ")
    nombre_de_mots = max(len(y.split()), 1)
    x = " ".join(avant.split()[-nombre_de_mots:]).strip(",").strip()
    return _majuscule(x), _majuscule(y)


def registre(texte: str) -> str:
    """Renvoie "vous" si le texte contient vous, votre ou vos (mot entier), sinon "tu"."""
    sans_rendez_vous = _RENDEZ_VOUS.sub(" ", texte)
    return "vous" if _VOUVOIEMENT.search(sans_rendez_vous) else "tu"


def bouton_repeter(texte: str) -> str:
    return "Vous pouvez répéter ?" if registre(texte) == "vous" else "Tu peux répéter ?"


def boutons(etiquette: str, texte: str) -> list[str]:
    """La liste des boutons du plan projet pour une carte."""
    repeter = bouton_repeter(texte)
    if etiquette == "question":
        sous_type = sous_type_question(texte)
        if sous_type == "fermee":
            return ["Oui", "Non", "Je ne sais pas", "Une minute", repeter]
        if sous_type == "ouverte":
            return ["Je ne sais pas", "Une minute", repeter, "Autre…"]
        x, y = choix_x_ou_y(texte)
        return [x, y, "Je ne sais pas", "Une minute", repeter]
    if etiquette == "consigne":
        return ["D'accord", "Je m'en occupe", "Pas maintenant", repeter]
    if etiquette == "info":
        return ["Compris", "Merci", repeter]
    if etiquette == "hors_categorie":
        return [repeter]
    raise ValueError(f"Étiquette inconnue : {etiquette!r}")
