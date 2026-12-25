"""Transcription d'un audio avec faster-whisper, réglée selon la décision T29.

L'audio reste en mémoire : il est décodé depuis ses octets (io.BytesIO), jamais écrit
sur le disque, et jamais écrit dans les logs. Le modèle Whisper n'est chargé qu'à la
première transcription, pour que l'API démarre vite et que les tests n'en aient pas besoin.
"""

import io
import os
import threading

from sayli.produit.decoupage import Segment

FREQUENCE = 16_000  # échantillons par seconde : Whisper décode toujours à 16 kHz
MODELE_PAR_DEFAUT = "small"  # décision T29 : small pour la démo cloud, medium en option sur PC


class AudioIllisible(ValueError):
    """Le fichier envoyé n'est pas un audio que l'on sait décoder."""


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

    def transcrire(self, echantillons) -> list[Segment]:
        """Sans VAD (elle fait rater des questions) et sans contexte (décision T29)."""
        segments, _ = self._charger().transcribe(
            echantillons, language="fr", vad_filter=False, condition_on_previous_text=False
        )
        return [Segment(s.start, s.end, s.text) for s in segments]
