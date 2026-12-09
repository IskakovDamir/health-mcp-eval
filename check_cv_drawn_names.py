# /// script
# requires-python = ">=3.11"
# ///
"""Two checks of the Canada Vigilance names drawn for the questions, added on 2026-12-09 after the run (checks.md).

Usage: uv run check_cv_drawn_names.py [path to canada_vigilance.sqlite]

Reads the local database that canada-vigilance-mcp builds from Health Canada's extract (by default the one in the
macOS user cache) with plain SQL and without the server's code, and prints two tables for the names in questions.jsonl:

1. the reports that name each drawn product or ingredient as suspect, and how many of them have no reaction term;
2. for each drawn active ingredient, the count under the rule of the server version that was evaluated (the rule of
   truth/cv.py as well) and the count under the rule of Health Canada's online search that was found on 2026-12-09:
   a report counts when the name of a suspect product equals the product name of an ingredient record with the
   chosen ingredient name. Both counts leave out reports without a reaction term.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT = Path.home() / "Library" / "Caches" / "canada-vigilance-mcp" / "canada_vigilance.sqlite"


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    meta = dict(db.execute("select key, value from meta"))
    suspect = db.execute("select label_id from labels where value = 'Suspect'").fetchone()[0]

    def ids(sql: str, *args: str) -> list[int]:
        return sorted({row[0] for row in db.execute(sql, args)})

    def reports(products: list[int], without_term: bool | None) -> int:
        """Reports that name one of the products as suspect: all, or those with or without a reaction term."""
        marks = ",".join("?" * len(products))
        term = {None: "", True: "and report_id not in", False: "and report_id in"}[without_term]
        term += " (select report_id from reactions)" if term else ""
        sql = f"select count(distinct report_id) from report_drug where role_id = ? and drug_product_id in ({marks}) "
        return db.execute(sql + term, [suspect, *products]).fetchone()[0]

    def by_brand(name: str) -> list[int]:
        return ids("select drug_product_id from drug_products where drugname = ?", name)

    def by_list(name: str) -> list[int]:
        """The rule of the server version evaluated: products that list the ingredient, and products named after it."""
        listed = ids(
            "select drug_product_id from drug_product_ingredients where lower(active_ingredient_name) = ?", name
        )
        return sorted({*listed, *ids("select drug_product_id from drug_products where lower(drugname) = ?", name)})

    def by_product_name(name: str) -> list[int]:
        """The rule of Health Canada's search: products whose name is the product name of such an ingredient record."""
        return ids(
            "select drug_product_id from drug_products where drugname in "
            "(select drugname from drug_product_ingredients where lower(active_ingredient_name) = ?)",
            name,
        )

    questions = [json.loads(line) for line in (HERE / "questions.jsonl").read_text().splitlines()]
    drawn = [q for q in questions if q["source"] == "canada_vigilance" and {"brand", "ingredient"} & set(q["draw"])]
    print(f"Database built from {meta['extract_name']}, SHA-256 of the download {meta['source_sha256']}")
    print(
        "\n| Question | Drawn name | Reports that name it as suspect | Of them without a reaction term |\n|---|---|---|---|"
    )
    for q in drawn:
        name = q["draw"].get("brand") or q["draw"]["ingredient"]
        products = by_brand(name) if "brand" in q["draw"] else by_list(name)
        print(f"| {q['id']} | {name} | {reports(products, None):,} | {reports(products, True)} |")
    print("\n| Question | Active ingredient | Stored answer | Rule of the server evaluated | Rule of the search |")
    print("|---|---|---|---|---|")
    for q in drawn:
        if "ingredient" in q["draw"]:
            name = q["draw"]["ingredient"]
            old, new = reports(by_list(name), False), reports(by_product_name(name), False)
            print(f"| {q['id']} | {name} | {q['answer']:,} | {old:,} | {new:,} |")


if __name__ == "__main__":
    main()
