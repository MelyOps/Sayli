"""DailyDialog traduit en français, avec nos étiquettes, pour entraîner le challenger.

Étapes :
1. Télécharger les 3 archives de roskoN/dailydialog (Hugging Face), à une version figée.
   Le jeu est fourni avec un script de chargement que `datasets` n'exécute plus :
   on lit donc nous-mêmes les archives, au même format que ce script.
2. Convertir les actes de dialogue vers nos étiquettes (voir `etiquette`) et ne garder
   que les répliques d'une seule phrase.
3. Tirer un sous-ensemble équilibré : au plus n/3 phrases par étiquette, graine fixe.
4. Traduire en français avec l'API DeepL, par lots. La clé est lue dans la variable
   d'environnement DEEPL_API_KEY, jamais dans un fichier.
5. Garder chaque traduction dans un cache : une phrase déjà traduite n'est jamais renvoyée.

Tout reste dans data/dailydialog/ (ignoré par Git). Le script n'affiche que des nombres.
"""

import argparse
import csv
import io
import json
import os
import random
import re
import tempfile
import zipfile
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from pathlib import Path

DEPOT = "roskoN/dailydialog"
REVISION = "5214b2a66405abf87fd229e5c1007985501ffe3e"  # version du 6 août 2021
PARTIES = ("train", "validation", "test")
ACTES = {1: "inform", 2: "question", 3: "directive", 4: "commissive"}
COLONNES = ("id", "texte", "etiquette")
DOSSIER = Path("data/dailydialog")
TAILLE_LOT = 50

# Un traducteur reçoit une liste de phrases anglaises et rend leurs traductions, dans l'ordre.
Traducteur = Callable[[list[str]], list[str]]

RE_ESPACE_PONCTUATION = re.compile(r"\s+([,.?!;:])")
RE_APOSTROPHE = re.compile(r"\s+'\s+")
RE_FIN_DE_PHRASE = re.compile(r"(?<=[.!?])\s+(?=\S)")


def nettoyer(texte: str) -> str:
    """Recolle la ponctuation de DailyDialog : « I ’ m here . » devient « I'm here. »."""
    texte = texte.replace("’", "'")
    texte = RE_APOSTROPHE.sub("'", texte)
    texte = RE_ESPACE_PONCTUATION.sub(r"\1", texte)
    return " ".join(texte.split())


def une_phrase(texte: str) -> bool:
    """Vrai si la réplique ne contient qu'une phrase (aucune fin de phrase au milieu)."""
    return bool(texte) and len(RE_FIN_DE_PHRASE.split(texte)) == 1


def etiquette(acte: int, texte: str) -> str | None:
    """Acte de DailyDialog -> étiquette Sayli, ou None si la réplique est écartée."""
    nom = ACTES.get(acte)
    if nom == "inform":
        return "info"
    if nom == "question":
        return "question"
    if nom == "directive":
        return "question" if texte.endswith("?") else "consigne"
    return None  # commissive (une promesse) ou acte inconnu


def lire_zip(chemin: Path, partie: str) -> list[dict]:
    """Lit une archive de roskoN/dailydialog : un dialogue par ligne, répliques et actes."""
    with zipfile.ZipFile(chemin) as archive:
        noms = archive.namelist()
        nom_actes = next(n for n in noms if "act" in n.lower())
        nom_dialogues = next(
            n
            for n in noms
            if "dialogues" in n.lower() and "act" not in n.lower() and "emotion" not in n.lower()
        )
        lignes_actes = io.TextIOWrapper(archive.open(nom_actes), encoding="utf-8").readlines()
        lignes_dialogues = io.TextIOWrapper(
            archive.open(nom_dialogues), encoding="utf-8"
        ).readlines()
    if len(lignes_actes) != len(lignes_dialogues):
        raise ValueError(f"{chemin.name} : pas autant de lignes d'actes que de dialogues")
    dialogues = []
    for i, (actes, repliques) in enumerate(zip(lignes_actes, lignes_dialogues, strict=True)):
        actes_int = [int(a) for a in actes.split()]
        textes = [r.strip() for r in repliques.strip().split("__eou__") if r.strip()]
        if len(actes_int) != len(textes):
            raise ValueError(f"{chemin.name}, dialogue {i} : répliques et actes décalés")
        dialogues.append({"id": f"{partie}_{i}", "acts": actes_int, "utterances": textes})
    return dialogues


