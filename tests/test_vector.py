import sys

from redstring.vector import CHUNK_WORDS, OVERLAP, chunk, embed_text, windows

ALL_SPACE = "".join(chr(c) for c in range(sys.maxunicode + 1) if chr(c).isspace())


def _old_chunk_texts(body: str) -> list[str]:  # Phases 1-3 vector.chunk, verbatim
    words = body.split()
    return [" ".join(words[s:s + CHUNK_WORDS]) for s in range(0, max(len(words) - OVERLAP, 1), CHUNK_WORDS - OVERLAP)]


def test_word_scan_matches_str_split_on_every_unicode_space():
    text = ALL_SPACE.join(f"w{i}" for i in range(len(ALL_SPACE) + 1)) + ALL_SPACE
    assert [t for t, _, _ in windows(text)] == _old_chunk_texts(text)


def test_windows_match_old_chunks_and_offsets_point_at_the_words():
    for n in (0, 1, 19, 20, 21, 100, 101, 180, 250, 1000):
        body = "\n\n".join(" ".join(f"word{i}" for i in range(j, min(j + 7, n))) for j in range(0, n, 7))
        got = windows(body)
        assert [t for t, _, _ in got] == _old_chunk_texts(body)
        for text, s, e in got:
            assert body[s:e].split() == text.split()


def test_chunk_keeps_doc_metadata_and_embed_text_skips_missing_parts():
    docs = [{"title": "T", "source": "S", "published_at": "2023-10-01T00:00:00+00:00", "body": "a b c"}]
    (c,) = chunk(docs)
    assert c == {"doc_id": 0, "title": "T", "source": "S", "published_at": "2023-10-01T00:00:00+00:00", "text": "a b c"}
    assert embed_text(c) == "S | T\na b c"
    assert embed_text({"source": None, "title": "T", "text": "x"}) == "T\nx"
    assert embed_text({"source": None, "title": None, "text": "x"}) == "x"
