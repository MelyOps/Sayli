"""Boutons de réponse d'une carte, choisis par des règles fixes (pas par un modèle).

Une carte a une étiquette (question, consigne, info, hors_categorie) et un texte.
Sayli ne répond jamais à la place de la personne : elle propose des boutons.
Les boutons suivent le registre : tutoiement ou vouvoiement (vous par défaut).
Toutes les cartes finissent par « Autre… » puis « Répéter » (toujours le dernier).
Aucune réponse n'est générée : les libellés sont fixes.
"""

import re

from sayli.produit.politesse import politesse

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

# « Vous avez une table qui se libère ? », « Est-ce que… ? » : la réponse est oui ou non.
# « qui » n'interroge qu'au début, après « à », « avec »…, ou après « c'est » ou « sais ».
_QUI_RELATIF = re.compile(
    r"(?<!^)(?<!\bmais )(?<!\bet )(?<!\bbon )(?<!, )(?<!\bah )(?<!\balors )(?<!\bdonc )"
    r"(?<!\bà )(?<!\bavec )(?<!\bpour )(?<!\bchez )(?<!\bde )(?<!\best )(?<!sais )(?<!savez )"
    r"\bqui\b(?!\s*\?)",
    re.IGNORECASE,
)
_EST_CE_QUE = re.compile(
    r"^\W*(?:(?:et|mais|bon|bah|ah|alors|sinon)\W+)*est-ce qu(?:e\b|['’])", re.IGNORECASE
)

# Registre : on compte les mots. « t' » compte (« t'as »), pas « vousvoyé » ni « Vosges ».
_TUTOIEMENT = re.compile(r"\b(tu|te|toi|ton|ta|tes)\b|\bt['’]", re.IGNORECASE)
_VOUVOIEMENT = re.compile(r"\b(vous|votre|vos)\b", re.IGNORECASE)
# « rendez-vous » est un nom : il ne dit rien du registre (« Tu as rendez-vous ? »).
_RENDEZ_VOUS = re.compile(r"\brendez-vous\b", re.IGNORECASE)

_SEPARATEUR_X_OU_Y = " ou "

AUTRE = "Autre…"  # texte exact : app.js ouvre le champ libre quand on clique dessus

# « ou pas », « ou non », « oui ou non », « ou quoi » : la réponse est oui ou non.
_OUI_OU_NON = re.compile(r"\b(ou pas|ou non|oui ou non|ou quoi)\b", re.IGNORECASE)

# « Tu viens ou tu viens pas ? » : le même verbe, repris avec « pas ».
_VERBE_REPRIS = re.compile(
    r"\b(je|tu|on|il|elle|nous|vous|ils|elles)\s+(\w+)\b.*\bou\s+\1\s+(?:ne\s+)?\2\s+pas\b",
    re.IGNORECASE,
)

# Un choix « X ou Y » ne fait pas un bouton s'il contient un sujet : c'est alors une
# phrase (« T'as faim ou on ne mange pas ? »), pas un choix court.
_SUJET = re.compile(
    r"(^|\s)(tu|je|on|il|elle|ils|elles|nous|vous|ça|c['’]est|t['’]\S*|j['’]\S*)(?=\s|$)",
    re.IGNORECASE,
)
MOTS_MAX_PAR_CHOIX = 3  # sans compter l'article : « le chocolat au lait » passe

# Article au début d'un choix. « de la », « de l' » comptent comme un seul article.
_ARTICLE = re.compile(r"(?:(?:le|la|les|un|une|des|du|de la)\s+|(?:de )?l['’])", re.IGNORECASE)
MOTS_AVANT_POUR_ARTICLE = 2  # on cherche l'article de X jusqu'à 2 mots plus tôt

# Demande polie en question (« Tu peux baisser le son ? ») : D'accord, en plus de Oui et Non.
# Après « tu peux », il faut un infinitif, avec au plus trois petits mots avant lui.
_DEMANDE_POLIE = re.compile(
    r"(?:^|,)\W*(?:(?:et|mais|bon|bah|ah|alors|sinon|du coup|d['’]ailleurs)\s+"
    r"(?:toi\s+|vous,?\s+(?=vous))?)*"
    r"(?:est-ce que\s+)?(?:tu peux|vous pouvez|tu pourrais|vous pourriez|peux[- ]tu"
    r"|pouvez[- ]vous|pourrais[- ]tu|pourriez[- ]vous)\s+"
    r"(?:(?:me|te|le|la|les|lui|leur|nous|vous|y|en|pas|bien|juste|aussi|encore|vite|quand même)"
    r"\s+|[mtl]['’]\s*){0,3}"
    r"(?:[mtl]['’])?(?!hier\b)\w*(?:er|ir|re|oir)\b",
    re.IGNORECASE,
)
_S_IL_VOUS_PLAIT = re.compile(r"\bs['’]il (?:te|vous) pla[iî]t\b", re.IGNORECASE)
# « Je peux… ? », « on peut… ? » demandent une permission : la réponse reste Oui ou Non.
_PERMISSION = re.compile(r"\b(?:je peux|on peut|puis-je|peut-on)\b", re.IGNORECASE)

# « Tu sais quoi ? » seulement si « quoi » termine la phrase (« Tu sais quoi faire ? »
# est une vraie question). « Tu sais où… ? » : la personne peut aussi répondre oui.
_SAIS_QUOI = re.compile(r"\b(tu sais|vous savez) quoi\s*[?!.…]*\s*$", re.IGNORECASE)
_SAIS_OU = re.compile(r"\b(tu sais|vous savez) où\b", re.IGNORECASE)

