"""Vérifier les filets de la T55 sur nos audios : combien sont gardés, combien écartés.

Lancer : python -m sayli.voix.silence data/audios_*

Entrée : un ou plusieurs dossiers d'audios. Rien n'est écrit, et seuls des nombres sont
affichés : ni texte, ni nom de fichier. Sur des audios où quelqu'un parle, « écartés » doit
être à 0 ; sinon, un seuil de sayli/api/voix.py est trop sévère.

Le modèle est celui de l'API : small, ou SAYLI_WHISPER_MODELE=medium.
"""

import argparse
from collections import Counter
from pathlib import Path

from sayli.api.voix import AudioIllisible, Whisper, a_ecarter, niveau, presque_muet

EXTENSIONS = {".aac", ".flac", ".m4a", ".mp3", ".mp4", ".oga", ".ogg", ".opus", ".wav", ".webm"}


def lister_audios(dossiers: list[Path]) -> list[Path]:
    return sorted(f for d in dossiers for f in d.iterdir() if f.suffix.lower() in EXTENSIONS)


def compter(fichiers: list[Path], whisper: Whisper) -> dict[str, int | float]:
    """Un audio est écarté quand il ne donnerait aucune carte."""
    n = Counter()
    niveaux = []
    for fichier in fichiers:
        try:
            echantillons = whisper.decoder(fichier.read_bytes())
        except AudioIllisible:
            n["illisibles"] += 1
            continue
        niveaux.append(niveau(echantillons))
        if presque_muet(echantillons):
            n["son presque nul"] += 1
            continue
        segments = whisper.segments_bruts(echantillons)
        ecartes = sum(a_ecarter(s) for s in segments)
        n["segments écartés"] += ecartes
        if not segments:
            n["aucun segment"] += 1
        elif ecartes == len(segments):
            n["tous les segments écartés"] += 1
        else:
            n["gardés"] += 1
    raisons = ("son presque nul", "aucun segment", "tous les segments écartés")
    return {
        "audios": len(fichiers),
        "audios gardés": n["gardés"],
        "audios écartés": sum(n[r] for r in raisons),
        "  dont son presque nul": n["son presque nul"],
        "  dont aucun segment rendu par Whisper": n["aucun segment"],
        "  dont tous les segments écartés": n["tous les segments écartés"],
        "audios illisibles": n["illisibles"],
        "segments écartés en tout": n["segments écartés"],
        "niveau le plus bas": round(min(niveaux, default=0.0), 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Audios gardés et écartés par la T55")
    parser.add_argument("dossiers", type=Path, nargs="+", help="ex. data/audios_*")
    args = parser.parse_args()
    fichiers = lister_audios(args.dossiers)
    if not fichiers:
        parser.error("aucun audio dans ces dossiers")
    for nom, valeur in compter(fichiers, Whisper()).items():
        print(f"{nom} : {valeur}")


if __name__ == "__main__":
    main()