def charger(dossier: Path = DOSSIER) -> list[dict]:
    """Télécharge les 3 archives (version figée) dans dossier/brut, puis les lit."""
    from huggingface_hub import hf_hub_download

    dialogues = []
    for partie in PARTIES:
        chemin = hf_hub_download(
            DEPOT,
            f"{partie}.zip",
            repo_type="dataset",
            revision=REVISION,
            local_dir=dossier / "brut",
        )
        dialogues += lire_zip(Path(chemin), partie)
    return dialogues


def repliques(dialogues: Iterable[dict]) -> list[dict[str, str]]:
    """Les répliques d'une seule phrase, avec leur étiquette Sayli (id, texte, etiquette)."""
    gardees = []
    for dialogue in dialogues:
        for i, (texte, acte) in enumerate(
            zip(dialogue["utterances"], dialogue["acts"], strict=True)
        ):
            texte = nettoyer(texte)
            if not une_phrase(texte):
                continue
            etiq = etiquette(acte, texte)
            if etiq is not None:
                gardees.append({"id": f"{dialogue['id']}_{i}", "texte": texte, "etiquette": etiq})
    return gardees


def dedoublonner(lignes: list[dict[str, str]]) -> list[dict[str, str]]:
    """Une seule fois chaque texte ; un texte vu avec deux étiquettes différentes est écarté."""
    etiquettes: dict[str, set[str]] = defaultdict(set)
    for ligne in lignes:
        etiquettes[ligne["texte"].lower()].add(ligne["etiquette"])
    vus: set[str] = set()
    uniques = []
    for ligne in lignes:
        cle = ligne["texte"].lower()
        if len(etiquettes[cle]) == 1 and cle not in vus:
            vus.add(cle)
            uniques.append(ligne)
    return uniques


def equilibrer(lignes: list[dict[str, str]], n: int, graine: int) -> list[dict[str, str]]:
    """Au plus n // 3 phrases par étiquette, tirées au hasard avec une graine fixe."""
    quota = n // 3
    hasard = random.Random(graine)  # noqa: S311 (tirage reproductible, pas de la crypto)
    groupes: dict[str, list[dict[str, str]]] = defaultdict(list)
    for ligne in sorted(lignes, key=lambda x: x["id"]):
        groupes[ligne["etiquette"]].append(ligne)
    choisies = []
    for etiq in sorted(groupes):
        groupe = groupes[etiq]
        choisies += groupe if len(groupe) <= quota else hasard.sample(groupe, quota)
    return sorted(choisies, key=lambda x: x["id"])


def lire_cache(chemin: Path) -> dict[str, str]:
    if chemin.exists():
        return json.loads(chemin.read_text(encoding="utf-8"))
    return {}


