"""Entraîner le classifieur de Sayli : TF-IDF + régression logistique, suivi dans MLflow.

Deux jeux d'entraînement :
- champion   = MIAM (partie LORIA) + les consignes relues ;
- challenger = les mêmes + DailyDialog traduit (data/dailydialog/dailydialog_fr.csv).

Découpage entraînement / validation stratifié (graine 2026). MLflow en local :
suivi dans sqlite:///mlflow.db, artefacts dans mlruns/ (les deux ignorés par Git).
Le modèle est enregistré sous le nom sayli-classifieur ; le premier reçoit l'alias champion.
Il est aussi exporté avec son empreinte SHA-256 (modele/export.py) pour la gate.

Option --test-oral : métriques sur le jeu de DEV (consensus.csv joint à a_annoter.csv),
avec les fonctions de la gate. Le jeu scellé n'est jamais ouvert par ce script.
Le script n'affiche que des nombres, jamais le texte des phrases.
"""

import argparse
import csv
import os
from collections import Counter, defaultdict
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline

from sayli.evaluation.gate import PHRASES, lire_dev, metriques
from sayli.evaluation.kappa import ETIQUETTES
from sayli.modele.export import exporter
from sayli.texte import normaliser

GRAINE = 2026
PART_VALIDATION = 0.2
NOM_MODELE = "sayli-classifieur"
ALIAS = "champion"
EXPERIENCE = "sayli"
SUIVI = "sqlite:///mlflow.db"
ARTEFACTS = Path("mlruns")
SCELLE = Path("data/scelle")

MIAM = Path("data/miam")
CONSIGNES = Path("data/consignes/consignes.csv")
DAILYDIALOG = Path("data/dailydialog/dailydialog_fr.csv")
EXPORTS = Path("models")

# Actes de MIAM (partie LORIA) -> étiquettes Sayli. Un acte absent de ce dictionnaire
# est écarté : les actes propres au jeu de LORIA (find_mold, inform_job...) peuvent être
# des questions comme des informations, on ne devine pas.
ACTES_MIAM = {
    "ask": "question",
    "inform": "info",
    "ack": "hors_categorie",
    "yes": "hors_categorie",
    "no": "hors_categorie",
    "greet": "hors_categorie",
    "quit": "hors_categorie",
    "kindAtt": "hors_categorie",
}

Exemple = tuple[str, str]  # (texte, étiquette)


