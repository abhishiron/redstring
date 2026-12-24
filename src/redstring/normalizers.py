"""Property normalisers: dates to ISO 8601 (relative dates resolved against a reference date), money to amount +
ISO 4217 currency, job titles to canonical roles. Each returns None when it cannot normalise; the raw text is kept."""
import re
from datetime import date, datetime, timedelta

_MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
     "december"])}
_MONTHS |= {m[:3]: i for m, i in list(_MONTHS.items())} | {"sept": 9}
_DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_MON = r"(?P<mon>" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\.?"


def _ref(ref) -> date | None:
    if ref is None or isinstance(ref, date) and not isinstance(ref, datetime):
        return ref
    if isinstance(ref, datetime):
        return ref.date()
    return datetime.fromisoformat(str(ref)).date()


def normalize_date(text: str, ref: date | datetime | str | None = None) -> str | None:
    """'2023-10-02', 'Oct. 2, 2023', '2 October 2023' -> '2023-10-02'; 'October 2023' -> '2023-10'; '2021' -> '2021'.
    Relative forms need ref (the article's publish date): today, yesterday, tomorrow, '(on) Tuesday' (most recent
    Tuesday on or before ref), 'last Tuesday' (strictly before), 'next Tuesday' (strictly after), 'last/this/next
    month|year'. Ambiguous numeric dates (10/02/2023) and vague spans ('last week', 'recently') return None."""
    t = re.sub(r"\s+", " ", text.strip().lower()).rstrip(".")
    t = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", t)
    r = _ref(ref)
    if m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})(?:[t ].*)?", t):
        return date(int(m[1]), int(m[2]), int(m[3])).isoformat()
    if m := re.fullmatch(rf"(?:\w+day,? )?{_MON} (?P<d>\d{{1,2}}),? (?P<y>\d{{4}})", t) or \
            re.fullmatch(rf"(?:\w+day,? )?(?P<d>\d{{1,2}}) {_MON},? (?P<y>\d{{4}})", t):
        return date(int(m["y"]), _MONTHS[m["mon"]], int(m["d"])).isoformat()
    if m := re.fullmatch(rf"{_MON},? (?P<y>\d{{4}})", t):
        return f"{m['y']}-{_MONTHS[m['mon']]:02d}"
    if re.fullmatch(r"(19|20)\d{2}", t):
        return t
    if r is None:
        return None
    if m := re.fullmatch(rf"(?:on )?{_MON} (?P<d>\d{{1,2}})", t) or re.fullmatch(rf"(?:on )?(?P<d>\d{{1,2}}) {_MON}", t):
        d = date(r.year, _MONTHS[m["mon"]], int(m["d"]))
        if d - r > timedelta(days=183):  # 'December 30' in an early-January article is last year
            d = d.replace(year=r.year - 1)
        return d.isoformat()
    rel = {"today": 0, "yesterday": -1, "tomorrow": 1}
    if t in rel:
        return (r + timedelta(days=rel[t])).isoformat()
    if m := re.fullmatch(r"(?:(on|last|this|next) )?(" + "|".join(_DAYS) + ")", t):
        delta = (_DAYS.index(m[2]) - r.weekday()) % 7  # days ahead to the next such weekday (0 = today)
        if m[1] == "next":
            return (r + timedelta(days=delta or 7)).isoformat()
        if m[1] == "this":
            return (r + timedelta(days=_DAYS.index(m[2]) - r.weekday())).isoformat()  # same Mon-Sun week
        back = (7 - delta) % 7  # days back to the most recent such weekday (0 = today)
        if m[1] == "last" and back == 0:
            back = 7
        return (r - timedelta(days=back)).isoformat()
    if m := re.fullmatch(r"(last|this|next) (month|year)", t):
        step = {"last": -1, "this": 0, "next": 1}[m[1]]
        if m[2] == "year":
            return str(r.year + step)
        y, mo = divmod(r.year * 12 + r.month - 1 + step, 12)
        return f"{y}-{mo + 1:02d}"
    return None


_CUR_SYMBOL = {"us$": "USD", "c$": "CAD", "a$": "AUD", "hk$": "HKD", "$": "USD", "€": "EUR", "£": "GBP", "¥": "JPY",
               "₹": "INR", "rs.": "INR", "rs": "INR"}
