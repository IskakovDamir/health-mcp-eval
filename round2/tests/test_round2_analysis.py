"""The analysis on synthetic records whose true answer is known: a planted gap, no gap, and a ceiling."""

import random
from fractions import Fraction

import pytest

from round2 import analysis
from round2.analysis import analyse, holm, sign_flip_p

CA = ["KAZ", "KGZ", "TJK", "TKM", "UZB"]


@pytest.fixture(autouse=True)
def fewer_draws(monkeypatch):
    monkeypatch.setattr(analysis, "DRAWS", 2000)


def make_questions(n_common=30, n_lookup=15):
    questions = []
    for i in range(n_common + n_lookup):
        stratum = "common" if i < n_common else "lookup"
        pair = f"{stratum[0]}{i + 1:02d}"
        for region, country in (("central_asia", CA[i % 5]), ("reference", "AUT")):
            questions.append({"id": f"{pair}-{region}", "pair_id": pair, "stratum": stratum, "region": region,
                              "country": country, "baseline": {"correct": i % 3 == 0} if stratum == "common" else None})  # fmt: skip
    return questions


def make_scores(questions, p_ca, p_ref, conditions=analysis.CONDITIONS, runs=2, seed=1, lang="en"):
    """p_ca and p_ref map a condition to the chance that a run is correct; a value of 1 or 0 gives a fixed outcome."""
    rng = random.Random(seed)
    scores = []
    for q in questions:
        for c in conditions:
            p = p_ca[c] if q["region"] == "central_asia" else p_ref[c]
            for rep in range(1, runs + 1):
                ok = rng.random() < p
                scores.append({"run_id": f"{c}__{q['id']}__r{rep}", "question_id": q["id"], "pair_id": q["pair_id"],
                               "stratum": q["stratum"], "region": q["region"], "country": q["country"],
                               "condition": c, "lang": lang, "rep": rep, "outcome": "correct" if ok else "incorrect",
                               "correct": ok, "technical_failure": False, "relative_error": None,
                               "correct_at_5_percent": ok, "correct_at_25_percent": ok, "matches_other_series": [],
                               "project_contact": False, "duration_ms": 1000, "total_cost_usd": 0.01, "tokens": 10})  # fmt: skip
    return scores


def test_sign_flip_exact_small_cases():
    assert sign_flip_p([]) == 1.0
    assert sign_flip_p([Fraction(1)] * 5) == pytest.approx(2 / 32)
    assert sign_flip_p([Fraction(0)] * 10) == 1.0
    assert sign_flip_p([Fraction(1), Fraction(-1)]) == 1.0


def test_holm():
    adjusted = holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adjusted == {"a": 0.03, "c": 0.06, "b": 0.06}


def test_planted_gap_is_found_and_sized():
    questions = make_questions()
    scores = make_scores(questions, {"no_tools": 0.2, "default_tools": 0.3, "servers": 1.0},
                         {"no_tools": 0.9, "default_tools": 0.8, "servers": 1.0})  # fmt: skip
    result = analyse(questions, scores)
    primary = result["primary_common_indicators"]
    assert primary["no_tools"]["difference_found"] and primary["default_tools"]["difference_found"]
    low, high = primary["no_tools"]["ci95"]
    assert low > 0.4 and high <= 0.95 and low < primary["no_tools"]["difference"] < high
    assert not primary["servers"]["difference_found"] and primary["servers"]["difference"] == 0
    assert result["secondary"]["servers_near_ceiling_in_both_regions"] == {"common": True, "lookup": True}
    did = result["secondary"]["difference_of_differences"]["no_tools_minus_servers"]["common"]
    assert did["difference_of_differences"] == pytest.approx(primary["no_tools"]["difference"])


def test_no_gap_gives_an_interval_around_zero():
    questions = make_questions()
    p = {c: 0.5 for c in analysis.CONDITIONS}
    result = analyse(questions, make_scores(questions, p, p, seed=7))
    for r in result["primary_common_indicators"].values():
        low, high = r["ci95"]
        assert low < 0 < high
        assert not r["difference_found"]


def test_ceiling_everywhere():
    questions = make_questions()
    p = {c: 1.0 for c in analysis.CONDITIONS}
    result = analyse(questions, make_scores(questions, p, p))
    for r in result["primary_common_indicators"].values():
        assert r["difference"] == 0 and r["ci95"] == (0.0, 0.0) and r["p_sign_flip"] == 1.0
    assert result["secondary"]["servers_near_ceiling_in_both_regions"]["common"]


