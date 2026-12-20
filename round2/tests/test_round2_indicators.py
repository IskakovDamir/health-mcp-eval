from round2 import hfa, indicators
from round2.common import CENTRAL_ASIA, COUNTRIES

CANDIDATE = {"code": "X", "entry": "Something", "kind": indicators.REPORTED, "tolerance": {"absolute": 0.1, "relative": 0.1},
             "who": None, "wb": None}  # fmt: skip


def values(spread=1.0):
    return {(c, y): 10.0 + spread * i for i, c in enumerate(COUNTRIES) for y in range(2000, 2015)}


def test_a_good_series_is_chosen():
    result = indicators.assess(CANDIDATE, hfa.Series("X", "X", "u", values()), [])
    assert result["fails_rule"] is None
    assert result["coverage"]["central_asia_years_with_9_references"] == {c: 15 for c in CENTRAL_ASIA}


def test_registered_series_without_comparison_is_left_out():
    candidate = {**CANDIDATE, "kind": indicators.REGISTERED}
    assert indicators.assess(candidate, hfa.Series("X", "X", "u", values()), [])["fails_rule"] == "comparison"


def test_disagreeing_comparison_is_left_out():
    other = {c: v * 1.5 if c[0] in CENTRAL_ASIA else v for c, v in values().items()}
    result = indicators.assess(CANDIDATE, hfa.Series("X", "X", "u", values()), [hfa.Series("W", "W", None, other)])
    assert result["fails_rule"] == "agreement"
    assert result["agreement"][0]["central_asia"] == {"country_years": 75, "agree": 0}


def test_too_few_years_is_left_out():
    short = {c: v for c, v in values().items() if not (c[0] == "TJK" and c[1] > 2004)}
    assert indicators.assess(CANDIDATE, hfa.Series("X", "X", "u", short), [])["fails_rule"] == "coverage"


def test_level_of_the_region_is_enough_is_left_out():
    flat = {c: 10.0 for c in values()}
    assert indicators.assess(CANDIDATE, hfa.Series("X", "X", "u", flat), [])["fails_rule"] == "baseline"


def test_rounding_unit_too_wide_is_left_out():
    small = {c: 0.5 + 0.1 * (hash(c) % 7) for c in values()}
    candidate = {**CANDIDATE, "tolerance": {"absolute": 0.5, "relative": 0.1}}
    assert indicators.assess(candidate, hfa.Series("X", "X", "u", small), [])["fails_rule"] == "rounding"
