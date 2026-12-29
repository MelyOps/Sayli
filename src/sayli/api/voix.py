"""Transcription d'un audio avec faster-whisper, réglée selon la décision T29.

L'audio reste en mémoire : il est décodé depuis ses octets (io.BytesIO), jamais écrit
sur le disque, et jamais écrit dans les logs. Le modèle Whisper n'est chargé qu'à la
première transcription, pour que l'API démarre vite et que les tests n'en aient pas besoin.

Sans parole, Whisper invente parfois une phrase (T55). Trois filets l'arrêtent, et une
liste vide veut dire « rien entendu » :
1. le son est presque nul : Whisper n'est pas lancé ;
2. Whisper pense qu'il n'y a pas de parole ET doute de son texte : segment écarté ;
3. tout le segment est une phrase connue pour être inventée : segment écarté.
"""

import io
import os
import re
import threading

import numpy as np

from sayli.produit.decoupage import Mot, Segment

FREQUENCE = 16_000  # échantillons par seconde : Whisper décode toujours à 16 kHz
MODELE_PAR_DEFAUT = "small"  # décision T29 : small pour la démo cloud, medium en option sur PC

# Seuils de la T55 : des choix de départ, pas des mesures. À vérifier sur nos audios avec
# python -m sayli.voix.silence : aucun audio avec de la parole ne doit être écarté.
NIVEAU_PRESQUE_NUL = 0.001  # -60 dB sous le maximum ; même valeur dans static/app.js
FENETRE_NIVEAU = 0.1  # secondes
SEUIL_SANS_PAROLE = 0.6  # no_speech_prob au-dessus : Whisper pense que personne ne parle
# avg_logprob en dessous : Whisper doute de son texte. faster-whisper écarte déjà tout seul
# sous -1,0 (avec le même 0,6) : notre seuil doit être plus haut pour servir à quelque chose.
SEUIL_DOUTE = -0.7

# Génériques de sous-titres que Whisper a appris et recrache sur du silence. Liste courte
# exprès : seulement des phrases que personne ne dit dans une conversation.
PHRASES_INVENTEES_PAR_WHISPER = (
    "Sous-titres réalisés par la communauté d'Amara.org",
    "Sous-titres réalisés para la communauté d'Amara.org",  # faute de frappe fréquente
    "Sous-titrage Société Radio-Canada",
)


class AudioIllisible(ValueError):
    """Le fichier envoyé n'est pas un audio que l'on sait décoder."""


def niveau(echantillons) -> float:
    """Niveau sonore (0 à 1) du dixième de seconde le plus fort.

    On ne prend pas la moyenne de tout l'audio : une phrase courte suivie d'un long
    silence aurait l'air muette. L'écart-type ignore un éventuel décalage constant du micro.
    """
    echantillons = np.asarray(echantillons, dtype=np.float32)
    if echantillons.size == 0:
        return 0.0
    taille = min(int(FENETRE_NIVEAU * FREQUENCE), echantillons.size)
    fenetres = echantillons[: echantillons.size // taille * taille].reshape(-1, taille)
    return float(fenetres.std(axis=1).max())


def presque_muet(echantillons) -> bool:
    return niveau(echantillons) < NIVEAU_PRESQUE_NUL


def _mots(texte: str) -> str:
    """Minuscules, sans ponctuation : « d’Amara.org ! » et « d'amara.org » sont pareils."""
    return " ".join(re.findall(r"\w+", texte.lower()))


_PHRASES_INVENTEES = frozenset(_mots(p) for p in PHRASES_INVENTEES_PAR_WHISPER)


def phrase_inventee(texte: str) -> bool:
    """Vrai seulement si TOUT le texte est une phrase connue, pas s'il la contient."""
    return _mots(texte) in _PHRASES_INVENTEES


def sans_parole(segment) -> bool:
    """Les deux signes ensemble, jamais un seul : rater une vraie phrase est grave aussi."""
    return segment.no_speech_prob > SEUIL_SANS_PAROLE and segment.avg_logprob < SEUIL_DOUTE


def a_ecarter(segment) -> bool:
    return sans_parole(segment) or phrase_inventee(segment.text)


class Whisper:
    """Décodage puis transcription. Les tests remplacent cet objet par un faux."""

    def __init__(self, modele: str | None = None, dossier: str | None = None) -> None:
        # SAYLI_WHISPER : dossier du modèle déjà présent (dans l'image, T43), sans téléchargement.
        self.nom_modele = (
            modele
            or os.environ.get("SAYLI_WHISPER")
            or os.environ.get("SAYLI_WHISPER_MODELE", MODELE_PAR_DEFAUT)
        )
        # Dossier où le modèle est téléchargé puis gardé (sinon le cache Hugging Face).
        self.dossier = dossier or os.environ.get("SAYLI_WHISPER_DOSSIER") or None
        self._modele = None
        self._verrou = threading.Lock()

    def decoder(self, audio: bytes):
        """Octets d'un fichier audio -> échantillons mono à 16 kHz (tableau numpy)."""
        from faster_whisper import decode_audio

        try:
            return decode_audio(io.BytesIO(audio), sampling_rate=FREQUENCE)
        except Exception as erreur:  # PyAV lève des erreurs variées selon le format
            raise AudioIllisible("Audio illisible.") from erreur

    def _charger(self):
        with self._verrou:
            if self._modele is None:
                from faster_whisper import WhisperModel

                self._modele = WhisperModel(
                    self.nom_modele, device="cpu", compute_type="int8", download_root=self.dossier
                )
        return self._modele

    def segments_bruts(self, echantillons) -> list:
        """Sans VAD (elle fait rater des questions) et sans contexte (décision T29).

        Avec le temps de chaque mot (T57) : c'est lui qui montre les vraies pauses.
        """
        segments, _ = self._charger().transcribe(
            echantillons,
            language="fr",
            vad_filter=False,
            condition_on_previous_text=False,
            word_timestamps=True,
        )
        return list(segments)

    def transcrire(self, echantillons) -> list[Segment]:
        """Les segments entendus. Liste vide : rien entendu (les trois filets de la T55)."""
        if presque_muet(echantillons):
            return []
        return [
            Segment(
                s.start, s.end, s.text, tuple(Mot(m.start, m.end, m.word) for m in s.words or ())
            )
            for s in self.segments_bruts(echantillons)
            if not a_ecarter(s)
        ]
