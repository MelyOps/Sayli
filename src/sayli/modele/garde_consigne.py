"""Règles de mots de la T66 : marqueurs du début, réactions, signes de demande.

Ce module ne classe rien : il répond à des questions simples sur un texte.
hybride.py s'en sert, seulement avec l'option regles=True (désactivée par défaut).

Pas d'analyse grammaticale : des listes de mots et des terminaisons. Un verbe rare peut
donc être manqué (limite écrite dans DECISIONS.md, T66).
"""

import re
import unicodedata

from sayli.texte import normaliser

_FIN_DE_MOT = r"(?![\w'’-])"  # « moi-même » ou « tiens-moi » ne sont pas des marqueurs
_PONCTUATION = r"[\s.,;:!…]"  # sans « ? » : une question n'est jamais touchée

# --- Marqueurs du début et réactions ---

# « Tiens » est aussi un verbe (« Tiens la porte », « Tiens bon ») : c'est un marqueur
# seulement devant une ponctuation, la fin, un sujet ou un marqueur sans ambiguïté.
_TIENS = (
    r"tiens(?=\s*(?:[.,;:!…]|$)"
    r"|\s+(?:je|tu|il|elle|on|nous|vous|ils|elles|donc|alors|ben|bah|euh|ah|oh|voilà|tiens)\b"
    r"|\s+[jtc]['’])"
)
_MARQUEURS = (
    r"ok|donc|du coup|bon|ben|bah|alors|euh|en fait|voilà|bref|ah non|ah|oh|"
    r"franchement|par contre|moi|personnellement|" + _TIENS
)
_REACTIONS = (
    r"exactement|c['’]est ça|carrément|grave|voilà|pas faux|ah bon|ok|d['’]accord|"
    r"ouais|oui|non|mince"
)

_DEBUT = re.compile(rf"{_PONCTUATION}*(?:(?:{_MARQUEURS}){_FIN_DE_MOT}{_PONCTUATION}*)+", re.I)
_SEULEMENT_REACTION = re.compile(
    rf"{_PONCTUATION}*(?:(?:{_REACTIONS}|{_MARQUEURS}){_FIN_DE_MOT}{_PONCTUATION}*)+", re.I
)


def enlever_marqueurs(texte: str) -> str:
    """Le texte sans ses marqueurs du début, pour classer seulement (jamais pour afficher).

    S'il ne resterait aucun mot, le texte est rendu entier.
    """
    texte = normaliser(texte)
    debut = _DEBUT.match(texte)
    reste = texte[debut.end() :] if debut else texte
    return reste if re.search(r"\w", reste) else texte


def est_reaction(texte: str) -> bool:
    """Vrai si la carte n'est faite que de réactions ou de marqueurs (« Ah ouais, ok. »)."""
    return _SEULEMENT_REACTION.fullmatch(normaliser(texte)) is not None


# --- Verbes ---


def _sans_accents(texte: str) -> str:
    """Minuscules sans accents : Whisper écrit parfois « Eteins » pour « Éteins »."""
    decompose = unicodedata.normalize("NFD", texte.lower())
    return "".join(c for c in decompose if not unicodedata.combining(c))


def _mots(texte: str) -> list[str]:
    """Les mots sans accents, coupés aux apostrophes et aux traits d'union."""
    return re.findall(r"\w+", _sans_accents(texte))


