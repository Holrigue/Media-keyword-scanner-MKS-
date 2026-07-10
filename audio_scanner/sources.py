"""Sources d'épisodes : dossier local de fichiers audio, ou flux RSS.

Chaque source produit une liste d'`Episode` (= une « task » à traiter).
En mode local, le champ `audio_url` contient le chemin absolu du fichier :
le téléchargeur le détecte comme déjà présent et ne télécharge rien.
"""

from __future__ import annotations

import os
from typing import List

from .config import Config
from .feed import Episode, fetch_episodes, resolve_rss_url

AUDIO_EXTS = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".flac", ".mp4", ".webm", ".opus"}


def get_episodes(cfg: Config) -> List[Episode]:
    """Retourne les épisodes selon la source configurée."""
    if cfg.source.type == "local":
        return list_local_episodes(cfg.source.audio_dir)
    rss = resolve_rss_url(cfg.feed.rss_url, cfg.feed.apple_id)
    print(f"Flux RSS : {rss}")
    return fetch_episodes(rss)


def list_local_episodes(audio_dir: str) -> List[Episode]:
    """Parcourt récursivement `audio_dir` et crée un Episode par fichier audio.

    Les épisodes sont triés par nom de fichier (ordre stable et reproductible) ;
    le titre est le nom du fichier (sans extension).
    """
    if not os.path.isdir(audio_dir):
        raise FileNotFoundError(
            f"Dossier audio introuvable : '{audio_dir}'. Vérifie "
            "'source.audio_dir' dans config.yaml."
        )

    paths: List[str] = []
    for root, _dirs, files in os.walk(audio_dir):
        for name in files:
            if os.path.splitext(name)[1].lower() in AUDIO_EXTS:
                paths.append(os.path.join(root, name))

    paths.sort(key=lambda p: os.path.basename(p).lower())

    episodes: List[Episode] = []
    for i, path in enumerate(paths, start=1):
        abspath = os.path.abspath(path)
        title = os.path.splitext(os.path.basename(path))[0]
        episodes.append(
            Episode(
                index=i,
                guid=abspath,        # identifiant stable = chemin du fichier
                title=title,
                published="",        # inconnu pour un fichier local
                audio_url=abspath,   # chemin local -> pas de téléchargement
            )
        )
    return episodes
