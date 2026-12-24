"""redstring extract with a custom schema (user feedback, 24 Dec): built-in prompts unchanged byte for byte; custom
prompts with type descriptions and the schema's own description; wrapped PDF lines kept as one sentence; "Let's
Encrypt" and Unicode hyphens; "Long name (ABC)" and "ABC (Long name)" merged; rejection reasons printed. Fake LLM,
fake embeddings."""
import importlib.util
import json
import re
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from redstring import cli, llm, vector
from redstring.api import Redstring
from redstring.claims import Claim, Entity
from redstring.extract import _entity, entity_prompt, system_prompt
from redstring.extract_folder import _jobs, defined_names
from redstring.grounding import check, evidence_at, join_wrapped_lines, sentence_spans
from redstring.llm import sha256
from redstring.normalizers import abbreviations, strip_possessive
from redstring.schema import SCHEMA_DIR, Schema, load_schema

ROOT = Path(__file__).resolve().parents[1]
# sha256 of the prompts as of 0.5.1 (Phase 2 / Re-DocRED runs): extract-v4 cache keys and results depend on them
PHASE2_PROMPTS = {
    ("news", "news articles", False): "ec3ecae1c765aa53b5fa9a0b0491e0f9b32988848cf2de476f86ae3e7525cf7a",
    ("news", "news articles", True): "f1fcefad7e4d8c062fecab87828fcd30b8d79d2e4e56fc690c0d64f52f6bf915",
    ("redocred", "Wikipedia articles", False): "01940fd4775bf6124180d24d8b0199a514af706d23ff105eeedec66e99880ea9",
    ("redocred", "Wikipedia articles", True): "51a08666965419ad4d63b0f571187babf6ad91f9df8553c64467a1913ad03c8d",
}
PHASE2_ENTITY_PROMPTS = {
    ("news", "news articles"): "bbcea74f8e24aeff99f5730e22d1ac2913e8836e108a20dd1176945a46f7ff7f",
    ("redocred", "Wikipedia articles"): "f15ca534f77e8a897b92b298047a1298ab8b7d0098077520391f1753a5870d7a",
}


@pytest.fixture
def tech(tmp_path) -> Path:
    """The example schema of docs/cli.md, saved as the docs tell the user to."""
    doc = (ROOT / "docs" / "cli.md").read_text(encoding="utf-8")
    p = tmp_path / "tech-notes.yaml"
    p.write_text(re.search(r"```yaml\n(name: tech-notes.*?)```", doc, re.S)[1], encoding="utf-8")
    return p


# -- 1. built-in prompts: byte-identical -------------------------------------------------------------------------
def test_builtin_prompts_are_byte_identical_to_phase2():
    for (name, domain, exhaustive), want in PHASE2_PROMPTS.items():
        assert sha256(system_prompt(load_schema(name), domain, exhaustive=exhaustive)) == want, (name, exhaustive)
    for (name, domain), want in PHASE2_ENTITY_PROMPTS.items():
        assert sha256(entity_prompt(load_schema(name), domain)) == want, name


def test_builtin_means_loaded_from_the_package(tech):
    assert load_schema("news").builtin and load_schema("redocred").builtin
    assert load_schema(SCHEMA_DIR / "news.yaml").builtin  # the same file by path
    assert not load_schema(tech).builtin
    assert not Schema(name="x", entity_types={"a": ""}, relations={"r": {"description": ""}}).builtin


