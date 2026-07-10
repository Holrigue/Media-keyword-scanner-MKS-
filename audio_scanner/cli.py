"""Interface en ligne de commande du scanner audio.

Sous-commandes :
  list             Liste les enregistrements (tasks) et leur statut.
  scan             Pipeline complet : récupère → transcrit → détecte → Excel.
  rescan-keywords  Re-détecte sur les transcriptions déjà en cache (rapide).
  report           Régénère l'Excel à partir de l'état/cache existant.

Options utiles :
  --episodes 1,2,5-9   Restreint à certains numéros d'épisode.
  --config chemin      Fichier de config (défaut : config.yaml).
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import traceback
from typing import List, Optional, Set

from .config import Config
from .downloader import download_audio
from .feed import Episode
from .sources import get_episodes
from .matcher import build_extracts, find_hits
from .report import Row, write_report
from .state import (
    DONE,
    DOWNLOADED,
    ERROR,
    PENDING,
    TRANSCRIBED,
    TaskStore,
)
from .transcriber import Transcriber, load_cached_words


def _paths(cfg: Config):
    work = cfg.output.work_dir
    return {
        "work": work,
        "audio": os.path.join(work, "audio"),
        "transcripts": os.path.join(work, "transcripts"),
        "state": os.path.join(work, "state.json"),
    }


def _parse_episode_selection(spec: Optional[str]) -> Optional[Set[int]]:
    """'1,3,5-8' → {1,3,5,6,7,8}. None si non fourni."""
    if not spec:
        return None
    out: Set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            out.update(range(int(a), int(b) + 1))
        elif part:
            out.add(int(part))
    return out


def _fmt_duration(seconds: float) -> str:
    """Secondes → durée lisible : '45s', '2m30s', '1h04m'."""
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h{m:02d}m"
    if m:
        return f"{m}m{s:02d}s"
    return f"{s}s"


def _progress_suffix(durations: List[float], remaining: int) -> str:
    """Suffixe ' · moyenne 2m30s/ép · reste ~1h04m (12 ép.)' basé sur la
    moyenne des épisodes déjà transcrits."""
    if not durations or remaining <= 0:
        return ""
    avg = sum(durations) / len(durations)
    eta = avg * remaining
    return (f" · moyenne {_fmt_duration(avg)}/ép · reste "
            f"~{_fmt_duration(eta)} ({remaining} ép.)")


def _slug_for(task: dict) -> str:
    ep = Episode(
        index=task["index"],
        guid="",
        title=task["title"],
        published=task.get("published", ""),
        audio_url=task.get("audio_url", ""),
    )
    return ep.slug


def _load_and_sync(cfg: Config, paths: dict) -> TaskStore:
    episodes = get_episodes(cfg)
    origine = (f"dossier local '{cfg.source.audio_dir}'"
               if cfg.source.type == "local" else "flux RSS")
    print(f"{len(episodes)} épisode(s) trouvé(s) — {origine}.")
    store = TaskStore(paths["state"])
    store.sync_from_feed(episodes)
    return store


def cmd_list(cfg: Config, args) -> int:
    paths = _paths(cfg)
    store = _load_and_sync(cfg, paths)
    print()
    print(f"{'#':>3}  {'STATUT':<12}  {'MATCHS':>6}  TITRE")
    print("-" * 80)
    for _guid, t in store.ordered():
        print(f"{t['index']:>3}  {t['status']:<12}  {t['n_matches']:>6}  "
              f"{t['title'][:60]}")
    return 0


def _selected(store: TaskStore, selection: Optional[Set[int]]):
    for guid, t in store.ordered():
        if selection is None or t["index"] in selection:
            yield guid, t


def cmd_scan(cfg: Config, args) -> int:
    paths = _paths(cfg)
    selection = _parse_episode_selection(args.episodes)
    store = _load_and_sync(cfg, paths)

    transcriber = Transcriber(
        model=cfg.transcription.model,
        language=cfg.transcription.language,
        device=cfg.transcription.device,
        compute_type=cfg.transcription.compute_type,
        initial_prompt=cfg.transcription.initial_prompt,
    )

    todo = [(g, t) for g, t in _selected(store, selection)]
    total = len(todo)
    print(f"\n{total} épisode(s) à traiter.\n")

    durations: List[float] = []  # temps des épisodes réellement transcrits
    for i, (guid, task) in enumerate(todo, start=1):
        slug = _slug_for(task)
        header = f"[{i}/{total}] {task['title'][:55]}"
        t0 = time.time()
        try:
            # 1) Récupération de l'audio (local = déjà présent, sinon download)
            if cfg.source.type == "local":
                print(f"{header}\n    → fichier local")
            else:
                print(f"{header}\n    → téléchargement…")
            audio_path = download_audio(task["audio_url"], paths["audio"], slug)
            store.set(guid, status=DOWNLOADED, audio_path=audio_path)

            # 2) Transcription (avec cache)
            cache_path = os.path.join(paths["transcripts"], slug + ".json")
            was_cached = os.path.exists(cache_path)
            if was_cached:
                print("    → transcription déjà en cache.")
            else:
                print("    → transcription en cours (peut être long)…")
            words = transcriber.transcribe(audio_path, cache_path)
            store.set(guid, status=TRANSCRIBED)

            # 3) Détection + extraits
            hits = find_hits(words, cfg.keywords)
            extracts = build_extracts(
                words,
                hits,
                cfg.window.seconds_before,
                cfg.window.seconds_after,
                cfg.window.merge_gap_seconds,
            )
            store.set(guid, status=DONE, n_matches=len(extracts), error="")
            elapsed = time.time() - t0
            if not was_cached:
                durations.append(elapsed)
            print(f"    ✓ {len(extracts)} extrait(s) — {_fmt_duration(elapsed)}"
                  f"{_progress_suffix(durations, total - i)}")
        except Exception as exc:  # noqa: BLE001
            store.set(guid, status=ERROR, error=str(exc))
            print(f"    ✗ ERREUR : {exc}", file=sys.stderr)
            if args.verbose:
                traceback.print_exc()

    _build_report(cfg, store, paths, selection)
    return 0


def cmd_rescan_keywords(cfg: Config, args) -> int:
    """Re-détecte sur les transcriptions en cache, sans re-télécharger ni
    re-transcrire. Idéal pour tester de nouveaux mots-clés."""
    paths = _paths(cfg)
    selection = _parse_episode_selection(args.episodes)
    store = TaskStore(paths["state"])
    if not store.tasks:
        print("Aucun état existant. Lance d'abord 'scan'.", file=sys.stderr)
        return 1

    n = 0
    for guid, task in _selected(store, selection):
        slug = _slug_for(task)
        cache_path = os.path.join(paths["transcripts"], slug + ".json")
        words = load_cached_words(cache_path)
        if words is None:
            continue
        hits = find_hits(words, cfg.keywords)
        extracts = build_extracts(
            words,
            hits,
            cfg.window.seconds_before,
            cfg.window.seconds_after,
            cfg.window.merge_gap_seconds,
        )
        store.set(guid, status=DONE, n_matches=len(extracts))
        n += 1
    print(f"Re-scan terminé sur {n} épisode(s) en cache.")
    _build_report(cfg, store, paths, selection)
    return 0


def cmd_report(cfg: Config, args) -> int:
    paths = _paths(cfg)
    store = TaskStore(paths["state"])
    selection = _parse_episode_selection(args.episodes)
    _build_report(cfg, store, paths, selection)
    return 0


def _build_report(cfg: Config, store: TaskStore, paths: dict,
                  selection: Optional[Set[int]]) -> None:
    rows: List[Row] = []
    for guid, task in _selected(store, selection):
        slug = _slug_for(task)
        cache_path = os.path.join(paths["transcripts"], slug + ".json")
        words = load_cached_words(cache_path)
        if words is None:
            continue
        hits = find_hits(words, cfg.keywords)
        extracts = build_extracts(
            words,
            hits,
            cfg.window.seconds_before,
            cfg.window.seconds_after,
            cfg.window.merge_gap_seconds,
        )
        # Nom du fichier audio source : chemin résolu stocké lors du scan
        # (mode local = chemin d'origine), sinon on cherche dans data/audio.
        audio_file = os.path.basename(task.get("audio_path", "")) if \
            task.get("audio_path") else ""
        if not audio_file:
            audio_dir = paths["audio"]
            if os.path.isdir(audio_dir):
                for f in os.listdir(audio_dir):
                    if f.startswith(slug):
                        audio_file = f
                        break
        for ex in extracts:
            rows.append(
                Row(
                    episode_title=task["title"],
                    episode_date=task.get("published", ""),
                    episode_index=task["index"],
                    audio_file=audio_file,
                    mention_time=ex.mention_time,
                    window_start=ex.window_start,
                    window_end=ex.window_end,
                    keywords=ex.keywords,
                    text=ex.text,
                )
            )

    rows.sort(key=lambda r: (r.episode_index, r.mention_time))
    write_report(rows, cfg.output.excel_path)
    print(f"\n📄 Rapport écrit : {cfg.output.excel_path} "
          f"({len(rows)} extrait(s) au total).")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="audio_scanner",
        description="Scanne des fichiers audio pour des mots-clés et extrait "
                    "le contexte retranscrit vers Excel.",
    )
    p.add_argument("--config", default="config.yaml",
                   help="Fichier de configuration (défaut : config.yaml)")
    p.add_argument("--episodes", default=None,
                   help="Numéros d'épisodes à traiter, ex. '1,3,5-9'")
    p.add_argument("--verbose", action="store_true",
                   help="Affiche les traces d'erreur complètes")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="Liste les épisodes et leur statut")
    sub.add_parser("scan", help="Pipeline complet télécharge→transcrit→Excel")
    sub.add_parser("rescan-keywords",
                   help="Re-détecte sur le cache (nouveaux mots-clés)")
    sub.add_parser("report", help="Régénère l'Excel depuis le cache")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = Config.load(args.config)

    handlers = {
        "list": cmd_list,
        "scan": cmd_scan,
        "rescan-keywords": cmd_rescan_keywords,
        "report": cmd_report,
    }
    return handlers[args.command](cfg, args)


if __name__ == "__main__":
    raise SystemExit(main())
