"""Mesurer toute la chaîne, de l'audio à l'étiquette (T53).

Pour chaque phrase, on classe deux textes avec le même modèle hybride (--modele) :
- le texte écrit par une personne (la transcription humaine) ;
- le texte que Whisper rend pour le même audio, avec les réglages de production (api/voix.py).
L'écart entre les deux dit ce que la transcription coûte au classement.

Deux modes :
- DEV (--audios) : les phrases MPF du DEV (consensus_dev.csv, joint par id à
  data/interim/mpf.csv pour le fichier, le début et la fin). L'extrait est découpé en
  mémoire, avec une marge fixe de MARGE secondes de chaque côté. Les phrases sans audio
  (DinG, fichier absent, phrase qui finit après la fin du fichier) sont comptées, pas
  mesurées.
- --dossier : nos audios inventés, avec reference.tsv comme dans voix/wer.py et un
  fichier facultatif etiquettes.tsv (numéro <tab> étiquette). Sans étiquettes, pas de
  macro-F1 : seulement la part de phrases qui reçoivent la même étiquette dans les deux cas.

Une phrase où Whisper ne rend rien reste dans le calcul : elle est comptée « rien entendu »
et compte comme une erreur. Le script n'affiche et n'écrit que des nombres : jamais une
phrase, un id ou un nom de fichier, même dans une erreur.

Cette mesure décrit le système. Elle ne sert pas à changer le modèle A, les règles ni les
seuils (DECISIONS.md, T53).
"""

import argparse
import csv
import json
import sys
import traceback
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from sayli.api.voix import FREQUENCE, AudioIllisible, Whisper
from sayli.evaluation.gate import RESUMES
from sayli.evaluation.gate_candidats import (
    CONSENSUS,
    PHRASES,
    ecart_apparie,
    f1_par_classe,
    refuser_scelle,
    verifier_dev,
)
from sayli.evaluation.kappa import ETIQUETTES
from sayli.modele.export import FICHIER_MODELE, charger, sha256
from sayli.modele.hybride import classer
from sayli.voix.wer import lire_references, mesurer, score_points_interrogation

# Fixée avant toute mesure, jamais réglée en regardant les résultats.
MARGE = 0.2  # secondes ajoutées avant et après chaque extrait, sans dépasser le fichier
MPF = Path("data/interim/mpf.csv")
EXTENSIONS_AUDIO = {".wav", ".mp3", ".ogg", ".m4a", ".flac", ".opus", ".webm"}
# Étiquette donnée quand Whisper ne rend rien. Elle n'est aucune des 4 classes, donc
# toujours fausse : un oubli de la vraie classe, sans fausse alarme dans une autre.
RIEN_ENTENDU = "rien_entendu"
LIMITE = (
    "Ces scores ne portent que sur les phrases qui ont un audio : ils ne se comparent pas "
    "à ceux de la gate, seulement entre eux."
)


class Refus(SystemExit):
    """Arrêt voulu du script. Le message ne contient que des nombres et des mots fixes."""


@dataclass
class Extrait:
    """Une phrase à mesurer. `cle` relie la phrase à son audio ; elle n'est jamais affichée."""

    cle: str
    texte: str
    etiquette: str | None = None
    debut: float | None = None  # None : on transcrit le fichier entier (mode --dossier)
    fin: float | None = None


# --- Briques ---


def bornes(debut: float, fin: float, total: int, marge: float = MARGE) -> tuple[int, int]:
    """Indices d'échantillons de [debut - marge ; fin + marge], sans sortir de [0 ; total]."""
    premier = min(total, max(0, round((debut - marge) * FREQUENCE)))
    dernier = min(total, max(0, round((fin + marge) * FREQUENCE)))
    return premier, max(premier, dernier)


def texte_whisper(whisper, echantillons) -> str:
    """Tous les segments réunis en un seul texte. Seul leur texte sert."""
    morceaux = (str(s.texte).strip() for s in whisper.transcrire(echantillons))
    return " ".join(m for m in morceaux if m)


def classer_whisper(textes: list[str], modele) -> list[str]:
    """classer(), sauf pour un texte vide : RIEN_ENTENDU, qui reste dans le calcul."""
    entendus = [t for t in textes if t.strip()]
    etiquettes = iter(classer(entendus, modele) if entendus else [])
    return [str(next(etiquettes)) if t.strip() else RIEN_ENTENDU for t in textes]


