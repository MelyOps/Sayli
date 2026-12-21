"""Extraire et nettoyer les énoncés de MPF (fichiers TextGrid) vers un CSV.

Règles de nettoyage : celles du guide d'annotation (docs/guide_annotation.md).
Le CSV produit reste dans data/ : aucun énoncé MPF ne va dans Git.
"""

import argparse
import csv
import re
import tempfile
from pathlib import Path

COLONNES = ("source", "fichier", "id", "locuteur", "debut", "fin", "texte")
TIERS_IGNORES = {"silences", "commentaire", "commentaires"}

RE_INCOMPREHENSIBLE = re.compile(r"\(x+\)|(?<!\w)x{1,3}(?!\w)")
RE_PAUSE = re.compile(r"\(\.+\)")
RE_PARENTHESES = re.compile(r"\([^)]*\)")  # bruits : (rire), (toux)...
RE_AMORCE = re.compile(r"(?<![\w-])[\w']+-(?=\s|$)")  # "ta- " mais jamais "peut-être"


def nettoyer(texte: str) -> str | None:
    """Retourne l'énoncé nettoyé, ou None s'il faut l'écarter."""
    if "(?)" in texte or RE_INCOMPREHENSIBLE.search(texte):
        return None
    texte = texte.replace("<", " ").replace(">", " ")
    texte = RE_PAUSE.sub(" ", texte)
    texte = RE_PARENTHESES.sub(" ", texte)
    texte = texte.replace("@s", " ").replace("[", " ").replace("]", " ")
    texte = RE_AMORCE.sub(" ", texte)
    texte = " ".join(texte.split())
    return texte or None


RE_ENTETE = re.compile(r'(Object class = "TextGrid"[ \t]*\r?\n)(?![ \t]*\r?\n)')


def lire_texte(chemin: Path) -> str:
    """Lit un TextGrid en UTF-8 ou en UTF-16 (avec ou sans BOM)."""
    brut = chemin.read_bytes()
    if brut.startswith((b"\xff\xfe", b"\xfe\xff")) or b"\x00" in brut[:200]:
        return brut.decode("utf-16")
    try:
        return brut.decode("utf-8-sig")
    except UnicodeDecodeError:
        return brut.decode("latin-1")


def ajouter_ligne_vide(texte: str) -> str:
    """Ajoute la ligne vide attendue par praatio après « Object class », si elle manque."""
    return RE_ENTETE.sub(lambda m: m.group(1) + "\n", texte, count=1)


def lire_textgrid(chemin: Path) -> list[dict[str, str]]:
    """Une ligne par énoncé gardé, toutes tiers de locuteurs confondues.

    Un fichier vide donne une liste vide. Le fichier d'origine n'est jamais modifié :
    la version corrigée est écrite dans une copie temporaire, effacée ensuite.
    """
    from praatio import textgrid  # importé ici : seul ce script en a besoin

    texte = lire_texte(chemin)
    if not texte.strip():
        return []
    with tempfile.TemporaryDirectory() as dossier:
        copie = Path(dossier) / "copie.TextGrid"
        copie.write_text(ajouter_ligne_vide(texte), encoding="utf-8")
        tg = textgrid.openTextgrid(str(copie), includeEmptyIntervals=False)
    enonces: list[dict[str, str]] = []
    for nom_tier in tg.tierNames:
        if nom_tier.strip().lower() in TIERS_IGNORES:
            continue
        for i, entree in enumerate(tg.getTier(nom_tier).entries):
            if len(entree) != 3:  # tier de points, pas d'intervalles
                break
            debut, fin, etiquette = entree
            texte = nettoyer(etiquette)
            if texte is None:
                continue
            enonces.append(
                {
                    "source": "mpf",
                    "fichier": chemin.stem,
                    "id": f"{chemin.stem}_{nom_tier}_{i:04d}",
                    "locuteur": f"{chemin.stem}_{nom_tier}",
                    "debut": f"{debut:.3f}",
                    "fin": f"{fin:.3f}",
                    "texte": texte,
                }
            )
    return enonces


def main() -> None:
    parser = argparse.ArgumentParser(description="MPF (TextGrid) -> CSV d'énoncés nettoyés")
    parser.add_argument("--entree", type=Path, default=Path("data/mpf"))
    parser.add_argument("--sortie", type=Path, default=Path("data/interim/mpf.csv"))
    args = parser.parse_args()

    fichiers = sorted(args.entree.rglob("*.TextGrid"))
    enonces: list[dict[str, str]] = []
    vides = erreurs = 0
    for chemin in fichiers:
        try:
            lus = lire_textgrid(chemin)
        except Exception:  # un fichier abîmé ne doit pas tout arrêter
            erreurs += 1
            continue
        if not lus and not lire_texte(chemin).strip():
            vides += 1
        enonces += lus

    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    with args.sortie.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES)
        ecrivain.writeheader()
        ecrivain.writerows(enonces)

    locuteurs = {e["locuteur"] for e in enonces}
    lus_ok = len(fichiers) - vides - erreurs
    print(f"{lus_ok} lus, {vides} vides, {erreurs} en erreur")
    print(f"{len(enonces)} énoncés gardés, {len(locuteurs)} locuteurs")
    print(f"Écrit dans {args.sortie}")


if __name__ == "__main__":
    main()
