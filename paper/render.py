# /// script
# requires-python = ">=3.11"
# ///
"""Render paper/report.md from paper/report.template.md with the values that report.py computes from the records.

Usage:
    uv run paper/render.py          # writes paper/report.md and paper/values.csv
    uv run paper/render.py --check  # fails if either file differs from a fresh render
    uv run paper/render.py --list   # prints every value that the template can name, with what it is

Three rules tie the text of the report to the records, and every mode applies them:

1. Every result is a placeholder such as {{servers_correct}}, filled from report.paper_values(), which computes it
   from the stored records with the code that writes RESULTS.md. A table placeholder such as {{table_outcomes}} stands
   alone on its line and is filled with a table of RESULTS.md. The render fails on a placeholder that paper_values()
   does not define and on a pair of braces that is no placeholder.
2. A number typed into the template by hand must match one of the forms in TYPED: a year, a date, a version number,
   a citation key, a page locator, a reference to a figure, table or section, a web address, or a name that holds a
   number. Any other number fails. A constant of DESIGN.md that the text has to state is added to TYPED with the
   section of DESIGN.md that fixes it.
3. paper/values.csv lists every placeholder of the template with the text put in and what it is.

paper/build.py runs this script before it turns paper/report.md into the PDF.
"""

from __future__ import annotations

import csv
import io
import re
import sys
from pathlib import Path

PAPER = Path(__file__).resolve().parent
ROOT = PAPER.parent
sys.path.insert(0, str(ROOT))

import report  # noqa: E402

TEMPLATE = PAPER / "report.template.md"
OUTPUT = PAPER / "report.md"
LOG = PAPER / "values.csv"
COMMAND = "uv run paper/render.py"
PLACEHOLDER = re.compile(r"\{\{([a-z0-9_]+)\}\}")

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
REFERENCE = r"(?:[A-Z]?\d+(?:\.\d+)*)"  # 2, 2.1 or S1
TYPED = [  # (pattern, what it is); applied in this order, after placeholders, code and link targets are removed
    (r"(?<![\w.])@\w[\w:.#$%&+?<>~/-]*", "the key of a citation, resolved from paper/references.bib"),
    (r"\bpp?\. \d+(?:-\d+)?\b", "a page of a cited source, in a citation"),
    (r"<?https?://[^\s<>)]+>?", "a web address"),
    (r"\{(?:[#.]|[a-z-]+=)[^{}\n]*\}", "a label or attribute of pandoc (a figure, a table, a section, a width)"),
    (
        rf"\b(?:Figures?|Tables?|Sections?|Appendix|Appendices|[Aa]mendments?) {REFERENCE}"
        rf"(?:(?:,| and| or| to) {REFERENCE})*",
        "a reference to a figure, table, section or amendment of this report or of a cited source",
    ),
    (rf"\b\d{{1,2}} (?:{MONTHS}) (?:19|20)\d\d\b", "a date"),
    (rf"\b(?:{MONTHS}) (?:19|20)\d\d\b", "a month"),
    (r"\b(?:19|20)\d\d-[01]\d-[0-3]\d(?:T[0-2]\d:[0-5]\d(?::[0-5]\d)?Z)?\b", "a date or a time in ISO 8601"),
    (r"\b[0-2]\d:[0-5]\d(?::[0-5]\d)? UTC\b", "a time of day in UTC, such as a commit time of the git log"),
    (r"\bUTC\+5\b", "the offset of local time in Almaty from UTC, which the git log of the repository gives as +0500"),
    (r"\b\d+\.\d+\.\d+\b", "a version number of three parts, such as 0.1.2 of who-europe-mcp"),
    (r"\b(?:[Vv]ersions?|CellMiner|Sonnet|pandoc|Python) \d+(?:\.\d+)*\b|\bv\d+\b", "a version number named as one"),
    (r"\bNCI-60\b|\bnci60-mcp\b|\bICD-(?:9|10)\b|\bSHA-256\b", "a name that holds a number"),
    (r"\b[A-Z]\d\d(?:\.\d)?(?:-[A-Z]\d\d(?:\.\d)?)?\b", "an ICD-10 code or range of codes, such as R95 or R00-R99"),
    (r"\b09[ABN]\b|\b[Ll]ists? 10[1-4](?: (?:and|or) 10[1-4])?\b", "a cause list of the WHO Mortality Database"),
    (r"\bCC BY(?:-[A-Z]+)* \d\.\d(?: IGO)?\b", "the name and version of a Creative Commons licence"),
    (
        r"\$\(1 - p\)\^n = 0\.05\$|\$p = 1 - 0\.05\^\{1/n\}\$|\$3/n\$",
        "the formula of the bound for zero events in n runs (report.upper_bound) and the rule of three",
    ),  # fmt: skip
    (r"\b95(?: |\\ )?%|\b0\.05\b|\b(?:2\.5|97\.5)(?:th)?\b", "the level of the intervals and bounds of report.py"),
    (r"(?<![\d.,-])(?:19|20)\d\ds?(?!\d|[.,-]\d)", "a single year or a decade"),
]  # a range of years is no allowed form


