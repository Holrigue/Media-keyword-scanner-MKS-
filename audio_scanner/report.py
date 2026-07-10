"""Génération du rapport Excel des extraits."""

from __future__ import annotations

from typing import List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


def _fmt_time(seconds: float) -> str:
    """Secondes → 'mm:ss' (ou 'h:mm:ss' au-delà d'une heure)."""
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


# En-têtes des colonnes (ordre = ordre dans le fichier Excel)
COLUMNS = [
    ("Épisode", 40),
    ("Date de l'épisode", 22),
    ("Minute de la mention", 16),
    ("Mot(s)-clé(s) détecté(s)", 22),
    ("Extrait retranscrit (-10s / +45s)", 90),
    ("Début extrait", 14),
    ("Fin extrait", 14),
    ("# épisode", 10),
    ("Fichier audio", 30),
]


class Row:
    """Une ligne du rapport = un extrait."""

    def __init__(
        self,
        episode_title: str,
        episode_date: str,
        episode_index: int,
        audio_file: str,
        mention_time: float,
        window_start: float,
        window_end: float,
        keywords: List[str],
        text: str,
    ):
        self.episode_title = episode_title
        self.episode_date = episode_date
        self.episode_index = episode_index
        self.audio_file = audio_file
        self.mention_time = mention_time
        self.window_start = window_start
        self.window_end = window_end
        self.keywords = keywords
        self.text = text


def write_report(rows: List[Row], path: str) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Extraits"

    header_fill = PatternFill("solid", fgColor="2F5496")
    header_font = Font(bold=True, color="FFFFFF")
    for col_idx, (name, width) in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=name)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(vertical="center", horizontal="center",
                                   wrap_text=True)
        ws.column_dimensions[get_column_letter(col_idx)].width = width
    ws.freeze_panes = "A2"

    for r in rows:
        ws.append(
            [
                r.episode_title,
                r.episode_date,
                _fmt_time(r.mention_time),
                ", ".join(r.keywords),
                r.text,
                _fmt_time(r.window_start),
                _fmt_time(r.window_end),
                r.episode_index,
                r.audio_file,
            ]
        )

    # Habillage : retour à la ligne pour l'extrait, alignement haut
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    wb.save(path)