def scores(vrais: list[str], predits: list[str]) -> dict:
    """Macro-F1 sur les 4 classes et rappel des questions, comme evaluer() de la gate.

    Même calcul de F1 (f1_par_classe), mais RIEN_ENTENDU est accepté : evaluer() le
    refuserait, et le remplacer par une vraie étiquette ajouterait une fausse alarme.
    """
    v, p = np.array(vrais), np.array(predits)
    questions = v == "question"
    return {
        "macro_f1": float(f1_par_classe(v, p).mean()),
        "rappel_question": float((p[questions] == "question").mean()) if questions.any() else None,
    }


def accord(premiers: list[str], seconds: list[str]) -> float:
    """Part des phrases qui reçoivent la même étiquette dans les deux cas."""
    return sum(a == b for a, b in zip(premiers, seconds, strict=True)) / len(premiers)


# --- Lecture des entrées (les erreurs ne donnent que des nombres) ---


def _lire_csv(chemin: Path) -> list[dict[str, str]]:
    with chemin.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _verifier_etiquettes(etiquettes: list[str]) -> None:
    inconnues = sum(e not in ETIQUETTES for e in etiquettes)
    if inconnues:
        raise Refus(f"{inconnues} étiquettes inconnues dans les étiquettes de référence.")


def index_audios(dossier: Path) -> dict[str, Path]:
    """Nom sans extension -> fichier audio, dans tout le dossier (sous-dossiers compris)."""
    index: dict[str, Path] = {}
    for fichier in sorted(dossier.rglob("*")):
        if fichier.is_file() and fichier.suffix.lower() in EXTENSIONS_AUDIO:
            index.setdefault(fichier.stem, fichier)
    return index


def extraits_dev(
    consensus: Path, phrases: Path, mpf: Path, audios: Path
) -> tuple[dict[Path, list[Extrait]], dict[str, int]]:
    """Les phrases du DEV regroupées par fichier audio, et le compte des phrases sans audio."""
    try:
        verifier_dev(consensus, phrases)
    except SystemExit as erreur:  # son message nomme le fichier : on le remplace
        message = str(erreur.code).replace(consensus.name, "consensus")
        raise Refus(message.replace(phrases.name, "phrases")) from None
    textes = {ligne["id"].strip(): ligne["texte"] for ligne in _lire_csv(phrases)}
    etiquettes = [
        (ligne["id"].strip(), ligne["etiquette"].strip()) for ligne in _lire_csv(consensus)
    ]
    _verifier_etiquettes([e for _, e in etiquettes])
    lieux = {ligne["id"].strip(): ligne for ligne in _lire_csv(mpf)}
    fichiers = index_audios(audios)

    par_fichier: dict[Path, list[Extrait]] = defaultdict(list)
    sans_audio = {"hors_mpf": 0, "fichier_absent": 0}
    for cle, etiquette in etiquettes:
        lieu = lieux.get(cle)
        if lieu is None:  # DinG, ou phrase sans temps dans MPF
            sans_audio["hors_mpf"] += 1
            continue
        fichier = fichiers.get(lieu["fichier"].strip())
        if fichier is None:
            sans_audio["fichier_absent"] += 1
            continue
        par_fichier[fichier].append(
            Extrait(cle, textes[cle], etiquette, float(lieu["debut"]), float(lieu["fin"]))
        )
    return dict(par_fichier), sans_audio


def lire_etiquettes(chemin: Path) -> dict[str, str]:
    """etiquettes.tsv : numéro <tab> étiquette."""
    etiquettes = {}
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        if ligne.strip():
            numero, etiquette = ligne.split("\t", maxsplit=1)
            etiquettes[numero.strip()] = etiquette.strip()
    _verifier_etiquettes(list(etiquettes.values()))
    return etiquettes


def extraits_dossier(dossier: Path) -> tuple[dict[Path, list[Extrait]], dict[str, int], bool]:
    """Nos audios inventés : un fichier par phrase, transcrit en entier."""
    references = lire_references(dossier / "reference.tsv")
    etiquettes = None
    if (dossier / "etiquettes.tsv").exists():
        etiquettes = lire_etiquettes(dossier / "etiquettes.tsv")
        manquantes = sum(n not in etiquettes for n in references)
        if manquantes:
            raise Refus(f"{manquantes} phrases de reference.tsv sans étiquette.")
    par_fichier: dict[Path, list[Extrait]] = {}
    sans_audio = {"fichier_absent": 0}
    for numero, texte in sorted(references.items()):
        trouves = [f for f in sorted(dossier.glob(f"{numero}.*")) if f.suffix != ".tsv"]
        if not trouves:
            sans_audio["fichier_absent"] += 1
            continue
        etiquette = etiquettes[numero] if etiquettes else None
        par_fichier[trouves[0]] = [Extrait(numero, texte, etiquette)]
    return par_fichier, sans_audio, etiquettes is not None