_CUR_WORD = {"dollars": "USD", "dollar": "USD", "euros": "EUR", "euro": "EUR", "pounds": "GBP", "pound": "GBP",
             "yen": "JPY", "rupees": "INR", "rupee": "INR", "yuan": "CNY"}
_CODES = {"usd", "eur", "gbp", "jpy", "inr", "cny", "cad", "aud", "hkd", "chf"}
_MULT = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mn": 1e6, "mm": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9,
         "billion": 1e9, "t": 1e12, "tn": 1e12, "trillion": 1e12, "lakh": 1e5, "crore": 1e7}
_SYM = "|".join(re.escape(s) for s in sorted(_CUR_SYMBOL, key=len, reverse=True))
_MONEY = re.compile(
    rf"(?:(?<!\w)(?P<pre>{_SYM}|{'|'.join(_CODES)})\s*)?(?P<num>\d[\d,]*(?:\.\d+)?)\s*"
    rf"(?P<mult>{'|'.join(sorted(_MULT, key=len, reverse=True))})?\b\s*"
    rf"(?P<post>{'|'.join(_CODES)}|{'|'.join(_CUR_WORD)})?\b", re.I)


def normalize_money(text: str) -> tuple[float, str] | None:
    """'$26.3 billion' -> (26300000000.0, 'USD'); '€5m', 'GBP 1,200', '500 crore rupees'. None without a currency."""
    for m in _MONEY.finditer(text.strip()):
        pre, post = (m["pre"] or "").lower(), (m["post"] or "").lower()
        cur = _CUR_SYMBOL.get(pre) or (pre.upper() if pre in _CODES else None) or \
            _CUR_WORD.get(post) or (post.upper() if post in _CODES else None)
        if cur:
            amount = float(m["num"].replace(",", "")) * _MULT.get((m["mult"] or "").lower(), 1)
            return round(amount, 2), cur
    return None


_ROLES = {
    "CEO": ["ceo", "chief executive", "chief executive officer", "chief exec"],
    "CFO": ["cfo", "chief financial officer", "finance chief", "finance director"],
    "COO": ["coo", "chief operating officer"],
    "CTO": ["cto", "chief technology officer", "chief technical officer"],
    "CPO": ["cpo", "chief product officer"],
    "president": ["president"],
    "vice president": ["vice president", "vp", "svp", "evp", "senior vice president", "executive vice president"],
    "chair": ["chair", "chairman", "chairwoman", "chairperson", "executive chairman", "board chair"],
    "founder": ["founder", "co-founder", "cofounder", "co founder"],
    "head coach": ["head coach", "coach"],
    "director": ["director", "senior director", "managing director", "executive director"],
    "spokesperson": ["spokesperson", "spokesman", "spokeswoman"],
    "editor": ["editor", "editor-in-chief", "editor in chief"],
}
_ROLE_OF = {alias: role for role, aliases in _ROLES.items() for alias in aliases}
_ROLE_RE = re.compile(r"(?<!\w)(" + "|".join(re.escape(a) for a in sorted(_ROLE_OF, key=len, reverse=True)) + r")(?!\w)")


def normalize_title(text: str) -> str | None:
    """Canonical role in a title phrase: 'OpenAI chief executive' -> 'CEO', 'former co-founder' -> 'founder'.
    Qualifiers (former, interim, acting) are dropped here; extraction records them in claim properties."""
    m = _ROLE_RE.search(re.sub(r"\s+", " ", text.lower()))
    return None if m is None else _ROLE_OF[m[1]]  # longest alias first, so "vice president" beats "president"


_OWNER = re.compile(r"['’]s\s+(?=[A-Z0-9])")  # "Microsoft’s Bing" -> "Bing"
# 's after these words is "us" or "is", not an owner: "Let's Encrypt", "What's New" are whole names
_CONTRACTED = {"let", "it", "that", "what", "here", "there", "who", "where", "how", "he", "she"}