def ecrire_cache(cache: dict[str, str], chemin: Path) -> None:
    """Écriture atomique : un arrêt au milieu ne laisse jamais un cache à moitié écrit."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=chemin.parent, suffix=".tmp", delete=False
    ) as f:
        json.dump(cache, f, ensure_ascii=False, indent=0, sort_keys=True)
    os.replace(f.name, chemin)


def traduire(
    textes: list[str],
    traducteur: Traducteur,
    cache: dict[str, str],
    chemin_cache: Path | None = None,
    taille_lot: int = TAILLE_LOT,
) -> tuple[list[str], int, int]:
    """Traduit ce qui n'est pas dans le cache, par lots, et sauve le cache après chaque lot.

    Retourne (traductions dans l'ordre de `textes`, phrases envoyées, caractères envoyés).
    """
    a_envoyer = [t for t in dict.fromkeys(textes) if t not in cache]
    caracteres = 0
    for debut in range(0, len(a_envoyer), taille_lot):
        lot = a_envoyer[debut : debut + taille_lot]
        traductions = traducteur(lot)
        if len(traductions) != len(lot):
            raise RuntimeError("Le traducteur n'a pas rendu autant de phrases qu'envoyé")
        cache.update(zip(lot, traductions, strict=True))
        caracteres += sum(len(t) for t in lot)
        if chemin_cache is not None:
            ecrire_cache(cache, chemin_cache)
    return [cache[t] for t in textes], len(a_envoyer), caracteres


def compter_questions(textes: Iterable[str]) -> int:
    """Nombre de phrases qui finissent par « ? »."""
    return sum(t.rstrip().endswith("?") for t in textes)


def ecrire_csv(lignes: list[dict[str, str]], sortie: Path) -> None:
    sortie.parent.mkdir(parents=True, exist_ok=True)
    with sortie.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES)
        ecrivain.writeheader()
        ecrivain.writerows(lignes)


def executer(
    dialogues: Iterable[dict],
    traducteur: Traducteur,
    dossier: Path = DOSSIER,
    n: int = 2000,
    graine: int = 2026,
    taille_lot: int = TAILLE_LOT,
) -> dict:
    """Toute la chaîne, sans réseau ici : le traducteur est passé en paramètre."""
    candidates = dedoublonner(repliques(dialogues))
    choisies = equilibrer(candidates, n, graine)
    anglais = [c["texte"] for c in choisies]
    cache = lire_cache(dossier / "cache.json")
    francais, envoyees, caracteres = traduire(
        anglais, traducteur, cache, dossier / "cache.json", taille_lot
    )
    sortie = [
        {"id": c["id"], "texte": fr, "etiquette": c["etiquette"]}
        for c, fr in zip(choisies, francais, strict=True)
    ]
    ecrire_csv(sortie, dossier / "dailydialog_fr.csv")
    return {
        "candidates": len(candidates),
        "par_etiquette": dict(sorted(Counter(c["etiquette"] for c in choisies).items())),
        "phrases_envoyees": envoyees,
        "depuis_cache": len(set(anglais)) - envoyees,
        "caracteres_envoyes": caracteres,
        "questions_avant": compter_questions(anglais),
        "questions_apres": compter_questions(francais),
    }


def cle_deepl() -> str:
    """La clé DeepL, lue dans l'environnement. Arrêt avec un message clair si elle manque."""
    cle = os.environ.get("DEEPL_API_KEY", "").strip()
    if not cle:
        raise SystemExit(
            "Variable DEEPL_API_KEY absente : rien n'a été envoyé.\n"
            "Dans le terminal : read -rs DEEPL_API_KEY && export DEEPL_API_KEY, relance, "
            "puis unset DEEPL_API_KEY."
        )
    return cle


def traducteur_deepl(cle: str) -> Traducteur:
    """Traducteur réel : API DeepL, de l'anglais vers le français."""
    try:
        import deepl
    except ImportError:
        raise SystemExit(
            "Module deepl absent : rien n'a été envoyé.\n"
            "Installe les dépendances de développement : pip install -r requirements-dev.txt"
        ) from None

    client = deepl.DeepLClient(cle)  # une clé gratuite (« :fx ») vise le serveur gratuit

    def traduire_lot(lot: list[str]) -> list[str]:
        resultats = client.translate_text(lot, source_lang="EN", target_lang="FR")
        return [r.text for r in resultats]

    return traduire_lot


def main() -> None:
    parser = argparse.ArgumentParser(description="DailyDialog -> CSV français étiqueté")
    parser.add_argument("--n", type=int, default=2000, help="taille visée du sous-ensemble")
    parser.add_argument("--graine", type=int, default=2026)
    parser.add_argument("--dossier", type=Path, default=DOSSIER)
    parser.add_argument("--taille-lot", type=int, default=TAILLE_LOT)
    args = parser.parse_args()

    traducteur = traducteur_deepl(cle_deepl())  # avant tout téléchargement
    stats = executer(
        charger(args.dossier), traducteur, args.dossier, args.n, args.graine, args.taille_lot
    )

    print(f"{stats['candidates']} répliques d'une seule phrase utilisables")
    for etiq, nombre in stats["par_etiquette"].items():
        print(f"{etiq} : {nombre}")
    print(f"{stats['phrases_envoyees']} phrases envoyées à DeepL, {stats['depuis_cache']} du cache")
    print(f"{stats['caracteres_envoyes']} caractères envoyés")
    print(
        f"« ? » en fin de phrase : {stats['questions_avant']} avant, "
        f"{stats['questions_apres']} après"
    )
    print(f"Écrit dans {args.dossier / 'dailydialog_fr.csv'}")


if __name__ == "__main__":
    main()