# -- 2. custom prompt ----------------------------------------------------------------------------------------------
def test_custom_prompt_sends_type_descriptions_and_the_schemas_description(tech):
    s = load_schema(tech)
    for text in (system_prompt(s), system_prompt(s, exhaustive=True), entity_prompt(s)):
        assert text.startswith("The documents: Facts from study notes and technical documentation.\n")
        assert "Entity types (t: only these are allowed):\n" in text
        for t, desc in s.entity_types.items():
            assert f"\n{t}: {desc}\n" in text + "\n"
        assert "news" not in text and "outlet" not in text
    sp = system_prompt(s)
    assert "uses (tool|concept>tool|concept): is built on, calls or requires" in sp
    assert "is_a (tool|concept>tool|concept): is a kind of" in sp
    assert "part_of (tool|concept>tool|concept|org): is a module or feature of" in sp
    assert "created_by (tool|concept>person|org): was made by\n" in sp
    assert "owned_by (tool|concept>person|org): is owned or maintained by" in sp
    assert "stated/reported" not in sp  # this schema has neither relation
    with_stated = Schema(name="m", description="Meeting minutes.", entity_types={"person": "a named human"},
                         relations={"stated": {"description": "said", "subject": ["person"], "object": ["person"]}})
    assert "stated/reported need the speaker" in system_prompt(with_stated)
    untyped = Schema(name="u", entity_types={"term": "a defined term"}, relations={"means": {"description": "defines"}})
    up = system_prompt(untyped)
    assert up.startswith("Extract every fact in these documents") and "term: a defined term" in up
    assert "Relations:\nmeans: defines" in up


# -- 3. wrapped PDF lines ------------------------------------------------------------------------------------------
SAMPLE = """3.2 Certificate issuance
Let's Encrypt issues certificates through the ACME protocol, which lets a client prove
control of a domain without any manual step. The client then installs the certificate
and renews it every sixty days.
Key points:
- Certificates are valid for 90 days and the
  client renews them automatically.
- Revocation uses OCSP.
Provider   Validity   Price
Let's Encrypt   90 days   free
    certbot certonly --webroot -w /var/www -d example.com
def renew():
RESULTS
The Certificate Transparency logs record every certificate that a public authority
issues, so a domain owner can watch for certificates issued without permission."""


def test_wrapped_lines_join_but_headings_lists_tables_and_code_do_not():
    j = join_wrapped_lines(SAMPLE)
    assert len(j) == len(SAMPLE) and join_wrapped_lines(SAMPLE.replace("\n", "\r\n")).count("\n") == j.count("\n")
    sents = [j[s:e] for s, e in sentence_spans(j)]
    assert sents == [
        "3.2 Certificate issuance",
        "Let's Encrypt issues certificates through the ACME protocol, which lets a client prove control of a domain "
        "without any manual step.",
        "The client then installs the certificate and renews it every sixty days.",
        "Key points:",
        "- Certificates are valid for 90 days and the   client renews them automatically.",  # a wrapped list item
        "- Revocation uses OCSP.",
        "Provider   Validity   Price",
        "Let's Encrypt   90 days   free",
        "certbot certonly --webroot -w /var/www -d example.com",
        "def renew():",
        "RESULTS",
        "The Certificate Transparency logs record every certificate that a public authority issues, so a domain owner "
        "can watch for certificates issued without permission.",
    ]


# Lines of prose that start with a word code also starts with, or name a call: each wraps onto the next line.
PROSE = """The browser sends each request to the web server and then waits for an answer
from the server before it draws the page again for the person who asked.
In Express, whatever the handler sends becomes the reply, so a handler does not
return a value but calls a method on the reply object, which ends the request.
Older React tutorials still teach the lifecycle methods that were part of
class components, even though hooks are now the usual way to write them.
HTTPS needs a certificate, and the certificate holds one half of a pair of
public and private keys that the browser uses to check who the server is.
Pages that only a signed-in user may open are what the course notes call
private routes, and the router checks the session before it shows them.
When the session has expired, the app should send the user to the login page and
let the router remember the page that was asked for, so it can go back there.
To ask the server for data without reloading the page, call the function
fetch() from a script and wait for the promise that it gives back to settle."""


def test_prose_that_starts_like_code_is_joined_but_real_code_is_not():
    lines = PROSE.split("\n")
    j = join_wrapped_lines(PROSE)
    assert [j[s:e] for s, e in sentence_spans(j)] == [f"{a} {b}" for a, b in zip(lines[::2], lines[1::2])]
    lead = "The notes build the smallest server step by step, and the next line shows"
    for code in ("from flask import Flask", "return res.json(data);", "let count = 0;", "class User(db.Model):",
                 "private int count;", "public static void main(String[] args) {", "items = fetch()",
                 "fetch('/api/users').then(r => r.json())", "def renew():"):
        text = f"{lead}\n{code}\nthe line that comes after it in the same listing"
        assert join_wrapped_lines(text) == text, code