# --- Mesure ---


def transcrire_tout(
    whisper, par_fichier: dict[Path, list[Extrait]]
) -> tuple[list[tuple[Extrait, str]], int]:
    """Chaque fichier est décodé une fois, en mémoire ; chaque extrait est transcrit à part.

    Renvoie les paires (extrait, texte de Whisper), le nombre de phrases dont l'audio est
    illisible et le nombre de phrases hors du fichier. Les illisibles sont comptées à part :
    un fichier absent est normal, un fichier qu'on n'arrive pas à lire est un problème à
    voir. Une phrase dont la fin (sans la marge) dépasse la durée du fichier n'est pas
    mesurable : son son n'existe pas, ce n'est pas une erreur de Whisper.
    """
    paires, illisibles, hors_du_fichier = [], 0, 0
    for fichier, extraits in par_fichier.items():
        try:
            echantillons = whisper.decoder(fichier.read_bytes())
        except AudioIllisible:
            illisibles += len(extraits)
            continue
        duree = len(echantillons) / FREQUENCE
        for extrait in extraits:
            if extrait.debut is None:
                morceau = echantillons
            elif extrait.fin > duree:  # seule la marge peut dépasser, pas la phrase
                hors_du_fichier += 1
                continue
            else:
                premier, dernier = bornes(extrait.debut, extrait.fin, len(echantillons))
                morceau = echantillons[premier:dernier]
            paires.append((extrait, texte_whisper(whisper, morceau) if len(morceau) else ""))
        del echantillons
    return paires, illisibles, hors_du_fichier


def calculer(paires: list[tuple[Extrait, str]], modele, avec_etiquettes: bool) -> dict:
    """Tous les nombres du résultat, à partir des paires (extrait, texte de Whisper)."""
    if not paires:
        raise Refus("Aucune phrase avec un audio : rien à mesurer.")
    humains = [e.texte for e, _ in paires]
    entendus = [t for _, t in paires]
    predits_humain = [str(e) for e in classer(humains, modele)]
    predits_whisper = classer_whisper(entendus, modele)
    resultat = {
        "phrases_mesurees": len(paires),
        "rien_entendu": sum(not t.strip() for t in entendus),
        "meme_etiquette": accord(predits_humain, predits_whisper),
        **mesurer(humains, entendus),
        "points_interrogation": score_points_interrogation(humains, entendus),
    }
    del resultat["audios"]  # même nombre que phrases_mesurees
    if avec_etiquettes:
        vrais = [str(e.etiquette) for e, _ in paires]
        resultat["texte_humain"] = scores(vrais, predits_humain)
        resultat["texte_whisper"] = scores(vrais, predits_whisper)
        resultat["ecart_whisper_moins_humain"] = ecart_apparie(
            vrais, predits_whisper, predits_humain
        )
    return resultat


def _fr(nombre: float | None, signe: bool = False) -> str:
    if nombre is None:
        return "—"
    return (f"{nombre:+.3f}" if signe else f"{nombre:.3f}").replace(".", ",")


def afficher(r: dict) -> str:
    sans_audio = sum(r["sans_audio"].values())
    detail = ", ".join(f"{k} {v}" for k, v in r["sans_audio"].items())
    q = r["points_interrogation"]
    lignes = [
        f"Bout en bout du {r['date'][:10]} · mode {r['mode']} · Whisper {r['whisper']}",
        f"Modèle : {r['sha256_modele'][:12]}…",
        f"Phrases mesurées : {r['phrases_mesurees']} · sans audio : {sans_audio} ({detail})"
        f" · audio illisible : {r['audio_illisible']} · rien entendu : {r['rien_entendu']}",
        f"Taux d'erreur de mots : {_fr(r['wer'])} (sens : {_fr(r['wer_sens'])})",
        f"« ? » gardés : {_fr(q['rappel'])} sur {q['questions_reference']} questions"
        f" (précision {_fr(q['precision'])})",
        f"Même étiquette avec les deux textes : {_fr(r['meme_etiquette'])}",
    ]
    if "texte_humain" in r:
        c = r["ecart_whisper_moins_humain"]
        for nom, cle in (("texte humain", "texte_humain"), ("texte Whisper", "texte_whisper")):
            s = r[cle]
            lignes.append(
                f"{nom} : macro-F1 {_fr(s['macro_f1'])} · "
                f"rappel des questions {_fr(s['rappel_question'])}"
            )
        lignes.append(
            f"Écart de macro-F1 (Whisper - humain) : {_fr(c['ecart'], True)}, "
            f"intervalle à 95 % [{_fr(c['ic95_bas'], True)} ; {_fr(c['ic95_haut'], True)}]"
        )
    else:
        lignes.append("Pas d'étiquettes : pas de macro-F1.")
    if r["audio_illisible"]:
        lignes.append(f"Attention : {r['audio_illisible']} phrases ont un audio illisible.")
    lignes += ["", LIMITE]
    return "\n".join(lignes)


