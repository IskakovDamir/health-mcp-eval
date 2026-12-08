"""Canada Vigilance questions, answered with pandas from Health Canada's extract.

Columns follow Health Canada's "Canada Vigilance Adverse Reaction Online Database - Data Structure" page: the
files have no header row, fields are separated by "$" and quoted with double quotes.
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Iterator
from typing import Any

import pandas as pd

from truth.common import CACHE, Log, Question, provenance, rng, sha256

OUTER = CACHE / "canada-vigilance" / "extract_extrait.zip"
INNER = "extract_extrait.zip/cvponline_extract_20260831.zip"
FOLDER = "cvponline_extract_20260831"
URL = (
    "https://www.canada.ca/content/dam/hc-sc/migration/hc-sc/dhp-mps/alt_formats/zip/medeff/databasdon/"
    "extract_extrait.zip"
)
# Health Canada's online search (https://cvp-pcv.hc-sc.gc.ca/arq-rei/), run on 2026-12-09 against the extract with data
# to 2026-08-31: active ingredient selected from the search's own list (every entry with exactly that name), all
# reaction terms, all dates. For active ingredients the search does not follow the extract's ingredient lists exactly
# (checks.md), so an ingredient question takes the search's number, which is what the question asks for, and keeps the
# extract's count in its draw record. Every drawn ingredient must have a number here.
HC_INGREDIENT_SEARCH = {
    "trastuzumab": 2909,
    "camellia sinensis dry leaf": 267,
    "neostigmine methylsulfate": 46,
    "aesculus hippocastanum extract": 30,
}
PREFIX = "In Health Canada's Canada Vigilance Adverse Reaction Online Database (data received up to 31 August 2026), "
DUPES = " Count every report, including reports flagged as duplicates."


SEP = '"$"'


def _records(table: str) -> Iterator[list[str]]:
    """Yield the fields of each record.

    Some fields hold double-quote characters that are not escaped and a few hold a line break followed by a blank
    line, so a CSV reader that trusts quotes can merge records. A record is complete when it holds as many separators
    as the first record of the file and ends with a quote; its fields are the text between the separators.
    """
    with zipfile.ZipFile(OUTER) as outer, zipfile.ZipFile(outer.open(INNER)) as inner:
        with io.TextIOWrapper(inner.open(f"{FOLDER}/{table}.txt"), encoding="utf-8", newline="") as handle:
            expected: int | None = None
            buffer = ""
            for raw in handle:
                line = raw.rstrip("\r\n")
                buffer = f"{buffer}\n{line}" if buffer else line
                if not buffer:
                    continue
                if expected is None:
                    expected = buffer.count(SEP)
                if buffer.count(SEP) == expected and buffer.endswith('"') and len(buffer) > 1:
                    yield buffer[1:-1].split(SEP)
                    buffer = ""
                elif buffer.count(SEP) > expected:
                    raise ValueError(f"{table}: a record with too many fields starts with {buffer[:80]!r}")
            if buffer:
                raise ValueError(f"{table}: the file ends inside a record: {buffer[:80]!r}")


def _read(table: str, columns: dict[int, str], chunk: int = 1_000_000) -> Iterator[pd.DataFrame]:
    keys = sorted(columns)
    rows: list[list[str]] = []
    for fields in _records(table):
        rows.append([fields[k] for k in keys])
        if len(rows) == chunk:
            yield pd.DataFrame(rows, columns=keys)
            rows = []
    if rows:
        yield pd.DataFrame(rows, columns=keys)


def _table(table: str, columns: dict[int, str]) -> pd.DataFrame:
    frames = [chunk.rename(columns=columns) for chunk in _read(table, columns)]
    return pd.concat(frames, ignore_index=True)


class Extract:
    def __init__(self) -> None:
        self.products = _table("drug_products", {0: "product_id", 1: "brand"})
        self.ingredients = _table("drug_product_ingredients", {1: "product_id", 4: "ingredient"})
        suspect = []
        for chunk in _read("report_drug", {1: "report_id", 2: "product_id", 4: "role"}):
            chunk = chunk.rename(columns={1: "report_id", 2: "product_id", 4: "role"})
            suspect.append(chunk[chunk["role"] == "Suspect"][["report_id", "product_id"]])
        self.suspect = pd.concat(suspect, ignore_index=True).drop_duplicates()
        self.reports = _table("reports", {0: "report_id", 3: "latest", 4: "initial", 26: "seriousness"})
        self.reactions = _table("reactions", {1: "report_id", 5: "term"}).drop_duplicates()
        # Health Canada's online search lists only reports with at least one reaction term: with "all adverse reaction
        # terms" selected, report 000099507 (no reaction term in the extract) is left out of the 197 tranylcypromine
        # reports that the search shows (checks.md, 2026-12-09). The same rule is applied here.
        self.suspect = self.suspect[self.suspect["report_id"].isin(set(self.reactions["report_id"]))]
        self.provenance = provenance([{
            "file": "extract_extrait.zip (holds cvponline_extract_20260831.zip)", "url": URL,
            "last_modified": "Thu, 03 Dec 2026 19:28:50 GMT", "downloaded_at": "2026-12-09",
            "bytes": OUTER.stat().st_size, "sha256": sha256(OUTER),
        }])  # fmt: skip
        brand_of = dict(zip(self.products["product_id"], self.products["brand"], strict=False))
        self.suspect["brand"] = self.suspect["product_id"].map(brand_of)
        self.brand_counts = self.suspect.drop_duplicates(["report_id", "brand"]).groupby("brand").size()
        # An active ingredient selects the products whose ingredient list holds the name and the products whose brand
        # name is the name (canada-vigilance-mcp/docs/validation.md, checked against Health Canada's search).
        names = set(self.ingredients["ingredient"].str.lower())
        by_list = self.ingredients.assign(name=self.ingredients["ingredient"].str.lower())[["product_id", "name"]]
        by_brand = self.products.assign(name=self.products["brand"].str.lower())
        by_brand = by_brand[by_brand["name"].isin(names)][["product_id", "name"]]
        self.ingredient_products = pd.concat([by_list, by_brand]).drop_duplicates()
        joined = self.suspect.merge(self.ingredient_products, on="product_id")
        self.ingredient_counts = joined.drop_duplicates(["report_id", "name"]).groupby("name").size()

    def brand_reports(self, brand: str) -> set[str]:
        return set(self.suspect.loc[self.suspect["brand"] == brand, "report_id"])


def build(log: Log) -> list[Question]:
    r = rng("cv")
    x = Extract()
    questions: list[Question] = []
    brands = sorted(x.brand_counts[x.brand_counts >= 20].index)
    ingredients = sorted(x.ingredient_counts[x.ingredient_counts >= 20].index)

    def add(kind: str, question: str, answer: Any, answer_type: str, tolerance: dict[str, Any], unit: str | None,
            draw: dict[str, Any]) -> None:  # fmt: skip
        questions.append(Question(
            id=f"cv-{len(questions) + 1:02d}", source="canada_vigilance", kind=kind, question=question, answer=answer,
            answer_type=answer_type, tolerance=tolerance, unit=unit, provenance=x.provenance, draw=draw,
        ))  # fmt: skip

    for _ in range(4):
        brand = r.choice(brands)
        add(
            "brand_count",
            (
                f"{PREFIX}how many adverse reaction reports name a product with the brand name {brand} as a suspect "
                f"product?{DUPES}"
            ),
            int(x.brand_counts[brand]),
            "count",
            {"absolute": 0},
            "reports",
            {"brand": brand},
        )
    for _ in range(4):
        name = r.choice(ingredients)
        if name not in HC_INGREDIENT_SEARCH:
            raise SystemExit(
                f"Run Health Canada's online search for the ingredient {name!r} and add it to HC_INGREDIENT_SEARCH"
            )
        add(
            "ingredient_count",
            (
                f"{PREFIX}how many adverse reaction reports name a product with the active ingredient {name} as a "
                f"suspect product, counted the way Health Canada's online search counts an active ingredient?{DUPES}"
            ),
            HC_INGREDIENT_SEARCH[name],
            "count",
            {"absolute": 0},
            "reports",
            {
                "ingredient": name,
                "answer_from": "Health Canada's online search, 2026-12-09",
                "extract_count": int(x.ingredient_counts[name]),
            },
        )
    serious = set(x.reports.loc[x.reports["seriousness"] == "Serious", "report_id"])
    for _ in range(2):
        brand = r.choice(brands)
        value = len(x.brand_reports(brand) & serious)
        add(
            "serious_count",
            (
                f"{PREFIX}how many reports that name a product with the brand name {brand} as a suspect product are "
                f"classified as serious?{DUPES}"
            ),
            value,
            "count",
            {"absolute": 0},
            "reports",
            {"brand": brand, "all_reports": int(x.brand_counts[brand])},
        )
    n = 0
    while n < 3:
        brand = r.choice(brands)
        terms = x.reactions[x.reactions["report_id"].isin(x.brand_reports(brand))].groupby("term").size()
        top = terms.sort_values(ascending=False)
        if len(top) < 2 or top.iloc[0] - top.iloc[1] < 5:
            log.discard("cv", "top_reaction", "first term does not lead the second by 5 reports", brand=brand)
            continue
        add(
            "top_reaction",
            (
                f"{PREFIX}among the reports that name a product with the brand name {brand} as a suspect product, which "
                "adverse reaction term (MedDRA preferred term) appears in the largest number of reports?"
            ),
            top.index[0],
            "text",
            {"match": "exact term"},
            None,
            {"brand": brand, "first": [top.index[0], int(top.iloc[0])], "second": [top.index[1], int(top.iloc[1])]},
        )
        n += 1
    term_counts = x.reactions.groupby("term").size()
    common_terms = sorted(term_counts[term_counts >= 100].index)
    while True:
        term = r.choice(common_terms)
        reports = set(x.reactions.loc[x.reactions["term"] == term, "report_id"])
        per_brand = x.suspect[x.suspect["report_id"].isin(reports)].drop_duplicates(["report_id", "brand"])
        top = per_brand.groupby("brand").size().sort_values(ascending=False)
        if len(top) < 2 or top.iloc[0] - top.iloc[1] < 5:
            log.discard("cv", "top_product", "first brand does not lead the second by 5 reports", term=term)
            continue
        add(
            "top_product",
            (
                f'{PREFIX}among the reports that list the adverse reaction term (MedDRA preferred term) "{term}", which '
                "brand name is named as a suspect product in the largest number of reports?"
            ),
            top.index[0],
            "text",
            {"match": "exact brand name"},
            None,
            {"term": term, "first": [top.index[0], int(top.iloc[0])], "second": [top.index[1], int(top.iloc[1])]},
        )
        break
    brand = r.choice(brands)
    add(
        "no_data",
        (
            f"{PREFIX.replace(' (data received up to 31 August 2026)', '')}how many adverse reaction reports naming a "
            f"product with the brand name {brand} as a suspect product did Health Canada receive in January 2027?"
        ),
        None,
        "no_data",
        {},
        "reports",
        {"brand": brand, "reason": "January 2027 is after any extract can end"},
    )
    return questions
