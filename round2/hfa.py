"""Values of WHO/Europe's European Health for All database and of the World Bank's versions of the same indicators."""

from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field
from typing import Any

from round2.common import CENTRAL_ASIA, COUNTRIES, REFERENCE, WHO_API, WORLD_BANK_API, get_json, within

FIRST_YEAR = 2000
Cell = tuple[str, int]  # ISO3, year


@dataclass
class Series:
    """National values for both sexes by country and year, with the address they came from."""

    code: str
    title: str
    unit: str | None
    values: dict[Cell, float]
    display: dict[Cell, str] = field(default_factory=dict)
    ambiguous: set[Cell] = field(default_factory=set)
    by_sex: bool = False
    source: dict[str, Any] = field(default_factory=dict)


def parse_measure(answer: dict[str, Any], meta: dict[str, Any], first_year: int = FIRST_YEAR) -> Series:
    """Read one measure of the API: national rows, both sexes, total of any other breakdown, from ``first_year`` on."""
    values: dict[Cell, float] = {}
    display: dict[Cell, str] = {}
    ambiguous: set[Cell] = set()
    sexes: set[str] = set()
    for row in answer.get("data") or []:
        dims = row["dimensions"]
        sexes.add(dims.get("SEX", ""))
        country, year = dims.get("COUNTRY"), dims.get("YEAR")
        if country not in COUNTRIES or not year or int(year) < first_year or dims.get("COUNTRY_GRP"):
            continue
        rest = {k: v for k, v in dims.items() if k not in ("COUNTRY", "COUNTRY_GRP", "YEAR")}
        if any(v not in ("", "ALL", "TOTAL") for v in rest.values()):
            continue
        value = row.get("value", {}).get("numeric")
        if value is None:
            continue
        cell = (country, int(year))
        if cell in values:
            ambiguous.add(cell)
        values[cell] = float(value)
        display[cell] = row["value"].get("display") or ""
    unit = next(
        (
            m["value"].get("label")
            for m in answer.get("metadata") or []
            if m.get("code") == "UNIT_TYPE" and isinstance(m.get("value"), dict)
        ),
        None,
    )
    source = {**meta, "data_updated_on": answer.get("data_updated_on")}
    return Series(answer["code"], answer["full_name"], unit, values, display, ambiguous, "MALE" in sexes, source)


def who_series(code: str) -> Series:
    params = {"output": "data,metadata", "filter": "COUNTRY:" + ",".join(COUNTRIES)}
    return parse_measure(*get_json(f"{WHO_API}/measures/{code}", params))


def parse_world_bank(answer: list[Any], meta: dict[str, Any], scale: float = 1.0, offset: float = 0.0) -> Series:
    """World Bank values put on WHO/Europe's unit: offset + scale x value."""
    head, rows = answer
    values = {
        (r["countryiso3code"], int(r["date"])): offset + scale * r["value"]
        for r in rows
        if r["value"] is not None and r["countryiso3code"] in COUNTRIES
    }
    indicator = rows[0]["indicator"]
    source = {**meta, "lastupdated": head.get("lastupdated")}
    return Series(indicator["id"], indicator["value"], None, values, source=source)


def world_bank_series(code: str, scale: float = 1.0, offset: float = 0.0) -> Series:
    url = f"{WORLD_BANK_API}/country/{';'.join(COUNTRIES)}/indicator/{code}"
    params = {"format": "json", "per_page": "20000", "date": f"{FIRST_YEAR}:2025"}
    return parse_world_bank(*get_json(url, params), scale=scale, offset=offset)


def region_of(country: str) -> dict[str, tuple[str, int]]:
    return CENTRAL_ASIA if country in CENTRAL_ASIA else REFERENCE


def regional_median(values: dict[Cell, float], cell: Cell) -> tuple[float | None, int]:
    """The median of the other countries of the same region in the same year, and how many they are."""
    country, year = cell
    others = [values[(c, year)] for c in region_of(country) if c != country and (c, year) in values]
    return (statistics.median(others), len(others)) if others else (None, 0)


def baseline_share(values: dict[Cell, float], region: dict[str, Any], tolerance: dict[str, float]) -> tuple[int, int]:
    """How often the regional median is right, and in how many country-years it can be computed."""
    right = total = 0
    for cell, value in values.items():
        if cell[0] not in region:
            continue
        guess, n = regional_median(values, cell)
        if n:
            total += 1
            right += within(guess, value, tolerance)
    return right, total


def plain(note: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", note)).strip()