# Verbes en -er courants : la même forme sert à « tu » (impératif) et à « il » (présent).
_VERBES_EN_E = frozenset(
    """
    accepte accompagne accroche aide ajoute allume amene annule appelle apporte appuie arrete
    arrive arrose attache attrape avance baisse balance bouge branche brosse cache calme change
    cherche chante coche colle commande commence compte continue controle coupe couche croise
    debarrasse debranche decoupe demande demarre deplace depeche depose descelle dessine donne
    double ecoute ecarte echange emmene empeche emporte enfile enleve entre enregistre envoie
    epluche essaie essaye essuie etale evite explique ferme frappe gare garde gagne glisse goute
    habille imprime indique installe invite jette joue lache laisse lance lave leve libere livre
    mange marche melange menage monte montre nettoie note occupe oublie pardonne parle partage
    passe patiente paye paie penche pense plie pose pousse prepare presente presse prete profite
    propose quitte raccroche raconte ralentis ramasse ramene range rappelle rapporte recommence
    recule refuse regarde regle relache remonte remplace remue rentre renverse repare repasse
    repete repose reserve respire reste retourne retire retrouve reveille reviens rince saute
    secoue separe serre signale signe sonne souffle stationne supprime surveille telephone tente
    termine tire tombe touche tourne traverse trempe trie trouve utilise valide verifie verse
    vide visse vote ouvre couvre decouvre offre cueille recupere rembourse recopie copie
    """.split()
)
# Autres impératifs à « tu », et ceux à « vous » ou « nous » qui ne suivent pas une règle.
_AUTRES_IMPERATIFS = frozenset(
    """
    va vas viens reviens tiens retiens fais refais dis redis mets remets promets prends reprends
    apprends comprends attends descends rends vends reponds tends etends suspends perds mords
    sors pars repars dors sers cours lis relis ecris inscris conduis traduis construis finis
    choisis remplis reflechis ralentis reussis grandis rougis saisis avertis previens deviens
    bois crois vois revois recois eteins peins plains rejoins crains assieds assois sois soyez
    aie aies ayez sache sachez veuille veuillez faites refaites dites redites stop
    allons faisons prenons mettons voyons venons partons sortons attendons buvons finissons
    disons descendons soyons ayons
    """.split()
)
_PAS_VERBE_EN_EZ = frozenset({"chez", "assez", "nez", "rez"})
# Mots en -e qui ouvrent souvent une phrase sans être un impératif.
_PAS_IMPERATIF_EN_E = frozenset(
    """
    elle une ce que le de je me te se ne notre votre cette quelle chaque comme contre meme juste
    presque toute autre quatre onze douze treize quatorze quinze seize trente quarante cinquante
    soixante mille madame mademoiselle monde encore ensuite puisque lorsque parce jusque derriere
    outre sauve quelque aucune personne mince peutetre rare triste
    """.split()
)
# Après un impératif rare, on attend ce qu'il désigne : « Repasse ta chemise. »
_SUITE_IMPERATIF = frozenset(
    """
    le la les l un une des du de ton ta tes votre vos mon ma mes son sa ses notre nos ce cet cette
    ces moi toi lui leur nous vous y en pas plus bien ca
    """.split()
)
# « n'importe quoi », « n'empêche », « n'est-ce pas » : pas des ordres au négatif.
_FAUX_NEGATIFS = frozenset({"importe", "empeche", "est"})


def _forme_en_ez(mot: str) -> bool:
    return len(mot) > 3 and mot.endswith("ez") and mot not in _PAS_VERBE_EN_EZ


def commence_par_un_imperatif(texte: str) -> bool:
    """Vrai si le premier mot est un verbe à l'impératif, y compris au négatif."""
    mots = _mots(texte)
    if not mots:
        return False
    premier, suivant = mots[0], mots[1] if len(mots) > 1 else ""
    if premier == "ne":
        return True
    if premier == "n":
        return suivant not in _FAUX_NEGATIFS
    if premier == "rendez" and suivant == "vous":
        return False  # le nom « rendez-vous »
    if premier == "entre" and suivant in {"nous", "vous", "eux", "les", "le", "la", "deux"}:
        return False  # la préposition : « Entre nous, … »
    if premier in _VERBES_EN_E or premier in _AUTRES_IMPERATIFS or _forme_en_ez(premier):
        return True
    if premier.endswith("ons") and premier[:-3].removesuffix("e") + "e" in _VERBES_EN_E:
        return True  # « Rangeons », « Fermons »
    if premier == "suis":
        return suivant in {"moi", "le", "la", "les", "nous"}  # pas « Suis fatigué »
    return (
        premier.endswith("e")
        and len(premier) > 3
        and premier not in _PAS_IMPERATIF_EN_E
        and suivant in _SUITE_IMPERATIF
    )


