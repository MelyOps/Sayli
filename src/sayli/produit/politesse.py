"""Les cartes qui ne sont qu'une politesse, et leurs réponses toutes prêtes (T67).

« Bonjour docteur », « Ah bah voilà, merci. », « Au revoir, bonne journée ! »… Une carte qui
dit autre chose en plus (« Bonjour, j'ai rendez-vous ») n'est pas une politesse : ses boutons
habituels restent. Les réponses sont fixes, au « tu » ou au « vous ».
"""

import re

_PONCTUATION = re.compile(r"[.,;:!?…«»\"()]")

# (nom, formules, réponses au tu, réponses au vous). « {} » : toi ou vous.
_MOI_AUSSI = "Merci, {} aussi"
_FAMILLES = (
    ("bonjour", r"re ?bonjour|bonjour|salut|coucou|hello|hey",
     ["Salut", "Salut, ça va ?"], ["Bonjour", "Bonjour, vous allez bien ?"]),
    ("bonsoir", r"bonsoir",
     ["Bonsoir", "Bonsoir, ça va ?"], ["Bonsoir", "Bonsoir, vous allez bien ?"]),
    # Whisper écrit parfois « Ça l'aime » pour « Salam ». Le texte de la carte ne change pas.
    ("salam", r"(?:as[ -]?)?s[ae]l[ae]m(?:oun?|u)?(?:[ -]?[wm]?[ae]l[aeiïyu]*k(?:ou|o|u)m)?"
     r"(?: wa rahmat\w*(?: wa bara\w*)?)?|salam à les cum|ça l['’]aime"
     r"|w[ae] ?[ae]l[aeiïyu]*k(?:ou|o|u)m(?:[ -]?(?:as[ -]?)?s[ae]l[ae]m)?",
     ["Wa aleykoum salam", "Salam", "Salut, ça va ?"], ["Wa aleykoum salam", "Salam", "Bonjour"]),
    ("ca_va", r"(?:comment )?ça va(?: bien)?(?: ou quoi)?|tranquille(?: ou quoi)?|bien ou quoi"
     r"|comment (?:tu vas|vas-tu|vous allez|allez-vous)"
     r"|tu vas bien|vous allez bien|et (?:toi|vous)",
     ["Ça va, et toi ?", "Très bien, merci", "Pas trop"],
     ["Ça va, et vous ?", "Très bien, merci", "Pas trop"]),
    ("allo", r"allô", ["Oui, allô ?", "Oui, je suis là"], None),
    ("enchante", r"enchantée?|ravie? de (?:te|vous) rencontrer",
     ["Moi de même", "Salut"], ["Moi de même", "Bonjour"]),
    ("bienvenue", r"(?:soyez la |sois la )?bienvenue?s?", ["Merci", "C'est gentil"], None),
    ("merci", r"(?:un grand |grand )?merci(?: (?:beaucoup|bien|infiniment|mille fois))?"
     r"|je (?:te|vous) remercie(?: (?:par avance|d['’]avance|beaucoup))?"
     r"|merci (?:par avance|d['’]avance)",
     ["De rien", "Avec plaisir"], None),
    ("de_rien", r"de rien|avec plaisir|je (?:t['’]en|vous en) prie|il n['’]y a pas de quoi",
     ["Merci encore", "Bonne journée"], None),
    ("pardon", r"excuse[sz]?[- ]moi|pardon|(?:je suis )?(?:vraiment )?désolée?",
     ["Pas de souci", "C'est pas grave", "Oui ?"],
     ["Pas de souci", "Ce n'est pas grave", "Oui ?"]),
    ("deranger", r"(?:excuse[sz]?[- ]moi|pardon|(?:je suis )?(?:vraiment )?désolée?)"
     r" (?:de|si je) (?:te|vous) (?:déranger|dérange|embêter|embête)",
     ["Salut", "Salut, je t'écoute", "Pas de souci"],
     ["Bonjour", "Bonjour, je vous écoute", "Pas de souci"]),
    ("felicitations", r"félicitations|bravo|joyeux anniversaire|bon anniversaire",
     ["Merci", "C'est gentil"], None),
    ("sante", r"(?:à tes|à vos) souhaits|bon rétablissement|soigne-toi bien|soignez-vous bien",
     ["Merci", "C'est gentil"], None),
    ("fetes", r"bonnes? fêtes?|joyeuses fêtes|bonne année|aïd moubarak|bon ramadan"
     r"|ramadan moubarak",
     [_MOI_AUSSI, "Merci"], None),
    ("appetit", r"bon appétit|bon courage|bonne chance|bonne route|bon voyage",
     [_MOI_AUSSI, "Merci"], None),
    ("souhait", r"(?:passez une |passe une )?(?:très )?bonne (?:journée|soirée|nuit|semaine"
     r"|continuation|fin de journée|fin de semaine)|bon week-?end|bonnes vacances"
     r"|bon après-midi|bonne après-midi",
     [_MOI_AUSSI, "Au revoir"], None),
    ("au_revoir", r"au revoir|bye|ciao|adieu", ["Au revoir", "Salut", "Bonne journée"],
     ["Au revoir", "Bonne journée"]),
    ("a_bientot", r"à (?:bientôt|demain|plus tard|plus|tout à l['’]heure|la prochaine"
     r"|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)",
     None, None),
)  # fmt: skip

