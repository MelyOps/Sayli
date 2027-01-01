"""Gate champion / challenger : le nouveau modèle ne remplace l'actuel que s'il fait mieux.

Règle (DECISIONS.md) : le challenger est promu si sa macro-F1 dépasse celle du champion
d'au moins la marge (0,05) ET si son rappel des questions ne baisse pas.
La décision se prend sur le jeu de DEV (consensus). Le jeu scellé ne s'ouvre qu'une
seule fois par PC, sur le modèle final (--final --modele).

Cette règle (T33) est remplacée par celle de la T39 : le choix entre les candidats A et B
se fait avec gate_candidats.py. Ici, c'est --final qui sert encore.

Deux options, sans effet sur la règle de décision :
- --hybride : la règle « ? » d'abord (modele/hybride.py), pour le challenger, ou pour le
  modèle final avec --final ;
- --r0 : ajoute les scores de la référence R0 (la règle « ? » seule).

Un modèle = tout objet avec predict(liste de textes) -> liste d'étiquettes.
Le script n'affiche que des nombres et la décision, jamais le texte des phrases.
"""

import argparse
import csv
import json
from datetime import UTC, datetime
from pathlib import Path

from sklearn.metrics import accuracy_score, f1_score, recall_score

from sayli.evaluation.kappa import ETIQUETTES
from sayli.modele.export import FICHIER_MODELE, charger, sha256
from sayli.modele.hybride import ModeleHybride, RegleR0, classer
from sayli.produit.type_affiche import type_affiche
from sayli.texte import normaliser

MARGE = 0.05
TOLERANCE = 1e-9  # 0,1 + 0,05 vaut 0,15000000000000002 en virgule flottante

CONSENSUS = Path("data/annotation/consensus.csv")
PHRASES = Path("data/annotation/a_annoter.csv")
SORTIE = Path("data/resultats/gate.json")
SCELLE_OUVERT = Path("data/resultats/scelle_ouvert.json")
RESUMES = Path("docs/resultats")  # hors de data/ : committable, sans aucune phrase
SOURCES = ("vecue", "ia_redigee")


def _verifier_etiquettes(etiquettes, origine: str) -> None:
    inconnues = set(etiquettes) - set(ETIQUETTES)
    if inconnues:
        raise ValueError(f"{origine} : étiquettes inconnues {sorted(inconnues)}")


def metriques(vrais: list[str], predits: list[str]) -> dict[str, float]:
    """macro_f1, rappel_question et exactitude."""
    if len(vrais) != len(predits) or not vrais:
        raise ValueError(f"{len(vrais)} étiquettes attendues pour {len(predits)} prédites")
    _verifier_etiquettes(vrais, "attendu")
    _verifier_etiquettes(predits, "prédiction")
    return {
        "macro_f1": float(f1_score(vrais, predits, average="macro", zero_division=0)),
        "rappel_question": float(
            recall_score(vrais, predits, labels=["question"], average="macro", zero_division=0)
        ),
        "exactitude": float(accuracy_score(vrais, predits)),
    }


def decider(champion: dict, challenger: dict, marge: float = MARGE) -> dict:
    """Renvoie {"promu": bool, "raisons": [...]} à partir des métriques des deux modèles."""
    raisons = []
    gain = challenger["macro_f1"] - champion["macro_f1"]
    assez_meilleur = gain + TOLERANCE >= marge
    raisons.append(
        f"macro-F1 {challenger['macro_f1']:.3f} contre {champion['macro_f1']:.3f} "
        f"(écart {gain:+.3f}, marge {marge:.2f}) : "
        + ("gain suffisant" if assez_meilleur else "gain insuffisant")
    )
    rappel_tenu = challenger["rappel_question"] + TOLERANCE >= champion["rappel_question"]
    raisons.append(
        f"rappel des questions {challenger['rappel_question']:.3f} contre "
        f"{champion['rappel_question']:.3f} : " + ("pas de baisse" if rappel_tenu else "en baisse")
    )
    return {"promu": assez_meilleur and rappel_tenu, "raisons": raisons}


def lire_jeu(chemin: Path) -> tuple[list[str], list[str], list[str] | None]:
    """CSV texte,attendu, avec une colonne source facultative (vecue ou ia_redigee)."""
    with chemin.open(encoding="utf-8", newline="") as f:
        lecteur = csv.DictReader(f)
        lignes = list(lecteur)
        colonnes = lecteur.fieldnames or []
    textes = [normaliser(ligne["texte"]) for ligne in lignes]
    attendus = [ligne["attendu"].strip() for ligne in lignes]
    _verifier_etiquettes(attendus, chemin.name)
    sources = None
    if "source" in colonnes:
        sources = [(ligne["source"] or "").strip() for ligne in lignes]
        inconnues = set(sources) - set(SOURCES)
        if inconnues:
            raise ValueError(f"{chemin.name} : sources inconnues {sorted(inconnues)}")
    return textes, attendus, sources


