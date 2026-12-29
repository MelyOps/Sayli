"""Gate des candidats A et B sur le DEV agrandi (T46), avec la règle fixée en T39.

- R0 : la règle « ? » seule (référence) ;
- R1 : le champion actuel, seul (affiché pour comparaison, hors décision) ;
- A  : hybride, la règle « ? » puis le challenger ;
- B  : hybride, la règle « ? » puis le challenger_b (augmentation contrefactuelle).

Règle de décision (DECISIONS.md, T39), dans l'ordre :
1. le rappel des questions ne descend pas sous celui de R0 ;
2. la macro-F1 bat celle de R0, avec un intervalle à 95 % de l'écart au-dessus de 0 ;
3. si A et B passent, B ne gagne que s'il bat A d'au moins 0,05, avec un intervalle
   au-dessus de 0. Sinon, A gagne. Si aucun ne passe, on garde R0.

La gate se lance une seule fois : elle refuse de démarrer si un résultat existe déjà.
Elle n'affiche et n'écrit que des nombres et la décision, jamais une phrase ni un id.
"""

import argparse
import csv
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from sklearn.metrics import confusion_matrix

from sayli.evaluation.gate import MARGE, RESUMES, TOLERANCE, lire_dev, metriques
from sayli.evaluation.kappa import ETIQUETTES
from sayli.modele.export import FICHIER_MODELE, charger, sha256
from sayli.modele.hybride import RegleR0, classer

GRAINE = 2026
TIRAGES = 10_000
CLASSES = list(ETIQUETTES)
CONSENSUS = Path("data/annotation/consensus_dev.csv")
PHRASES = Path("data/annotation/a_annoter_dev.csv")
R1 = Path("models/champion")
A = Path("models/challenger")
B = Path("models/challenger_b")

NOMS = {
    "R0": "règle « ? » seule",
    "R1": "champion seul, hors décision",
    "A": "hybride + challenger",
    "B": "hybride + challenger_b",
}
# (premier, second) : l'écart est premier - second.
COMPARAISONS = (("A", "R0"), ("B", "R0"), ("B", "A"), ("R1", "R0"))


def f1_par_classe(vrais: np.ndarray, predits: np.ndarray) -> np.ndarray:
    """F1 de chacune des 4 classes, sur la dernière dimension (0 si la classe est absente).

    Les 4 classes comptent toujours : sinon un tirage sans consigne donnerait une moyenne
    sur 3 classes à un modèle et sur 4 à l'autre, et l'écart ne voudrait plus rien dire.
    """
    f1 = []
    for classe in CLASSES:
        vrai, predit = vrais == classe, predits == classe
        justes = (vrai & predit).sum(axis=-1)
        total = vrai.sum(axis=-1) + predit.sum(axis=-1)
        f1.append(2 * justes / np.maximum(total, 1))
    return np.stack(f1, axis=-1)


def macro_f1(vrais: np.ndarray, predits: np.ndarray) -> np.ndarray:
    return f1_par_classe(vrais, predits).mean(axis=-1)


def evaluer(vrais: list[str], predits: list[str]) -> dict:
    """Scores d'un modèle : macro-F1, rappel des questions, F1 par classe, confusion."""
    scores = metriques(vrais, predits)  # vérifie aussi les longueurs et les étiquettes
    f1 = f1_par_classe(np.array(vrais), np.array(predits))
    return {
        "macro_f1": float(f1.mean()),
        "rappel_question": scores["rappel_question"],
        "exactitude": scores["exactitude"],
        "f1_par_classe": {c: float(v) for c, v in zip(CLASSES, f1, strict=True)},
        "confusion": confusion_matrix(vrais, predits, labels=CLASSES).tolist(),
    }


def ecart_apparie(
    vrais: list[str],
    premier: list[str],
    second: list[str],
    tirages: int = TIRAGES,
    graine: int = GRAINE,
) -> dict[str, float]:
    """Écart de macro-F1 (premier - second) et son intervalle à 95 % par bootstrap apparié.

    À chaque tirage, on reprend n phrases au hasard avec remise, les mêmes pour les deux
    modèles. L'intervalle va du 2,5e au 97,5e centile des écarts.
    """
    v, p, s = np.array(vrais), np.array(premier), np.array(second)
    index = np.random.default_rng(graine).integers(0, len(v), size=(tirages, len(v)))
    ecarts = macro_f1(v[index], p[index]) - macro_f1(v[index], s[index])
    bas, haut = np.percentile(ecarts, [2.5, 97.5])
    return {
        "ecart": float(macro_f1(v, p) - macro_f1(v, s)),
        "ic95_bas": float(bas),
        "ic95_haut": float(haut),
    }


