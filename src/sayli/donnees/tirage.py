"""Tirer les phrases de l'annotation croisée, séparées par locuteur.

Lit les CSV produits par ding.py et mpf.py (data/interim/), garde des phrases
annotables (ni trop courtes ni trop longues), prend au plus 2 phrases par
locuteur, puis écrit un fichier à annoter : id, source, texte.

Le tirage est reproductible : mêmes CSV + même graine = mêmes phrases, chez
chacune. Le script n'affiche que des nombres, jamais le texte.

Deuxième tirage (DEV agrandi, T38) : --exclure retire les phrases déjà tirées et
les pièges (par id et par texte), --cibler N ajoute N phrases qui contiennent un
indice de consigne (INDICES_CONSIGNE). La sortie garde les colonnes id,source,texte,
et le mode de tirage de chaque phrase va dans un fichier à part, pour que
l'annotation reste à l'aveugle.
"""

import argparse
import csv
import hashlib
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

COLONNES = ("id", "source", "texte")

# Indices de consigne : liste courte, volontairement simple (mots entiers, sans
# casse). Ils ne servent qu'à PROPOSER des phrases candidates pour le tirage ciblé :
# l'étiquette de chaque phrase est décidée à l'annotation, à l'aveugle, avec le
# guide. Une phrase ciblée peut très bien être annotée question ou info.
# « faut qu' » est l'élision de « faut que » (« faut qu'on parte »).
INDICES_CONSIGNE = (
    # Impératifs fréquents à l'oral, en « tu » puis en « vous ».
    "attends",
    "regarde",
    "viens",
    "mets",
    "prends",
    "arrête",
    "écoute",
    "attendez",
    "regardez",
    "venez",
    "mettez",
    "prenez",
    "arrêtez",
    "écoutez",
    # Verbes de jeu (dialogues DinG), en « tu » puis en « vous ».
    "donne",
    "lance",
    "pose",
    "passe",
    "donnez",
    "lancez",
    "posez",
    "passez",
    # Tournures d'obligation ou de demande.
    "il faut",
    "faut que",
    "faut qu'",
    "tu peux",
    "vous pouvez",
)
# Mot entier : rien de collé avant (« j'attends » ne compte pas : c'est un constat),
# rien de collé après, sauf pour « faut qu' », suivi directement du mot élidé.
_INDICE = re.compile(
    r"(?<![\w'])("
    + "|".join(re.escape(i) + ("" if i.endswith("'") else r"(?!\w)") for i in INDICES_CONSIGNE)
    + ")",
    re.IGNORECASE,
)


def lire_csv(chemin: Path) -> list[dict[str, str]]:
    with chemin.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def annotable(texte: str, mots_min: int = 3, mots_max: int = 30) -> bool:
    """Une phrase de 3 à 30 mots : assez pour juger, pas un monologue."""
    return mots_min <= len(texte.split()) <= mots_max


def contient_indice(texte: str) -> bool:
    """Vrai si la phrase contient un indice de consigne (INDICES_CONSIGNE)."""
    return bool(_INDICE.search(texte))


def _normaliser(texte: str) -> str:
    return " ".join(texte.lower().split())


def lire_exclusions(chemins: list[Path]) -> tuple[set[str], set[str]]:
    """Les id et les textes à exclure, lus dans les colonnes id et texte des fichiers."""
    ids: set[str] = set()
    textes: set[str] = set()
    for chemin in chemins:
        for ligne in lire_csv(chemin):
            if ligne.get("id"):
                ids.add(ligne["id"].strip())
            if ligne.get("texte"):
                textes.add(_normaliser(ligne["texte"]))
    return ids, textes


