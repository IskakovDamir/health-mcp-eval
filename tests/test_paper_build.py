"""The technical report in paper/: its render from the records (paper/render.py) and its PDF (paper/build.py).

None of these tests needs pandoc or tectonic. They compare the SHA-256 that the last build recorded in
paper/build.json with the files as they are now, so CI fails when the Markdown, the .bib, the header, the filter, the
build script or a figure changed after the PDF was built, and they check that paper/report.md matches a fresh render
of its template from the records.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"paper_{name}", ROOT / "paper" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = _load("build")
render = _load("render")


def test_the_pdf_was_built_from_the_current_inputs() -> None:
    if not build.RECORD.exists():
        pytest.skip("paper/build.json does not exist yet: the PDF has not been built")
    problems = build.stale()
    assert problems == [], f"the PDF is out of date ({problems}); run: {build.COMMAND}"


def test_the_record_names_the_tools_and_the_build_script() -> None:
    if not build.RECORD.exists():
        pytest.skip("paper/build.json does not exist yet: the PDF has not been built")
    record = json.loads(build.RECORD.read_text())
    assert record["tools"]["pandoc"] and record["tools"]["tectonic"]
    assert "paper/build.py" in record["inputs"] and "paper/report.md" in record["inputs"]


def test_the_report_matches_a_fresh_render_of_its_template() -> None:
    if not render.OUTPUT.exists():
        pytest.skip("paper/report.md does not exist yet: run uv run paper/render.py")
    text, facts = render.report.compute()
    rendered, log = render.render(render.TEMPLATE.read_text(), render.report.paper_values(text, facts))
    assert render.OUTPUT.read_text() == rendered, f"paper/report.md is stale; run: {render.COMMAND}"
    assert render.LOG.read_text() == render.as_csv(log), f"paper/values.csv is stale; run: {render.COMMAND}"


def test_no_email_address_or_long_dash_is_in_the_files_of_the_report() -> None:
    files = [build.TEMPLATE, build.REPORT, build.BIB]
    assert build.emails(*files) == []
    assert build.dashes(*files) == []


def test_every_page_carries_the_notice_and_a_page_number_and_no_line_numbers() -> None:
    header = build.HEADER.read_text()
    assert build.NOTICE == "Technical report. Not peer reviewed."
    assert build.NOTICE in header and "\\thepage" in header
    assert "\\linenumbers" not in header and "lineno" not in header
    assert "--variable=papersize:a4" in build.PANDOC_OPTIONS and "--variable=fontsize:11pt" in build.PANDOC_OPTIONS


def test_text_that_the_author_has_to_fill_in_is_found() -> None:
    text = (
        "Funding. [To be completed by the author.] The version [the tag is fixed at release], see [@key] and [a link]."
    )
    assert build.OPEN.findall(text) == ["[To be completed by the author.]", "[the tag is fixed at release]"]


def test_a_pdf_built_with_text_to_fill_in_is_recorded_as_a_draft() -> None:
    if not build.RECORD.exists():
        pytest.skip("paper/build.json does not exist yet: the PDF has not been built")
    record = json.loads(build.RECORD.read_text())
    assert record.get("draft", []) == build.open_items(build.REPORT)
    assert record["built_by"].endswith("--draft") == bool(record.get("draft"))


def test_an_email_address_is_found_and_a_citation_is_not() -> None:
    text = "Write to someone@example.org, see [@iskakov2026healthmcpeval, p. 12]."
    assert build.EMAIL.findall(text) == ["someone@example.org"]


def test_the_figures_are_found_as_the_filter_finds_them() -> None:
    text = (
        "![By source](../figures/correct_by_source.png){#fig:by-source}\n\n"
        "![Again [twice]](figures/correct_by_source.png) and `![code](figures/none.png)`"
    )
    assert build.figures(text) == [ROOT / "figures" / "correct_by_source.png"]


def _fake_paper(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repository with one figure and a PDF recorded as built from the files as they are."""
    paper, figures = tmp_path / "paper", tmp_path / "figures"
    paper.mkdir()
    figures.mkdir()
    places = {"ROOT": tmp_path, "PAPER": paper, "REPORT": paper / "report.md", "BIB": paper / "references.bib",
              "HEADER": paper / "header.tex", "FILTER": paper / "filter.lua", "PDF": paper / "report.pdf",
              "RECORD": paper / "build.json", "SCRIPT": paper / "build.py"}  # fmt: skip
    for key, value in places.items():
        monkeypatch.setattr(build, key, value)
    (paper / "report.md").write_text("Text.\n\n![A figure](../figures/fig1.png)\n")
    (paper / "header.tex").write_text("% header\n")
    (paper / "filter.lua").write_text("-- filter\n")
    (paper / "build.py").write_text("PANDOC_OPTIONS = ['--fontsize=11pt']\n")
    (paper / "report.pdf").write_bytes(b"%PDF")
    (figures / "fig1.png").write_bytes(b"png")
    record = {
        "inputs": build.inputs(),
        "output": {"paper/report.pdf": hashlib.sha256(b"%PDF").hexdigest()},
        "tools": {"pandoc": "3.9", "tectonic": "0.17.0"},
    }
    (paper / "build.json").write_text(json.dumps(record))
    return tmp_path


