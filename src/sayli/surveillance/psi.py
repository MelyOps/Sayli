"""Dérive en production, mesurée par le PSI (Population Stability Index).

PSI = somme de (p - q) * ln(p / q), pour chaque catégorie :
p = sa part en production, q = sa part dans la référence. 0 = rien n'a bougé.

Deux commandes :
- reference : prédit sur le DEV et écrit les répartitions dans un fichier JSON ;
- calculer  : compare cette référence à un fichier de logs exportés.

Elles n'affichent et n'écrivent que des nombres, jamais une phrase ni un id.
"""

import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path

from sayli.evaluation.gate_candidats import refuser_scelle
from sayli.modele.export import FICHIER_MODELE, charger, sha256
from sayli.modele.hybride import RegleR0, classer
from sayli.produit.decoupage import Segment, decouper
from sayli.produit.garder import ETIQUETTES
from sayli.surveillance.journal import TRANCHES, mesurer

PHRASES = Path("data/annotation/a_annoter_dev.csv")
REFERENCE = Path("docs/resultats/reference_drift.json")

# Ajoutée à chaque part : une catégorie absente ne fait ni division par zéro ni ln(0).
EPSILON = 0.001
SEUIL_SURVEILLER = 0.1
SEUIL_DERIVE = 0.25
MINIMUM = 100  # en dessous, le PSI bouge beaucoup par simple hasard

CATEGORIES = {
    "etiquette": ETIQUETTES,
    "longueur": TRANCHES,
    "regle": ("oui", "non"),
}


def psi(reference: dict[str, int], production: dict[str, int]) -> float:
    """PSI entre deux répartitions données en comptes. L'ordre des catégories est libre."""
    total_ref, total_prod = sum(reference.values()), sum(production.values())
    if not total_ref or not total_prod:
        raise ValueError("Répartition vide : le PSI ne peut pas être calculé.")
    somme = 0.0
    for categorie in reference.keys() | production.keys():
        q = reference.get(categorie, 0) / total_ref + EPSILON
        p = production.get(categorie, 0) / total_prod + EPSILON
        somme += (p - q) * math.log(p / q)
    return somme


def niveau(valeur: float) -> str:
    """stable (< 0,1), à surveiller (0,1 à 0,25) ou dérive (> 0,25)."""
    if valeur < SEUIL_SURVEILLER:
        return "stable"
    if valeur <= SEUIL_DERIVE:
        return "à surveiller"
    return "dérive"


def repartitions(mesures: list[dict]) -> dict[str, dict[str, int]]:
    """Compte chaque catégorie de chaque variable, y compris celles à 0."""
    comptes = {variable: Counter() for variable in CATEGORIES}
    for mesure in mesures:
        comptes["etiquette"][mesure["etiquette"]] += 1
        comptes["longueur"][mesure["longueur"]] += 1
        comptes["regle"]["oui" if mesure["regle"] else "non"] += 1
    return {v: {c: comptes[v][c] for c in categories} for v, categories in CATEGORIES.items()}


def extraire(ligne: str) -> dict | None:
    """La mesure contenue dans une ligne exportée, ou None si ce n'en est pas une.

    Azure peut ajouter une date devant le JSON : on lit du premier « { » au dernier « } ».
    """
    try:
        mesure = json.loads(ligne[ligne.index("{") : ligne.rindex("}") + 1])
    except ValueError:  # pas d'accolade, ou pas du JSON
        return None
    if set(mesure) != set(CATEGORIES):
        return None
    if mesure["etiquette"] not in ETIQUETTES or mesure["longueur"] not in TRANCHES:
        return None
    return mesure if isinstance(mesure["regle"], bool) else None


def lire_logs(chemin: Path) -> tuple[list[dict], int]:
    """Les mesures du fichier, et le nombre de lignes ignorées (démarrage, accès HTTP...)."""
    with chemin.open(encoding="utf-8-sig") as f:
        lues = [extraire(ligne) for ligne in f if ligne.strip()]
    mesures = [m for m in lues if m is not None]
    return mesures, len(lues) - len(mesures)


