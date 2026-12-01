import hashlib
import json
from collections import Counter

from redstring.data import SPLIT_PATH, make_split

# Pinned: the split is frozen. If this fails, someone edited or regenerated it — revert, never update this hash.
FROZEN_SPLIT_SHA256 = "f1234cbec9d7d50e109b2955391ec72ff73acb301f203f0c297c4e49d2338d13"


def test_split_file_is_frozen():
    assert hashlib.sha256(SPLIT_PATH.read_bytes()).hexdigest() == FROZEN_SPLIT_SHA256


def test_frozen_split_is_disjoint_and_complete():
    s = json.loads(SPLIT_PATH.read_text(encoding="utf-8"))
    assert not set(s["dev"]) & set(s["test"])
    assert sorted(s["dev"] + s["test"]) == list(range(2556))


def test_make_split_stratified_and_deterministic():
    qs = [{"question_type": t} for t in ["a"] * 10 + ["b"] * 20]
    s = make_split(qs, dev_fraction=0.3, seed=0)
    assert s == make_split(qs, dev_fraction=0.3, seed=0)
    assert Counter(qs[i]["question_type"] for i in s["dev"]) == {"a": 3, "b": 6}
    assert sorted(s["dev"] + s["test"]) == list(range(30))