def _fr(nombre: float, signe: bool = False) -> str:
    return (f"{nombre:+.3f}" if signe else f"{nombre:.3f}").replace(".", ",")


def _ecart_fr(c: dict) -> str:
    return (
        f"écart de macro-F1 {_fr(c['ecart'], True)}, "
        f"intervalle à 95 % [{_fr(c['ic95_bas'], True)} ; {_fr(c['ic95_haut'], True)}]"
    )


def passe(nom: str, scores: dict, comparaisons: dict) -> tuple[bool, str]:
    """Étapes 1 et 2 de la règle pour un candidat, et la raison."""
    rappel, rappel_r0 = scores[nom]["rappel_question"], scores["R0"]["rappel_question"]
    if rappel + TOLERANCE < rappel_r0:
        return False, (
            f"{nom} refusé à l'étape 1 : rappel des questions {_fr(rappel)}, "
            f"sous celui de R0 ({_fr(rappel_r0)})"
        )
    c = comparaisons[f"{nom}-R0"]
    if c["ecart"] > TOLERANCE and c["ic95_bas"] > TOLERANCE:
        return True, f"{nom} passe les étapes 1 et 2 : {_ecart_fr(c)} par rapport à R0"
    return False, (
        f"{nom} refusé à l'étape 2 : {_ecart_fr(c)} par rapport à R0, "
        "il faut un gain et un intervalle au-dessus de 0"
    )


def decider(scores: dict, comparaisons: dict) -> dict:
    """La règle T39 : {"retenu": "A", "B" ou "R0", "raisons": [...]}."""
    a_passe, raison_a = passe("A", scores, comparaisons)
    b_passe, raison_b = passe("B", scores, comparaisons)
    raisons = [raison_a, raison_b]
    if a_passe and b_passe:
        c = comparaisons["B-A"]
        if c["ecart"] + TOLERANCE >= MARGE and c["ic95_bas"] > TOLERANCE:
            retenu = "B"
            raisons.append(f"étape 3 : B bat A d'au moins {_fr(MARGE)} ({_ecart_fr(c)})")
        else:
            retenu = "A"
            raisons.append(
                f"étape 3 : B ne bat pas A d'au moins {_fr(MARGE)} avec un intervalle "
                f"au-dessus de 0 ({_ecart_fr(c)}), le plus simple l'emporte"
            )
    elif a_passe or b_passe:
        retenu = "A" if a_passe else "B"
        raisons.append(f"{retenu} est le seul candidat qui passe")
    else:
        retenu = "R0"
        raisons.append("aucun candidat ne passe : on garde la règle seule")
    return {"retenu": retenu, "raisons": raisons}


def comparer(vrais: list[str], predictions: dict[str, list[str]]) -> dict:
    """Scores, écarts et décision à partir des prédictions de R0, R1, A et B."""
    scores = {nom: evaluer(vrais, predictions[nom]) for nom in NOMS}
    comparaisons = {
        f"{x}-{y}": ecart_apparie(vrais, predictions[x], predictions[y]) for x, y in COMPARAISONS
    }
    return {
        "scores": scores,
        "comparaisons": comparaisons,
        **decider(scores, comparaisons),
    }


def refuser_scelle(*chemins: Path) -> None:
    """Refuse tout chemin qui parle d'un jeu scellé (dossier ou fichier)."""
    for chemin in chemins:
        if any(
            "scelle" in partie.lower() for c in (chemin, chemin.resolve()) for partie in c.parts
        ):
            raise SystemExit("Un chemin désigne un jeu scellé : cette gate ne l'ouvre jamais.")


def verifier_dev(consensus: Path, phrases: Path) -> None:
    """Mêmes id, une seule fois, dans les deux fichiers. Les erreurs ne donnent que des nombres."""
    ids = []
    for chemin in (consensus, phrases):
        with chemin.open(encoding="utf-8", newline="") as f:
            liste = [ligne["id"].strip() for ligne in csv.DictReader(f)]
        doubles = len(liste) - len(set(liste))
        if doubles:
            raise SystemExit(f"{chemin.name} : {doubles} id en double.")
        ids.append(set(liste))
    differents = len(ids[0] ^ ids[1])
    if differents:
        raise SystemExit(f"{differents} id ne sont que dans un seul des deux fichiers du DEV.")


