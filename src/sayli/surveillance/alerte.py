"""Alerte quand la dérive dépasse le seuil (T64) : une issue GitHub, avec des chiffres seulement.

Lancer à la main, sur un fichier de logs exporté (docs/surveillance.md, section 3) :

    python -m sayli.surveillance.alerte --logs export_drift.log
    python -m sayli.surveillance.alerte --logs export_drift.log --ouvrir
    python -m sayli.surveillance.alerte --essai

Sans --ouvrir, l'issue est seulement affichée : rien n'est envoyé. Le dépôt est public, donc
l'issue ne contient que des PSI et des nombres de cartes : jamais une ligne de log.

--essai joue toute l'alerte avec des chiffres inventés, sans lire de logs ni de référence.
L'issue porte un autre titre et dit que c'est un essai. Là aussi, rien n'est envoyé sans --ouvrir.
"""

import argparse
import json
import subprocess
from pathlib import Path

from sayli.surveillance.psi import (
    MINIMUM,
    REFERENCE,
    SEUIL_DERIVE,
    comparer,
    fr,
    lire_logs,
    lire_reference,
    niveau,
    repartitions,
)

DEPOT = "MelyOps/Sayli"
TITRE = "Alerte · Dérive en production"
TITRE_ESSAI = "Essai · Alerte de dérive (chiffres inventés)"
MENTION_ESSAI = (
    "**Ceci est un essai.** Les chiffres sont inventés, il n'y a pas de dérive. "
    "Cette issue peut être fermée."
)


def en_derive(valeurs: dict[str, float]) -> list[str]:
    """Les variables dont le PSI dépasse le seuil."""
    return [variable for variable, valeur in valeurs.items() if valeur > SEUIL_DERIVE]


def chiffres_essai() -> tuple[dict, list[dict]]:
    """Une référence et une production inventées, où deux mesures sur trois dérivent."""
    info = {"etiquette": "info", "longueur": "4-8", "regle": False}
    question = {"etiquette": "question", "longueur": "4-8", "regle": True}
    reference = [info] * 90 + [question] * 30
    production = [info] * 30 + [question] * 90
    return {"n": len(reference), "repartitions": repartitions(reference)}, production


def corps(valeurs: dict[str, float], n_reference: int, n_production: int) -> str:
    """Le texte de l'issue : des nombres, et des noms de variables écrits dans notre code."""
    lignes = [
        f"Le PSI dépasse {fr(SEUIL_DERIVE)} pour : {', '.join(en_derive(valeurs))}.",
        "",
        "| Mesure | PSI | Niveau |",
        "| --- | --- | --- |",
        *(f"| {variable} | {fr(v)} | {niveau(v)} |" for variable, v in valeurs.items()),
        "",
        f"- Cartes en production : {n_production:d}",
        f"- Cartes dans la référence : {n_reference:d}",
    ]
    if n_reference < MINIMUM:
        lignes.append(f"- Attention : référence de moins de {MINIMUM} cartes, PSI peu fiable.")
    lignes += [
        "",
        "Le PSI dit que quelque chose a bougé, pas que le modèle se trompe. "
        "Que faire : `docs/surveillance.md`, section 4.",
        "",
        "Ne jamais ajouter ici une phrase ou une ligne de log.",
    ]
    return "\n".join(lignes)


def _gh(*arguments: str) -> str:
    try:
        resultat = subprocess.run(  # noqa: S603 (pas de shell, arguments construits ici)
            ["gh", *arguments],  # noqa: S607 (gh vient du PATH de la personne qui lance)
            capture_output=True,
            text=True,
            check=True,
        )
    except FileNotFoundError:
        raise SystemExit("GitHub CLI (gh) n'est pas installé : aucune issue ouverte.") from None
    except subprocess.CalledProcessError as erreur:
        raise SystemExit(f"gh a échoué : {erreur.stderr.strip()}") from None
    return resultat.stdout.strip()


def alerte_deja_ouverte(titre: str = TITRE) -> int | None:
    """Le numéro d'une issue encore ouverte avec ce titre, pour ne pas en créer une deuxième."""
    recherche = f'in:title "{titre}"'
    options = ("--repo", DEPOT, "--state", "open", "--search", recherche, "--json", "number,title")
    issues = json.loads(_gh("issue", "list", *options))
    return next((i["number"] for i in issues if i["title"] == titre), None)


def ouvrir(texte: str, titre: str = TITRE) -> str:
    """Ouvre l'issue et renvoie son adresse."""
    return _gh("issue", "create", "--repo", DEPOT, "--title", titre, "--body", texte)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Alerte de dérive (chiffres seulement)")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--logs", type=Path, help="fichier de logs exportés")
    source.add_argument(
        "--essai", action="store_true", help="essayer l'alerte avec des chiffres inventés"
    )
    parser.add_argument("--reference", type=Path, default=REFERENCE)
    parser.add_argument("--ouvrir", action="store_true", help="ouvrir l'issue sur GitHub")
    args = parser.parse_args(argv)

    if args.essai:
        titre = TITRE_ESSAI
        reference, mesures = chiffres_essai()
    else:
        titre = TITRE
        reference = lire_reference(args.reference)
        mesures, _ = lire_logs(args.logs)
    if len(mesures) < MINIMUM:
        print(f"{len(mesures)} cartes en production, il en faut {MINIMUM} : pas d'alerte.")
        return
    valeurs = comparer(reference, mesures)
    if not en_derive(valeurs):
        print(f"Aucun PSI au-dessus de {fr(SEUIL_DERIVE)} : pas d'alerte.")
        return
    texte = corps(valeurs, reference["n"], len(mesures))
    if args.essai:
        texte = f"{MENTION_ESSAI}\n\n{texte}"
    print(f"{titre}\n\n{texte}\n")
    if not args.ouvrir:
        print("Rien n'a été envoyé. Pour ouvrir l'issue, relancer avec --ouvrir.")
        return
    numero = alerte_deja_ouverte(titre)
    if numero is not None:
        print(f"Une alerte est déjà ouverte (#{numero}) : pas de deuxième issue.")
        return
    print(f"Issue ouverte : {ouvrir(texte, titre)}")


if __name__ == "__main__":
    main()
