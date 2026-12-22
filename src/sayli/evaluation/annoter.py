"""Annoter des phrases au clavier, une par une, dans le terminal.

Entrée : un CSV avec les colonnes id et texte (par exemple a_annoter.csv).
Sortie : un CSV id,etiquette, prêt pour le kappa. On peut s'arrêter et reprendre :
les phrases déjà annotées sont sautées.

Touches : q = question · c = consigne · i = info · h = hors_categorie · x = quitter.
"""

import argparse
import csv
from collections.abc import Callable
from pathlib import Path

TOUCHES = {"q": "question", "c": "consigne", "i": "info", "h": "hors_categorie"}
AIDE = "q = question · c = consigne · i = info · h = hors_categorie · x = quitter"


def deja_annotees(sortie: Path) -> dict[str, str]:
    if not sortie.exists():
        return {}
    with sortie.open(encoding="utf-8", newline="") as f:
        return {ligne["id"]: ligne["etiquette"] for ligne in csv.DictReader(f)}


def annoter(
    phrases: list[dict[str, str]],
    sortie: Path,
    demander: Callable[[str], str] = input,
    afficher: Callable[[str], None] = print,
) -> int:
    """Demande une étiquette pour chaque phrase pas encore annotée. Retourne le nombre fait."""
    faites = deja_annotees(sortie)
    nouveau = not sortie.exists()
    sortie.parent.mkdir(parents=True, exist_ok=True)
    compteur = 0
    with sortie.open("a", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=("id", "etiquette"))
        if nouveau:
            ecrivain.writeheader()
        a_faire = [p for p in phrases if p["id"] not in faites]
        for rang, phrase in enumerate(a_faire, start=len(faites) + 1):
            afficher(f"\n[{rang}/{len(phrases)}] {phrase['texte']}")
            while True:
                touche = demander(f"   {AIDE}\n   > ").strip().lower()
                if touche == "x":
                    return compteur
                if touche in TOUCHES:
                    break
                afficher("   Touche inconnue.")
            ecrivain.writerow({"id": phrase["id"], "etiquette": TOUCHES[touche]})
            f.flush()
            compteur += 1
    return compteur


def main() -> None:
    parser = argparse.ArgumentParser(description="Annoter des phrases au clavier")
    parser.add_argument("entree", type=Path, help="ex. data/annotation/a_annoter.csv")
    parser.add_argument("sortie", type=Path, help="ex. data/annotation/mel.csv")
    args = parser.parse_args()

    with args.entree.open(encoding="utf-8", newline="") as f:
        phrases = list(csv.DictReader(f))
    faites = annoter(phrases, args.sortie)
    total = len(deja_annotees(args.sortie))
    print(f"\n{faites} annotées cette fois · {total}/{len(phrases)} au total · {args.sortie}")


if __name__ == "__main__":
    main()
