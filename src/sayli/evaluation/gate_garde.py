"""Gate du garde-fou (T66) : A contre A+règles, sur le DEV agrandi.

- A        : hybride, la règle « ? » puis le challenger (retenu en T46) ;
- A+règles : le même modèle, avec les règles de la T66 (classer(..., regles=True)).

Règle de décision (DECISIONS.md, T66, écrite avant de mesurer), dans l'ordre :
1. le rappel des questions ne baisse pas par rapport à A ;
2. la macro-F1 bat celle de A, avec un intervalle à 95 % de l'écart au-dessus de 0.
Sinon, on garde A.

La gate se lance une seule fois : elle refuse de démarrer si un résultat existe déjà.
Elle n'affiche et n'écrit que des nombres et la décision, jamais une phrase ni un id.
Les calculs (scores, bootstrap apparié, contrôles du DEV) sont ceux de gate_candidats.py.
"""

import argparse
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from sayli.evaluation import gate_candidats as gc
from sayli.evaluation.gate import RESUMES, TOLERANCE, lire_dev
from sayli.modele.export import FICHIER_MODELE, charger, sha256
from sayli.modele.hybride import classer

AVEC_REGLES = "A+règles"
NOMS = {"A": "hybride + challenger", AVEC_REGLES: "A avec les règles de la T66"}


def decider(scores: dict, comparaison: dict) -> dict:
    """La règle T66 : {"retenu": "A" ou "A+règles", "raisons": [...]}."""
    rappel, rappel_a = (scores[nom]["rappel_question"] for nom in (AVEC_REGLES, "A"))
    if rappel + TOLERANCE < rappel_a:
        raison = f"étape 1 : rappel des questions {gc._fr(rappel)}, sous {gc._fr(rappel_a)}"
        return {"retenu": "A", "raisons": [raison, "on garde A"]}
    raisons = [f"étape 1 : rappel des questions {gc._fr(rappel)}, pas de baisse"]
    gagne = comparaison["ecart"] > TOLERANCE and comparaison["ic95_bas"] > TOLERANCE
    raisons.append(
        f"étape 2 : {gc._ecart_fr(comparaison)}, "
        + ("au-dessus de 0" if gagne else "il faut un gain et un intervalle au-dessus de 0")
    )
    raisons.append(f"{AVEC_REGLES} remplace A" if gagne else "on garde A")
    return {"retenu": AVEC_REGLES if gagne else "A", "raisons": raisons}


def comparer(vrais: list[str], a: list[str], avec_regles: list[str]) -> dict:
    """Scores, écart et décision à partir des prédictions des deux versions."""
    scores = {"A": gc.evaluer(vrais, a), AVEC_REGLES: gc.evaluer(vrais, avec_regles)}
    ecart = gc.ecart_apparie(vrais, avec_regles, a)
    return {
        "scores": scores,
        "comparaisons": {f"{AVEC_REGLES}-A": ecart},
        "etiquettes_changees": sum(x != y for x, y in zip(a, avec_regles, strict=True)),
        **decider(scores, ecart),
    }


def afficher(resultat: dict) -> str:
    lignes = [
        f"Gate du garde-fou, {resultat['date'][:10]} · DEV de {resultat['n']} phrases ("
        + ", ".join(f"{c} {n}" for c, n in resultat["effectifs"].items())
        + ")"
    ]
    for nom, s in resultat["scores"].items():
        lignes += [
            "",
            f"{nom} ({NOMS[nom]}) : macro-F1 {gc._fr(s['macro_f1'])} · "
            f"rappel des questions {gc._fr(s['rappel_question'])}",
            "  F1 par classe : "
            + ", ".join(f"{c} {gc._fr(v)}" for c, v in s["f1_par_classe"].items()),
            "  Matrice de confusion (lignes = vrai, colonnes = prédit : "
            + f"{', '.join(gc.CLASSES)}) :",
            *("    " + " ".join(f"{n:4d}" for n in ligne) for ligne in s["confusion"]),
        ]
    ecart = resultat["comparaisons"][f"{AVEC_REGLES}-A"]
    lignes += [
        "",
        f"Étiquettes changées par les règles : {resultat['etiquettes_changees']}",
        f"{AVEC_REGLES} - A : {gc._ecart_fr(ecart)} "
        f"(bootstrap apparié, {gc.TIRAGES} tirages, graine {gc.GRAINE})",
        "",
        f"Retenu : {resultat['retenu']}",
        *(f"  - {raison}" for raison in resultat["raisons"]),
    ]
    return "\n".join(lignes)


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(
        description="Gate A contre A+règles sur le DEV, une seule fois (chiffres seulement)"
    )
    parser.add_argument("--consensus", type=Path, default=gc.CONSENSUS, help="CSV id,etiquette")
    parser.add_argument("--phrases", type=Path, default=gc.PHRASES, help="CSV id,source,texte")
    parser.add_argument("--a", type=Path, default=gc.A, help="dossier du modèle A")
    parser.add_argument("--resultats", type=Path, default=RESUMES)
    args = parser.parse_args(argv)

    gc.refuser_scelle(args.consensus, args.phrases, args.a)
    if any(args.resultats.glob("gate_garde_*.json")):
        parser.error(
            f"{args.resultats} contient déjà un résultat : la gate ne se lance qu'une fois."
        )

    # 1. Tout calculer, sans rien afficher ni écrire.
    modele = charger(args.a)
    gc.verifier_dev(args.consensus, args.phrases)
    textes, vrais = lire_dev(args.consensus, args.phrases)
    a = [str(e) for e in classer(textes, modele)]
    avec_regles = [str(e) for e in classer(textes, modele, regles=True)]
    compte = Counter(vrais)
    maintenant = datetime.now(UTC)
    resultat = {
        "jeu": "dev_agrandi",
        "date": maintenant.isoformat(timespec="seconds"),
        "n": len(vrais),
        "effectifs": {c: compte[c] for c in gc.CLASSES},
        "bootstrap": {
            "tirages": gc.TIRAGES,
            "graine": gc.GRAINE,
            "intervalle": "centiles 2,5 et 97,5",
        },
        "sha256_modele": sha256(args.a / FICHIER_MODELE),
        "sha256_dev": {"consensus": sha256(args.consensus), "phrases": sha256(args.phrases)},
        "ordre_confusion": gc.CLASSES,
        **comparer(vrais, a, avec_regles),
    }
    # 2. Écrire (mode « x » : jamais par-dessus un résultat), puis seulement afficher.
    args.resultats.mkdir(parents=True, exist_ok=True)
    fichier = args.resultats / f"gate_garde_{maintenant:%Y-%m-%d}.json"
    with fichier.open("x", encoding="utf-8") as f:
        f.write(json.dumps(resultat, ensure_ascii=False, indent=2) + "\n")
    print(afficher(resultat))
    print(f"\nRésultat écrit dans {fichier}")
    return resultat


if __name__ == "__main__":
    main()