def afficher(resultat: dict) -> str:
    lignes = [
        f"Gate du {resultat['date'][:10]} · DEV de {resultat['n']} phrases ("
        + ", ".join(f"{c} {n}" for c, n in resultat["effectifs"].items())
        + ")"
    ]
    for nom, s in resultat["scores"].items():
        f1 = ", ".join(f"{c} {_fr(v)}" for c, v in s["f1_par_classe"].items())
        lignes += [
            "",
            f"{nom} ({NOMS[nom]}) : macro-F1 {_fr(s['macro_f1'])} · "
            f"rappel des questions {_fr(s['rappel_question'])}",
            f"  F1 par classe : {f1}",
            f"  Matrice de confusion (lignes = vrai, colonnes = prédit : {', '.join(CLASSES)}) :",
            *("    " + " ".join(f"{n:4d}" for n in ligne) for ligne in s["confusion"]),
        ]
    lignes += ["", f"Écarts (bootstrap apparié, {TIRAGES} tirages, graine {GRAINE}) :"]
    lignes += [f"  {nom} : {_ecart_fr(c)}" for nom, c in resultat["comparaisons"].items()]
    lignes += ["", f"Retenu : {resultat['retenu']} ({NOMS[resultat['retenu']]})"]
    lignes += [f"  - {raison}" for raison in resultat["raisons"]]
    return "\n".join(lignes)


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(
        description="Gate des candidats A et B sur le DEV, une seule fois (chiffres seulement)"
    )
    parser.add_argument("--consensus", type=Path, default=CONSENSUS, help="CSV id,etiquette")
    parser.add_argument("--phrases", type=Path, default=PHRASES, help="CSV id,source,texte")
    parser.add_argument("--r1", type=Path, default=R1, help="dossier du champion actuel")
    parser.add_argument("--a", type=Path, default=A, help="dossier du modèle du candidat A")
    parser.add_argument("--b", type=Path, default=B, help="dossier du modèle du candidat B")
    parser.add_argument("--resultats", type=Path, default=RESUMES)
    args = parser.parse_args(argv)

    refuser_scelle(args.consensus, args.phrases)
    if any(args.resultats.glob("gate_*.json")):
        parser.error(
            f"{args.resultats} contient déjà un résultat : la gate ne se lance qu'une fois."
        )

    # 1. Tout calculer, sans rien afficher ni écrire.
    dossiers = {"R1": args.r1, "A": args.a, "B": args.b}
    modeles = {nom: charger(dossier) for nom, dossier in dossiers.items()}
    verifier_dev(args.consensus, args.phrases)
    textes, vrais = lire_dev(args.consensus, args.phrases)
    predictions = {
        "R0": RegleR0().predict(textes),
        "R1": [str(e) for e in modeles["R1"].predict(textes)],
        "A": [str(e) for e in classer(textes, modeles["A"])],
        "B": [str(e) for e in classer(textes, modeles["B"])],
    }
    compte = Counter(vrais)
    maintenant = datetime.now(UTC)
    resultat = {
        "jeu": "dev_agrandi",
        "date": maintenant.isoformat(timespec="seconds"),
        "n": len(vrais),
        "effectifs": {c: compte[c] for c in CLASSES},
        "bootstrap": {"tirages": TIRAGES, "graine": GRAINE, "intervalle": "centiles 2,5 et 97,5"},
        "marge_b_sur_a": MARGE,
        "sha256_modeles": {nom: sha256(d / FICHIER_MODELE) for nom, d in dossiers.items()},
        "sha256_dev": {"consensus": sha256(args.consensus), "phrases": sha256(args.phrases)},
        "ordre_confusion": CLASSES,
        **comparer(vrais, predictions),
    }
    # 2. Écrire (mode « x » : jamais par-dessus un résultat), puis seulement afficher.
    args.resultats.mkdir(parents=True, exist_ok=True)
    fichier = args.resultats / f"gate_{maintenant:%Y-%m-%d}.json"
    with fichier.open("x", encoding="utf-8") as f:
        f.write(json.dumps(resultat, ensure_ascii=False, indent=2) + "\n")
    print(afficher(resultat))
    print(f"\nRésultat écrit dans {fichier}")
    return resultat


if __name__ == "__main__":
    main()
