"""Le type montré sur la carte (T67) : l'étiquette du modèle, corrigée par des règles de mots.

Le modèle A ne change pas : son étiquette reste dans l'API, le journal et la dérive. Ce
module décide seulement de ce que la personne voit :
1. une consigne prédite sans aucun signe de demande devient « info » ;
2. une info ou une hors_categorie qui contient un ordre clair devient « consigne » ;
3. une question prédite sans « ? » ni forme de question suit les deux règles ci-dessus ;
4. un texte dicté sans ponctuation qui commence comme une question (« mais pourquoi tu… »)
   devient « question » ; une carte qui n'est qu'une politesse reste « hors_categorie ».

Limites (DECISIONS.md, T67) : des listes de mots, sans analyse grammaticale. « Tu fermes la
porte. » n'est pas reconnue comme une demande.
"""

import re

from sayli.modele.garde_consigne import (
    a_un_signe_de_demande,
    commence_par_un_imperatif,
    enlever_marqueurs,
)
from sayli.modele.hybride import finit_par_point_d_interrogation
from sayli.produit.politesse import politesse
from sayli.texte import normaliser

# Ce qui ressemble à une demande, mais n'en est pas une (remplacé par « ce » avant de chercher).
_FAUSSE_DEMANDE = re.compile(
    r"\bmerci (?:de (?:ton|ta|tes|votre|vos)\b|d['’](?:être|avoir)\b)"
    r"|\b(?:tu dois|vous devez) (?:être|avoir)\b"
    r"|\b(?:il )?faut dire qu(?:e\b|['’])"
    r"|\bne (?:t['’]inqui[eè]te|vous inqui[eé]tez) pas\b"
    r"|\blaisse[zr]? tomber\b"
    r"|\b(?:tu peux|vous pouvez) (?:même )?(?:plus|pas)\b"
    r"|\brassure[sz]?[- ]moi\b"
    r"|\bexcuse[sz]?[- ]moi\b|\bdésolée?s?\b",
    re.I,
)
_DEMANDE_INDIRECTE = re.compile(
    r"\bil (?:va falloir|faudra|faudrait)\b"
    r"|\b(?:je (?:veux|voudrais)|j['’]aimerais) que (?:tu|vous)\b",
    re.I,
)
_ORDRE_SANS_IMPERATIF = re.compile(
    r"\bveuillez\b|\bfaut que (?:tu|vous|t['’])|\bn['’]oublie[sz]? pas\b"
    r"|\bs['’]il (?:te|vous) pla[iî]t\b|\bmerci de (?:ne pas )?\w+(?:er|ir|re)\b",
    re.I,
)
_LIAISONS = re.compile(r"^(?:(?:et|puis|mais|surtout|alors|donc|non|juste)\s+)+", re.I)
# Des impératifs qui servent surtout à parler : « attends, je cherche », « regarde ça ! ».
# Seuls, ils ne suffisent pas à transformer une info en consigne.
_IMPERATIFS_DE_CONVERSATION = re.compile(
    r"^(?:attends|attendez|(?:tiens|tenez)(?![- ](?:moi|nous|toi|vous)\b)"
    r"|regarde|regardez|[ée]coute|[ée]coutez|dis|dites|allez"
    r"|allons|va(?! \w+(?:er|ir|re)\b)|vas|voyons|disons|imagine|imaginez"
    r"|arr[êe]tez?(?! de\b| d['’])|n['’]importe|stop"
    r"|(?:laisse|laissez)(?=\s*(?:[.!…]|$)))\b",
    re.I,
)
_AUTRE_SUJET = re.compile(r"\b(?:il|elle|on|ils|elles|ça)\b", re.I)
_FORME_DE_QUESTION = re.compile(
    r"\best-ce qu|\bqu['’]est-ce|(?<!\brendez)-(?:tu|vous|il|elle|on|ils|elles)\b"
    r"|^(?:qui|où|quand|comment|combien|pourquoi|quel|quelle|quels|quelles)\b"
    r"|\b(?:tu fais|vous faites|on fait|c['’]est) quoi\b",
    re.I,
)


