"""Chargement et validation de config.yaml."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List

import yaml


@dataclass
class WindowConfig:
    seconds_before: float = 10.0
    seconds_after: float = 45.0
    merge_gap_seconds: float = 20.0


@dataclass
class TranscriptionConfig:
    model: str = "medium"
    language: str = "fr"
    device: str = "auto"
    compute_type: str = "int8"
    # Amorce donnée à Whisper : biaise le vocabulaire vers le français
    # québécois (« chum », « blonde », etc.) et améliore la reconnaissance
    # de l'accent. Voir config.yaml.
    initial_prompt: str = ""


@dataclass
class FeedConfig:
    name: str = ""
    rss_url: str = ""
    apple_id: str = ""


@dataclass
class SourceConfig:
    # "local" = scanner un dossier de fichiers audio déjà présents
    # "rss"   = télécharger les épisodes depuis un flux RSS
    type: str = "local"
    # Dossier des fichiers audio (mode "local"). Parcouru récursivement.
    audio_dir: str = "audios"


@dataclass
class OutputConfig:
    work_dir: str = "data"
    excel_path: str = "extraits.xlsx"


@dataclass
class Config:
    source: SourceConfig = field(default_factory=SourceConfig)
    feed: FeedConfig = field(default_factory=FeedConfig)
    keywords: List[str] = field(default_factory=list)
    keywords_file: str = "keywords.txt"
    window: WindowConfig = field(default_factory=WindowConfig)
    transcription: TranscriptionConfig = field(default_factory=TranscriptionConfig)
    output: OutputConfig = field(default_factory=OutputConfig)

    @classmethod
    def load(cls, path: str = "config.yaml") -> "Config":
        if not os.path.exists(path):
            raise FileNotFoundError(
                f"Fichier de configuration introuvable : {path}\n"
                "Copie config.yaml fourni et adapte-le."
            )
        with open(path, "r", encoding="utf-8") as fh:
            raw = yaml.safe_load(fh) or {}

        keywords_file = raw.get("keywords_file", "keywords.txt")
        keywords = _merge_keywords(
            list(raw.get("keywords") or []),
            _read_keywords_file(keywords_file),
        )

        cfg = cls(
            source=SourceConfig(**(raw.get("source") or {})),
            feed=FeedConfig(**(raw.get("feed") or {})),
            keywords=keywords,
            keywords_file=keywords_file,
            window=WindowConfig(**(raw.get("window") or {})),
            transcription=TranscriptionConfig(**(raw.get("transcription") or {})),
            output=OutputConfig(**(raw.get("output") or {})),
        )
        cfg.validate()
        return cfg

    def validate(self) -> None:
        if not self.keywords:
            raise ValueError(
                "Aucun mot-clé défini. Ajoute au moins un mot dans keywords.txt "
                "ou dans la section 'keywords:' de config.yaml."
            )
        if self.source.type not in ("local", "rss"):
            raise ValueError(
                f"source.type invalide : '{self.source.type}'. "
                "Utilise 'local' (dossier de MP3) ou 'rss' (flux RSS)."
            )
        if self.source.type == "local":
            if not self.source.audio_dir:
                raise ValueError(
                    "Mode local : renseigne 'source.audio_dir' (le dossier de "
                    "tes fichiers MP3) dans config.yaml."
                )
        elif self.source.type == "rss":
            if not self.feed.rss_url and not self.feed.apple_id:
                raise ValueError(
                    "Mode rss : ni 'feed.rss_url' ni 'feed.apple_id' ne sont "
                    "renseignés dans config.yaml. Il faut au moins l'un des deux."
            )


def _read_keywords_file(path: str) -> List[str]:
    """Lit un fichier de mots-clés (un par ligne). Ignore lignes vides et
    commentaires (#). Retourne [] si le fichier n'existe pas."""
    if not path or not os.path.exists(path):
        return []
    out: List[str] = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            out.append(line)
    return out


def _merge_keywords(*groups: List[str]) -> List[str]:
    """Fusionne plusieurs listes de mots-clés en dédupliquant (insensible à la
    casse) tout en conservant l'ordre d'apparition."""
    seen = set()
    merged: List[str] = []
    for group in groups:
        for kw in group:
            key = kw.strip().lower()
            if key and key not in seen:
                seen.add(key)
                merged.append(kw.strip())
    return merged
