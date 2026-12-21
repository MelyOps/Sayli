"""Mesurer Whisper sur nos audios : WER et conservation du « ? ».

Entrée : un dossier avec les audios (01.m4a, 02.m4a...) et reference.tsv
(numéro <tab> texte exact prononcé). Les audios et les résultats restent dans data/.

Deux mesures :
- le WER (taux d'erreur sur les mots), après normalisation (minuscules, sans ponctuation) ;
- le « ? » : parmi les phrases de référence qui sont des questions, combien de fois
  Whisper écrit aussi « ? ». C'est important : le classifieur s'appuie dessus.
"""

import argparse
import json
import re
import time
from pathlib import Path

RE_PONCTUATION = re.compile(r"[^\w\s'’-]")


def normaliser(texte: str) -> str:
    texte = texte.lower().replace("’", "'")
    texte = RE_PONCTUATION.sub(" ", texte)
    return " ".join(texte.split())


def est_question(texte: str) -> bool:
    return texte.strip().endswith("?")


def score_points_interrogation(references: list[str], hypotheses: list[str]) -> dict:
    """Rappel : questions de référence où Whisper a mis un « ? ».
    Précision : « ? » de Whisper qui correspondent à une vraie question."""
    paires = list(zip(references, hypotheses, strict=True))
    vraies = [est_question(h) for r, h in paires if est_question(r)]
    predites = [est_question(r) for r, h in paires if est_question(h)]
    return {
        "questions_reference": len(vraies),
        "rappel": sum(vraies) / len(vraies) if vraies else None,
        "precision": sum(predites) / len(predites) if predites else None,
    }


def lire_references(chemin: Path) -> dict[str, str]:
    references = {}
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        if ligne.strip():
            numero, texte = ligne.split("\t", maxsplit=1)
            references[numero.strip()] = texte.strip()
    return references


def transcrire(fichiers: list[Path], modele: str = "small") -> list[str]:
    """Le seul endroit qui dépend du moteur de transcription."""
    from faster_whisper import WhisperModel

    whisper = WhisperModel(modele, device="cpu", compute_type="int8")
    textes = []
    for fichier in fichiers:
        segments, _ = whisper.transcribe(str(fichier), language="fr")
        textes.append(" ".join(s.text.strip() for s in segments))
    return textes


def main() -> None:
    import jiwer

    parser = argparse.ArgumentParser(description="WER de Whisper sur nos audios")
    parser.add_argument("dossier", type=Path, help="ex. data/audios_mel")
    parser.add_argument("--modele", default="small")
    args = parser.parse_args()

    references = lire_references(args.dossier / "reference.tsv")
    fichiers, refs = [], []
    for numero, texte in sorted(references.items()):
        trouves = sorted(args.dossier.glob(f"{numero}.*"))
        trouves = [f for f in trouves if f.suffix != ".tsv"]
        if not trouves:
            print(f"Audio manquant : {numero}")
            continue
        fichiers.append(trouves[0])
        refs.append(texte)

    debut = time.perf_counter()
    hyps = transcrire(fichiers, args.modele)
    duree = time.perf_counter() - debut

    wer = jiwer.wer([normaliser(r) for r in refs], [normaliser(h) for h in hyps])
    resultat = {
        "modele": f"faster-whisper {args.modele} int8",
        "audios": len(fichiers),
        "wer": round(wer, 4),
        "secondes_par_audio": round(duree / max(len(fichiers), 1), 2),
        **score_points_interrogation(refs, hyps),
    }
    sortie = Path("data/resultats") / f"wer_{args.dossier.name}.json"
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(json.dumps(resultat, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(resultat, indent=2, ensure_ascii=False))
    print(f"Écrit dans {sortie}")


if __name__ == "__main__":
    main()