# -- folder with a fake LLM ----------------------------------------------------------------------------------------
@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr(vector, "embed_passages",
                        lambda texts, batch_size=32: np.ones((len(texts), vector.DIM), dtype=np.float32) / vector.DIM**.5)
    for k in ("REDSTRING_PROVIDER", "REDSTRING_MODEL", "REDSTRING_CACHE_ONLY", "REDSTRING_CACHE", "GROQ_API_KEY",
              "OPENROUTER_API_KEY", "REDSTRING_BASE_URL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("WANDB_API_KEY", "k")
    monkeypatch.setenv("WANDB_PROJECT", "t/p")
    state = SimpleNamespace(calls=[], items=lambda system, user: [])

    def client(provider):
        def create(model, messages, **kw):
            state.calls.append(messages)
            text = json.dumps({"c": state.items(messages[0]["content"], messages[1]["content"])})
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
                                   usage=SimpleNamespace(model_dump=lambda: {"prompt_tokens": 10, "completion_tokens": 5}),
                                   model=model)
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    monkeypatch.setattr(llm, "_client", client)
    return state


def _pdf(path: Path, lines: list[str]):
    pytest.importorskip("pypdf")
    spec = importlib.util.spec_from_file_location("make_fixtures", ROOT / "tests" / "fixtures" / "loaders" / "make_fixtures.py")
    mf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mf)
    esc = [ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for ln in lines]
    path.write_bytes(mf.text_pdf([esc]))


PDF_LINES = ["Certificate notes",
             "Let's Encrypt issues free certificates through the ACME protocol, and certbot",
             "renews them automatically every sixty days for each domain it manages here.",
             "- Revocation uses OCSP."]


def _numbered(user: str) -> list[str]:
    return re.findall(r"^\[\d+\] (.*)$", user, re.M)


def test_pdf_wrapped_sentence_is_one_sentence_for_custom_schemas_only(fake, tmp_path, tech):
    for name in ("news", "custom"):
        (tmp_path / name).mkdir()
        _pdf(tmp_path / name / "notes.pdf", PDF_LINES)
        Redstring(tmp_path / name).index()
    joined = ("Let’s Encrypt issues free certificates through the ACME protocol, and certbot renews them "
              "automatically every sixty days for each domain it manages here.")  # pypdf reads ' as ’

    def items(system, user):
        n = next(i for i, s in enumerate(_numbered(user), 1) if s.startswith("Let’s Encrypt"))
        return [{"e": [n], "s": {"n": "Let’s Encrypt", "t": "tool", "a": []}, "r": "uses",
                 "o": {"n": "ACME", "t": "concept", "a": []}, "status": "asserted", "p": [], "k": 0.9}]
    fake.items = items
    Redstring(tmp_path / "news", provider="wandb").extract()
    system, user = fake.calls[-1][0]["content"], fake.calls[-1][1]["content"]
    assert sha256(system) == PHASE2_PROMPTS[("news", "news articles", False)]  # what the package sends for news
    assert joined not in _numbered(user) and PDF_LINES[1].replace("'", "’") in _numbered(user)  # as in Phase 2

    rs = Redstring(tmp_path / "custom", provider="wandb")
    plain, unwrapped = (_jobs(rs.store(), tmp_path / "custom", unwrap=u)[0][0]["body"] for u in (False, True))
    assert "certbot\nrenews" in plain and "certbot renews" in unwrapped and len(plain) == len(unwrapped)
    r = rs.extract(schema=str(tech))
    user = fake.calls[-1][1]["content"]
    assert joined in _numbered(user) and r.claims == 1
    (c,) = rs.claims()
    assert c["evidence"] == joined and (c["subject"], c["object"]) == ("Let’s Encrypt", "ACME")  # not "Encrypt"
    from redstring.ingest import file_text
    f = tmp_path / "custom" / "notes.pdf"
    original = file_text(f, f.read_bytes())[0]  # offsets still point at the extracted text: newline vs space only
    assert original[c["evidence_start"]:c["evidence_end"]].replace("\n", " ") == joined