def strip_possessive(name: str, contractions: bool = False) -> str:
    """Entity name without an owner prefix: "Microsoft’s Bing" -> "Bing". A lowercase remainder is a description,
    not a name, so it is left alone ("U.S. government’s antitrust trial"); a bare trailing possessive is kept
    ("McDonald's"). contractions (custom schemas): 's after "Let", "What"... is part of the name ("Let's Encrypt");
    built-in schemas cut it as in Phase 2. Callers keep the original as an alias."""
    # shortcut: also cuts brand names with an inner possessive ("Moody's Analytics" -> "Analytics"); add an
    # exception list if such names show up in the claims.
    name = name.strip()
    for m in _OWNER.finditer(name):
        word = re.search(r"\w+$", name[:m.start()])
        if m.start() and not (contractions and word and word[0].casefold() in _CONTRACTED):
            return name[m.end():]
    return name


_DESCRIPTOR = re.compile(r"^(?:[a-z][a-z’'-]*\s+)+(?=[A-Z0-9])")  # "billionaire Elon Musk"; not "iPhone 15"
_THE = re.compile(r"^the\s+(?=\S)", re.I)


def split_title(name: str) -> tuple[str, str | None]:
    """Person name without a leading job title or descriptor; the title is returned for the role property.
    'Mozilla Senior Director of Content Carolyn O’Hara' -> ('Carolyn O’Hara', 'Mozilla Senior Director of Content');
    'billionaire Elon Musk' -> ('Elon Musk', None). A trailing title ('Sam Altman, CEO') is left alone."""
    title, last = None, None
    for last in _ROLE_RE.finditer(name.lower()):
        pass
    if last:
        # shortcut: "<title> of <one word>" only ("Director of Content"); a longer department stays in the name
        of = re.match(r"\s+of\s+\S+", name[last.end():])
        cut = last.end() + (of.end() if of else 0)
        if re.search(r"[A-Z]", name[cut:]):
            title, name = name[:cut].strip(" ,"), name[cut:].strip(" ,")
    return _DESCRIPTOR.sub("", name), title


def strip_the(name: str) -> str:
    """'The DOJ' -> 'DOJ'. Callers keep the written form as an alias."""
    return _THE.sub("", name.strip()) if len(name.split()) > 1 else name.strip()


_PAREN = re.compile(r"\(([^()\s]{2,10})\)")
_SHORT_FIRST = re.compile(r"(?<!\S)([^()\s]{2,10}) \(([^()]+)\)")  # "JSON (JavaScript Object Notation)"


def _long_form(short: str, before: str) -> str | None:
    """Schwartz & Hearst (2003): the shortest run of words at the end of `before` that contains the short form's
    letters in order, its first letter at the start of a word; None if there is none."""
    s, i = len(short) - 1, len(before) - 1
    while s >= 0:
        c = short[s].lower()
        if not c.isalnum():
            s -= 1
            continue
        while i >= 0 and (before[i].lower() != c or (s == 0 and i > 0 and before[i - 1].isalnum())):
            i -= 1
        if i < 0:
            return None
        i, s = i - 1, s - 1
    return before[before.rfind(" ", 0, i + 1) + 1:]


def abbreviations(text: str) -> dict[str, str]:
    """Short forms the text defines as "Long name (ABC)" or "ABC (Long name)": {"ABC": "Long name"}, the first
    definition of each. The short form has a capital letter and spells the long form (2+ words, at most
    min(len + 5, 2 x len) of them) as above, so "Google (GOOG)", "the deal (2023)", "Alphabet (Google)" or
    "Express (a Node framework)" define nothing. In "ABC (Long name)" the long form is the whole parenthesis, up to
    its first comma or other clause mark."""
    found = []  # (position, short, long or None)
    for m in _PAREN.finditer(text):
        n = min(len(m[1]) + 5, 2 * len(m[1]))
        words = re.split(r"[.;:!?()]", text[max(0, m.start() - 300):m.start()])[-1].split()  # this clause only
        found.append((m.start(), m[1], _long_form(m[1], " ".join(words[-n:]))))
    for m in _SHORT_FIRST.finditer(text):
        inner = " ".join(re.split(r"[.,;:!?]", m[2])[0].split())
        ok = len(inner.split()) <= min(len(m[1]) + 5, 2 * len(m[1])) and _long_form(m[1], inner) == inner
        found.append((m.start(), m[1], inner if ok else None))
    out = {}
    for _, short, long in sorted(found, key=lambda f: f[0]):
        if (short not in out and short[0].isalnum() and any(ch.isupper() for ch in short)
                and long and len(long.split()) >= 2):
            out[short] = long
    return out