def compter_deja_tires(chemins: list[Path], corpus: list[dict[str, str]]) -> Counter:
    """Phrases déjà tirées par locuteur, dans les fichiers de --exclure.

    Le locuteur vient de la colonne locuteur si le fichier en a une, sinon il est
    retrouvé par l'id dans le corpus (a_annoter.csv n'a que id,source,texte).
    Une ligne dont l'id n'est pas dans le corpus (les pièges, inventés) ne compte pas.
    """
    locuteur_par_id = {ligne["id"]: ligne["locuteur"] for ligne in corpus}
    deja: Counter = Counter()
    for chemin in chemins:
        for ligne in lire_csv(chemin):
            locuteur = (ligne.get("locuteur") or "").strip()
            locuteur = locuteur or locuteur_par_id.get((ligne.get("id") or "").strip(), "")
            if locuteur:
                deja[locuteur] += 1
    return deja


def exclure(lignes: list[dict[str, str]], ids: set[str], textes: set[str]) -> list[dict[str, str]]:
    return [
        ligne
        for ligne in lignes
        if ligne["id"] not in ids and _normaliser(ligne["texte"]) not in textes
    ]


def tirer(
    lignes: list[dict[str, str]],
    n: int,
    par_locuteur: int,
    graine: int,
    deja: Counter | None = None,
) -> list[dict[str, str]]:
    """Au plus `par_locuteur` phrases par locuteur, puis `n` au total.

    `deja` compte les phrases déjà prises par locuteur (tirage ciblé) : le plafond
    par locuteur vaut pour l'ensemble du tirage. Sans `deja`, le résultat est
    identique à celui du premier tirage.
    """
    deja = deja or Counter()
    hasard = random.Random(graine)  # noqa: S311 (tirage reproductible, pas de la crypto)
    par_loc: dict[str, list[dict[str, str]]] = defaultdict(list)
    for ligne in sorted(lignes, key=lambda x: x["id"]):
        if annotable(ligne["texte"]):
            par_loc[ligne["locuteur"]].append(ligne)
    reserve = []
    for locuteur in sorted(par_loc):
        phrases = par_loc[locuteur]
        place = max(par_locuteur - deja[locuteur], 0)
        reserve += hasard.sample(phrases, min(place, len(phrases)))
    if len(reserve) < n:
        raise ValueError(f"Seulement {len(reserve)} phrases possibles pour {n} demandées")
    return hasard.sample(reserve, n)


def empreinte(chemin: Path) -> str:
    """Les 12 premiers caractères du SHA-256 : pour comparer sans montrer."""
    return hashlib.sha256(chemin.read_bytes()).hexdigest()[:12]


def tirage_2(
    ding: list[dict[str, str]],
    mpf: list[dict[str, str]],
    n_ding: int,
    n_mpf: int,
    cibler: int,
    par_locuteur: int,
    graine: int,
    deja_tires: Counter | None = None,
) -> list[dict[str, str]]:
    """Tirage mixte : d'abord `cibler` phrases à indice de consigne (DinG + MPF),
    puis le tirage aléatoire habituel sur le reste. Chaque phrase reçoit son mode.

    `deja_tires` : phrases par locuteur du premier tirage. Le plafond `par_locuteur`
    compte les deux tirages ensemble.
    """
    deja = Counter(deja_tires or {})
    cibles = []
    if cibler:
        candidates = [ligne for ligne in ding + mpf if contient_indice(ligne["texte"])]
        choisies = tirer(candidates, cibler, par_locuteur, graine, deja)
        cibles = [{**c, "mode": "cible"} for c in choisies]
    pris = {c["id"] for c in cibles}
    deja.update(c["locuteur"] for c in cibles)
    aleatoires = []
    for lignes, n in ((ding, n_ding), (mpf, n_mpf)):
        if n:
            reste = [ligne for ligne in lignes if ligne["id"] not in pris]
            choisies = tirer(reste, n, par_locuteur, graine, deja)
            deja.update(c["locuteur"] for c in choisies)
            aleatoires += [{**c, "mode": "aleatoire"} for c in choisies]
    tout = cibles + aleatoires
    random.Random(graine).shuffle(tout)  # noqa: S311
    return tout


