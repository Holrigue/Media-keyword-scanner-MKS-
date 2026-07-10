"""Lecture d'un flux RSS audio → liste d'enregistrements (les « tasks »).

Utilise uniquement la bibliothèque standard (xml.etree) pour éviter toute
dépendance fragile. Gère les balises RSS classiques.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, asdict
from typing import List, Optional

import requests

USER_AGENT = "audio-keyword-scanner/1.0"


@dataclass
class Episode:
    """Un épisode = une task à traiter."""

    index: int              # 1 = le plus récent (ordre du flux)
    guid: str
    title: str
    published: str          # date brute du flux
    audio_url: str
    duration: str = ""

    @property
    def slug(self) -> str:
        """Nom de fichier sûr, stable, dérivé du titre."""
        base = re.sub(r"[^\w\s-]", "", self.title, flags=re.UNICODE).strip()
        base = re.sub(r"[\s]+", "_", base)
        return f"{self.index:03d}_{base}"[:120]

    def to_dict(self) -> dict:
        return asdict(self)


def resolve_rss_url(rss_url: str, apple_id: str) -> str:
    """Retourne l'URL RSS ; la retrouve via l'API iTunes si seul l'ID Apple
    est fourni."""
    if rss_url:
        return rss_url
    if not apple_id:
        raise ValueError("Aucune URL RSS ni ID Apple fourni.")
    resp = requests.get(
        "https://itunes.apple.com/lookup",
        params={"id": apple_id},
        headers={"User-Agent": USER_AGENT},
        timeout=30,
    )
    resp.raise_for_status()
    results = resp.json().get("results") or []
    if not results or not results[0].get("feedUrl"):
        raise RuntimeError(
            f"Impossible de retrouver le flux RSS pour l'ID Apple {apple_id}. "
            "Renseigne 'feed.rss_url' manuellement dans config.yaml."
        )
    return results[0]["feedUrl"]


def _text(elem: Optional[ET.Element], default: str = "") -> str:
    return elem.text.strip() if elem is not None and elem.text else default


def fetch_episodes(rss_url: str) -> List[Episode]:
    """Télécharge et parse le flux RSS, retourne la liste ordonnée d'épisodes.

    index 1 = premier <item> du flux (le plus récent en général).
    """
    resp = requests.get(rss_url, headers={"User-Agent": USER_AGENT}, timeout=60)
    resp.raise_for_status()
    root = ET.fromstring(resp.content)

    channel = root.find("channel")
    if channel is None:
        raise RuntimeError("Flux RSS invalide : pas de balise <channel>.")

    episodes: List[Episode] = []
    for i, item in enumerate(channel.findall("item"), start=1):
        enclosure = item.find("enclosure")
        audio_url = enclosure.get("url") if enclosure is not None else ""
        if not audio_url:
            # certains flux mettent l'audio ailleurs — on saute si vraiment rien
            continue

        guid = _text(item.find("guid")) or audio_url
        title = _text(item.find("title"), default=f"Episode {i}")
        published = _text(item.find("pubDate"))

        episodes.append(
            Episode(
                index=i,
                guid=guid,
                title=title,
                published=published,
                audio_url=audio_url,
            )
        )
    return episodes
