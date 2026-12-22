"""Mesurer Whisper sur nos audios : WER et conservation du « ? ».

Entrée : un dossier avec les audios (01.m4a, 02.ogg...) et reference.tsv
(numéro <tab> texte exact prononcé). Les audios et les résultats restent dans data/.

Trois mesures :
- le WER (taux d'erreur sur les mots), après normalisation (minuscules, sans ponctuation) ;
- le WER « sens », après une normalisation de plus : nombres en chiffres (de 0 à 100)
  et oral familier écrit en entier (« chais pas » -> « je sais pas »). On ne compte
  plus comme une erreur « vingt-deux » contre « 22 » : on mesure les mots qui changent le sens ;
- le « ? » : parmi les phrases de référence qui sont des questions, combien de fois
  Whisper écrit aussi « ? ». C'est important : le classifieur s'appuie dessus.

Avec --conditions 5,5,5, les audios sont répartis dans l'ordre des numéros entre
calme, bruit et loin, et chaque mesure est aussi donnée par condition.
"""

import argparse
import json
import re
import time
from pathlib import Path

RE_PONCTUATION = re.compile(r"[^\w\s'’-]")
CONDITIONS = ("calme", "bruit", "loin")

# Oral familier -> forme écrite complète. Appliqué après normaliser(), donc en minuscules.
FAMILIER = (
    (re.compile(r"(?<![\w'])chais pas(?![\w'])"), "je sais pas"),
    (re.compile(r"(?<![\w'])(?:il )?y'aura(?![\w'])"), "il y aura"),
    (re.compile(r"(?<![\w'])(?:il )?y'a(?![\w'])"), "il y a"),
    (re.compile(r"(?<![\w'])t'as(?![\w'])"), "tu as"),
    (re.compile(r"(?<![\w'])j'te(?![\w'])"), "je te"),
)

_UNITES = (
    "zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize"
).split()
_DIZAINES = {20: "vingt", 30: "trente", 40: "quarante", 50: "cinquante", 60: "soixante"}


def _en_lettres(n: int) -> list[str]:
    """Les écritures en lettres de n (0 à 100), mot par mot, sans tirets."""
    if n <= 16:
        return [_UNITES[n]]
    if n < 20:
        return [f"dix {_UNITES[n - 10]}"]
    if n < 70:
        dizaine, unite = divmod(n, 10)
        base = _DIZAINES[dizaine * 10]
        if unite == 0:
            return [base]
        return [f"{base} et un" if unite == 1 else f"{base} {_en_lettres(unite)[0]}"]
    if n < 80:
        reste = n - 60
        return ["soixante et onze" if reste == 11 else f"soixante {_en_lettres(reste)[0]}"]
    if n == 80:
        return ["quatre vingts", "quatre vingt"]
    if n < 100:
        return [f"quatre vingt {_en_lettres(n - 80)[0]}"]
    return ["cent"]


NOMBRES: dict[tuple[str, ...], str] = {
    tuple(ecriture.split()): str(n) for n in range(101) for ecriture in _en_lettres(n)
}
# Le féminin : « une heure », « vingt et une heures ».
NOMBRES |= {cle[:-1] + ("une",): n for cle, n in NOMBRES.items() if cle[-1] == "un"}
MOTS_NOMBRES = {mot for cle in NOMBRES for mot in cle}
LONGUEUR_MAX = max(len(cle) for cle in NOMBRES)


def normaliser(texte: str) -> str:
    texte = texte.lower().replace("’", "'")
    texte = RE_PONCTUATION.sub(" ", texte)
    return " ".join(texte.split())


def _separer_tirets(mot: str) -> list[str]:
    """« vingt-deux » -> « vingt deux », mais « peut-être » reste entier."""
    parties = mot.split("-")
    if len(parties) > 1 and all(p in MOTS_NOMBRES for p in parties):
        return parties
    return [mot]


def nombres_en_chiffres(texte: str) -> str:
    mots = [partie for mot in texte.split() for partie in _separer_tirets(mot)]
    sortie: list[str] = []
    i = 0
    while i < len(mots):
        for taille in range(min(LONGUEUR_MAX, len(mots) - i), 0, -1):
            nombre = NOMBRES.get(tuple(mots[i : i + taille]))
            if nombre is not None:
                sortie.append(nombre)
                i += taille
                break
        else:
            sortie.append(mots[i])
            i += 1
    return " ".join(sortie)


def normaliser_sens(texte: str) -> str:
    """Comme normaliser(), puis oral familier en entier et nombres de 0 à 100 en chiffres."""
    texte = normaliser(texte)
    for motif, remplacement in FAMILIER:
        texte = motif.sub(remplacement, texte)
    return nombres_en_chiffres(texte)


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


