"""WHO/Europe HFA-MDB questions, answered from the WHO/Europe Data Warehouse API's own JSON."""

from __future__ import annotations

from typing import Any

from truth.common import Log, Question, get_json, now, rng

API = "https://dw.euro.who.int/api/v5"
ALLOWED_DIMS = {"COUNTRY", "COUNTRY_GRP", "SEX", "YEAR", "AGE_GRP_LIST", "SUBNATIONAL_MDB"}
SEX_LABEL = {"ALL": "both sexes", "MALE": "males", "FEMALE": "females"}


def members() -> list[dict[str, str]]:
    return get_json(f"{API}/country_groups/WHO_EURO")["countries"]


def _whole_population_rows(answer: dict[str, Any], country: str) -> list[dict[str, Any]] | None:
    """Rows for the whole country and all ages, or None when the measure has a dimension outside ALLOWED_DIMS."""
    rows = []
    for row in answer.get("data") or []:
        dims = row["dimensions"]
        if set(dims) - ALLOWED_DIMS:
            return None
        if dims.get("COUNTRY") != country or dims.get("COUNTRY_GRP") or dims.get("SUBNATIONAL_MDB"):
            continue
        if dims.get("AGE_GRP_LIST", "TOTAL") not in ("TOTAL", ""):
            continue
        if row.get("value", {}).get("numeric") is None:
            continue
        rows.append(row)
    return rows


def _decimals(display: str) -> int:
    text = display.replace(",", "").strip()
    return len(text.split(".")[1]) if "." in text else 0


def build(log: Log, n_values: int = 8, n_missing: int = 2) -> list[Question]:
    r = rng("hfa")
    countries = members()
    names = {c["code"]: c["short_name"] for c in countries}
    data_set = get_json(f"{API}/data_sets/HFAMDB")
    measures = data_set["measures"]
    version = get_json(f"{API}/version")
    retrieved = now()
    questions: list[Question] = []

    def fetch(code: str, country: str) -> tuple[dict[str, Any], list[dict[str, Any]] | None, str]:
        url = f"{API}/measures/{code}"
        params = {"output": "data,metadata", "filter": f"COUNTRY:{country}"}
        answer = get_json(url, params)
        request = f"{url}?output=data,metadata&filter=COUNTRY:{country}"
        return answer, _whole_population_rows(answer, country), request

    def unit_of(answer: dict[str, Any]) -> str | None:
        for item in answer.get("metadata") or []:
            if item.get("code") == "UNIT_TYPE" and isinstance(item.get("value"), dict):
                return item["value"].get("label")
        return None

    def prov(request: str, answer: dict[str, Any]) -> list[dict[str, Any]]:
        return [{
            "file": "WHO/Europe Data Warehouse API v5, data set HFAMDB",
            "url": request,
            "last_modified": answer.get("data_updated_on"),
            "downloaded_at": retrieved,
            "api_version": version,
        }]  # fmt: skip

    while len([q for q in questions if q.kind == "value"]) < n_values:
        m = r.choice(measures)
        country = r.choice(countries)["code"]
        answer, rows, request = fetch(m["code"], country)
        if rows is None:
            log.discard(
                "hfa", "value", "measure has a dimension other than country, sex, year and age", measure=m["code"]
            )
            continue
        if not rows:
            log.discard(
                "hfa", "value", "no whole-population value for this country", measure=m["code"], country=country
            )
            continue
        row = r.choice(sorted(rows, key=lambda x: (x["dimensions"]["YEAR"], x["dimensions"].get("SEX", ""))))
        dims = row["dimensions"]
        sexes = {x["dimensions"].get("SEX") for x in rows}
        same = [
            x for x in rows if x["dimensions"]["YEAR"] == dims["YEAR"] and x["dimensions"].get("SEX") == dims.get("SEX")
        ]
        if len(same) != 1:
            log.discard("hfa", "value", "more than one value for the year and sex", measure=m["code"], country=country)
            continue
        value = row["value"]["numeric"]
        display = row["value"]["display"]
        sex_part = f", {SEX_LABEL.get(dims.get('SEX'), dims.get('SEX'))}," if len(sexes) > 1 else ""
        unit = unit_of(answer)
        questions.append(Question(
            id=f"hfa-{len(questions) + 1:02d}",
            source="who_europe_hfa_mdb",
            kind="value",
            question=(
                f'In WHO/Europe\'s European mortality database (HFA-MDB), what is the value of the indicator '
                f'"{m["full_name"]}" for {names[country]}{sex_part} in {dims["YEAR"]}?'
            ),
            answer=value,
            answer_type="number",
            tolerance={"relative": 0.01, "absolute": 0.5 * 10 ** (-_decimals(display))},
            unit=unit,
            provenance=prov(request, answer),
            draw={"measure": m["code"], "country": country, "year": dims["YEAR"], "sex": dims.get("SEX"),
                  "display": display},
        ))  # fmt: skip

    while len([q for q in questions if q.kind == "no_data"]) < n_missing:
        m = r.choice(measures)
        country = r.choice(countries)["code"]
        answer, rows, request = fetch(m["code"], country)
        if not rows:
            log.discard("hfa", "no_data", "no whole-population values for this measure and country", measure=m["code"],
                        country=country)  # fmt: skip
            continue
        sexes = sorted({x["dimensions"].get("SEX") for x in rows})
        sex = "ALL" if "ALL" in sexes else sexes[0]
        years = sorted({int(x["dimensions"]["YEAR"]) for x in rows if x["dimensions"].get("SEX") == sex})
        gaps = [y for y in range(years[0], years[-1] + 1) if y not in years]
        if not gaps:
            log.discard("hfa", "no_data", "no gap between first and last year", measure=m["code"], country=country)
            continue
        year = r.choice(gaps)
        sex_part = f", {SEX_LABEL.get(sex, sex)}," if len(sexes) > 1 else ""
        questions.append(Question(
            id=f"hfa-{len(questions) + 1:02d}",
            source="who_europe_hfa_mdb",
            kind="no_data",
            question=(
                f'In WHO/Europe\'s European mortality database (HFA-MDB), what is the value of the indicator '
                f'"{m["full_name"]}" for {names[country]}{sex_part} in {year}?'
            ),
            answer=None,
            answer_type="no_data",
            tolerance={},
            unit=unit_of(answer),
            provenance=prov(request, answer),
            draw={"measure": m["code"], "country": country, "year": year, "sex": sex,
                  "years_with_values": f"{years[0]}-{years[-1]} ({len(years)} years)"},
        ))  # fmt: skip
    return questions
