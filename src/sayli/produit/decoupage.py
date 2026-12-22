"""Découper la transcription de Whisper en cartes, une par phrase.

Whisper rend des segments (début, fin, texte) qui ne suivent pas les phrases :
un segment peut contenir deux phrases, ou une phrase peut être coupée en deux.
On recolle les mots, puis on coupe :
- après un « . », un « ? » ou un « ! » (sauf « ... » et les abréviations comme « M. ») ;
- quand le silence entre deux segments dépasse `pause` secondes, même sans ponctuation.

Les temps d'une carte sont ceux des segments qui la composent (Whisper ne donne
pas ici le temps de chaque mot).
"""

from dataclasses import dataclass

ABREVIATIONS = {"m.", "mme.", "mlle.", "dr.", "pr.", "st.", "ste.", "mr."}
PAUSE = 0.8  # secondes


@dataclass(frozen=True)
class Segment:
    debut: float
    fin: float
    texte: str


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


def decouper(segments: list[Segment], pause: float = PAUSE) -> list[Carte]:
    cartes: list[Carte] = []
    mots: list[str] = []
    debut = fin = 0.0

    def fermer() -> None:
        nonlocal mots
        if mots:
            cartes.append(Carte(" ".join(mots), debut, fin))
            mots = []

    for seg in segments:
        if mots and seg.debut - fin >= pause:
            fermer()
        for mot in seg.texte.split():
            if not mots:
                debut = seg.debut
            mots.append(mot)
            fin = seg.fin
            if fin_de_phrase(mot):
                fermer()
        fin = seg.fin
    fermer()
    return cartes