# -- 4. "Let's Encrypt", Unicode hyphens ---------------------------------------------------------------------------
def test_contraction_stays_in_the_name_for_custom_schemas():
    assert strip_possessive("Let's Encrypt", contractions=True) == "Let's Encrypt"
    assert strip_possessive("Let’s Encrypt", contractions=True) == "Let’s Encrypt"
    assert strip_possessive("Microsoft’s Bing", contractions=True) == "Bing"  # an owner is still cut
    assert strip_possessive("Let's Encrypt's CA", contractions=True) == "CA"
    assert strip_possessive("Let's Encrypt") == "Encrypt"  # built-in schemas: Phase 2 behaviour
    raw = {"n": "Let's Encrypt", "t": "org", "a": []}
    assert _entity(raw, None, custom=True)[0].name == "Let's Encrypt" and _entity(raw, None)[0].name == "Encrypt"


def test_unicode_hyphens_match_for_custom_schemas_only():
    text = "Acme released the Wi\u2011Fi 7 Router in May, with X.509\u2010based setup."
    claim = Claim(subject=Entity(name="Acme", type="org"), relation="released",
                  object=Entity(name="Wi-Fi 7 Router", type="product"), evidence=evidence_at("d", text, 0, len(text)),
                  confidence=0.9, prompt_version="t", model="m")
    custom = Schema(name="c", grounding="loose", entity_types={"org": "", "product": ""},
                    relations={"released": {"description": "", "subject": ["org"], "object": ["product"]}})
    assert check(claim, text, custom) is None
    assert check(claim, text, load_schema("news")) == "object_not_in_document"  # unchanged for built-ins


# -- 5. "Long name (ABC)" ------------------------------------------------------------------------------------------
def test_abbreviations_need_a_real_definition():
    text = ("The Certificate Transparency (CT) logs. We use Transport Layer\nSecurity (TLS). Google (GOOG) rose; "
            "the deal (2023); Alphabet (Google); JavaScript Object Notation (JSON); Kubernetes (K8s).")
    assert abbreviations(text) == {"CT": "Certificate Transparency", "TLS": "Transport Layer Security",
                                   "JSON": "JavaScript Object Notation"}
    d = defined_names("Certificate Transparency (CT) logs certificates.")
    assert d["ct"] == d["certificate transparency"] == d["certificate transparency ct"] == \
        ("certificate transparency", "Certificate Transparency (CT)")
    assert "transparency" not in d and "google" not in defined_names("Google (GOOG) rose.")


def test_short_form_first_needs_the_same_real_definition():
    text = ("JSON (JavaScript Object Notation) is text. DOM (Document Object Model, the page tree) changes. "
            "Express (a Node framework) runs. React (see chapter 4). HTTP (port 80). Google (the search company) "
            "grew. SQL (Structured Query Language) and later SQL (Some Query Lingo). XML (the markup language).")
    assert abbreviations(text) == {"JSON": "JavaScript Object Notation", "DOM": "Document Object Model",
                                   "SQL": "Structured Query Language"}  # the first definition wins
    assert defined_names("JSON (JavaScript Object Notation) stores data.")["json"] == \
        ("javascript object notation", "JavaScript Object Notation (JSON)")