def lire_dev(consensus: Path, phrases: Path) -> tuple[list[str], list[str]]:
    """Jeu de DEV : consensus.csv (id,etiquette) joint par id à a_annoter.csv (id,source,texte)."""
    with phrases.open(encoding="utf-8", newline="") as f:
        textes_par_id = {
            ligne["id"].strip(): normaliser(ligne["texte"]) for ligne in csv.DictReader(f)
        }
    with consensus.open(encoding="utf-8", newline="") as f:
        etiquettes = [
            (ligne["id"].strip(), ligne["etiquette"].strip()) for ligne in csv.DictReader(f)
        ]
    manquants = [i for i, _ in etiquettes if i not in textes_par_id]
    if manquants:
        raise ValueError(
            f"{len(manquants)} id du consensus absents de {phrases.name} : {manquants[:10]}"
        )
    _verifier_etiquettes([e for _, e in etiquettes], consensus.name)
    return [textes_par_id[i] for i, _ in etiquettes], [e for _, e in etiquettes]


def evaluer(modele, textes: list[str], attendus: list[str]) -> dict[str, float]:
    return metriques(attendus, list(modele.predict(textes)))


def evaluer_hybride(modele, textes: list[str], attendus: list[str]) -> dict[str, float]:
    """Comme evaluer(), avec la règle « ? » d'abord et le modèle pour le reste."""
    return metriques(attendus, classer(textes, modele))


def evaluer_par_source(modele, textes, attendus, sources) -> dict:
    """Métriques au total, et par source si la colonne existe. Chaque score a son n."""
    predits = list(modele.predict(textes))
    if len(predits) != len(textes):
        raise ValueError(f"{len(predits)} prédictions pour {len(textes)} phrases")
    resultat = {"total": {"n": len(attendus), **metriques(attendus, predits)}}
    if sources is not None:
        resultat["par_source"] = {}
        for source in SOURCES:
            index = [i for i, s in enumerate(sources) if s == source]
            if index:
                vrais = [attendus[i] for i in index]
                resultat["par_source"][source] = {
                    "n": len(index),
                    **metriques(vrais, [predits[i] for i in index]),
                }
    return resultat


def _ecrire(chemin: Path, resultat: dict, exclusif: bool = False) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("x" if exclusif else "w", encoding="utf-8") as f:
        f.write(json.dumps(resultat, ensure_ascii=False, indent=2) + "\n")


class _Affichage:
    """Ce que la page montre (T67) : l'étiquette du modèle, puis les règles d'affichage."""

    def __init__(self, modele):
        self.modele = modele

    def predict(self, textes: list[str]) -> list[str]:
        etiquettes = self.modele.predict(textes)
        return [type_affiche(str(e), t) for e, t in zip(etiquettes, textes, strict=True)]


def resume_final(resultat: dict) -> str:
    """Une ligne par groupe, le nombre de phrases à côté de chaque score."""
    groupes = [("total", resultat["total"]), *resultat.get("par_source", {}).items()]
    if "affichage" in resultat:
        affichage = resultat["affichage"]
        groupes.append(("type affiché, total", affichage["total"]))
        groupes += [(f"type affiché, {s}", m) for s, m in affichage.get("par_source", {}).items()]
    lignes = [
        f"Jeu scellé ouvert le {resultat['date']} · modèle {resultat['sha256_modele'][:12]}"
        f" · jeu {resultat['sha256_jeu'][:12]}"
        f" · {'hybride' if resultat['hybride'] else 'modèle seul'}"
    ]
    for nom, s in groupes:
        lignes.append(
            f"  {nom} (n = {s['n']}) : macro-F1 {s['macro_f1']:.3f} · "
            f"rappel des questions {s['rappel_question']:.3f} · exactitude {s['exactitude']:.3f}"
        )
    return "\n".join(lignes)