def creer_pipeline(graine: int = GRAINE) -> Pipeline:
    """TF-IDF sur les mots (1-2) et sur les caractères (2-5), puis régression logistique."""
    return Pipeline(
        [
            (
                "tfidf",
                FeatureUnion(
                    [
                        ("mots", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
                        (
                            "caracteres",
                            TfidfVectorizer(
                                analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True
                            ),
                        ),
                    ]
                ),
            ),
            (
                "logreg",
                LogisticRegression(class_weight="balanced", max_iter=2000, random_state=graine),
            ),
        ]
    )


def _lire_csv(chemin: Path) -> list[dict[str, str]]:
    with chemin.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def lire_miam(dossier: Path) -> list[Exemple]:
    """Les CSV de MIAM loria (colonnes Utterance, Dialogue_Act), avec nos étiquettes."""
    fichiers = sorted(dossier.glob("*.csv"))
    if not fichiers:
        raise FileNotFoundError(f"{dossier} : aucun fichier CSV de MIAM")
    exemples = []
    for fichier in fichiers:
        for ligne in _lire_csv(fichier):
            texte = normaliser(ligne.get("Utterance") or "")
            etiquette = ACTES_MIAM.get((ligne.get("Dialogue_Act") or "").strip())
            if texte and etiquette:
                exemples.append((texte, etiquette))
    return exemples


def lire_etiquetes(chemin: Path, par_defaut: str | None = None) -> list[Exemple]:
    """CSV avec une colonne texte, et une colonne etiquette (sinon `par_defaut`)."""
    exemples = []
    for ligne in _lire_csv(chemin):
        texte = normaliser(ligne.get("texte") or "")
        etiquette = (ligne.get("etiquette") or par_defaut or "").strip()
        if etiquette not in ETIQUETTES:
            raise ValueError(f"{chemin.name} : étiquette inconnue ou absente")
        if texte:
            exemples.append((texte, etiquette))
    return exemples


def dedoublonner(exemples: list[Exemple]) -> list[Exemple]:
    """Une seule fois chaque texte ; un texte vu avec deux étiquettes différentes est écarté.

    Sans cela, une même phrase pourrait se trouver à la fois en entraînement et en validation.
    """
    etiquettes: dict[str, set[str]] = defaultdict(set)
    for texte, etiquette in exemples:
        etiquettes[texte.lower()].add(etiquette)
    vus: set[str] = set()
    uniques = []
    for texte, etiquette in exemples:
        cle = texte.lower()
        if len(etiquettes[cle]) == 1 and cle not in vus:
            vus.add(cle)
            uniques.append((texte, etiquette))
    return uniques


def verifier_pas_scelle(*chemins: Path, scelle: Path = SCELLE) -> None:
    """Refuse tout fichier du jeu scellé : il ne s'ouvre qu'une fois, avec la gate (--final)."""
    racine = scelle.resolve()
    for chemin in chemins:
        if chemin is not None and chemin.resolve().is_relative_to(racine):
            raise SystemExit(f"{chemin} est dans {scelle}/ : le jeu scellé n'est jamais lu ici.")


def assembler(
    jeu: str, miam: Path, consignes: Path, dailydialog: Path
) -> tuple[list[Exemple], dict[str, int]]:
    """Exemples du jeu demandé, dédoublonnés, et le nombre de phrases par source."""
    sources = {
        "miam": lire_miam(miam),
        "consignes": lire_etiquetes(consignes, par_defaut="consigne"),
    }
    if jeu == "challenger":
        sources["dailydialog"] = lire_etiquetes(dailydialog)
    exemples = dedoublonner([e for liste in sources.values() for e in liste])
    return exemples, {nom: len(liste) for nom, liste in sources.items()}


def entrainer(exemples: list[Exemple], graine: int = GRAINE) -> dict:
    """Découpage stratifié, entraînement, métriques sur la validation."""
    textes = [t for t, _ in exemples]
    etiquettes = [e for _, e in exemples]
    x_train, x_val, y_train, y_val = train_test_split(
        textes, etiquettes, test_size=PART_VALIDATION, stratify=etiquettes, random_state=graine
    )
    modele = creer_pipeline(graine).fit(x_train, y_train)
    predits = list(modele.predict(x_val))
    classes = [e for e in ETIQUETTES if e in set(etiquettes)]
    return {
        "modele": modele,
        "n_train": len(x_train),
        "n_validation": len(x_val),
        "validation": metriques(y_val, predits),
        "classes": classes,
        "confusion": confusion_matrix(y_val, predits, labels=classes).tolist(),
    }


def suivre(resultat: dict, jeu: str, params: dict, suivi: str, artefacts: Path) -> dict:
    """Enregistre la run dans MLflow et le modèle sous sayli-classifieur (alias champion au 1er)."""
    os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")  # rien ne sort du poste
    import mlflow
    from mlflow import MlflowClient

    mlflow.set_tracking_uri(suivi)
    if mlflow.get_experiment_by_name(EXPERIENCE) is None:
        mlflow.create_experiment(EXPERIENCE, artifact_location=artefacts.resolve().as_uri())
    mlflow.set_experiment(EXPERIENCE)

    with mlflow.start_run(run_name=jeu) as run:
        mlflow.log_params(params)
        mlflow.log_metrics(
            {
                "n_train": resultat["n_train"],
                "n_validation": resultat["n_validation"],
                **resultat["validation"],
                **{f"test_oral_{k}": v for k, v in resultat.get("test_oral", {}).items()},
            }
        )
        mlflow.log_dict(
            {"classes": resultat["classes"], "matrice": resultat["confusion"]},
            "matrice_confusion.json",
        )
        info = mlflow.sklearn.log_model(
            resultat["modele"], name="modele", registered_model_name=NOM_MODELE
        )

    client = MlflowClient(tracking_uri=suivi)
    version = str(info.registered_model_version)
    if ALIAS not in client.get_registered_model(NOM_MODELE).aliases:
        client.set_registered_model_alias(NOM_MODELE, ALIAS, version)
    return {"run_id": run.info.run_id, "version": version}


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(
        description="Entraînement TF-IDF + LogReg (chiffres seulement)"
    )
    parser.add_argument("--jeu", choices=("champion", "challenger"), required=True)
    parser.add_argument("--miam", type=Path, default=MIAM, help="dossier des CSV de MIAM loria")
    parser.add_argument(
        "--consignes", type=Path, default=CONSIGNES, help="CSV avec une colonne texte"
    )
    parser.add_argument("--dailydialog", type=Path, default=DAILYDIALOG)
    parser.add_argument("--test-oral", type=Path, help="consensus.csv (id,etiquette) : jeu de DEV")
    parser.add_argument(
        "--phrases", type=Path, default=PHRASES, help="a_annoter.csv (id,source,texte)"
    )
    parser.add_argument("--graine", type=int, default=GRAINE)
    parser.add_argument("--suivi", default=SUIVI)
    parser.add_argument("--artefacts", type=Path, default=ARTEFACTS)
    parser.add_argument("--export", type=Path, default=EXPORTS)
    args = parser.parse_args(argv)

    verifier_pas_scelle(args.miam, args.consignes, args.dailydialog, args.test_oral, args.phrases)

    exemples, par_source = assembler(args.jeu, args.miam, args.consignes, args.dailydialog)
    resultat = entrainer(exemples, args.graine)
    if args.test_oral is not None:
        textes, attendus = lire_dev(args.test_oral, args.phrases)
        resultat["test_oral"] = {
            "n": len(attendus),
            **metriques(attendus, list(resultat["modele"].predict(textes))),
        }

    params = {
        "jeu": args.jeu,
        "graine": args.graine,
        "part_validation": PART_VALIDATION,
        "tfidf_mots": "1-2",
        "tfidf_caracteres": "char_wb 2-5",
        "sublinear_tf": True,
        "logreg_class_weight": "balanced",
        "logreg_max_iter": 2000,
        **{f"n_{nom}": n for nom, n in par_source.items()},
        "n_apres_dedoublonnage": len(exemples),
    }
    suivi = suivre(resultat, args.jeu, params, args.suivi, args.artefacts)
    empreinte = exporter(resultat["modele"], args.export / args.jeu)

    for nom, n in par_source.items():
        print(f"{nom} : {n} phrases")
    compte = Counter(e for _, e in exemples)
    print("Par étiquette : " + ", ".join(f"{e} {compte[e]}" for e in resultat["classes"]))
    print(f"{resultat['n_train']} en entraînement, {resultat['n_validation']} en validation")
    v = resultat["validation"]
    print(
        f"Validation : macro-F1 {v['macro_f1']:.3f} · rappel des questions "
        f"{v['rappel_question']:.3f} · exactitude {v['exactitude']:.3f}"
    )
    print(f"Matrice de confusion (lignes = vrai, colonnes = prédit, {resultat['classes']}) :")
    for ligne in resultat["confusion"]:
        print("  " + " ".join(f"{n:5d}" for n in ligne))
    if "test_oral" in resultat:
        t = resultat["test_oral"]
        print(
            f"Oral réel (n = {t['n']}) : macro-F1 {t['macro_f1']:.3f} · rappel des questions "
            f"{t['rappel_question']:.3f} · exactitude {t['exactitude']:.3f}"
        )
    print(f"MLflow : run {suivi['run_id'][:8]}, {NOM_MODELE} version {suivi['version']}")
    print(f"Export : {args.export / args.jeu} (SHA-256 {empreinte[:12]})")
    return {**resultat, **suivi, "sha256": empreinte}


if __name__ == "__main__":
    main()
