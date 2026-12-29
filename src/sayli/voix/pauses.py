"""Choisir le seuil de pause de la T57 sur nos histoires inventées.

Lancer : python -m sayli.voix.pauses data/<dossier_des_histoires>

Pour chaque seuil (0,3 s, 0,5 s et 0,8 s), le script affiche le nombre de cartes, la plus
longue, et combien font moins de 3 mots. Rien n'est écrit, et seuls des nombres sont
affichés : ni texte, ni nom de fichier. Chaque audio n'est transcrit qu'une fois.

Le seuil choisi va dans PAUSE (sayli/produit/decoupage.py). Le modèle est celui de l'API :
small, ou SAYLI_WHISPER_MODELE=medium.
"""

import argparse
from pathlib import Path

from sayli.api.voix import AudioIllisible, Whisper
from sayli.produit.decoupage import MOTS_MAX, MOTS_MIN, Segment, compter_mots, decouper
from sayli.voix.silence import lister_audios

SEUILS = (0.3, 0.5, 0.8)


def transcrire(fichiers: list[Path], whisper: Whisper) -> tuple[list[list[Segment]], int]:
    """Les segments de chaque audio, et le nombre d'audios illisibles."""
    transcriptions = []
    illisibles = 0
    for fichier in fichiers:
        try:
            echantillons = whisper.decoder(fichier.read_bytes())
        except AudioIllisible:
            illisibles += 1
            continue
        transcriptions.append(whisper.transcrire(echantillons))
    return transcriptions, illisibles


def compter(transcriptions: list[list[Segment]], pause: float) -> dict[str, int]:
    longueurs = [
        compter_mots(carte.texte.split())
        for segments in transcriptions
        for carte in decouper(segments, pause)
    ]
    return {
        "cartes": len(longueurs),
        "mots dans la plus longue": max(longueurs, default=0),
        f"cartes de plus de {MOTS_MAX} mots": sum(n > MOTS_MAX for n in longueurs),
        f"cartes de moins de {MOTS_MIN} mots": sum(n < MOTS_MIN for n in longueurs),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Effet du seuil de pause sur les cartes")
    parser.add_argument("dossiers", type=Path, nargs="+", help="dossiers d'histoires inventées")
    args = parser.parse_args()
    fichiers = lister_audios(args.dossiers)
    if not fichiers:
        parser.error("aucun audio dans ces dossiers")
    transcriptions, illisibles = transcrire(fichiers, Whisper())
    print(f"audios : {len(fichiers)} (illisibles : {illisibles})")
    for seuil in SEUILS:
        comptes = compter(transcriptions, seuil)
        nombres = " · ".join(f"{nom} : {valeur}" for nom, valeur in comptes.items())
        print(f"pause de {str(seuil).replace('.', ',')} s · {nombres}")


if __name__ == "__main__":
    main()
