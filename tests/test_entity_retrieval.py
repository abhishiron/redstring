from datetime import date

from research.entity_retrieval import link_entities, norm, parse_dates, parse_sources, source_aliases


def test_norm():
    assert norm("The Verge's") == "verge"
    assert norm("Sam Bankman-Fried") == "sam bankman fried"


def test_parse_dates():
    assert parse_dates("the TechCrunch report on October 7, 2023") == [(date(2023, 10, 6), date(2023, 10, 8))]
    assert parse_dates("between November 9, 2023, and December 21, 2023?")[0] == (date(2023, 11, 8), date(2023, 12, 22))
    assert parse_dates("published in October 2023") == [(date(2023, 10, 1), date(2023, 10, 31))]
    assert parse_dates("on October 14th after") == [(date(2023, 10, 13), date(2023, 10, 15))]
    assert parse_dates("Did Apple win?") == []


def test_parse_sources():
    a = source_aliases({"The Verge", "The Independent - Life and Style", "The Independent - Sports",
                        "Cnbc | World Business News Leader"})
    assert parse_sources("Did 'The Independent - Life and Style' and The Verge", a)[0] == \
        {"The Independent - Life and Style", "The Verge"}
    assert parse_sources("as The Independent reported", a)[0] == {"The Independent - Life and Style", "The Independent - Sports"}
    assert parse_sources("the Cnbc | World Business News Leader report", a)[0] == {"Cnbc | World Business News Leader"}
    assert parse_sources("as The Verge said", a)[1] == "as " + " " * len("The Verge") + " said"


def test_link_entities():
    names = ["sam bankman fried", "ftx", "apple", "google", "ebay"]
    got = link_entities("Did Sam Bankman-Fried run FTX, and did Google pay apple?", names, set(names))
    assert {g["entity"] for g in got} == {"sam bankman fried", "ftx", "google"}  # lowercase 'apple' is not a name
    assert link_entities("Did eBay fees rise?", names, set(names))[0]["entity"] == "ebay"
    assert link_entities("Was Sam Bankman Fryed charged?", names, set(names))[0]["entity"] == "sam bankman fried"


def test_publish_dates_only():
    q = "Did the TechCrunch report published on October 7, 2023 say the drug was approved as of July 2023?"
    assert parse_dates(q, publish_only=True) == [(date(2023, 10, 6), date(2023, 10, 8))]
    assert len(parse_dates(q)) == 2
    assert parse_dates("hardware available starting November 16th", publish_only=True) == []


def test_config_label():
    from research.entity_retrieval import Config
    assert Config().label() == "hybrid"
    assert Config(cap=2, dates="boost", date_boost=1, idf=1).label() == "hybrid[cap=2,boost=1,idf=1]"


def test_decompose_windows():
    from redstring.retrieval import publish_windows as _windows
    w, bad = _windows([{"value": "2023-10-07", "kind": "publish"}, {"value": "2023-07", "kind": "content"},
                       {"value": "2023-11", "kind": "publish"}, {"value": "2023-11-09..2023-12-21", "kind": "publish"},
                       {"value": "soon", "kind": "publish"}])
    assert w == [(date(2023, 10, 6), date(2023, 10, 8)), (date(2023, 11, 1), date(2023, 11, 30)),
                 (date(2023, 11, 8), date(2023, 12, 22))]
    assert bad == ["soon"]


def test_leaked_entities():
    from redstring.decompose import leaked_entities
    q = "Did The Verge's report on Sam Bankman-Fried say the company that sued Epic lost?"
    sub = {"entities": ["Sam Bankman-Fried", "the Verge", "Epic", "Apple", "company"]}
    assert leaked_entities(sub, q) == ["Apple"]
    assert leaked_entities({"entities": ["Bank"]}, q) == ["Bank"]  # whole words only
