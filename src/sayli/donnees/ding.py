"""Extraire les phrases du corpus ding-01 (fichiers AMR) vers un CSV.

Dans un fichier AMR, chaque phrase a un bloc qui commence par :
    # ::id 0003R        -> numéro de la phrase + lettre du locuteur
    # ::snt le chat dort sur le tapis   -> la phrase transcrite (exemple inventé)
On ne garde que ces deux lignes : le graphe AMR en dessous ne nous sert pas.
"""

import argparse
import csv
import re
from pathlib import Path

FICHIERS = ("ding1-1.amr", "ding1-2.amr")
COLONNES = ("source", "fichier", "id", "locuteur", "texte")
RE_ID = re.compile(r"^# ::id (\d+)([A-Z])\s*$")
PREFIXE_SNT = "# ::snt"


def lire_amr(chemin: Path) -> list[dict[str, str]]:
    """Retourne une ligne par phrase : source, fichier, id, locuteur, texte."""
    partie = chemin.stem.split("-")[0]  # "ding1-1" -> "ding1"
    phrases: list[dict[str, str]] = []
    courant: dict[str, str] | None = None
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        trouve = RE_ID.match(ligne)
        if trouve:
            numero, lettre = trouve.groups()
            courant = {
                "source": "ding-01",
                "fichier": chemin.stem,
                "id": f"{chemin.stem}_{numero}",
                "locuteur": f"{partie}_{lettre}",
            }
        elif ligne.startswith(PREFIXE_SNT) and courant is not None:
            texte = " ".join(ligne[len(PREFIXE_SNT) :].split())
            if texte:
                phrases.append({**courant, "texte": texte})
            courant = None
    return phrases


def ecrire_csv(phrases: list[dict[str, str]], sortie: Path) -> None:
    sortie.parent.mkdir(parents=True, exist_ok=True)
    with sortie.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES)
        ecrivain.writeheader()
        ecrivain.writerows(phrases)


def main() -> None:
    parser = argparse.ArgumentParser(description="ding-01 (AMR) -> CSV de phrases")
    parser.add_argument("--entree", type=Path, default=Path("data/ding/ding-01/data/ding1"))
    parser.add_argument("--sortie", type=Path, default=Path("data/interim/ding.csv"))
    args = parser.parse_args()

    phrases: list[dict[str, str]] = []
    for nom in FICHIERS:
        phrases += lire_amr(args.entree / nom)
    ecrire_csv(phrases, args.sortie)

    locuteurs = sorted({p["locuteur"] for p in phrases})
    questions = sum(p["texte"].endswith("?") for p in phrases)
    print(f"{len(phrases)} phrases, {questions} finissent par « ? »")
    print(f"{len(locuteurs)} locuteurs : {', '.join(locuteurs)}")
    print(f"Écrit dans {args.sortie}")


if __name__ == "__main__":
    main()
