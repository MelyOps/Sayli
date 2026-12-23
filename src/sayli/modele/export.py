"""Exporter un modèle avec son empreinte SHA-256, et refuser de charger un fichier modifié.

Un fichier joblib (pickle) peut exécuter du code quand on l'ouvre : on vérifie donc
l'empreinte AVANT joblib.load, jamais après.
"""

import hashlib
import hmac
from pathlib import Path

import joblib

FICHIER_MODELE = "modele.joblib"
FICHIER_EMPREINTE = "modele.sha256"


class EmpreinteInvalide(ValueError):
    """Le fichier du modèle ne correspond pas à son empreinte : chargement refusé."""


def sha256(fichier: Path) -> str:
    empreinte = hashlib.sha256()
    with fichier.open("rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            empreinte.update(bloc)
    return empreinte.hexdigest()


def exporter(modele, dossier: Path) -> str:
    """Écrit modele.joblib puis modele.sha256 (format de sha256sum). Renvoie l'empreinte."""
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    fichier = dossier / FICHIER_MODELE
    joblib.dump(modele, fichier)
    empreinte = sha256(fichier)
    (dossier / FICHIER_EMPREINTE).write_text(f"{empreinte}  {FICHIER_MODELE}\n", encoding="utf-8")
    return empreinte


def charger(dossier: Path):
    """Recalcule le SHA-256 du fichier, le compare à modele.sha256, puis seulement charge."""
    dossier = Path(dossier)
    fichier = dossier / FICHIER_MODELE
    fichier_empreinte = dossier / FICHIER_EMPREINTE
    if not fichier.exists() or not fichier_empreinte.exists():
        raise FileNotFoundError(f"{dossier} : il faut {FICHIER_MODELE} et {FICHIER_EMPREINTE}")
    attendue = fichier_empreinte.read_text(encoding="utf-8").split()[0].lower()
    obtenue = sha256(fichier)
    if not hmac.compare_digest(attendue, obtenue):
        raise EmpreinteInvalide(
            f"{fichier} : empreinte SHA-256 différente de {FICHIER_EMPREINTE} "
            f"(attendue {attendue[:12]}…, obtenue {obtenue[:12]}…). "
            "Le fichier a été modifié : chargement refusé."
        )
    return joblib.load(fichier)  # noqa: S301 (empreinte vérifiée juste avant)
