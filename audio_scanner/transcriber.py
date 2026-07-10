"""Transcription audio via faster-whisper, avec horodatage au mot.

Chaque transcription est mise en cache sur disque (JSON) : la liste des mots
avec leur temps de début/fin. Cela permet de re-scanner avec d'autres mots-clés
sans re-transcrire (opération coûteuse).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class Word:
    start: float
    end: float
    text: str


class Transcriber:
    """Enveloppe autour de faster-whisper. Le modèle est chargé paresseusement
    (une seule fois) pour ne pas payer le coût si tout est déjà en cache."""

    def __init__(
        self,
        model: str = "medium",
        language: str = "fr",
        device: str = "auto",
        compute_type: str = "int8",
        initial_prompt: str = "",
    ):
        self.model_name = model
        self.language = language
        self.device = device
        self.compute_type = compute_type
        self.initial_prompt = initial_prompt or None
        self._model = None

    def _ensure_model(self):
        if self._model is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:  # pragma: no cover
                raise RuntimeError(
                    "faster-whisper n'est pas installé. Lance : "
                    "pip install -r requirements.txt"
                ) from exc

            device = self.device
            if device == "auto":
                try:
                    import torch  # noqa: F401

                    device = "cuda" if _cuda_available() else "cpu"
                except Exception:
                    device = "cpu"
            compute = self.compute_type
            if device == "cpu" and compute == "float16":
                compute = "int8"  # float16 non supporté sur CPU
            print(f"    [whisper] chargement du modèle '{self.model_name}' "
                  f"({device}/{compute})…")
            self._model = WhisperModel(
                self.model_name, device=device, compute_type=compute
            )
        return self._model

    def transcribe(self, audio_path: str, cache_path: str) -> List[Word]:
        """Transcrit un fichier audio, retourne la liste de mots horodatés.

        Utilise le cache s'il existe.
        """
        cached = load_cached_words(cache_path)
        if cached is not None:
            return cached

        model = self._ensure_model()
        segments, _info = model.transcribe(
            audio_path,
            language=self.language,
            word_timestamps=True,
            vad_filter=True,  # ignore les longs silences
            initial_prompt=self.initial_prompt,  # amorce vocabulaire québécois
        )

        words: List[Word] = []
        for seg in segments:
            if seg.words:
                for w in seg.words:
                    words.append(
                        Word(start=float(w.start), end=float(w.end),
                             text=w.word)
                    )
            else:
                # secours : pas de mots → on garde le segment entier
                words.append(
                    Word(start=float(seg.start), end=float(seg.end),
                         text=seg.text)
                )

        _save_cache(cache_path, words)
        return words


def _cuda_available() -> bool:
    try:
        import torch

        return bool(torch.cuda.is_available())
    except Exception:
        return False


def load_cached_words(cache_path: str) -> Optional[List[Word]]:
    if not os.path.exists(cache_path):
        return None
    with open(cache_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    return [Word(**w) for w in data["words"]]


def _save_cache(cache_path: str, words: List[Word]) -> None:
    os.makedirs(os.path.dirname(cache_path) or ".", exist_ok=True)
    payload = {"words": [w.__dict__ for w in words]}
    tmp = cache_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False)
    os.replace(tmp, cache_path)
