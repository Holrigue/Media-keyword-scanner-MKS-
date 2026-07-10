"""File de « tasks » reprenable.

Chaque épisode est une task avec un statut. L'état est persisté sur disque
(state.json) pour permettre de reprendre un scan interrompu sans tout refaire.
"""

from __future__ import annotations

import json
import os
from typing import Dict, List

# Statuts possibles d'une task (épisode)
PENDING = "pending"          # pas encore traité
DOWNLOADED = "downloaded"    # audio téléchargé
TRANSCRIBED = "transcribed"  # transcription en cache
DONE = "done"                # scanné, extraits calculés
ERROR = "error"              # échec (voir champ 'error')


class TaskStore:
    def __init__(self, path: str):
        self.path = path
        self.tasks: Dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if os.path.exists(self.path):
            with open(self.path, "r", encoding="utf-8") as fh:
                self.tasks = json.load(fh)

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.tasks, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def sync_from_feed(self, episodes: List) -> None:
        """Ajoute les nouveaux épisodes du flux sans écraser l'état existant."""
        for ep in episodes:
            if ep.guid not in self.tasks:
                self.tasks[ep.guid] = {
                    "index": ep.index,
                    "title": ep.title,
                    "published": ep.published,
                    "audio_url": ep.audio_url,
                    "duration": ep.duration,
                    "status": PENDING,
                    "error": "",
                    "n_matches": 0,
                }
            else:
                # garde le statut mais rafraîchit les métadonnées du flux
                self.tasks[ep.guid].update(
                    index=ep.index,
                    title=ep.title,
                    published=ep.published,
                    audio_url=ep.audio_url,
                    duration=ep.duration,
                )
        self.save()

    def set(self, guid: str, **fields) -> None:
        self.tasks[guid].update(fields)
        self.save()

    def ordered(self) -> List[tuple]:
        """(guid, task) triés par index d'épisode."""
        return sorted(self.tasks.items(), key=lambda kv: kv[1]["index"])
