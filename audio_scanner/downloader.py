"""Téléchargement des fichiers audio des épisodes."""

from __future__ import annotations

import os

import requests

from .feed import USER_AGENT


def _ext_from_url(url: str) -> str:
    path = url.split("?")[0]
    ext = os.path.splitext(path)[1].lower()
    return ext if ext in {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".mp4"} else ".mp3"


def download_audio(audio_url: str, dest_dir: str, slug: str) -> str:
    """Rend disponible l'audio et retourne son chemin local.

    - Si `audio_url` est déjà un fichier local (mode dossier local), on le
      retourne tel quel : rien n'est téléchargé ni copié (l'original reste
      intact, ce qui est important pour un usage légal).
    - Sinon on télécharge depuis l'URL (mode RSS). Idempotent : si le fichier
      existe déjà (taille > 0), pas de re-téléchargement.
    """
    local = audio_url[7:] if audio_url.startswith("file://") else audio_url
    if os.path.isfile(local) and os.path.getsize(local) > 0:
        return local

    os.makedirs(dest_dir, exist_ok=True)
    path = os.path.join(dest_dir, slug + _ext_from_url(audio_url))

    if os.path.exists(path) and os.path.getsize(path) > 0:
        return path

    tmp = path + ".part"
    with requests.get(
        audio_url, headers={"User-Agent": USER_AGENT}, stream=True, timeout=120
    ) as resp:
        resp.raise_for_status()
        with open(tmp, "wb") as fh:
            for chunk in resp.iter_content(chunk_size=1 << 16):
                if chunk:
                    fh.write(chunk)
    os.replace(tmp, path)
    return path
