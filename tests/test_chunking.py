from redstring.chunking import CHUNK_TOKENS, chunk_text, n_tokens, pack, skip_reason

PARA = "Nvidia reported revenue of $18.1 billion for the quarter, beating analyst estimates by a wide margin. "


def test_chunks_keep_exact_offsets_and_cover_text():
    text = "\n\n".join(PARA * k for k in (3, 40, 2)) + "\nShort tail."
    chunks = chunk_text("d1", text)
    for c in chunks:
        assert text[c["start"]:c["end"]] == c["text"] and c["tokens"] == n_tokens(c["text"])
        assert c["tokens"] <= CHUNK_TOKENS
    assert [c["start"] for c in chunks] == sorted(c["start"] for c in chunks)
    joined = "".join(c["text"] for c in chunks).replace(" ", "").replace("\n", "")
    assert joined == text.replace(" ", "").replace("\n", "")  # nothing dropped or duplicated
    assert len(chunks) >= 3  # the 40-sentence paragraph was cut at sentence ends


def test_small_paragraphs_merge_into_one_chunk():
    text = "\n".join(["Apple released the iPhone 15 in September.", "It costs $799 in the US."] * 3)
    chunks = chunk_text("d1", text)
    assert len(chunks) == 1 and chunks[0]["start"] == 0 and chunks[0]["end"] == len(text)


def test_boilerplate_paragraph_is_its_own_chunk():
    promo = "Sign up to our free daily newsletter. Privacy Notice: newsletters may contain ads. Subscribe now."
    text = (f"Arsenal beat Chelsea 2-1 at the Emirates Stadium on Sunday afternoon.\n{promo}\n"
            "Bukayo Saka scored the late winner for Arsenal from the penalty spot.")
    chunks = chunk_text("d1", text)
    assert [skip_reason(c["text"]) for c in chunks] == [None, "boilerplate", None]
    assert chunks[1]["text"] == promo


def test_skip_reasons():
    assert skip_reason("Read more.") == "too_short"
    assert skip_reason("Table of Contents Sign up for our newsletter and subscribe today to get the best deals "
                       "delivered to your inbox every single week of the year") == "boilerplate"
    assert skip_reason("the market went up and then it went down again for most of the day after that") == \
        "no_named_entities"
    assert skip_reason("Shares of Tesla fell after the company cut prices again in China this week.") is None


def test_pack_respects_budget_and_order():
    chunks = [{"tokens": t, "i": i} for i, t in enumerate([500, 500, 300, 1500, 100, 100])]
    packs = pack(chunks, budget=1200)
    assert [[c["i"] for c in p] for p in packs] == [[0, 1], [2], [3], [4, 5]]