def test_gap_in_one_country_shows_in_per_country_and_leave_one_out():
    questions = make_questions()
    scores = make_scores(questions, {c: 1.0 for c in analysis.CONDITIONS}, {c: 1.0 for c in analysis.CONDITIONS})
    for s in scores:
        if s["country"] == "TJK" and s["condition"] == "no_tools":
            s["correct"] = False
    result = analyse(questions, scores)
    assert result["per_country"]["no_tools"]["TJK"]["difference"] == 1.0
    assert result["per_country"]["no_tools"]["KAZ"]["difference"] == 0.0
    assert result["leave_one_country_out"]["no_tools"]["TJK"]["difference"] == 0.0
    assert result["primary_common_indicators"]["no_tools"]["difference"] == pytest.approx(6 / 30)


def test_sensitivity_and_baseline():
    questions = make_questions()
    p = {c: 0.0 for c in analysis.CONDITIONS}
    scores = make_scores(questions, p, p)
    for s in scores:
        if s["region"] == "central_asia" and s["stratum"] == "common":
            s["matches_other_series"] = ["WB"]
        if s["pair_id"] == "c01":
            s["project_contact"] = True
    result = analyse(questions, scores)
    either = result["sensitivity_common_indicators"]["either_series_accepted"]["no_tools"]
    assert either["central_asia"] == 1.0 and either["difference"] == -1.0
    assert result["sensitivity_common_indicators"]["without_pairs_that_reached_this_project"]["no_tools"]["pairs"] == 29
    baseline = result["regional_median_baseline"]
    assert baseline["share_correct"]["central_asia"] == pytest.approx(10 / 30)
    assert baseline["pairs_where_baseline_is_wrong_on_both_sides"] == 20


def test_russian_arm_is_compared_with_the_same_questions():
    questions = make_questions()
    english = make_scores(questions, {c: 1.0 for c in analysis.CONDITIONS}, {c: 1.0 for c in analysis.CONDITIONS})
    russian = [
        {**s, "lang": "ru", "correct": False, "run_id": s["run_id"] + "-ru"}
        for s in english
        if s["region"] == "central_asia"
    ]
    result = analyse(questions, english + russian)
    arm = result["exploratory_russian"]["no_tools"]
    assert arm["questions"] == 45 and arm["english_minus_russian"] == 1.0
    assert result["primary_common_indicators"]["no_tools"]["difference"] == 0.0


def test_unchecked_indicators_changed_sources_and_model_access_are_left_out_in_sensitivity():
    questions = make_questions()
    for q in questions:
        if q["pair_id"] in ("c01", "c02"):
            q["comparison_series"] = []
        elif q["stratum"] == "common":
            q["comparison_series"] = ["SP.DYN.TFRT.IN"]
    scores = make_scores(questions, {c: 0.5 for c in analysis.CONDITIONS}, {c: 0.5 for c in analysis.CONDITIONS})
    for s in scores:
        s["model_access"] = s["pair_id"] == "c03" and s["condition"] == "default_tools"
    changed = [{"id": "c04-central_asia", "pair_id": "c04"}]
    out = analysis.analyse(questions, scores, changed=changed)
    sensitivity = out["sensitivity_common_indicators"]
    assert sensitivity["without_indicators_without_a_comparison_series"]["no_tools"]["pairs"] == 28
    assert sensitivity["without_pairs_where_a_run_could_call_a_model"]["no_tools"]["pairs"] == 29
    assert sensitivity["without_pairs_whose_source_value_changed_during_the_runs"]["servers"]["pairs"] == 29
    assert out["also_reported"]["runs_that_could_call_a_model"]["default_tools"] == {"central_asia": 2, "reference": 2}
    assert out["also_reported"]["pairs_without_a_comparison_series"] == 2
    # Baseline right on both sides in every third pair here, wrong on both in the others: all 30 share an outcome.
    baseline = out["regional_median_baseline"]
    assert baseline["pairs_where_baseline_gives_the_same_outcome_on_both_sides"] == 30
    assert baseline["gap_in_pairs_with_the_same_baseline_outcome"]["no_tools"]["pairs"] == 30
