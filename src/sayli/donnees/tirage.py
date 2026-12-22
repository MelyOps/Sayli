"""Tirer les phrases de l'annotation croisée, séparées par locuteur.

Lit les CSV produits par ding.py et mpf.py (data/interim/), garde des phrases
annotables (ni trop courtes ni trop longues), prend au plus 2 phrases par
locuteur, puis écrit un fichier à annoter : id, source, texte.

Le tirage est reproductible : mêmes CSV + même graine = mêmes phrases, chez
chacune. Le script n'affiche que des nombres, jamais le texte.
"""

import argparse
import csv
import hashlib
import random
from collections import defaultdict
from pathlib import Path

COLONNES = ("id", "source", "texte")


def lire_csv(chemin: Path) -> list[dict[str, str]]:
    with chemin.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def annotable(texte: str, mots_min: int = 3, mots_max: int = 30) -> bool:
    """Une phrase de 3 à 30 mots : assez pour juger, pas un monologue."""
    return mots_min <= len(texte.split()) <= mots_max


def tirer(
    lignes: list[dict[str, str]], n: int, par_locuteur: int, graine: int
) -> list[dict[str, str]]:
    """Au plus `par_locuteur` phrases par locuteur, puis `n` au total."""
    hasard = random.Random(graine)  # noqa: S311 (tirage reproductible, pas de la crypto)
    par_loc: dict[str, list[dict[str, str]]] = defaultdict(list)
    for ligne in sorted(lignes, key=lambda x: x["id"]):
        if annotable(ligne["texte"]):
            par_loc[ligne["locuteur"]].append(ligne)
    reserve = []
    for locuteur in sorted(par_loc):
        phrases = par_loc[locuteur]
        reserve += hasard.sample(phrases, min(par_locuteur, len(phrases)))
    if len(reserve) < n:
        raise ValueError(f"Seulement {len(reserve)} phrases possibles pour {n} demandées")
    return hasard.sample(reserve, n)


def empreinte(chemin: Path) -> str:
    """Les 12 premiers caractères du SHA-256 : pour comparer sans montrer."""
    return hashlib.sha256(chemin.read_bytes()).hexdigest()[:12]


def main() -> None:
    parser = argparse.ArgumentParser(description="Tirage des phrases à annoter à deux")
    parser.add_argument("--ding", type=Path, default=Path("data/interim/ding.csv"))
    parser.add_argument("--mpf", type=Path, default=Path("data/interim/mpf.csv"))
    parser.add_argument("--n-ding", type=int, default=10)
    parser.add_argument("--n-mpf", type=int, default=40)
    parser.add_argument("--par-locuteur", type=int, default=2)
    parser.add_argument("--graine", type=int, default=2026)
    parser.add_argument("--sortie", type=Path, default=Path("data/annotation/a_annoter.csv"))
    args = parser.parse_args()

    choisies = tirer(lire_csv(args.ding), args.n_ding, args.par_locuteur, args.graine)
    choisies += tirer(lire_csv(args.mpf), args.n_mpf, args.par_locuteur, args.graine)
    random.Random(args.graine).shuffle(choisies)  # noqa: S311

    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    with args.sortie.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES, extrasaction="ignore")
        ecrivain.writeheader()
        ecrivain.writerows(choisies)

    locuteurs = {c["locuteur"] for c in choisies}
    n_loc = len(locuteurs)
    print(f"{len(choisies)} phrases ({args.n_ding} DinG, {args.n_mpf} MPF), {n_loc} locuteurs")
    print(f"Écrit dans {args.sortie} · empreinte {empreinte(args.sortie)}")


if __name__ == "__main__":
    main()