# « Attends, j'ai oublié mon sac » : un mot pour parler, pas une demande. Seul, il en est une.
_ATTENDS_SUIVI = re.compile(
    r"^(?:(?:ah|bah|non|mais|oui|bon)[\s,]+)*(?:attends|attendez|allez|vas-y|allez-y)"
    r"(?P<virgule>,)?\s+(?=\w)",
    re.I,
)
_SUJET = re.compile(r"(?:[jtc]['’]|(?:je|on|il|elle|ça|ne)\b)", re.I)

# « Je voulais juste savoir si tu viens. » : une question, même sans « ? ».
_QUESTION_INDIRECTE = re.compile(
    r"\bje (?:voulais|voudrais|veux) (?:(?:juste|bien|te|vous) )*(?:savoir|demander) s(?:i\b|['’])",
    re.I,
)
# Dictée sans ponctuation : « Mais pourquoi tu as pris… », « Mais c'est quoi cette scène… ».
_QUESTION_DICTEE = re.compile(
    r"^(?:(?:mais|et|ah|bah|attends|bon|non)\s+)*"
    r"(?:est-ce qu|pourquoi\b|comment (?:tu|vous|on|ça)\b|combien\b|où (?:est|sont|tu|vous|on)\b"
    r"|qui (?:a|est|veut|peut|vient)\b|c['’]est (?:quoi|qui|où|quand|quel|quelle|combien)\b)",
    re.I,
)


def _sans_attends(texte: str) -> str:
    """Sans « attends » devant une virgule, un sujet ou un ordre. « Attends ton tour » reste."""
    m = _ATTENDS_SUIVI.match(texte)
    if m is None:
        return texte
    suite = texte[m.end() :]
    if m["virgule"] or _SUJET.match(suite) or commence_par_un_imperatif(suite):
        return suite
    return texte


def _morceaux(texte: str) -> list[str]:
    """La phrase coupée aux virgules, sans les petits mots du début de chaque morceau."""
    morceaux = re.split(r"[,;:]\s+", enlever_marqueurs(texte))
    return [_LIAISONS.sub("", enlever_marqueurs(m)) for m in morceaux if m.strip()]


def a_une_demande(texte: str) -> bool:
    """Vrai s'il y a un signe de demande, même après une virgule (« Demain, apporte… »)."""
    if _DEMANDE_INDIRECTE.search(texte):
        return True
    texte = _sans_attends(texte)
    return any(a_un_signe_de_demande(m) for m in _morceaux(_FAUSSE_DEMANDE.sub("ce", texte)))


def a_un_ordre_clair(texte: str) -> bool:
    """Plus strict que a_une_demande : il faut un vrai impératif, ou « faut que tu »."""
    texte = _FAUSSE_DEMANDE.sub("ce", _sans_attends(texte))
    if _ORDRE_SANS_IMPERATIF.search(texte):
        return True
    morceaux = _morceaux(texte)
    for i, morceau in enumerate(morceaux):
        if not commence_par_un_imperatif(morceau) or _IMPERATIFS_DE_CONVERSATION.match(morceau):
            continue
        # « Elle rentre, range ses affaires » : le verbe suit un autre sujet, pas un ordre.
        if i == 0 or not _AUTRE_SUJET.search(morceaux[i - 1]):
            return True
    return False


def type_affiche(etiquette: str, texte: str) -> str:
    """Le type à montrer, à partir de l'étiquette du modèle et du texte de la carte."""
    texte = normaliser(texte)
    if etiquette != "question" and not texte.endswith("?") and politesse(texte):
        return "hors_categorie"
    if finit_par_point_d_interrogation(texte):
        return "question"
    if _QUESTION_INDIRECTE.search(texte):
        return "question"
    if texte[-1:].isalnum() and _QUESTION_DICTEE.search(texte):
        return "question"
    if etiquette == "question":
        if _FORME_DE_QUESTION.search(enlever_marqueurs(texte)) and not texte.endswith("!"):
            return "question"
        return "consigne" if a_un_ordre_clair(texte) else "info"
    if etiquette == "consigne":
        return "consigne" if a_une_demande(texte) else "info"
    return "consigne" if a_un_ordre_clair(texte) else etiquette