# --- Signes de demande ---

_DEMANDE = re.compile(
    r"\b(?:tu dois|vous devez|tu peux|vous pouvez|peux[- ]tu|pouvez[- ]vous|merci de|merci d['’]"
    r"|s['’]il (?:te|vous) pla[iî]t|n['’]oublie[sz]? pas|n['’]oubliez pas|veuillez"
    r"|il faut (?:que tu|que vous|que t['’]))"
    r"|^(?:il )?faut\b"
    # « Pense à… » ouvre une demande ; « je pense à… », « mon frère pense à… » non.
    r"|(?:^|[.,;:!…]\s*|\b(?:et|mais|puis|surtout)\s+)pensez? (?:à|au|aux)\b",
    re.I,
)


def a_un_signe_de_demande(texte: str) -> bool:
    """Vrai si la phrase, sans ses marqueurs du début, demande quelque chose à quelqu'un."""
    return commence_par_un_imperatif(texte) or _DEMANDE.search(texte) is not None


# --- Exclamations sans verbe conjugué ---

_SUJET = re.compile(r"\b(?:je|tu|il|elle|on|nous|vous|ils|elles|ça)\b|\b[jtc]['’]", re.I)
# Avec leurs accents : « a » est un verbe, « à » n'en est pas un.
_FORMES_CONJUGUEES = frozenset(
    """
    est sont était étaient sera seront serait a ont avait avaient aura auront va vont ira iront
    fait font fera feront faut faudra peut peuvent pourra doit doivent devra veut veulent voudra
    vient viennent viendra revient reviennent sait savent prend prennent met mettent part partent
    sort sortent dit disent voit voient dort dorment tient tiennent pleut neige finit finissent
    perd perdent rend rendent attend attendent répond répondent court courent boit boivent lit
    lisent écrit écrivent ouvrent marchent arrivent rentrent mangent jouent commencent restent
    passent chantent gagnent tombent ferment parlent manque manquent brûle brûlent fonctionne
    fonctionnent suffit vaut existe déborde sent sentent bout grandit
    """.split()
)
_IMPARFAIT = re.compile(r"\w{3,}(?:aient|eait|sait|rait|dait|tait|nait|lait|vait|mait|çait)$")
_NOMS_EN_AIT = frozenset({"souhait", "portrait", "extrait", "parfait", "bienfait", "retrait"})
_QUEL = re.compile(r"(?:quel|quelle|quels|quelles)\b", re.I)


def _a_un_verbe_conjugue(texte: str) -> bool:
    mots = re.findall(r"\w+", texte.lower())
    if _SUJET.search(texte) or any(m in _FORMES_CONJUGUEES for m in mots):
        return True
    if any(_IMPARFAIT.fullmatch(m) and m not in _NOMS_EN_AIT for m in mots):
        return True
    if "rendez-vous" not in texte.lower() and any(_forme_en_ez(m) for m in mots):
        return True
    # « Quelle marche ! » : après « quel », un mot comme « marche » est un nom.
    return not _QUEL.match(texte) and any(_sans_accents(m) in _VERBES_EN_E for m in mots)


def est_exclamation_sans_verbe(texte: str) -> bool:
    """Vrai pour « Quel vacarme ! », faux s'il y a un verbe conjugué, une demande ou un « ? »."""
    texte = normaliser(texte)
    return (
        texte.endswith("!")
        and "?" not in texte
        and not a_un_signe_de_demande(texte)
        and not _a_un_verbe_conjugue(texte)
    )