def nom_resultat(args, maintenant: datetime) -> str:
    """DEV : bout_en_bout_<date>.json.

    --dossier : bout_en_bout_dossier_<date>_<empreinte>.json, avec les 12 premiers
    caractères du SHA-256 de reference.tsv. Deux personnes peuvent le lancer le même jour
    sur leurs audios sans conflit, et aucun nom de dossier n'apparaît.
    """
    if args.dossier is None:
        return f"bout_en_bout_{maintenant:%Y-%m-%d}.json"
    empreinte = sha256(args.dossier / "reference.tsv")[:12]
    return f"bout_en_bout_dossier_{maintenant:%Y-%m-%d}_{empreinte}.json"


def lancer(args, whisper=None) -> dict:
    chemins = [args.modele, args.resultats]
    if args.dossier is not None:
        chemins.append(args.dossier)
    else:
        chemins += [args.consensus, args.phrases, args.mpf, args.audios]
    refuser_scelle(*chemins)

    maintenant = datetime.now(UTC)
    fichier = args.resultats / nom_resultat(args, maintenant)
    if fichier.exists():
        raise Refus("Un résultat existe déjà pour ce jour : il n'est jamais écrasé.")

    modele = charger(args.modele)  # vérifie l'empreinte avant de charger
    if args.dossier is not None:
        par_fichier, sans_audio, avec_etiquettes = extraits_dossier(args.dossier)
        mode = "dossier"
    else:
        par_fichier, sans_audio = extraits_dev(args.consensus, args.phrases, args.mpf, args.audios)
        avec_etiquettes, mode = True, "dev"

    whisper = whisper or Whisper(args.whisper)
    paires, illisibles, hors_du_fichier = transcrire_tout(whisper, par_fichier)
    if mode == "dev":
        sans_audio["hors_du_fichier"] = hors_du_fichier
    resultat = {
        "mode": mode,
        "date": maintenant.isoformat(timespec="seconds"),
        "whisper": Path(str(whisper.nom_modele)).name,
        "sha256_modele": sha256(args.modele / FICHIER_MODELE),
        "marge_secondes": MARGE if mode == "dev" else None,
        "sans_audio": sans_audio,
        "audio_illisible": illisibles,
        **calculer(paires, modele, avec_etiquettes),
        "limite": LIMITE,
    }
    args.resultats.mkdir(parents=True, exist_ok=True)
    with fichier.open("x", encoding="utf-8") as f:  # « x » : jamais par-dessus un résultat
        f.write(json.dumps(resultat, ensure_ascii=False, indent=2) + "\n")
    print(afficher(resultat))
    print(f"\nRésultat écrit dans {fichier}")
    return resultat


def analyser(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="De l'audio à l'étiquette : texte humain contre texte de Whisper"
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--audios", type=Path, help="dossier des audios MPF (mode DEV)")
    mode.add_argument("--dossier", type=Path, help="nos audios avec reference.tsv")
    parser.add_argument("--modele", type=Path, required=True, help="dossier du modèle (hybride)")
    parser.add_argument("--consensus", type=Path, default=CONSENSUS, help="CSV id,etiquette")
    parser.add_argument("--phrases", type=Path, default=PHRASES, help="CSV id,source,texte")
    parser.add_argument("--mpf", type=Path, default=MPF, help="CSV de mpf.py (id, fichier...)")
    parser.add_argument("--whisper", help="modèle Whisper (par défaut, celui de production)")
    parser.add_argument("--resultats", type=Path, default=RESUMES)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None, whisper=None) -> dict:
    args = analyser(argv)
    try:
        return lancer(args, whisper)
    except SystemExit:
        raise
    except Exception as erreur:  # le message peut contenir une phrase ou un nom de fichier
        lieu = traceback.extract_tb(erreur.__traceback__)[-1]
        print(
            f"Erreur : {type(erreur).__name__} ({Path(lieu.filename).name}:{lieu.lineno})",
            file=sys.stderr,
        )
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