# Des petits mots qui n'empêchent pas une carte d'être une politesse.
_REMPLISSAGE = (
    r"ah|oh|bah|ben|bon|alors|allez|voilà|ok|d['’]accord|oui|et|donc|euh|eh|encore|inch?['’]?all?ah?|hamdoull?i?ll?ah|hamdoulah|wallah|khey|khouya"
    r"|quand même|en tout cas|beaucoup|bien sûr|vraiment|à (?:tous|toutes|toi|vous)"
    r"|madame|monsieur|mademoiselle|messieurs|mesdames|docteur|maître|tout le monde"
    r"|les (?:gars|filles|amis)|maman|papa|tata|tonton|mamie|papi|wesh|hein"
    r"|ma sœur|mon frère|frère|frérot|mon reuf|bro|t['’]assures|tu assures|vous assurez"
    r"|c['’]est (?:très |trop )?gentil"
    r"|ouais|pour (?:tout|(?:votre|ton|ta) (?:aide|compréhension|patience|temps|accueil))"
    r"|de (?:votre|ton) aide"
)
_FORMULES = [(nom, re.compile(rf"(?:{formules})(?!\w)")) for nom, formules, _, _ in _FAMILLES]
_VIDE = re.compile(rf"(?:{_REMPLISSAGE})(?![\w'’-])")
_REPONSES = {nom: (tu, vous or tu) for nom, _, tu, vous in _FAMILLES}


def _familles(texte: str) -> list[tuple[str, str]] | None:
    """Les politesses de la carte, dans l'ordre ; None s'il y a autre chose dedans."""
    reste = " ".join(_PONCTUATION.sub(" ", texte.lower()).split())
    trouvees = []
    while reste:
        candidats = [(m.end(), nom, m.group()) for nom, f in _FORMULES if (m := f.match(reste))]
        if candidats:
            fin, nom, formule = max(candidats)
            trouvees.append((nom, formule))
        elif m := _VIDE.match(reste):
            fin = m.end()
        else:
            return None
        reste = reste[fin:].lstrip()
    return trouvees or None


def politesse(texte: str, vous: bool = True) -> list[str] | None:
    """Les réponses d'une carte qui n'est qu'une politesse, sinon None."""
    familles = _familles(texte)
    if familles is None:
        return None
    # La dernière formule compte (« Merci, bonne journée »), sauf un « merci » après un adieu.
    nom, formule = familles[-1]
    if nom == "merci" and len(familles) > 1 and familles[-2][0] in ("souhait", "au_revoir"):
        nom, formule = familles[-2]
    if re.match(r"salut|coucou|hey|hello|ciao|bye", formule):  # des mots qu'on dit au « tu »
        vous = False
    if re.search(r"\b(?:madame|monsieur|mesdames|messieurs|docteur|maître)\b", texte.lower()):
        vous = True
    if nom == "a_bientot":
        return [formule[:1].upper() + formule[1:], "Au revoir"]
    reponses = [r.format("vous" if vous else "toi") for r in _REPONSES[nom][vous]]
    if nom == "ca_va" and familles[0][0] == "salam":  # « Salam, ça va ? »
        reponses[0] = "Wa aleykoum salam, ça va, et " + ("vous ?" if vous else "toi ?")
    if nom == "salam" and formule.startswith("wa"):  # on nous rend déjà notre salam
        reponses = ["Vous allez bien ?" if vous else "Ça va ?"]
    if nom == "souhait":  # « Bonne soirée » : on peut la rendre telle quelle
        court = re.sub(r"^(?:passez|passe) une (?:très )?|^très ", "", formule)
        reponses.insert(1, court[:1].upper() + court[1:])
    return reponses
