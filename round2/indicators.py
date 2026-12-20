# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx>=0.27", "certifi>=2024.2.2"]
# ///
"""Choose the common indicators by stated rules and write indicators.json with the numbers behind each decision.

Usage: ROUND2_CACHE=<folder> uv run round2/indicators.py

The candidates are the series of WHO/Europe's European Health for All database that measure an entry of WHO's "2018
Global Reference List of 100 Core Health Indicators (plus health-related SDGs)" (WHO/HIS/IER/GPM/2018.1). The rules
are in RULES below and are applied in that order; a candidate that fails keeps all its numbers in the file.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from round2 import hfa  # noqa: E402
from round2.common import CENTRAL_ASIA, COUNTRIES, REFERENCE, now, within  # noqa: E402

MIN_REFERENCES_IN_YEAR = 9
MIN_REFERENCES = 15
MIN_YEARS = 8
MIN_AGREEMENT = 0.5
MIN_USABLE_YEARS = 3
MAX_UNIT_SHARE = 0.25
MAX_BASELINE = 2 / 3
MAX_SERIES_PER_ENTRY = 2
RULES = {
    "concept": "The series measures the entry of WHO's list of 100 core health indicators that it stands for. Maternal "
    "mortality is left out by the design, because its Western European values are too small and unstable.",
    "comparison": "A series of registered deaths or registered cases needs a second published series to be compared "
    "with, because a gap between registration and estimates is the trap this list has to avoid.",
    "coverage": f"From {hfa.FIRST_YEAR} on, every Central Asian country has at least {MIN_YEARS} years in which at "
    f"least {MIN_REFERENCES_IN_YEAR} of the 18 reference countries also have a value, and at least {MIN_REFERENCES} "
    "reference countries have a value in some year.",
    "agreement": "In each region the series agrees within its tolerance with every comparison series (WHO/Europe's "
    "other series of the same quantity, and the World Bank's published version) in at least half of the country-years "
    "that both hold.",
    "usable_years": f"After the country-years that disagree with a comparison series are dropped, every Central Asian "
    f"country still has at least {MIN_USABLE_YEARS} years.",
    "rounding": "The rounding unit is wider than 10 % of the value in at most a quarter of the country-years of each "
    "region (checked for series with a relative tolerance).",
    "baseline": "The median of the other countries of the region is within the tolerance in at most two thirds of the "
    "country-years of each region, so that an answer needs more than the level of the region.",
    "one_concept": f"At most {MAX_SERIES_PER_ENTRY} series stand for one entry of WHO's list. When more pass, the ones "
    "with values for more reference countries stay, then the order below.",
}
REPORTED = "reported"
RECORDED = "recorded"  # recorded consumption, from production, trade and sales data (WHO/Europe's note on HFA_426)
ESTIMATED = "estimated"
REGISTERED = "registered"  # registered deaths or registered cases of disease
WIDE = {"relative": 0.10}


def rel(unit: float) -> dict[str, float]:
    return {"absolute": unit, "relative": 0.10}


# code, entry of WHO's list, kind of series, tolerance, other WHO/Europe series, World Bank (code, scale, offset)
CANDIDATES: list[dict[str, Any]] = [
    {"code": c, "entry": e, "kind": k, "tolerance": t, "who": w, "wb": b}
    for c, e, k, t, w, b in [
        ("HFA_43", "Life expectancy at birth", REGISTERED, {"absolute": 1.0}, "HFA_70", ("SP.DYN.LE00.IN", 1, 0)),
        ("HFA_61", "Under-five mortality rate", REGISTERED, rel(0.5), "HFA_64", ("SH.DYN.MORT", 1, 0)),
        ("HFA_74", "Infant mortality rate", REGISTERED, rel(0.5), "HFA_73", ("SP.DYN.IMRT.IN", 1, 0)),
        ("HFA_77", "Neonatal mortality rate", REGISTERED, rel(0.5), None, ("SH.DYN.NMRT", 1, 0)),
        ("HFA_82", "Stillbirth rate", REGISTERED, rel(0.5), None, None),
        ("HFA_176", "Suicide rate", REGISTERED, rel(0.5), None, ("SH.STA.SUIC.P5", 1, 0)),
        ("HFA_167", "Death rate due to road traffic injuries", REGISTERED, rel(0.5), None, ("SH.STA.TRAF.P5", 1, 0)),
        ("HFA_185", "Mortality rate due to homicide", REGISTERED, rel(0.5), None, ("VC.IHR.PSRC.P5", 1, 0)),
        ("HFA_25", "Total fertility rate", REPORTED, rel(0.1), None, ("SP.DYN.TFRT.IN", 1, 0)),
        ("HFA_305", "TB notification rate", REGISTERED, rel(0.5), "HFA_307", ("SH.TBS.INCD", 1, 0)),
        ("HFA_307", "TB incidence rate", ESTIMATED, rel(0.5), "HFA_305", ("SH.TBS.INCD", 1, 0)),
        ("HFA_318", "Hepatitis B incidence", REGISTERED, rel(0.1), None, None),
        ("HFA_357", "Cancer incidence, by type of cancer", REGISTERED, rel(1.0), None, None),
        ("HFA_600", "Incidence of low birth weight among newborns", REPORTED, {"absolute": 1.0}, None,
         ("SH.STA.BRTW.ZS", -1, 100)),
        ("HFA_426", "Total alcohol per capita (age 15+ years) consumption", RECORDED, rel(0.1), None,
         ("SH.ALC.PCAP.LI", 1, 0)),
        ("HFA_622", "Tobacco use among persons aged 15+ years", ESTIMATED, rel(0.5), None, ("SH.PRV.SMOK", 1, 0)),
        ("HFA_627", "Overweight and obesity in adults", ESTIMATED, rel(0.5), None, None),
        ("HFA_630", "Overweight and obesity in adults", ESTIMATED, rel(0.5), None, None),
        ("HFA_379", "Raised blood glucose/diabetes among adults", REGISTERED, rel(0.5), None,
         ("SH.STA.DIAB.ZS", 1, 0)),
        ("HFA_598", "Births attended by skilled health personnel", REPORTED, {"absolute": 1.0}, None,
         ("SH.STA.BRTC.ZS", 1, 0)),
        ("HFA_609", "Immunization coverage rate by vaccine", REPORTED, {"absolute": 1.0}, None,
         ("SH.IMM.MEAS", 1, 0)),
        ("HFA_606", "Immunization coverage rate by vaccine", REPORTED, {"absolute": 1.0}, None,
         ("SH.IMM.IDPT", 1, 0)),
        ("HFA_612", "Immunization coverage rate by vaccine", REPORTED, {"absolute": 1.0}, None,
         ("SH.IMM.HEPB", 1, 0)),
        ("HFA_543", "Outpatient service utilization", REPORTED, rel(0.1), None, None),
        ("HFA_470", "Health facility density and distribution", REPORTED, rel(0.1), None, None),
        ("HFA_476", "Hospital bed density", REPORTED, rel(1.0), None, ("SH.MED.BEDS.ZS", 100, 0)),
        ("HFA_494", "Health worker density and distribution", REPORTED, rel(1.0), None, ("SH.MED.PHYS.ZS", 100, 0)),
        ("HFA_515", "Health worker density and distribution", REPORTED, rel(1.0), None, ("SH.MED.NUMW.P3", 100, 0)),
        ("HFA_509", "Health worker density and distribution", REPORTED, rel(1.0), None, None),
        ("HFA_513", "Health worker density and distribution", REPORTED, rel(1.0), None, None),
        ("HFA_565", "Total current expenditure on health as % of gross domestic product", ESTIMATED, rel(0.1),
         "HFA_566", ("SH.XPD.CHEX.GD.ZS", 1, 0)),
        ("HFA_572", "Public domestic sources of current spending on health as % of current health expenditure",
         ESTIMATED, rel(0.5), "HFA_573", ("SH.XPD.GHED.CH.ZS", 1, 0)),
    ]
]  # fmt: skip
NOT_CANDIDATES = {
    "HFA_97": "maternal mortality, left out by the design",
    "HFA_349": "counts new HIV diagnoses, while the entry of WHO's list is the rate of new infections",
    "HFA_592": "share of births to mothers under 20, while the entry is births per 1000 adolescents",
    "HFA_326": "measles cases: zero or near zero in many years, so a relative tolerance has no meaning",
    "HFA_101": "age-standardised death rates by broad cause are not an entry of WHO's list",
}


def comparison_agreement(main: hfa.Series, other: hfa.Series, tolerance: dict[str, float]) -> dict[str, dict[str, int]]:
    """Country-years that both series hold and those in which they agree within the tolerance, by region."""
    out = {}
    for name, region in (("central_asia", CENTRAL_ASIA), ("reference", REFERENCE)):
        both = [c for c in main.values if c in other.values and c[0] in region]
        agree = sum(within(other.values[c], main.values[c], tolerance) for c in both)
        out[name] = {"country_years": len(both), "agree": agree}
    return out


def assess(candidate: dict[str, Any], main: hfa.Series, others: list[hfa.Series]) -> dict[str, Any]:
    """Every number the rules need, and the first rule that the candidate fails."""
    tolerance = candidate["tolerance"]
    references_in_year: dict[int, int] = {}
    for country, year in main.values:
        if country in REFERENCE:
            references_in_year[year] = references_in_year.get(year, 0) + 1
    in_scope = [c for c in main.values if references_in_year.get(c[1], 0) >= MIN_REFERENCES_IN_YEAR]
    years = {c: sum(1 for cell in in_scope if cell[0] == c) for c in CENTRAL_ASIA}
    agrees = [
        c for c in in_scope if all(c not in o.values or within(o.values[c], main.values[c], tolerance) for o in others)
    ]
    usable = {c: sum(1 for cell in agrees if cell[0] == c) for c in CENTRAL_ASIA}
    comparisons = [{"code": o.code, "title": o.title, **comparison_agreement(main, o, tolerance)} for o in others]
    unit_share, baseline = {}, {}
    for name, region in (("central_asia", CENTRAL_ASIA), ("reference", REFERENCE)):
        values = [v for c, v in main.values.items() if c[0] in region]
        wide = (
            sum(tolerance["absolute"] > tolerance["relative"] * abs(v) for v in values)
            if "relative" in tolerance
            else 0
        )
        unit_share[name] = round(wide / len(values), 3) if values else None
        right, total = hfa.baseline_share(main.values, region, tolerance)
        baseline[name] = {"country_years": total, "right": right}
    n_references = len({c for c, _ in main.values if c in REFERENCE})
    failed = None
    if candidate["kind"] == REGISTERED and not others:
        failed = "comparison"
    elif min(years.values()) < MIN_YEARS or n_references < MIN_REFERENCES:
        failed = "coverage"
    elif any(
        part["country_years"] and part["agree"] < MIN_AGREEMENT * part["country_years"]
        for item in comparisons
        for part in (item["central_asia"], item["reference"])
    ):
        failed = "agreement"
    elif min(usable.values()) < MIN_USABLE_YEARS:
        failed = "usable_years"
    elif any((share or 0) > MAX_UNIT_SHARE for share in unit_share.values()):
        failed = "rounding"
    elif any(b["country_years"] and b["right"] > MAX_BASELINE * b["country_years"] for b in baseline.values()):
        failed = "baseline"
    return {
        "code": candidate["code"],
        "title": main.title,
        "unit": main.unit,
        "who_core_list_entry": candidate["entry"],
        "kind_of_series": candidate["kind"],
        "tolerance": tolerance,
        "rounding_unit": tolerance["absolute"],
        "by_sex": main.by_sex,
        "other_who_europe_series": candidate["who"],
        "world_bank_series": dict(zip(("code", "scale", "offset"), candidate["wb"], strict=True))
        if candidate["wb"]
        else None,
        "coverage": {
            "central_asia_years_with_9_references": years,
            "central_asia_years_after_agreement": usable,
            "reference_countries": n_references,
            "reference_country_years": sum(c in REFERENCE for c, _ in main.values),
            "first_year": min(y for c, y in in_scope if c in CENTRAL_ASIA) if any(years.values()) else None,
            "last_year": max(y for c, y in in_scope if c in CENTRAL_ASIA) if any(years.values()) else None,
        },
        "agreement": comparisons,
        "share_where_rounding_unit_exceeds_10_percent": unit_share,
        "regional_median_baseline": baseline,
        "fails_rule": failed,
        "source": main.source,
    }  # fmt: skip


def main() -> None:
    assessed = []
    for candidate in CANDIDATES:
        series = hfa.who_series(candidate["code"])
        others = [hfa.who_series(candidate["who"])] if candidate["who"] else []
        if candidate["wb"]:
            others.append(hfa.world_bank_series(*candidate["wb"]))
        assessed.append(assess(candidate, series, others))
    kept: dict[str, list[dict[str, Any]]] = {}
    for item in sorted(
        (a for a in assessed if not a["fails_rule"]), key=lambda a: -a["coverage"]["reference_countries"]
    ):
        group = kept.setdefault(item["who_core_list_entry"], [])
        if len(group) < MAX_SERIES_PER_ENTRY:
            group.append(item)
        else:
            item["fails_rule"] = "one_concept"
    chosen = [a for a in assessed if not a["fails_rule"]]
    out = {
        "made_at": now(),
        "database": "European Health for All database (WHO/Europe Data Warehouse API v5, data set HFA)",
        "reference_list": "2018 Global Reference List of 100 Core Health Indicators (plus health-related SDGs), "
        "WHO/HIS/IER/GPM/2018.1, https://iris.who.int/handle/10665/259951",
        "countries": list(COUNTRIES),
        "rules": RULES,
        "indicators": chosen,
        "left_out": [a for a in assessed if a["fails_rule"]],
        "not_candidates": NOT_CANDIDATES,
    }
    (HERE / "indicators.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    for a in assessed:
        c = a["coverage"]
        print(
            f"{a['code']:8}{a['fails_rule'] or 'CHOSEN':13}{a['title'][:52]:53}"
            f"{list(c['central_asia_years_with_9_references'].values())} {list(c['central_asia_years_after_agreement'].values())}"
            f" refs {c['reference_countries']} "
            + " ".join(
                f"{x['code']}:{x['central_asia']['agree']}/{x['central_asia']['country_years']},"
                f"{x['reference']['agree']}/{x['reference']['country_years']}"
                for x in a["agreement"]
            )
            + f" unit {list(a['share_where_rounding_unit_exceeds_10_percent'].values())} base "
            + " ".join(
                f"{b['right'] / b['country_years']:.2f}" if b["country_years"] else "-"
                for b in a["regional_median_baseline"].values()
            )
        )


if __name__ == "__main__":
    main()
