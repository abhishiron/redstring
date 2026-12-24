"""Replay ASK1 and ASKH on the 767 dev questions with the current code, from the v0.5.0 run's cache only, with
network calls blocked. Proves that later code changes (the default switch, the clean-up) changed no answer.

python -m research.v050_replay      writes results/v050/replay.json; exit 1 on any difference or cache miss

No API key is needed or loaded: a cached reply is served without one, REDSTRING_CACHE_ONLY=1 makes a miss an error,
and every socket connection raises.
"""
import os
import socket

os.environ.update(REDSTRING_CACHE_ONLY="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")


def _blocked(*a, **kw):
    raise OSError("network blocked during the replay")


socket.socket.connect = _blocked  # type: ignore[method-assign]
socket.create_connection = _blocked  # type: ignore[assignment]

import json  # noqa: E402
import sys  # noqa: E402
from concurrent.futures import ThreadPoolExecutor  # noqa: E402
from pathlib import Path  # noqa: E402

from research import v050_eval as ev  # noqa: E402

SYSTEMS = ("ask1", "askh")


def compare(row: dict, r: dict) -> list[str]:
    """What differs between the stored row and the replayed answer (empty = identical)."""
    diffs = []
    if r["text"] != row["raw"]:
        diffs.append("answer text")
    if sorted(set(r["paths"])) != row["context_files"]:
        diffs.append("context files")
    if r["sub_queries"] != row["sub_queries"]:
        diffs.append("sub-queries")
    if r["retrieval"] != row["retrieval"] or not r["cached"]:
        diffs.append("retrieval or cache")
    return diffs


def main() -> int:
    from redstring import Redstring
    from research.phase4_repro import MD_DIR
    os.environ["REDSTRING_BASE_URL"] = ev.BASE_URL  # part of the cache key; no request is sent
    rs = Redstring(MD_DIR, read_only=True)
    rs.searcher()
    items = {it["id"]: it for it in ev.dev_items()}
    res: dict = {"questions": len(items), "systems": {}}
    for system in SYSTEMS:
        rows = ev.load_rows(ev.OUT / f"dev_{system}.jsonl")
        assert set(rows) == set(items)

        def one(i):
            try:
                return i, compare(rows[i], ev.answer_one(rs, system, items[i]["query"], ev.CACHE))
            except Exception as e:  # noqa: BLE001 - a cache miss or a blocked call is a failure
                return i, [f"{type(e).__name__}: {str(e)[:160]}"]

        with ThreadPoolExecutor(ev.WORKERS) as ex:
            out = dict(ex.map(one, sorted(items)))
        bad = {i: d for i, d in out.items() if d}
        res["systems"][system] = {"identical": len(out) - len(bad), "different": len(bad),
                                  "examples": dict(list(bad.items())[:10])}
        print(f"{system}: {len(out) - len(bad)}/{len(out)} identical", flush=True)
    res["passed"] = all(v["different"] == 0 for v in res["systems"].values())
    Path(ev.OUT / "replay.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print("PASSED" if res["passed"] else "FAILED", flush=True)
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
