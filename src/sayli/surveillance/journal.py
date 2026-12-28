"""La ligne de log écrite à chaque carte analysée : trois mesures, jamais le texte.

Exemple : {"etiquette": "question", "longueur": "4-8", "regle": true}

- etiquette : l'étiquette prédite ;
- longueur  : une tranche de nombre de mots, pas le nombre exact ;
- regle     : vrai si la règle « ? » a décidé, faux si c'est le modèle.
"""

import json
import logging

from sayli.modele.hybride import finit_par_point_d_interrogation
from sayli.texte import normaliser

TRANCHES = ("1-3", "4-8", "9-15", "plus de 15")

journal = logging.getLogger("sayli.surveillance")


class SortieStandard(logging.Handler):
    """Écrit le message seul sur la sortie standard, que la Container App collecte.

    Sans elle, rien ne sortirait : uvicorn ne configure que ses propres journaux.
    """

    def emit(self, record: logging.LogRecord) -> None:
        print(self.format(record), flush=True)


def activer() -> None:
    """Branche le journal sur la sortie standard, une seule fois même si on rappelle."""
    journal.setLevel(logging.INFO)
    if not any(isinstance(h, SortieStandard) for h in journal.handlers):
        journal.addHandler(SortieStandard())


def tranche(texte: str) -> str:
    """Tranche de longueur. Un signe isolé, comme « ? » après une espace, n'est pas un mot."""
    mots = sum(any(c.isalnum() for c in mot) for mot in normaliser(texte).split())
    if mots <= 3:
        return "1-3"
    if mots <= 8:
        return "4-8"
    if mots <= 15:
        return "9-15"
    return "plus de 15"


def mesurer(texte: str, etiquette: str) -> dict[str, str | bool]:
    """Les trois mesures d'une carte. Le texte n'en fait jamais partie."""
    return {
        "etiquette": etiquette,
        "longueur": tranche(texte),
        "regle": finit_par_point_d_interrogation(texte),
    }


def journaliser(texte: str, etiquette: str) -> None:
    """Écrit une ligne JSON pour une carte."""
    journal.info(json.dumps(mesurer(texte, etiquette), ensure_ascii=False))
