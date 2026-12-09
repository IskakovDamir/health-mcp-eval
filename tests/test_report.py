"""The passages of README.md that quote counts are written by report.py between markers."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from report import decimals, fill, series, upper_bound  # noqa: E402


def test_fill_replaces_only_the_text_between_the_markers() -> None:
    text = "before 1\n<!-- computed:x -->\nold 2\n<!-- /computed:x -->\nafter 3\n"
    assert fill(text, {"x": "new 4"}) == "before 1\n<!-- computed:x -->\nnew 4\n<!-- /computed:x -->\nafter 3\n"


def test_the_readme_has_one_pair_of_markers_for_each_computed_passage() -> None:
    readme = (ROOT / "README.md").read_text()
    opened = re.findall(r"<!-- computed:(\w+) -->", readme)
    assert sorted(opened) == ["answers", "readings", "records", "rerun", "results"]
    assert sorted(re.findall(r"<!-- /computed:(\w+) -->", readme)) == sorted(opened)
    # The results table and the figure stand inside the computed passage.
    results = readme.split("<!-- computed:results -->")[1].split("<!-- /computed:results -->")[0]
    assert "| Condition |" in results and "of 180" in results


def test_small_helpers() -> None:
    assert series(["2,909", "267", "30"]) == "2,909, 267 and 30"
    assert (decimals(4057.7), decimals(0.0946), decimals(24)) == (1, 4, 0)
    assert round(100 * upper_bound(21), 1) == 13.3
