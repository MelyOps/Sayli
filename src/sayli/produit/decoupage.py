"""Découper la transcription de Whisper en cartes courtes (T57).

Whisper rend des segments (début, fin, texte) qui ne suivent pas les phrases :
un segment peut contenir deux phrases, ou une phrase peut être coupée en deux.
On recolle les mots, puis on coupe, dans cet ordre :
a. après un « . », un « ? » ou un « ! » (sauf « ... » et les abréviations comme « M. ») ;
b. quand le silence entre deux mots dépasse `pause` secondes ;
c. si une carte dépasse MOTS_MAX mots, à la virgule la plus proche du milieu, puis on
   recommence si besoin.

Ce qu'on ne fait jamais :
- couper entre un nombre et son mot (« 9 heures », « 30 minutes », « à 16 h ») ;
- créer une carte de moins de MOTS_MIN mots, sauf si c'est une phrase entière (« Merci. ») ;
- couper une phrase de MOTS_MAX mots ou moins qui finit par « ? », même à une pause : le
  début perdrait son « ? ». Plus longue, elle se coupe aux pauses, jamais à la virgule.

Le texte n'est jamais réécrit : les cartes mises bout à bout redonnent la transcription.
Sans le temps de chaque mot, un mot prend les temps de son segment. Un texte tapé n'a pas
de temps du tout : la règle b ne s'applique pas.
"""

from collections.abc import Iterable
from dataclasses import dataclass

ABREVIATIONS = {"m.", "mme.", "mlle.", "dr.", "pr.", "st.", "ste.", "mr."}
# Secondes. Un choix de départ, pas une mesure : à régler sur nos histoires inventées avec
# python -m sayli.voix.pauses.
PAUSE = 0.8
MOTS_MAX = 20
MOTS_MIN = 3

NOMBRES_EN_LETTRES = frozenset(
    "un une deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze "
    "seize vingt trente quarante cinquante soixante cent cents mille".split()
)
HEURES = {"h", "heure", "heures"}


@dataclass(frozen=True)
class Mot:
    """Un mot et ses temps. Whisper garde l'espace devant : « bus », puis « ? » collé ou non."""

    debut: float
    fin: float
    texte: str


@dataclass(frozen=True)
class Segment:
    debut: float
    fin: float
    texte: str
    mots: tuple[Mot, ...] = ()  # vide si le temps de chaque mot n'est pas connu


@dataclass(frozen=True)
class Carte:
    texte: str
    debut: float
    fin: float


def fin_de_phrase(mot: str) -> bool:
    if mot.endswith(("?", "!")):
        return True
    if mot.endswith(("...", "…")):
        return False
    return mot.endswith(".") and mot.lower() not in ABREVIATIONS


def compter_mots(textes: Iterable[str]) -> int:
    """Un signe isolé, comme « ? » après une espace, n'est pas un mot."""
    return sum(_est_un_mot(texte) for texte in textes)


def _longueur(mots: list[Mot]) -> int:
    return compter_mots(m.texte for m in mots)


def _est_un_mot(texte: str) -> bool:
    return any(c.isalnum() for c in texte)


def _est_un_nombre(texte: str) -> bool:
    """« 16 », « 12.50 », « 9h » ou « vingt-deux ». Avec une virgule après, le nombre est fini."""
    if texte.endswith(","):
        return False
    if any(c.isdigit() for c in texte):
        return True
    return all(partie in NOMBRES_EN_LETTRES for partie in texte.lower().split("-"))


def _inseparables(avant: str, apres: str) -> bool:
    """Vrai si on ne peut pas couper entre ces deux mots."""
    if not _est_un_mot(apres):  # un « ? » isolé reste avec sa phrase
        return True
    if _est_un_nombre(avant):  # « 9 | heures »
        return True
    return _est_un_nombre(apres) and avant.lower() in HEURES | {"à"}  # « à | 16 h », « 9 h | 30 »


def _mots(segment: Segment) -> list[Mot]:
    """Les mots du segment, tels qu'ils sont écrits dans son texte.

    Whisper sépare parfois un signe de son mot : un morceau sans espace devant se recolle au
    précédent. Si on ne retrouve pas exactement le texte, on garde le texte et les temps du
    segment : une coupe en moins vaut mieux qu'un mot changé.
    """
    recolles: list[Mot] = []
    for mot in segment.mots:
        texte = mot.texte.strip()
        if not texte:
            continue
        if recolles and not mot.texte[0].isspace():
            dernier = recolles[-1]
            recolles[-1] = Mot(dernier.debut, mot.fin, dernier.texte + texte)
        else:
            recolles.append(Mot(mot.debut, mot.fin, texte))
    # Une espace insécable avant « ? » : deux mots pour split(), un seul pour Whisper.
    separes = [Mot(m.debut, m.fin, texte) for m in recolles for texte in m.texte.split()]
    attendus = segment.texte.split()
    if [m.texte for m in separes] == attendus:
        return separes
    return [Mot(segment.debut, segment.fin, texte) for texte in attendus]


def _phrases(mots: list[Mot]) -> list[list[Mot]]:
    """Règle a : la ponctuation."""
    phrases: list[list[Mot]] = [[]]
    for mot in mots:
        phrases[-1].append(mot)
        if fin_de_phrase(mot.texte):
            phrases.append([])
    return [p for p in phrases if p]


def _peut_couper(mots: list[Mot], i: int) -> bool:
    """Peut-on couper juste avant le mot i ?"""
    return (
        not _inseparables(mots[i - 1].texte, mots[i].texte)
        and _longueur(mots[:i]) >= MOTS_MIN
        and _longueur(mots[i:]) >= MOTS_MIN
    )


def _couper_aux_pauses(phrase: list[Mot], pause: float) -> list[list[Mot]]:
    """Règle b : les vrais silences."""
    morceaux = []
    reste = phrase
    i = 1
    while i < len(reste):
        if reste[i].debut - reste[i - 1].fin >= pause and _peut_couper(reste, i):
            morceaux.append(reste[:i])
            reste = reste[i:]
            i = 1
        else:
            i += 1
    return [*morceaux, reste]


def _couper_aux_virgules(mots: list[Mot]) -> list[list[Mot]]:
    """Règle c : une carte trop longue. Sans virgule bien placée, elle reste longue."""
    total = _longueur(mots)
    if total <= MOTS_MAX:
        return [mots]
    virgules = [
        i for i in range(1, len(mots)) if mots[i - 1].texte.endswith(",") and _peut_couper(mots, i)
    ]
    if not virgules:
        return [mots]
    i = min(virgules, key=lambda i: abs(_longueur(mots[:i]) - total / 2))
    return _couper_aux_virgules(mots[:i]) + _couper_aux_virgules(mots[i:])


def decouper(segments: list[Segment], pause: float = PAUSE) -> list[Carte]:
    cartes = []
    for phrase in _phrases([mot for segment in segments for mot in _mots(segment)]):
        question = "?" in phrase[-1].texte
        entiere = question and _longueur(phrase) <= MOTS_MAX
        for morceau in [phrase] if entiere else _couper_aux_pauses(phrase, pause):
            for mots in [morceau] if question else _couper_aux_virgules(morceau):
                texte = " ".join(m.texte for m in mots)
                cartes.append(Carte(texte, mots[0].debut, mots[-1].fin))
    return cartes
