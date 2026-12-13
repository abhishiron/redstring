"""Real embedding model (cached in CI): batch 32 gives the same vectors as batch 256 (v0.2.1 default change)."""
import numpy as np
import pytest

from redstring import vector


def test_batch_32_matches_batch_256_on_long_and_short_chunks(capsys):
    pytest.importorskip("fastembed")
    long = " ".join(f"The committee reviewed item {i} of the annual budget and its risk notes." for i in range(60))
    texts = [long[: 200 + 97 * k] for k in range(30)] + [long] * 6 + ["short", "a b c", "Revenue rose 5% in Q3."]
    a = vector.embed_passages(texts, batch_size=32)
    b = vector.embed_passages(texts, batch_size=256)
    diff = float(np.max(np.abs(a - b)))
    cos = float(np.min(np.sum(a * b, axis=1)))
    print(f"batch 32 vs 256: {len(texts)} texts, bit-identical={np.array_equal(a, b)}, max_abs_diff={diff:.2e}, "
          f"min_cosine={cos:.9f}")
    assert diff <= 1e-6 and cos >= 0.999999
