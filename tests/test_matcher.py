"""Tests de la détection de mots-clés et de l'extraction de contexte.

Exécuter :  python -m pytest   (ou simplement  python tests/test_matcher.py)
Ne nécessite ni réseau ni ffmpeg : on utilise une transcription synthétique.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from audio_scanner.matcher import build_extracts, find_hits  # noqa: E402
from audio_scanner.transcriber import Word  # noqa: E402


def _mk_words(phrase, start=0.0, step=0.5):
    words = []
    t = start
    for w in phrase.split():
        words.append(Word(start=t, end=t + step * 0.8, text=" " + w))
        t += step
    return words


def test_detecte_expression_multi_mots():
    words = _mk_words("bonjour mon chum est parti", start=60.0)
    hits = find_hits(words, ["mon chum"])
    assert len(hits) == 1
    assert hits[0].keyword == "mon chum"
    assert abs(hits[0].start - 60.5) < 0.01


def test_recherche_insensible_aux_accents_et_casse():
    words = _mk_words("mon Époux et mon CONJOINT", start=0.0)
    hits = find_hits(words, ["epoux", "conjoint"])
    kws = {h.keyword for h in hits}
    assert kws == {"epoux", "conjoint"}


def test_fenetre_10s_avant_45s_apres():
    # mention à t=100s
    before = _mk_words("un deux trois quatre cinq six", start=88.0)  # 88→90.5
    mention = _mk_words("mon chum", start=100.0)
    after = _mk_words("sept huit neuf dix onze douze", start=101.0)
    words = before + mention + after
    hits = find_hits(words, ["mon chum"])
    ex = build_extracts(words, hits, seconds_before=10, seconds_after=45,
                        merge_gap_seconds=20)
    assert len(ex) == 1
    e = ex[0]
    assert abs(e.window_start - 90.0) < 0.01   # 100 - 10
    assert e.window_end >= 101.0               # couvre l'après-mention
    assert "mon chum" in e.text.lower()


def test_fusion_des_mentions_rapprochees():
    words = _mk_words("bla mon chum bla bla mon conjoint bla", start=10.0)
    hits = find_hits(words, ["mon chum", "mon conjoint"])
    ex = build_extracts(words, hits, seconds_before=10, seconds_after=45,
                        merge_gap_seconds=20)
    # les deux mentions sont proches → un seul extrait fusionné
    assert len(ex) == 1
    assert set(ex[0].keywords) == {"mon chum", "mon conjoint"}


def test_mentions_eloignees_restent_separees():
    w1 = _mk_words("mon chum ici", start=10.0)
    w2 = _mk_words("mon chum la-bas", start=500.0)
    words = w1 + w2
    hits = find_hits(words, ["mon chum"])
    ex = build_extracts(words, hits, seconds_before=10, seconds_after=45,
                        merge_gap_seconds=20)
    assert len(ex) == 2


def test_fusion_keywords_fichier_et_config():
    from audio_scanner.config import _merge_keywords

    merged = _merge_keywords(["mon chum", "chum"], ["Chum", "mon ex", "conjoint"])
    # "Chum" est un doublon insensible à la casse de "chum"
    assert merged == ["mon chum", "chum", "mon ex", "conjoint"]


def test_source_locale_detecte_les_mp3(tmp_path=None):
    import os
    import tempfile

    from audio_scanner.downloader import download_audio
    from audio_scanner.sources import list_local_episodes

    d = tmp_path and str(tmp_path) or tempfile.mkdtemp()
    for name in ["b.mp3", "a.mp3", "note.txt"]:
        with open(os.path.join(d, name), "wb") as fh:
            fh.write(b"x")
    eps = list_local_episodes(d)
    assert [e.title for e in eps] == ["a", "b"]  # trié, .txt ignoré
    # un fichier local n'est jamais re-téléchargé
    got = download_audio(eps[0].audio_url, os.path.join(d, "unused"), eps[0].slug)
    assert got == eps[0].audio_url
    assert not os.path.exists(os.path.join(d, "unused"))


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
        print(f"  ✓ {fn.__name__}")
    print(f"\n{len(fns)} test(s) OK")
