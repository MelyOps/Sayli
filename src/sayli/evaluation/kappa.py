"""Accord entre deux annotatrices : kappa de Cohen.

Chaque annotatrice a son fichier CSV avec deux colonnes : id, etiquette.
Le script compare les étiquettes phrase par phrase. Il affiche les id des
désaccords, jamais le texte des phrases.
"""

import argparse
import csv
from collections import Counter
from pathlib import Path

from sklearn.metrics import cohen_kappa_score

ETIQUETTES = ("question", "consigne", "info", "hors_categorie")


def lire_annotations(chemin: Path) -> dict[str, str]:
    with chemin.open(encoding="utf-8", newline="") as f:
        lignes = list(csv.DictReader(f))
    annotations: dict[str, str] = {}
    for ligne in lignes:
        identifiant = ligne["id"].strip()
        if identifiant in annotations:  # sinon la 2e étiquette écraserait la 1re en silence
            raise ValueError(f"{chemin.name} : id en double {identifiant}")
        annotations[identifiant] = ligne["etiquette"].strip()
    inconnues = set(annotations.values()) - set(ETIQUETTES)
    if inconnues:
        raise ValueError(f"{chemin.name} : étiquettes inconnues {sorted(inconnues)}")
    return annotations


def comparer(a: dict[str, str], b: dict[str, str]) -> dict:
    if set(a) != set(b):
        manquants = sorted(set(a) ^ set(b))
        raise ValueError(f"Les deux fichiers n'ont pas les mêmes id : {manquants[:10]}")
    ids = sorted(a)
    etiquettes_a = [a[i] for i in ids]
    etiquettes_b = [b[i] for i in ids]
    desaccords = [i for i in ids if a[i] != b[i]]
    return {
        "n": len(ids),
        "kappa": cohen_kappa_score(etiquettes_a, etiquettes_b, labels=list(ETIQUETTES)),
        "accord_brut": 1 - len(desaccords) / len(ids),
        "desaccords": desaccords,
        "paires": Counter((a[i], b[i]) for i in desaccords),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Kappa de Cohen entre deux fichiers d'annotation")
    parser.add_argument("fichier_a", type=Path)
    parser.add_argument("fichier_b", type=Path)
    args = parser.parse_args()

    r = comparer(lire_annotations(args.fichier_a), lire_annotations(args.fichier_b))
    print(f"{r['n']} phrases · accord brut {r['accord_brut']:.0%} · kappa {r['kappa']:.2f}")
    for (ea, eb), nombre in r["paires"].most_common():
        print(f"  {nombre} × {ea} / {eb}")
    print("Id à discuter :", ", ".join(r["desaccords"]) or "aucun")


if __name__ == "__main__":
    main()