def ecrire(chemin: Path, lignes: list[dict[str, str]], colonnes: tuple[str, ...]) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=colonnes, extrasaction="ignore")
        ecrivain.writeheader()
        ecrivain.writerows(lignes)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Tirage des phrases à annoter à deux")
    parser.add_argument("--ding", type=Path, default=Path("data/interim/ding.csv"))
    parser.add_argument("--mpf", type=Path, default=Path("data/interim/mpf.csv"))
    parser.add_argument("--n-ding", type=int, default=10)
    parser.add_argument("--n-mpf", type=int, default=40)
    parser.add_argument("--par-locuteur", type=int, default=2)
    parser.add_argument("--graine", type=int, default=2026)
    parser.add_argument("--sortie", type=Path, help="défaut : a_annoter.csv, ou a_annoter_2.csv")
    parser.add_argument(
        "--exclure",
        type=Path,
        action="append",
        default=[],
        help="CSV dont les id et les textes sont exclus (répétable)",
    )
    parser.add_argument("--cibler", type=int, default=0, help="phrases à indice de consigne")
    parser.add_argument("--modes", type=Path, default=Path("data/annotation/tirage_2_modes.csv"))
    args = parser.parse_args(argv)

    second = bool(args.exclure or args.cibler)
    if args.sortie is None:
        nom = "a_annoter_2.csv" if second else "a_annoter.csv"
        args.sortie = Path("data/annotation") / nom
    sortie = args.sortie.resolve()
    if any(sortie == chemin.resolve() for chemin in args.exclure):
        parser.error("--sortie ne peut pas être un fichier de --exclure")
    if second and args.sortie.exists():
        parser.error(f"{args.sortie} existe déjà : choisis une autre --sortie")

    ding, mpf = lire_csv(args.ding), lire_csv(args.mpf)
    if not second:
        choisies = tirer(ding, args.n_ding, args.par_locuteur, args.graine)
        choisies += tirer(mpf, args.n_mpf, args.par_locuteur, args.graine)
        random.Random(args.graine).shuffle(choisies)  # noqa: S311
        ecrire(args.sortie, choisies, COLONNES)
        n_loc = len({c["locuteur"] for c in choisies})
        print(f"{len(choisies)} phrases ({args.n_ding} DinG, {args.n_mpf} MPF), {n_loc} locuteurs")
        print(f"Écrit dans {args.sortie} · empreinte {empreinte(args.sortie)}")
        return

    ids, textes = lire_exclusions(args.exclure)
    deja_tires = compter_deja_tires(args.exclure, ding + mpf)
    avant = len(ding) + len(mpf)
    ding, mpf = exclure(ding, ids, textes), exclure(mpf, ids, textes)
    choisies = tirage_2(
        ding,
        mpf,
        args.n_ding,
        args.n_mpf,
        args.cibler,
        args.par_locuteur,
        args.graine,
        deja_tires,
    )
    ecrire(args.sortie, choisies, COLONNES)
    ecrire(args.modes, sorted(choisies, key=lambda c: c["id"]), ("id", "mode"))

    modes = Counter(c["mode"] for c in choisies)
    n_loc = len({c["locuteur"] for c in choisies})
    print(f"{avant - len(ding) - len(mpf)} phrases exclues ({len(args.exclure)} fichiers)")
    complets = sum(1 for n in deja_tires.values() if n >= args.par_locuteur)
    print(f"{len(deja_tires)} locuteurs déjà tirés, dont {complets} au plafond")
    print(
        f"{len(choisies)} phrases : {modes['cible']} ciblées, {modes['aleatoire']} aléatoires "
        f"({args.n_ding} DinG, {args.n_mpf} MPF), {n_loc} locuteurs"
    )
    print(f"Écrit dans {args.sortie} · empreinte {empreinte(args.sortie)}")
    print(f"Modes dans {args.modes} · empreinte {empreinte(args.modes)}")


if __name__ == "__main__":
    main()