def lire_conditions(valeur: str) -> list[int]:
    """« 5,5,5 » -> [5, 5, 5] : nombre d'audios en calme, bruit et loin."""
    nombres = [int(x) for x in valeur.split(",")]
    if len(nombres) != len(CONDITIONS) or min(nombres) < 0:
        raise ValueError(f"--conditions attend 3 nombres positifs ({', '.join(CONDITIONS)})")
    return nombres


def repartir_conditions(numeros: list[str], par_condition: list[int]) -> dict[str, str]:
    """Numéro d'audio -> condition, dans l'ordre des numéros."""
    if sum(par_condition) != len(numeros):
        raise ValueError(
            f"--conditions totalise {sum(par_condition)} audios, reference.tsv en a {len(numeros)}"
        )
    conditions = [c for c, n in zip(CONDITIONS, par_condition, strict=True) for _ in range(n)]
    return dict(zip(sorted(numeros), conditions, strict=True))


def nom_sortie(dossier: Path, modele: str, vad: bool, contexte: bool) -> Path:
    """data/resultats/<dossier>/wer_<modèle>_<vad|sansvad>_<contexte|sanscontexte>.json"""
    modele = re.sub(r"[^\w.-]", "-", modele)
    reglages = f"{'vad' if vad else 'sansvad'}_{'contexte' if contexte else 'sanscontexte'}"
    return Path("data/resultats") / dossier.name / f"wer_{modele}_{reglages}.json"


def transcrire(
    fichiers: list[Path], modele: str = "small", vad: bool = True, contexte: bool = False
) -> list[str]:
    """Le seul endroit qui dépend du moteur de transcription.

    vad : enlève les silences et les bruits avant la transcription (vad_filter).
    contexte : laisse Whisper s'appuyer sur la phrase précédente (condition_on_previous_text).
    """
    from faster_whisper import WhisperModel

    whisper = WhisperModel(modele, device="cpu", compute_type="int8")
    textes = []
    for fichier in fichiers:
        segments, _ = whisper.transcribe(
            str(fichier), language="fr", vad_filter=vad, condition_on_previous_text=contexte
        )
        textes.append(" ".join(s.text.strip() for s in segments))
    return textes


def mesurer(refs: list[str], hyps: list[str]) -> dict:
    import jiwer

    return {
        "audios": len(refs),
        "wer": round(jiwer.wer([normaliser(r) for r in refs], [normaliser(h) for h in hyps]), 4),
        "wer_sens": round(
            jiwer.wer([normaliser_sens(r) for r in refs], [normaliser_sens(h) for h in hyps]), 4
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="WER de Whisper sur nos audios")
    parser.add_argument("dossier", type=Path, help="ex. data/audios_mel")
    parser.add_argument("--modele", default="small", help="small, medium...")
    parser.add_argument("--vad", dest="vad", action="store_true", default=True)
    parser.add_argument("--sans-vad", dest="vad", action="store_false")
    parser.add_argument("--contexte", dest="contexte", action="store_true", default=False)
    parser.add_argument("--sans-contexte", dest="contexte", action="store_false")
    parser.add_argument("--conditions", help="audios par condition (calme,bruit,loin), ex. 5,5,5")
    args = parser.parse_args()

    references = lire_references(args.dossier / "reference.tsv")
    conditions = {}
    if args.conditions:
        conditions = repartir_conditions(list(references), lire_conditions(args.conditions))

    numeros, fichiers, refs = [], [], []
    for numero, texte in sorted(references.items()):
        trouves = sorted(args.dossier.glob(f"{numero}.*"))
        trouves = [f for f in trouves if f.suffix != ".tsv"]
        if not trouves:
            print(f"Audio manquant : {numero}")
            continue
        numeros.append(numero)
        fichiers.append(trouves[0])
        refs.append(texte)

    debut = time.perf_counter()
    hyps = transcrire(fichiers, args.modele, vad=args.vad, contexte=args.contexte)
    duree = time.perf_counter() - debut

    resultat = {
        "modele": f"faster-whisper {args.modele} int8",
        "vad": args.vad,
        "contexte": args.contexte,
        **mesurer(refs, hyps),
        "secondes_par_audio": round(duree / max(len(fichiers), 1), 2),
        **score_points_interrogation(refs, hyps),
    }
    if conditions:
        resultat["par_condition"] = {}
        for condition in CONDITIONS:
            rangs = [i for i, numero in enumerate(numeros) if conditions[numero] == condition]
            if rangs:
                resultat["par_condition"][condition] = mesurer(
                    [refs[i] for i in rangs], [hyps[i] for i in rangs]
                )

    sortie = nom_sortie(args.dossier, args.modele, args.vad, args.contexte)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(json.dumps(resultat, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(resultat, indent=2, ensure_ascii=False))
    print(f"Écrit dans {sortie}")


if __name__ == "__main__":
    main()
