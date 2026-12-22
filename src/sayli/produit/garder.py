"""Garder : les cartes choisies par la personne, sur son appareil seulement.

On ne garde que le texte, l'étiquette et la date, jamais d'audio.
Le fichier JSON est local (variable SAYLI_GARDER, sinon
~/.local/share/sayli/garder.json), lisible par son seul propriétaire (0600),
et les cartes de plus de 7 jours sont effacées à chaque lecture.
"""

import json
import os
import tempfile
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

ETIQUETTES = ("question", "consigne", "info", "hors_categorie")
JOURS_CONSERVATION = 7
CHAMPS = ("id", "texte", "etiquette", "date")


def chemin() -> Path:
    """Le fichier de stockage : SAYLI_GARDER, sinon le dossier de données de l'utilisateur."""
    personnalise = os.environ.get("SAYLI_GARDER")
    if personnalise:
        return Path(personnalise)
    return Path.home() / ".local" / "share" / "sayli" / "garder.json"


def _maintenant() -> datetime:
    return datetime.now(UTC)


def _lire() -> list[dict]:
    fichier = chemin()
    if not fichier.exists():
        return []
    return json.loads(fichier.read_text(encoding="utf-8"))


def _ecrire(cartes: list[dict]) -> None:
    """Écriture atomique : fichier temporaire dans le même dossier, puis os.replace."""
    fichier = chemin()
    fichier.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # mkstemp crée le fichier temporaire en 0600 : il n'est jamais lisible par d'autres.
    descripteur, temporaire = tempfile.mkstemp(dir=fichier.parent, prefix=".garder-", suffix=".tmp")
    try:
        with os.fdopen(descripteur, "w", encoding="utf-8") as sortie:
            json.dump(cartes, sortie, ensure_ascii=False, indent=2)
            sortie.flush()
            os.fsync(sortie.fileno())
        os.chmod(temporaire, 0o600)
        os.replace(temporaire, fichier)
    except BaseException:
        Path(temporaire).unlink(missing_ok=True)
        raise


def garder(texte: str, etiquette: str) -> str:
    """Garde une carte et renvoie son id (uuid4)."""
    if etiquette not in ETIQUETTES:
        raise ValueError(f"Étiquette inconnue : {etiquette!r} (attendu : {', '.join(ETIQUETTES)})")
    texte = texte.strip()
    if not texte:
        raise ValueError("Texte vide : rien à garder.")
    carte = {
        "id": str(uuid.uuid4()),
        "texte": texte,
        "etiquette": etiquette,
        "date": _maintenant().isoformat(),
    }
    _ecrire([*_lire(), carte])
    return carte["id"]


def purger(jours: int = JOURS_CONSERVATION) -> int:
    """Efface les cartes de plus de `jours` jours et renvoie leur nombre."""
    cartes = _lire()
    limite = _maintenant() - timedelta(days=jours)
    restantes = [c for c in cartes if datetime.fromisoformat(c["date"]) >= limite]
    effacees = len(cartes) - len(restantes)
    if effacees:
        _ecrire(restantes)
    return effacees


def lister() -> list[dict]:
    """Les cartes gardées, la plus récente d'abord. Purge les anciennes avant."""
    purger()
    cartes = _lire()
    # À date égale, la dernière gardée passe devant.
    ordre = sorted(enumerate(cartes), key=lambda p: (p[1]["date"], p[0]), reverse=True)
    return [{champ: carte[champ] for champ in CHAMPS} for _, carte in ordre]


def supprimer(id_carte: str) -> bool:
    """Supprime une carte. Renvoie False si l'id n'existe pas."""
    cartes = _lire()
    restantes = [c for c in cartes if c["id"] != id_carte]
    if len(restantes) == len(cartes):
        return False
    _ecrire(restantes)
    return True


def tout_effacer() -> None:
    """Efface toutes les cartes et supprime le fichier."""
    chemin().unlink(missing_ok=True)