def ouvrir_scelle(
    modele_dossier: Path, jeu: Path, marqueur: Path, resumes: Path, hybride: bool = False
) -> dict:
    """Une seule ouverture par PC. Ordre : calcul complet, écritures, puis affichage.

    Avec `hybride`, la règle « ? » passe d'abord, le modèle fait le reste. Le score du type
    affiché (T67) est alors calculé en même temps : c'est un score secondaire.
    """
    if marqueur.exists():
        raise FileExistsError(f"{marqueur} existe déjà : le jeu scellé a déjà été ouvert.")
    # 1. Tout calculer, sans rien afficher ni écrire.
    modele = charger(modele_dossier)
    if hybride:
        modele = ModeleHybride(modele)
    textes, attendus, sources = lire_jeu(jeu)
    scores = evaluer_par_source(modele, textes, attendus, sources)
    if hybride:
        scores["affichage"] = evaluer_par_source(_Affichage(modele), textes, attendus, sources)
    maintenant = datetime.now(UTC)
    sha_jeu = sha256(jeu)
    resultat = {
        "jeu": "scelle",
        "hybride": hybride,
        "date": maintenant.isoformat(timespec="seconds"),
        "sha256_modele": sha256(Path(modele_dossier) / FICHIER_MODELE),
        "sha256_jeu": sha_jeu,
        **scores,
    }
    # 2. Le marqueur local (data/) puis le résumé committable (docs/), sans aucune phrase.
    _ecrire(marqueur, resultat, exclusif=True)
    _ecrire(resumes / f"scelle_{maintenant:%Y-%m-%d}_{sha_jeu[:12]}.json", resultat, exclusif=True)
    # 3. Seulement maintenant, l'affichage.
    print(resume_final(resultat))
    return resultat


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description="Gate champion / challenger (chiffres seulement)")
    parser.add_argument("--champion", type=Path, help="dossier exporté du modèle actuel")
    parser.add_argument("--challenger", type=Path, help="dossier exporté du candidat")
    parser.add_argument(
        "--jeu", type=Path, help="CSV texte,attendu[,source] (obligatoire avec --final)"
    )
    parser.add_argument("--consensus", type=Path, default=CONSENSUS)
    parser.add_argument("--phrases", type=Path, default=PHRASES)
    parser.add_argument("--sortie", type=Path, default=SORTIE)
    parser.add_argument(
        "--hybride", action="store_true", help="règle « ? » d'abord (challenger ou --final)"
    )
    parser.add_argument(
        "--r0", action="store_true", help="ajoute les scores de R0, la règle « ? » seule"
    )
    parser.add_argument("--final", action="store_true", help="ouvre le jeu scellé, une seule fois")
    parser.add_argument("--modele", type=Path, help="avec --final : le modèle qui a gagné la gate")
    parser.add_argument("--scelle-ouvert", type=Path, default=SCELLE_OUVERT)
    parser.add_argument("--resumes", type=Path, default=RESUMES)
    args = parser.parse_args(argv)

    if args.final:
        if args.modele is None or args.jeu is None:
            parser.error("--final demande --modele (le modèle final) et --jeu (le jeu scellé)")
        if args.champion or args.challenger:
            parser.error("--final prend un seul dossier : --modele")
        if args.r0:
            parser.error("--r0 n'est pas prévu avec --final")
        if args.scelle_ouvert.exists():
            parser.error(f"{args.scelle_ouvert} existe déjà : le jeu scellé a déjà été ouvert.")
        return ouvrir_scelle(args.modele, args.jeu, args.scelle_ouvert, args.resumes, args.hybride)

    if args.champion is None or args.challenger is None:
        parser.error("--champion et --challenger sont obligatoires (sauf avec --final)")
    if args.modele is not None:
        parser.error("--modele ne sert qu'avec --final")
    champion, challenger = charger(args.champion), charger(args.challenger)
    if args.jeu is not None:
        textes, attendus, _ = lire_jeu(args.jeu)
        nom_jeu = "jeu"
    else:
        textes, attendus = lire_dev(args.consensus, args.phrases)
        nom_jeu = "dev"
    m_champion = evaluer(champion, textes, attendus)
    if args.hybride:
        m_challenger = evaluer_hybride(challenger, textes, attendus)
    else:
        m_challenger = evaluer(challenger, textes, attendus)
    resultat = {
        "jeu": nom_jeu,
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "n": len(attendus),
        "marge": MARGE,
        "champion": m_champion,
        "challenger": m_challenger,
        **decider(m_champion, m_challenger),
    }
    if args.hybride:
        resultat["challenger_hybride"] = True
    if args.r0:
        resultat["r0"] = evaluer(RegleR0(), textes, attendus)
    _ecrire(args.sortie, resultat)
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
    return resultat


if __name__ == "__main__":
    main()
