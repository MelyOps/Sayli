"""Orchestrer l'entraînement avec Prefect : vérifier, entraîner, passer la gate, exporter.

Se lance en local, sans serveur Prefect à démarrer : python -m sayli.pipeline

Le flow « entrainement » n'a pas de logique à lui : il appelle les scripts existants
(modele/entrainer.py, evaluation/gate_candidats.py) dans le bon ordre. Une étape qui
échoue arrête les suivantes : sans gate réussie, rien n'est exporté.

- Un chemin qui désigne un jeu scellé arrête le flow avant la première tâche.
- La gate ne se lance qu'une fois : si un résultat existe déjà, le flow s'arrête avant
  l'entraînement, pour ne pas remplacer les modèles déjà jugés.
- Un rejeu (--resultats changé) doit aussi changer --modeles et --gagnant.
- Les logs ne contiennent que des nombres, jamais une phrase, même en cas d'erreur.
"""

import argparse
import csv
import functools
import os
import shutil
import traceback
from dataclasses import dataclass, fields
from pathlib import Path

# Avant l'import de Prefect, qui lit ces variables tout de suite : rien ne sort du poste.
os.environ.setdefault("DO_NOT_TRACK", "1")
os.environ.setdefault("PREFECT_SERVER_ANALYTICS_ENABLED", "false")

from prefect import flow, get_run_logger, task
from prefect.cache_policies import NO_CACHE
from prefect.settings import (
    PREFECT_API_URL,
    PREFECT_SERVER_ALLOW_EPHEMERAL_MODE,
    temporary_settings,
)

from sayli.evaluation import gate_candidats
from sayli.evaluation.gate import RESUMES
from sayli.modele import entrainer
from sayli.modele.export import FICHIER_EMPREINTE, FICHIER_MODELE, EmpreinteInvalide, sha256

# Nom du candidat dans la gate -> jeu d'entraînement (et dossier du modèle).
CANDIDATS = {"A": "challenger", "B": "challenger_b"}


@dataclass(frozen=True)
class Chemins:
    """Tout ce que le flow lit et écrit. Chaque champ est aussi une option de la commande."""

    miam: Path = entrainer.MIAM
    consignes: Path = entrainer.CONSIGNES
    dailydialog: Path = entrainer.DAILYDIALOG
    consensus: Path = gate_candidats.CONSENSUS
    phrases: Path = gate_candidats.PHRASES
    champion: Path = gate_candidats.R1
    modeles: Path = entrainer.EXPORTS
    resultats: Path = RESUMES
    gagnant: Path = entrainer.EXPORTS / "gagnant"
    artefacts: Path = entrainer.ARTEFACTS
    suivi: str = entrainer.SUIVI


class ErreurPipeline(RuntimeError):
    """Une étape a échoué. Le message ne contient jamais de texte venu des données."""


def sans_texte(fonction):
    """Remplace toute erreur par une ErreurPipeline sans contenu de fichier.

    Prefect écrit les erreurs dans ses logs, et certaines contiennent un bout du fichier lu
    (UnicodeDecodeError, par exemple). Hors des erreurs connues, on ne garde que le type
    et la ligne de code.
    """

    @functools.wraps(fonction)
    def enveloppe(*args, **kwargs):
        try:
            return fonction(*args, **kwargs)
        except (ErreurPipeline, EmpreinteInvalide, FileNotFoundError) as e:
            raise ErreurPipeline(str(e)) from None
        except SystemExit as e:  # refus des scripts ; un code seul vient d'argparse
            message = e.code if isinstance(e.code, str) else "refus du script, voir au-dessus"
            raise ErreurPipeline(message) from None
        except Exception as e:
            lieu = traceback.extract_tb(e.__traceback__)[-1]
            raise ErreurPipeline(
                f"{fonction.__name__} : {type(e).__name__} "
                f"({Path(lieu.filename).name}:{lieu.lineno})"
            ) from None

    return enveloppe


@sans_texte
def refuser_jeux_scelles(chemins: Chemins) -> None:
    """Vérifie tous les chemins, et la vraie cible des liens posés dans le dossier MIAM."""
    tous = [v for v in vars(chemins).values() if isinstance(v, Path)]
    tous += chemins.miam.glob("*.csv")
    gate_candidats.refuser_scelle(*tous)
    entrainer.verifier_pas_scelle(*tous)


@sans_texte
def refuser_rejeu_incomplet(chemins: Chemins) -> None:
    """Avec un autre dossier de résultats, les modèles doivent aussi aller ailleurs.

    Sans résultat dans ce dossier, la règle « une seule gate » ne protège plus les modèles.
    """

    def par_defaut(nom: str) -> bool:
        return getattr(chemins, nom).resolve() == getattr(Chemins, nom).resolve()

    if par_defaut("resultats"):
        return
    risques = {"modeles": "le modèle jugé", "gagnant": "le modèle gagnant"}
    oublis = [nom for nom in risques if par_defaut(nom)]
    if oublis:
        options = " et ".join(f"--{nom}" for nom in oublis)
        raise ErreurPipeline(
            f"--resultats a changé, il faut aussi changer {options} : "
            f"sinon on écraserait {' et '.join(risques[n] for n in oublis)}."
        )


def compter_lignes(chemin: Path) -> int:
    with chemin.open(encoding="utf-8", newline="") as f:
        return sum(1 for _ in csv.DictReader(f))


