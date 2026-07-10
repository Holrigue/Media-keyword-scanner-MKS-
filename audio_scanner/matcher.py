"""Détection des mots-clés dans une transcription horodatée et extraction du
contexte (-N s avant / +M s après chaque mention).

- Recherche insensible à la casse ET aux accents.
- Gère les expressions de plusieurs mots (« mon chum »).
- Fusionne les mentions rapprochées pour éviter les extraits en double.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import List

from .transcriber import Word


@dataclass
class Hit:
    """Une mention d'un mot-clé."""

    keyword: str
    start: float   # début de l'expression dans l'audio (secondes)
    end: float     # fin de l'expression


@dataclass
class Extract:
    """Un extrait à retranscrire : fenêtre autour d'une ou plusieurs mentions."""

    mention_time: float          # temps de la 1re mention (pour la colonne minute)
    window_start: float          # début de la fenêtre transcrite
    window_end: float            # fin de la fenêtre transcrite
    keywords: List[str] = field(default_factory=list)
    text: str = ""


def _normalize(text: str) -> str:
    """Minuscules + suppression des accents + espaces normalisés."""
    text = text.lower()
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text


def _tokenize_keyword(keyword: str) -> List[str]:
    return [t for t in re.findall(r"\w+", _normalize(keyword), flags=re.UNICODE) if t]


def _word_token(word: Word) -> str:
    toks = re.findall(r"\w+", _normalize(word.text), flags=re.UNICODE)
    return toks[0] if toks else ""


def find_hits(words: List[Word], keywords: List[str]) -> List[Hit]:
    """Retourne toutes les mentions (Hit) des mots-clés, triées par temps."""
    # Table des tokens normalisés alignés sur les Word (on ignore les Word
    # sans token alphanumérique, ex. ponctuation isolée).
    idx_words: List[Word] = []
    tokens: List[str] = []
    for w in words:
        tok = _word_token(w)
        if tok:
            tokens.append(tok)
            idx_words.append(w)

    kw_tokens = [(kw, _tokenize_keyword(kw)) for kw in keywords]
    kw_tokens = [(kw, kt) for kw, kt in kw_tokens if kt]

    hits: List[Hit] = []
    n = len(tokens)
    for i in range(n):
        for kw, kt in kw_tokens:
            k = len(kt)
            if i + k <= n and tokens[i : i + k] == kt:
                hits.append(
                    Hit(
                        keyword=kw,
                        start=idx_words[i].start,
                        end=idx_words[i + k - 1].end,
                    )
                )
    hits.sort(key=lambda h: h.start)
    return hits


def build_extracts(
    words: List[Word],
    hits: List[Hit],
    seconds_before: float,
    seconds_after: float,
    merge_gap_seconds: float,
) -> List[Extract]:
    """Fusionne les mentions dont les fenêtres se chevauchent (ou sont proches)
    et construit le texte de chaque extrait."""
    if not hits:
        return []

    audio_end = max((w.end for w in words), default=0.0)

    # Groupes de hits fusionnés
    groups: List[List[Hit]] = [[hits[0]]]
    for h in hits[1:]:
        prev = groups[-1][-1]
        # fenêtres : [h.start - before, ...]. On fusionne si la nouvelle
        # mention démarre avant la fin de la fenêtre du groupe courant + gap.
        prev_window_end = prev.end + seconds_after
        if h.start - seconds_before <= prev_window_end + merge_gap_seconds:
            groups[-1].append(h)
        else:
            groups.append([h])

    extracts: List[Extract] = []
    for group in groups:
        w_start = max(0.0, group[0].start - seconds_before)
        w_end = min(audio_end, group[-1].end + seconds_after)
        text = _text_between(words, w_start, w_end)
        # mots-clés uniques en conservant l'ordre d'apparition
        seen = []
        for h in group:
            if h.keyword not in seen:
                seen.append(h.keyword)
        extracts.append(
            Extract(
                mention_time=group[0].start,
                window_start=w_start,
                window_end=w_end,
                keywords=seen,
                text=text,
            )
        )
    return extracts


def _text_between(words: List[Word], start: float, end: float) -> str:
    parts = [w.text for w in words if w.start >= start and w.start < end]
    joined = "".join(parts) if _looks_prejoined(parts) else " ".join(parts)
    return re.sub(r"\s+", " ", joined).strip()


def _looks_prejoined(parts: List[str]) -> bool:
    # faster-whisper préfixe souvent les mots d'un espace (" mot") ; dans ce
    # cas on les concatène directement pour garder la ponctuation correcte.
    return any(p.startswith(" ") for p in parts[:5])
