from redstring.retrieval import meta_rank, merged_ranking


def test_meta_rank_puts_passing_chunks_first_and_falls_back_to_vector_order():
    by_vec = [3, 1, 4, 0, 2]
    assert meta_rank(by_vec, lambda ci: ci in {4, 2}, True) == [4, 2, 3, 1, 0]
    assert meta_rank(by_vec, lambda ci: ci in {4, 2}, False) == by_vec  # nothing parsed
    assert meta_rank(by_vec, lambda ci: False, True) == by_vec  # nothing passes


def test_merged_ranking_splits_budget_skips_taken_chunks_and_fills_with_vector():
    chunks = [{"text": str(i)} for i in range(6)]
    one_each = lambda cs, budget: ["x"] * min(len(cs), budget // 100)  # noqa: E731  fake pack: 100 tokens a chunk
    ranks = {"a": [0, 1, 2], "b": [0, 3, 4]}
    got = merged_ranking([{"q": "a"}, {"q": "b"}], [5, 4, 3, 2, 1, 0], lambda s: ranks[s["q"]], chunks, budget=200,
                         pack=one_each)
    assert got == [0, 3, 5, 4, 2, 1]  # a gets chunk 0; b skips 0 and gets 3; then vector order without repeats