def typed_numbers(template: str) -> list[str]:
    """Numbers typed into a template that match none of the forms in TYPED."""
    body = re.sub(r"```.*?```", " ", template, flags=re.DOTALL)
    body = re.sub(r"\{\{[a-z0-9_]+\}\}|`[^`\n]*`|\]\([^)\n]*\)", " ", body)
    for pattern, _ in TYPED:
        body = re.sub(pattern, " ", body)
    return re.findall(r"\S*\d\S*", body)


def render(template: str, values: dict[str, tuple[str, str]]) -> tuple[str, list[dict[str, str]]]:
    """The template with every placeholder filled, and one row of the log per placeholder."""
    stray = typed_numbers(template)
    if stray:
        raise SystemExit(f"{TEMPLATE.name}: numbers typed by hand that TYPED does not allow: {stray}")
    braces = re.findall(r".*(?:\{\{|\}\}).*", PLACEHOLDER.sub(" ", template))
    if braces:
        raise SystemExit(f"{TEMPLATE.name}: braces that are no placeholder of the form {{{{key}}}}: {braces}")
    keys = list(dict.fromkeys(PLACEHOLDER.findall(template)))
    unknown = [key for key in keys if key not in values]
    if unknown:
        raise SystemExit(f"{TEMPLATE.name}: placeholders that report.paper_values() does not define: {unknown}")
    tables = [f"{{{{{key}}}}}" for key in keys if key in report.PAPER_TABLES]
    inline = sorted({t for t in tables for line in template.split("\n") if t in line and line != t})
    if inline:
        raise SystemExit(f"{TEMPLATE.name}: a table placeholder must stand alone on its line: {inline}")
    rendered = PLACEHOLDER.sub(lambda m: values[m.group(1)][0], template)
    log = [
        {"key": key, "value": "(a table)" if key in report.PAPER_TABLES else values[key][0], "what": values[key][1]}
        for key in keys
    ]
    return rendered, log


def as_csv(rows: list[dict[str, str]]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=["key", "value", "what"], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def main() -> None:
    text, facts = report.compute()
    values = report.paper_values(text, facts)
    if "--list" in sys.argv:
        for key, (value, what) in values.items():
            print(f"{{{{{key}}}}} = {'(a table)' if key in report.PAPER_TABLES else value}: {what}")
        return
    rendered, log = render(TEMPLATE.read_text(), values)
    files = ((OUTPUT, rendered), (LOG, as_csv(log)))
    if "--check" in sys.argv:
        for path, expected in files:
            if not path.exists() or path.read_text() != expected:
                raise SystemExit(f"paper/{path.name} differs from a fresh render; run: {COMMAND}")
        print(f"paper/{OUTPUT.name} matches the records ({len(log)} placeholders, no other typed number)")
        return
    for path, expected in files:
        path.write_text(expected)
    print(f"wrote paper/{OUTPUT.name} and paper/{LOG.name} with {len(log)} placeholders")


if __name__ == "__main__":
    main()
