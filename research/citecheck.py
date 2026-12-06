"""Automatic citation check: for each answer sentence with [n], does the cited context passage contain the sentence's
key numbers, names, dates and quoted phrases?

Lexical, no LLM, no network. A sentence is "supported" when every key item occurs in the union of its cited passages
(text plus header: path, source, date, title). Numbers that are a difference or relative change of two numbers in the
cited passages count as supported ("derived"), so arithmetic answers are not flagged for doing arithmetic. A sentence
with no key items is "unchecked". For an unsupported sentence, `recite` lists other context passages that contain all
its items (candidates for re-citing).

Known limits: it cannot see meaning (a cited passage with the right words but the wrong claim passes; a paraphrase
without names or numbers is unchecked), and it reads only names it recognises as capitalised words.
"""
import re

MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
_MONTH_ABBR = {m[:3]: m for m in MONTHS} | {"sept": "september"}
NUMBER_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
    "eighteen nineteen twenty".split())}
# capitalised words that are not names when they start a sentence or bullet
_COMMON = set("""a an the this that these those it its they their there here he she we you i in on at of for to from by
with without and or but not no yes both neither either each all any some none most many more less after before during
until since as when while because so if however also only still then thus therefore although though instead rather
what which who whom whose why how where note overall current currently latest status summary answer key decision
decisions proposed proposal proposals approved approval result results reason reasons root cause fix verification
impact included excluded excludes includes nothing documents document sources source context passages passage
likewise similarly additionally finally meanwhile together""".split())
_CITE = re.compile(r"[\[【](\d+(?:\s*[,;]\s*\d+)*)(?:†[^\]】]*)?[\]】]")
_PART = re.compile(r"^\[(\d+)\] ([^\n]*)\n(.*)\Z", re.S)
_NUM = re.compile(r"(?<![\w.])[-+−]?\d+(?:,\d{3})*(?:\.\d+)?")
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_QUOTED = re.compile(r"[\"“”]([^\"“”]{3,60})[\"“”]")
_WORD = re.compile(r"[A-Za-z][\w'’.-]*[A-Za-z0-9]|[A-Z]")
_ID = re.compile(r"\b[A-Z]{1,3}-?\d{1,4}\b")  # D-021, P0, P1


def norm(text: str) -> str:
    """Lowercase, one kind of hyphen/quote/space, no markdown emphasis, collapsed whitespace."""
    t = text.replace(" ", " ").replace(" ", " ")
    t = re.sub(r"[‐-―−]", "-", t)
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = re.sub(r"[*_`]+", "", t)
    return re.sub(r"\s+", " ", t).strip().lower()


def parse_parts(parts: list[str]) -> dict[int, str]:
    """Context parts ('[n] header\\ntext', as Answer.context and --show-context print them) -> n: support text.
    The header's ISO date is also written out as '18 november 2026' so 'November 18' can match it."""
    out = {}
    for p in parts:
        m = _PART.match(p.strip("\r\n"))
        if not m:
            continue
        head = m.group(2)
        extra = " ".join(f"{int(d)} {MONTHS[int(mo) - 1]} {y}" for y, mo, d in _ISO.findall(head)
                         if 1 <= int(mo) <= 12)
        out[int(m.group(1))] = norm(f"{head} {extra}\n{m.group(3)}")
    return out


def sentence_groups(answer: str) -> list[list[str]]:
    """Sentences per paragraph or bullet (one non-empty line); a citation-only fragment ('. [2][9]') joins the
    sentence before it. A trailing 'Sources:' block (CLI output) is dropped."""
    answer = re.split(r"\n\s*Sources:\s*\n", answer)[0]
    groups = []
    for line in answer.splitlines():
        line = line.strip()
        if not line or set(line) <= set("-*|: "):
            continue
        out = []
        for s in re.split(r"(?<=[.!?])\s+(?=[\[【]|[A-Z0-9\"“(*])", line):
            if out and re.fullmatch(r"(?:\s*[\[【][^\]】]*[\]】])+\s*[.;,]?", s):
                out[-1] += " " + s
            elif s.strip():
                out.append(s.strip())
        if out:
            groups.append(out)
    return groups