@task(name="verifier_donnees", cache_policy=NO_CACHE)
@sans_texte
def verifier_donnees(chemins: Chemins) -> dict[str, int]:
    """Chaque fichier est présent et non vide. Renvoie le nombre de lignes par source."""
    if any(chemins.resultats.glob("gate_*.json")):
        raise ErreurPipeline(
            f"{chemins.resultats} contient déjà un résultat : la gate ne se lance qu'une fois."
        )
    if not (chemins.champion / FICHIER_MODELE).is_file():
        raise ErreurPipeline(f"{chemins.champion} : modèle du champion absent")
    sources = {
        "miam": sorted(chemins.miam.glob("*.csv")),
        "consignes": [chemins.consignes],
        "dailydialog": [chemins.dailydialog],
        "consensus": [chemins.consensus],
        "phrases": [chemins.phrases],
    }
    lignes = {nom: sum(map(compter_lignes, fichiers)) for nom, fichiers in sources.items()}
    for nom, n in lignes.items():
        get_run_logger().info("%s : %d lignes", nom, n)
    vides = [nom for nom, n in lignes.items() if n == 0]
    if vides:
        raise ErreurPipeline(f"aucune ligne dans : {', '.join(vides)}")
    return lignes


@task(name="entrainer_candidat", task_run_name="entrainer_{jeu}", cache_policy=NO_CACHE)
@sans_texte
def entrainer_candidat(jeu: str, chemins: Chemins) -> None:
    r = entrainer.main(
        [
            "--jeu", jeu,
            "--miam", str(chemins.miam),
            "--consignes", str(chemins.consignes),
            "--dailydialog", str(chemins.dailydialog),
            "--suivi", chemins.suivi,
            "--artefacts", str(chemins.artefacts),
            "--export", str(chemins.modeles),
        ]
    )  # fmt: skip
    get_run_logger().info(
        "%s : %d en entraînement, %d en validation, macro-F1 %.3f",
        jeu, r["n_train"], r["n_validation"], r["validation"]["macro_f1"],
    )  # fmt: skip


@task(name="lancer_gate", cache_policy=NO_CACHE)
@sans_texte
def lancer_gate(chemins: Chemins) -> tuple[str, str]:
    """Renvoie le candidat retenu et l'empreinte du modèle jugé. Échoue si aucun ne passe."""
    r = gate_candidats.main(
        [
            "--consensus", str(chemins.consensus),
            "--phrases", str(chemins.phrases),
            "--r1", str(chemins.champion),
            "--a", str(chemins.modeles / CANDIDATS["A"]),
            "--b", str(chemins.modeles / CANDIDATS["B"]),
            "--resultats", str(chemins.resultats),
        ]
    )  # fmt: skip
    for nom, s in r["scores"].items():
        get_run_logger().info(
            "%s : macro-F1 %.3f, rappel des questions %.3f",
            nom, s["macro_f1"], s["rappel_question"],
        )  # fmt: skip
    if r["retenu"] not in CANDIDATS:
        raise ErreurPipeline("aucun candidat ne passe la gate : rien à exporter")
    return r["retenu"], r["sha256_modeles"][r["retenu"]]


@task(name="exporter_gagnant", cache_policy=NO_CACHE)
@sans_texte
def exporter_gagnant(retenu: str, empreinte: str, chemins: Chemins) -> str:
    """Copie le modèle jugé par la gate, octet pour octet, et vérifie son empreinte.

    On copie au lieu de réexporter : l'empreinte reste celle du résultat de la gate.
    """
    source = chemins.modeles / CANDIDATS[retenu]
    if sha256(source / FICHIER_MODELE) != empreinte:
        raise ErreurPipeline("le modèle a changé depuis la gate : export refusé")
    chemins.gagnant.mkdir(parents=True, exist_ok=True)
    for fichier in (FICHIER_MODELE, FICHIER_EMPREINTE):
        shutil.copyfile(source / fichier, chemins.gagnant / fichier)
    get_run_logger().info("Candidat %s exporté, SHA-256 %s", retenu, empreinte[:12])
    return empreinte


@flow(name="entrainement")
def entrainement(chemins: Chemins) -> dict[str, str]:
    """Les étapes, l'une après l'autre. Une erreur arrête tout ce qui suit."""
    refuser_jeux_scelles(chemins)
    refuser_rejeu_incomplet(chemins)
    verifier_donnees(chemins)
    for jeu in CANDIDATS.values():
        entrainer_candidat(jeu, chemins)
    retenu, empreinte = lancer_gate(chemins)
    exporter_gagnant(retenu, empreinte, chemins)
    return {"retenu": retenu, "sha256": empreinte}


def main(argv: list[str] | None = None) -> dict[str, str]:
    parser = argparse.ArgumentParser(description="Pipeline d'entraînement (chiffres seulement)")
    for champ in fields(Chemins):
        parser.add_argument(f"--{champ.name}", type=champ.type, default=champ.default)
    chemins = Chemins(**vars(parser.parse_args(argv)))
    # En local, même si le poste est réglé pour un serveur Prefect ou Prefect Cloud.
    with temporary_settings(
        updates={PREFECT_SERVER_ALLOW_EPHEMERAL_MODE: True}, restore_defaults={PREFECT_API_URL}
    ):
        try:
            return entrainement(chemins)
        except ErreurPipeline as e:
            raise SystemExit(f"Pipeline arrêté : {e}") from None


if __name__ == "__main__":
    main()
