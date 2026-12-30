"""Boutons de réponse d'une carte, choisis par des règles fixes (pas par un modèle).

Une carte a une étiquette (question, consigne, info, hors_categorie) et un texte.
Sayli ne répond jamais à la place de la personne : elle propose des boutons.
Les boutons suivent le registre : tutoiement ou vouvoiement (vous par défaut).
Toutes les cartes finissent par « Autre… » puis « Répéter » (toujours le dernier).
Aucune réponse n'est générée : les libellés sont fixes.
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

# Registre : on compte les mots. « t' » compte (« t'as »), pas « vousvoyé » ni « Vosges ».
_TUTOIEMENT = re.compile(r"\b(tu|te|toi|ton|ta|tes)\b|\bt['’]", re.IGNORECASE)
_VOUVOIEMENT = re.compile(r"\b(vous|votre|vos)\b", re.IGNORECASE)
# « rendez-vous » est un nom : il ne dit rien du registre (« Tu as rendez-vous ? »).
_RENDEZ_VOUS = re.compile(r"\brendez-vous\b", re.IGNORECASE)

_SEPARATEUR_X_OU_Y = " ou "

AUTRE = "Autre…"  # texte exact : app.js ouvre le champ libre quand on clique dessus

# « ou pas », « ou non », « oui ou non », « ou quoi » : la réponse est oui ou non.
_OUI_OU_NON = re.compile(r"\b(ou pas|ou non|oui ou non|ou quoi)\b", re.IGNORECASE)

# Un choix « X ou Y » ne fait pas un bouton s'il contient un sujet : c'est alors une
# phrase (« T'as faim ou on ne mange pas ? »), pas un choix court.
_SUJET = re.compile(
    r"(^|\s)(tu|je|on|il|elle|ils|elles|nous|vous|ça|c['’]est|t['’]\S*|j['’]\S*)(?=\s|$)",
    re.IGNORECASE,
)
MOTS_MAX_PAR_CHOIX = 3

# « Tu sais quoi ? » seulement si « quoi » termine la phrase (« Tu sais quoi faire ? »
# est une vraie question). « Tu sais où… ? » : la personne peut aussi répondre oui.
_SAIS_QUOI = re.compile(r"\b(tu sais|vous savez) quoi\s*[?!.…]*\s*$", re.IGNORECASE)
_SAIS_OU = re.compile(r"\b(tu sais|vous savez) où\b", re.IGNORECASE)

# Une info pratique (un changement à prévoir) : on remercie d'avoir prévenu.
_INFO_PRATIQUE = re.compile(r"\b(demain|prévois|prévoyez|travaux)\b", re.IGNORECASE)

# Politesses : la carte n'est QUE ça, avec ponctuation et quelques mots acceptés.
_MOTS_ACCEPTES = re.compile(r"\b(beaucoup|madame|monsieur|à tous)\b", re.IGNORECASE)
_PONCTUATION = re.compile(r"[.,;:!?…«»\"()-]")
POLITESSES = {
    "bonjour": ["Bonjour"],
    "bonsoir": ["Bonsoir"],
    "salut": ["Salut"],
    "coucou": ["Salut"],
    "au revoir": ["Au revoir", "Bonne journée"],
    "bonne journée": ["Au revoir", "Bonne journée"],
    "merci": ["De rien", "Avec plaisir"],
}


def _choix_valide(choix: str) -> bool:
    mots = choix.split()
    return 0 < len(mots) <= MOTS_MAX_PAR_CHOIX and not _SUJET.search(choix)


def _liste_de_choix(texte: str) -> bool:
    """Vrai pour « A, B ou C » : une virgule avant le dernier « ou », sans sujet entre.

    Une virgule collée à « ou » (« du thé, ou du café ») ne compte pas.
    """
    avant = texte[: texte.lower().rindex(_SEPARATEUR_X_OU_Y)].rstrip()
    if avant.endswith(","):
        avant = avant[:-1]
    if "," not in avant:
        return False
    morceau = avant[avant.rindex(",") + 1 :]
    return not _SUJET.search(morceau)


def sous_type_question(texte: str) -> str:
    """Renvoie "fermee", "x_ou_y", "ouverte", "sais_quoi" ou "sais_ou".

    - « ou pas », « ou non », « oui ou non », « ou quoi » : fermée.
    - « A, B ou C » : ouverte, pour ne jamais cacher un choix.
    - « X ou Y » : deux boutons si X et Y font 3 mots ou moins, sans sujet ;
      sinon ouverte.
    """
    if _OUI_OU_NON.search(texte):
        return "fermee"
    if _SEPARATEUR_X_OU_Y in texte.lower():
        if _liste_de_choix(texte):
            return "ouverte"
        if all(map(_choix_valide, choix_x_ou_y(texte))):
            return "x_ou_y"
        return "ouverte"
    if _SAIS_QUOI.search(texte):
        return "sais_quoi"
    if _SAIS_OU.search(texte):
        return "sais_ou"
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


def _compter(texte: str) -> tuple[int, int]:
    """Nombre de mots de tutoiement et de vouvoiement, sans « rendez-vous »."""
    sans_rendez_vous = _RENDEZ_VOUS.sub(" ", texte)
    return (
        len(_TUTOIEMENT.findall(sans_rendez_vous)),
        len(_VOUVOIEMENT.findall(sans_rendez_vous)),
    )


def registre(texte: str, contexte: str = "") -> str:
    """Renvoie "tu" ou "vous".

    Le registre le plus fréquent dans la carte ; sinon (aucun ou égalité) le plus
    fréquent dans le contexte (tout l'enregistrement) ; sinon vous.
    """
    for morceau in (texte, contexte):
        tu, vous = _compter(morceau)
        if tu != vous:
            return "tu" if tu > vous else "vous"
    return "vous"


def bouton_repeter(texte: str, contexte: str = "") -> str:
    if registre(texte, contexte) == "vous":
        return "Vous pouvez répéter ?"
    return "Tu peux répéter ?"


def politesse(texte: str) -> list[str] | None:
    """Les boutons d'une carte qui n'est qu'une politesse, sinon None."""
    reste = _MOTS_ACCEPTES.sub(" ", _PONCTUATION.sub(" ", texte.lower()))
    return POLITESSES.get(" ".join(reste.split()))


def boutons(etiquette: str, texte: str, contexte: str = "") -> list[str]:
    """La liste des boutons d'une carte : « Autre… » puis « Répéter » à la fin.

    contexte : le texte de toutes les cartes de l'enregistrement, pour le registre.
    """
    vous = registre(texte, contexte) == "vous"
    if etiquette not in ("question", "consigne", "info", "hors_categorie"):
        raise ValueError(f"Étiquette inconnue : {etiquette!r}")
    reponses_polies = politesse(texte) if etiquette != "question" else None
    if reponses_polies is not None:
        debut = list(reponses_polies)
    elif etiquette == "question":
        sous_type = sous_type_question(texte)
        if sous_type == "fermee":
            debut = ["Oui", "Non", "Je ne sais pas", "Une minute"]
        elif sous_type == "x_ou_y":
            debut = [*choix_x_ou_y(texte), "Je ne sais pas", "Une minute"]
        elif sous_type == "sais_quoi":
            debut = ["Non, quoi ?", "Dites-moi" if vous else "Dis-moi"]
        elif sous_type == "sais_ou":
            debut = ["Oui", "Non, où ?", "Aucune idée"]
        else:
            debut = ["Je ne sais pas", "Une minute"]
    elif etiquette == "consigne":
        debut = ["D'accord", "Je m'en occupe", "Pas maintenant"]
    else:  # info ou hors_categorie
        if vous:
            debut = ["Ah bon ?", "Ah mince", "Je vois", "D'accord"]
        else:
            debut = ["Sérieux ?", "Oh non", "Haha", "Ok"]
        if etiquette == "info" and _INFO_PRATIQUE.search(texte):
            debut[-1] = "Merci de me prévenir"  # à la place de Ok ou D'accord
    return [*debut, AUTRE, bouton_repeter(texte, contexte)]