def test_defined_abbreviation_and_long_name_are_one_entity(fake, tmp_path, tech):
    (tmp_path / "ct.md").write_text("Certificate Transparency (CT) records every public certificate. CT uses Merkle "
                                    "trees. Google created Certificate Transparency. Express and Express.js differ.\n",
                                    encoding="utf-8")
    Redstring(tmp_path).index()

    def it(e, s, st, r, o, ot):
        return {"e": [e], "s": {"n": s, "t": st, "a": []}, "r": r, "o": {"n": o, "t": ot, "a": []},
                "status": "asserted", "p": [], "k": 0.9}
    fake.items = lambda system, user: [it(2, "CT", "concept", "uses", "Merkle trees", "concept"),
                                       it(3, "Certificate Transparency", "concept", "created_by", "Google", "org"),
                                       it(4, "Express", "tool", "alternative_to", "Express.js", "tool")]
    rs = Redstring(tmp_path, provider="wandb")
    assert rs.extract(schema=str(tech)).claims == 3
    ents = {e["name"]: e["claims"] for e in rs.entities()}
    assert ents["Certificate Transparency (CT)"] == 2 and "CT" not in ents and "Certificate Transparency" not in ents
    assert "Express" in ents and "Express.js" in ents  # similar names are not merged
    from redstring.tools import Tools
    found = Tools(Redstring(tmp_path, read_only=True)).resolve_entity("CT").entities
    assert found[0].name == "Certificate Transparency (CT)"


@pytest.mark.parametrize("define", ["{long} ({short})", "{short} ({long})"])
def test_a_short_form_is_merged_only_by_its_own_documents_definition(fake, tmp_path, tech, define):
    (tmp_path / "a.md").write_text(define.format(long="Certificate Transparency", short="CT") + " records every public "
                                   "certificate. CT uses Merkle trees for its public logs.\n", encoding="utf-8")
    (tmp_path / "b.md").write_text(define.format(long="Computed Tomography", short="CT") + " builds images from many "
                                   "X-ray slices. CT uses a rotating gantry around the patient.\n", encoding="utf-8")
    (tmp_path / "c.md").write_text("Our checklist mentions CT only once. CT uses a shared dashboard for every "
                                   "team member.\n", encoding="utf-8")
    Redstring(tmp_path).index()
    objects = {"Certificate Transparency": "Merkle trees", "Computed Tomography": "rotating gantry",
               "Our checklist": "shared dashboard"}

    def items(system, user):
        obj = next(o for k, o in objects.items() if k in user)
        return [{"e": [2], "s": {"n": "CT", "t": "concept", "a": []}, "r": "uses",
                 "o": {"n": obj, "t": "concept", "a": []}, "status": "asserted", "p": [], "k": 0.9}]
    fake.items = items
    rs = Redstring(tmp_path, provider="wandb")
    assert rs.extract(schema=str(tech)).claims == 3
    by_doc = {c["path"]: c["subject"] for c in rs.claims()}
    assert by_doc == {"a.md": "Certificate Transparency (CT)", "b.md": "Computed Tomography (CT)", "c.md": "CT"}
    assert len({e["name"] for e in rs.entities()} & set(by_doc.values())) == 3  # three entities, none merged


# -- 6. rejection reasons ------------------------------------------------------------------------------------------
def test_extract_prints_rejection_reasons_with_counts(fake, tmp_path, tech, monkeypatch, capsys):
    (tmp_path / "a.md").write_text("Flask uses Werkzeug for routing and Jinja for its HTML templates.\n", encoding="utf-8")
    Redstring(tmp_path).index()

    def it(r="uses", o="Werkzeug", e=1):
        return {"e": [e], "s": {"n": "Flask", "t": "tool", "a": []}, "r": r, "o": {"n": o, "t": "tool", "a": []},
                "status": "asserted", "p": [], "k": 0.9}
    fake.items = lambda system, user: [it(), it(r="depends_on"), it(r="depends_on"), it(o="Django"), it(e=9)]
    monkeypatch.chdir(tmp_path)
    assert cli.main(["extract", "--yes", "--schema", str(tech)]) == 0
    out = capsys.readouterr().out
    assert "1 claims kept, 4 rejected" in out
    assert re.search(r"Rejected, by reason:\n\s+2\s+unknown_relation:depends_on\n", out)
    assert re.search(r"\n\s+1\s+object_not_in_document\n", out) and re.search(r"\n\s+1\s+bad_sentence_id", out)