def sentences(answer: str) -> list[str]:
    return [s for g in sentence_groups(answer) for s in g]


def _numbers(t: str) -> list[float]:
    vals = []
    for m in _NUM.finditer(t):
        try:
            vals.append(float(m.group().replace(",", "").replace("−", "-").lstrip("+")))
        except ValueError:
            pass
    return vals


def _num_text(t: str) -> str:
    """Number words as digits: 'six August shifts' -> '6 august shifts'."""
    return re.sub(r"\b(" + "|".join(NUMBER_WORDS) + r")\b", lambda m: NUMBER_WORDS[m.group(1)], t)


def key_items(sentence: str, names: set[str] | None = None) -> dict[str, list[str]]:
    """{'numbers', 'names', 'dates', 'quotes'} of one answer sentence (citation markers removed).
    names: lowercase proper nouns of the corpus; they count even at the start of a sentence."""
    raw = _CITE.sub(" ", sentence)
    raw = re.sub(r"\*\*|__|`", "", raw)
    items = {"numbers": [], "names": [], "dates": [], "quotes": []}
    for y, mo, d in _ISO.findall(raw):
        if 1 <= int(mo) <= 12:
            items["dates"].append(f"{int(d)} {MONTHS[int(mo) - 1]}")
    raw_wo_iso = _ISO.sub(" ", raw)
    for q in _QUOTED.findall(raw_wo_iso):  # "none of the proposals … are approved": each fragment must occur
        for frag in re.split(r"…|\.\.\.|\[[^\]]*\]", q):
            frag = norm(frag).strip(" .,;:!?'\"")
            if len(frag) >= 3 and frag not in items["quotes"]:
                items["quotes"].append(frag)
    t = _num_text(norm(raw_wo_iso))
    for m in _NUM.finditer(t):
        n = m.group().replace(",", "").replace("−", "-").lstrip("+-")
        if n not in items["numbers"]:
            items["numbers"].append(n)
    starts = {0} | {m.end() for m in re.finditer(r"(?:^\s*[-*•]\s+|^\s*\d+[.)]\s+|[.!?:;]\s+|\(\s*|^)", raw_wo_iso)}
    for m in _WORD.finditer(raw_wo_iso):
        w = re.sub(r"['’]s$", "", m.group().rstrip(".'’"))  # Signal's -> Signal
        low = w.lower()
        if w[0].isupper() and (low in MONTHS or low in _MONTH_ABBR):  # capital: "May" the month, not "may"
            mon = _MONTH_ABBR.get(low, low)
            if mon not in items["names"]:
                items["names"].append(mon)
            continue
        if not w[0].isupper() or low in _COMMON or len(w) < 2:
            continue
        at_start = m.start() in starts or raw_wo_iso[:m.start()].strip() == ""
        if at_start and not (names and low in names) and not _ID.fullmatch(w):
            continue
        if low not in items["names"]:
            items["names"].append(low)
    return items


def _has(text: str, item: str) -> bool:
    return re.search(r"(?<![\w])" + re.escape(item) + r"(?![\w])", text) is not None


def _derived(n: str, pool: list[float]) -> bool:
    """n is |a-b| or a relative change of two numbers in the cited passages: as a percentage to one decimal (10.8,
    33.3), rounded to a whole percent (33), or as a fraction (0.108)."""
    try:
        x = float(n)
    except ValueError:
        return False
    tol = 0.5 if x == int(x) else 0.051
    vals = sorted(set(pool))
    for a in vals:
        for b in vals:
            if a == b:
                continue
            if abs(abs(a - b) - x) < 0.051:
                return True
            if a:
                rel = abs((b - a) / a * 100)
                if abs(rel - x) < tol or (x < 1 and abs(rel / 100 - x) < 0.0051):
                    return True
    return False


def cites(sentence: str) -> list[int]:
    out = []
    for m in _CITE.finditer(sentence):
        out += [int(x) for x in re.split(r"\s*[,;]\s*", m.group(1)) if int(x) not in out]
    return out