def test_a_record_of_the_current_files_is_not_stale(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_paper(tmp_path, monkeypatch)
    assert build.stale() == []


def test_a_changed_figure_a_new_bib_and_a_replaced_pdf_make_the_record_stale(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _fake_paper(tmp_path, monkeypatch)
    (root / "figures" / "fig1.png").write_bytes(b"another png")
    (root / "paper" / "references.bib").write_text("@misc{key2026, title = {T}}\n")
    (root / "paper" / "report.pdf").write_bytes(b"%PDF edited by hand")
    assert build.stale() == [
        "paper/references.bib: a new input since the PDF was built",
        "figures/fig1.png: changed since the PDF was built",
        "paper/report.pdf: differs from the PDF that the build recorded",
    ]


def test_a_changed_option_of_the_build_makes_the_record_stale(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _fake_paper(tmp_path, monkeypatch)
    (root / "paper" / "build.py").write_text("PANDOC_OPTIONS = ['--fontsize=12pt']\n")
    assert build.stale() == ["paper/build.py: changed since the PDF was built"]


def test_a_figure_taken_out_of_the_text_makes_the_record_stale(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _fake_paper(tmp_path, monkeypatch)
    (root / "paper" / "report.md").write_text("Text.\n")
    assert build.stale() == [
        "figures/fig1.png: no longer an input",
        "paper/report.md: changed since the PDF was built",
    ]


def test_the_bundle_of_tectonic_is_read_from_its_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hashes = tmp_path / "bundles" / "hashes"
    hashes.mkdir(parents=True)
    (hashes / "https,58,,47,,47,relay.example.net,47,bundle_v1.tar").write_text("abc123\n")
    (hashes / "https,58,,47,,47,relay.example.net,47,bundle_v1.lock").write_text("1797835539\n")
    monkeypatch.setenv("TECTONIC_CACHE_DIR", str(tmp_path))
    assert build.tectonic_bundle() == {"https://relay.example.net/bundle_v1.tar": "abc123"}
    monkeypatch.delenv("TECTONIC_CACHE_DIR")
    assert build.tectonic_bundle() == {}


VALUES = {"servers_correct": ("169", "correct runs"), "table_outcomes": ("| a |\n|---|\n| 1 |", "a table")}


def test_placeholders_are_filled_and_logged() -> None:
    text, log = render.render("Correct: {{servers_correct}}.\n\n{{table_outcomes}}\n", VALUES)
    assert text == "Correct: 169.\n\n| a |\n|---|\n| 1 |\n"
    assert [row["key"] for row in log] == ["servers_correct", "table_outcomes"]
    assert log[1]["value"] == "(a table)"


def test_an_unknown_placeholder_stops_the_render() -> None:
    with pytest.raises(SystemExit, match="does not define"):
        render.render("Correct: {{servers_corect}}.\n", VALUES)


def test_braces_that_are_no_placeholder_stop_the_render() -> None:
    with pytest.raises(SystemExit, match="no placeholder"):
        render.render("Correct: {{ servers_correct }}.\n", VALUES)


def test_a_table_placeholder_must_stand_alone_on_its_line() -> None:
    with pytest.raises(SystemExit, match="alone on its line"):
        render.render("See {{table_outcomes}} here.\n", VALUES)


def test_a_number_typed_by_hand_stops_the_render() -> None:
    with pytest.raises(SystemExit, match="TYPED does not allow"):
        render.render("The servers answered 169 of {{servers_correct}} runs.\n", VALUES)


def test_the_allowed_typed_forms_pass_and_other_numbers_do_not() -> None:
    text = (
        "In 2026, on 9 December 2026 (2026-12-09T08:08:48Z, 08:08 UTC), who-europe-mcp 0.1.2, CellMiner 2.16, "
        "Claude Sonnet 5.5 and API v5 were used (Table 1, Figures 1 and 2, Section 3, amendment 2) "
        "[@iskakov2026healthmcpeval, p. 12; pp. 3-5]. See <https://github.com/IskakovDamir/health-mcp-eval> and "
        "[the repo](https://example.org/x1). NCI-60, ICD-10, SHA-256, R95, R00-R99, 09B and lists 103 and 104, "
        "CC BY-NC-SA 3.0 IGO, the 95 % interval, `af31b53` and {{servers_correct}}.\n"
        "![By source](../figures/correct_by_source.png){#fig:by-source width=80%}\n"
        "Of the runs, 42 were correct, 93.9 % in all, and 1,068 were serious; the years 2000-2023."
    )
    assert render.typed_numbers(text) == ["42", "93.9", "1,068", "2000-2023."]


def test_every_value_of_the_report_has_a_text_and_a_description() -> None:
    text, facts = render.report.compute()
    values = render.report.paper_values(text, facts)
    assert all(value and what for value, what in values.values())
    assert set(render.report.PAPER_TABLES) <= set(values)
    assert values["servers_correct"][0] == str(facts["by_cond"]["servers"]["correct"])
    assert values["table_outcomes"][0].startswith("| Condition |")