# Une info pratique (un changement à prévoir) : on remercie d'avoir prévenu.
_INFO_PRATIQUE = re.compile(r"\b(demain|prévois|prévoyez|travaux)\b", re.IGNORECASE)

_PLUTOT = re.compile(r"^(?:plutôt|bien|alors|sinon)\s+", re.IGNORECASE)  # « ou plutôt un café »


def _choix_valide(choix: str) -> bool:
    if _SUJET.search(choix):
        return False
    mots = _ARTICLE.sub("", choix, count=1).split() if _ARTICLE.match(choix) else choix.split()
    return 0 < len(mots) <= MOTS_MAX_PAR_CHOIX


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
    """Renvoie "fermee", "x_ou_y", "ouverte", "sais_quoi", "sais_ou" ou "demande_polie".

    - « ou pas », « ou non », « oui ou non », « ou quoi » : fermée.
    - « A, B ou C » : ouverte, pour ne jamais cacher un choix.
    - « X ou Y » : deux boutons si X et Y font 3 mots ou moins, sans sujet ;
      sinon ouverte.
    - « Tu peux » ou « vous pouvez » suivi d'un verbe : demande polie, sauf « X ou Y ».
      « s'il te plaît » aussi, sauf dans une question ouverte (« Où est la gare, s'il
      vous plaît ? ») ou une permission (« Je peux entrer, s'il vous plaît ? »).
    """
    demande_polie = _DEMANDE_POLIE.search(texte) is not None
    if _OUI_OU_NON.search(texte) or _VERBE_REPRIS.search(texte):
        return "demande_polie" if demande_polie else "fermee"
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
    if demande_polie:
        return "demande_polie"
    if _INTERROGATIF.search(_QUI_RELATIF.sub(" ", texte)) and not _EST_CE_QUE.search(texte):
        return "ouverte"
    if _S_IL_VOUS_PLAIT.search(texte) and not _PERMISSION.search(texte):
        return "demande_polie"
    return "fermee"


def _majuscule(mots: str) -> str:
    return mots[:1].upper() + mots[1:]


def _debut_de_x(mots: list[str], n: int) -> int | None:
    """Où commence X s'il a un article : aux n derniers mots, un peu avant, ou après."""
    debut = max(len(mots) - n, 0)
    plus_tot = range(debut, max(debut - MOTS_AVANT_POUR_ARTICLE, 0) - 1, -1)
    for i in [*plus_tot, *range(debut + 1, len(mots))]:
        if i < debut and mots[i].endswith(","):
            break  # une virgule sépare X de ce qui précède
        if _ARTICLE.match(" ".join(mots[i:])):
            # « de la soupe » : garder « de » avec « la ».
            partitif = (
                i > 0 and mots[i - 1].lower() == "de" and mots[i].lower()[:2] in ("la", "l'", "l’")
            )
            return i - 1 if partitif else i
    return None


def choix_x_ou_y(texte: str) -> tuple[str, str]:
    """X et Y autour du dernier " ou ", courts pour tenir sur un bouton.

    Y = ce qui suit " ou ", sans la ponctuation finale.
    X = autant de mots que Y, juste avant " ou ", sans virgule éventuelle.
    Les deux ont la même forme : si Y a un article, X garde le sien ; si un seul des deux
    a un article, on l'enlève. Les deux commencent par une majuscule.
    Exemples : "Tu veux du thé ou du café ?" -> ("Du thé", "Du café") ;
    "Vous préférez le matin ou l'après-midi ?" -> ("Le matin", "L'après-midi").
    """
    position = texte.lower().rindex(_SEPARATEUR_X_OU_Y)
    mots = texte[:position].strip().rstrip(",").split()
    y = texte[position + len(_SEPARATEUR_X_OU_Y) :].strip().rstrip("?!. ")
    y = _PLUTOT.sub("", y)
    n = max(len(y.split()), 1)
    if _ARTICLE.match(y):
        debut = _debut_de_x(mots, n)
        if debut is None:  # X n'a pas d'article : Y perd le sien
            y = _ARTICLE.sub("", y, count=1)
            debut = max(len(mots) - max(len(y.split()), 1), 0) if len(mots) > n else 0
        x = " ".join(mots[debut:])
    else:
        x = " ".join(mots[-n:])
        if _ARTICLE.match(x):
            x = _ARTICLE.sub("", x, count=1)
    x = x.strip(",").strip()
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


def boutons(
    etiquette: str, texte: str, contexte: str = "", secours: str | None = None
) -> list[str]:
    """La liste des boutons d'une carte : « Autre… » puis « Répéter » à la fin.

    contexte : le texte de toutes les cartes de l'enregistrement, pour le registre.
    secours : l'étiquette du modèle quand la carte montre une info à sa place (T67). La
    réponse qui manquerait reste proposée : « Je m'en occupe » pour une consigne, Oui et
    Non pour une question.
    """
    vous = registre(texte, contexte) == "vous"
    if etiquette not in ("question", "consigne", "info", "hors_categorie"):
        raise ValueError(f"Étiquette inconnue : {etiquette!r}")
    reponses_polies = politesse(texte, vous)
    if reponses_polies is not None:
        debut = list(reponses_polies)
    elif etiquette == "question":
        sous_type = sous_type_question(texte)
        if sous_type == "fermee":
            debut = ["Oui", "Non", "Je ne sais pas", "Une minute"]
        elif sous_type == "demande_polie":
            debut = ["D'accord", "Oui", "Non", "Une minute"]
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
        if secours == "question":
            debut = ["Oui", "Non", "Je vois", debut[-1]]
        elif secours == "consigne":
            debut = [debut[0], "Je vois", debut[-1], "Je m'en occupe"]
    return [*debut, AUTRE, bouton_repeter(texte, contexte)]