def check_sentence(sentence: str, support: dict[int, str], names: set[str] | None = None,
                   inherited: list[int] | None = None) -> dict:
    """inherited: the citations of the next cited sentence in the same paragraph or bullet, used when this sentence
    has none of its own (an answer often cites once at the end of a paragraph)."""
    cited = cites(sentence) or list(inherited or [])
    items = key_items(sentence, names)
    row = {"sentence": sentence, "cited": cited, "inherited": not cites(sentence) and bool(cited), "items": items}
    if not cited:
        row["status"] = "uncited"
        return row
    text = "\n".join(support.get(n, "") for n in cited)
    num_text = _num_text(text)
    pool = _numbers(num_text)
    missing, derived = [], []
    for kind in ("numbers", "names", "dates", "quotes"):
        for it in items[kind]:
            hay = num_text if kind == "numbers" else text
            if kind == "dates":
                d, mon = it.split()
                ok = _has(text, it) or re.search(rf"\b{mon}\s+{d}\b", text) is not None
            else:
                ok = _has(hay, it)
            if ok:
                continue
            if kind == "numbers" and _derived(it, pool):
                derived.append(it)
                continue
            missing.append(f"{kind[:-1]}:{it}")
    found = [f"{k[:-1]}:{it}" for k in ("numbers", "names", "dates", "quotes") for it in items[k]]
    found = [f for f in found if f not in missing and f.split(":", 1)[1] not in derived]
    # a cited passage holding none of the sentence's found items: cited as a block, not for this claim
    weak = [n for n in cited if found and not any(_has(_num_text(support.get(n, "")), f.split(":", 1)[1]) or
                                                 (f.startswith("date:") and _has(support.get(n, ""), f[5:]))
                                                 for f in found)]
    row.update(missing=missing, derived=derived, weak=weak, invalid=[n for n in cited if n not in support])
    n_items = sum(len(v) for v in items.values())
    row["status"] = "unchecked" if n_items == 0 else ("supported" if not missing else "unsupported")
    if row["status"] == "unsupported":
        row["recite"] = [n for n, t in support.items() if n not in cited
                         and all(_has(_num_text(t), it.split(":", 1)[1]) for it in missing)]
    return row


def check_answer(answer: str, parts: list[str], names: set[str] | None = None) -> dict:
    support = parse_parts(parts)
    rows = []
    for para in sentence_groups(answer):
        later: list[int] = []
        checked_para = []
        for s in reversed(para):  # an uncited sentence takes the citations of the next cited one in its paragraph
            later = cites(s) or later
            checked_para.append(check_sentence(s, support, names, inherited=later))
        rows += reversed(checked_para)
    counts = {k: sum(r["status"] == k for r in rows) for k in ("supported", "unsupported", "unchecked", "uncited")}
    checked = counts["supported"] + counts["unsupported"]
    return {"sentences": rows, "counts": counts,
            "unsupported_share": round(counts["unsupported"] / checked, 4) if checked else None,
            "any_unsupported": counts["unsupported"] > 0,
            "weak_citations": sum(len(r.get("weak", [])) for r in rows),
            "any_weak": any(r.get("weak") for r in rows)}


def corpus_names(texts: list[str]) -> set[str]:
    """Lowercase capitalised words that occur mid-sentence in the corpus and never in lowercase (proper nouns)."""
    out, lower = set(), set()
    for t in texts:
        lower |= {w for w in re.findall(r"\b[a-z][\w'-]*", t)}
        for line in t.splitlines():
            line = re.sub(r"^[\s#>*\-\d.|]+", "", line)
            for s in re.split(r"(?<=[.!?:;])\s+", line):
                for m in list(_WORD.finditer(s))[1:]:
                    w = m.group().rstrip(".'’")
                    if w[0].isupper() and w.lower() not in _COMMON and len(w) > 1:
                        out.add(w.lower())
    return out - lower


def spearman(x: list[float], y: list[float]) -> float:
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2 + 1
            i = j + 1
        return r
    rx, ry = ranks(x), ranks(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sx = sum((a - mx) ** 2 for a in rx) ** 0.5
    sy = sum((b - my) ** 2 for b in ry) ** 0.5
    return cov / (sx * sy) if sx and sy else float("nan")