def comparer(reference: dict, mesures: list[dict]) -> dict[str, float]:
    """Le PSI de chaque variable, entre la référence et les mesures de la production."""
    production = repartitions(mesures)
    return {v: psi(reference["repartitions"][v], production[v]) for v in CATEGORIES}


def lire_reference(chemin: Path) -> dict:
    reference = json.loads(chemin.read_text(encoding="utf-8"))
    for variable, categories in CATEGORIES.items():
        if set(reference["repartitions"][variable]) != set(categories):
            raise ValueError(f"{chemin.name} : catégories inattendues pour « {variable} ».")
    return reference


def mesurer_phrases(textes: list[str], modele) -> list[dict]:
    """Même chemin que l'API : découpage en cartes, règle « ? », puis modèle."""
    cartes = [c.texte for t in textes for c in decouper([Segment(0.0, 0.0, t)])]
    etiquettes = [str(e) for e in classer(cartes, modele)]
    inconnues = sum(e not in ETIQUETTES for e in etiquettes)
    if inconnues:
        raise ValueError(f"{inconnues} prédictions ont une étiquette inconnue.")
    return [mesurer(c, e) for c, e in zip(cartes, etiquettes, strict=True)]


def fr(nombre: float) -> str:
    return f"{nombre:.3f}".replace(".", ",")


def commande_reference(args: argparse.Namespace) -> None:
    refuser_scelle(args.phrases)
    modele = RegleR0() if args.regle_seule else charger(args.modele)
    empreinte = None if args.regle_seule else sha256(args.modele / FICHIER_MODELE)[:12]
    with args.phrases.open(encoding="utf-8", newline="") as f:
        textes = [ligne["texte"] for ligne in csv.DictReader(f)]
    mesures = mesurer_phrases(textes, modele)
    if not mesures:
        raise SystemExit("Aucune phrase : la référence n'est pas écrite.")
    reference = {
        "jeu": "dev_agrandi",
        "empreinte_modele": empreinte,  # None = règle « ? » seule
        "n": len(mesures),
        "repartitions": repartitions(mesures),
    }
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    args.sortie.write_text(
        json.dumps(reference, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Référence écrite dans {args.sortie} : {len(textes)} phrases, {len(mesures)} cartes.")


def commande_calculer(args: argparse.Namespace) -> None:
    reference = lire_reference(args.reference)
    mesures, ignorees = lire_logs(args.logs)
    if not mesures:
        raise SystemExit(f"Aucune mesure trouvée ({ignorees} lignes ignorées).")
    print(
        f"Référence : {reference['n']} cartes · production : {len(mesures)} cartes "
        f"({ignorees} lignes ignorées)"
    )
    for variable, valeur in comparer(reference, mesures).items():
        print(f"{variable:<10} PSI {fr(valeur)}  {niveau(valeur)}")
    if min(len(mesures), reference["n"]) < MINIMUM:
        print(f"Attention : moins de {MINIMUM} cartes d'un côté, le PSI est peu fiable.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Dérive par PSI (chiffres seulement)")
    commandes = parser.add_subparsers(required=True)

    ref = commandes.add_parser("reference", help="produire la référence sur le DEV")
    choix = ref.add_mutually_exclusive_group(required=True)
    choix.add_argument("--modele", type=Path, help="dossier du modèle qui tourne en production")
    choix.add_argument("--regle-seule", action="store_true", help="la production utilise R0")
    ref.add_argument("--phrases", type=Path, default=PHRASES, help="CSV avec une colonne texte")
    ref.add_argument("--sortie", type=Path, default=REFERENCE)
    ref.set_defaults(commande=commande_reference)

    calcul = commandes.add_parser("calculer", help="comparer des logs exportés à la référence")
    calcul.add_argument("--logs", type=Path, required=True, help="fichier de logs exportés")
    calcul.add_argument("--reference", type=Path, default=REFERENCE)
    calcul.set_defaults(commande=commande_calculer)

    args = parser.parse_args(argv)
    args.commande(args)


if __name__ == "__main__":
    main()
