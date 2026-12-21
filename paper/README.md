# The technical report

This folder holds the build of a technical report on the evaluation in this repository. The report has not been peer reviewed, and every page of the PDF carries the line "Technical report. Not peer reviewed." and its page number. The text of the report is `report.template.md`, and every entry of `references.bib` carries a comment that says how it was checked. The build is adapted from the manuscript build of [central-asia-yll](https://github.com/IskakovDamir/central-asia-yll).

## Files

- `report.template.md` is the text. Every number taken from the records is a placeholder such as `{{servers_correct}}`, and every table is a placeholder such as `{{table_outcomes}}` on a line of its own.
- `report.md` is the rendered text, written by `render.py`. Edit the template, never this file.
- `values.csv` lists every placeholder of the template with the text put in and what it is.
- `render.py` fills the template from `paper_values()` in `report.py`, which computes every value from the stored records with the code that writes RESULTS.md, and takes every table from RESULTS.md. The render fails on a placeholder that `paper_values()` does not define, and on a number typed by hand that matches none of the forms in `TYPED` (a year, a date, a version number, a citation key, a page locator, a reference to a figure, table or section, a web address, or a name that holds a number). The check sees only numbers written with digits, so a count written as a word, such as "two", passes it; such words in the text are counts of design elements fixed in DESIGN.md, and a new count of the records belongs in a placeholder.
- `references.bib` holds the references, which pandoc formats in its built-in Chicago author-date style.
- `header.tex` and `filter.lua` set the layout of the PDF: A4, 11pt serif type, a line spacing of 1.15, no line numbers, the notice and the page number on every page, figures at the full text width and tables fitted to the page.
- `build.py` renders the text, converts it with pandoc and compiles it with tectonic. `report.pdf` is the PDF, and `build.json` records the SHA-256 of every file the PDF was built from (`build.py` among them) and of the PDF itself, the date of the build and the versions of pandoc, tectonic and tectonic's bundle.

## Write the report

```bash
uv run paper/render.py --list   # every value and table that the template can name, with what it is
uv run paper/render.py          # writes report.md and values.csv
```

A value that the text needs and `--list` does not show is added to `paper_values()` in `report.py`, computed from the records. A constant fixed in DESIGN.md that the text states, such as a tolerance, is added to `TYPED` in `render.py` with the section of DESIGN.md that fixes it.

## Build the PDF

The build needs [tectonic](https://tectonic-typesetting.github.io) on the path. pandoc comes from the `pypandoc_binary` wheel, which `uv` fetches for the run.

```bash
uv run --with pypandoc_binary==1.17 paper/build.py           # a release: stops on text that the author has to fill in
uv run --with pypandoc_binary==1.17 paper/build.py --draft   # a draft: builds, and lists that text in build.json
```

The script renders `report.md`, converts it to LaTeX in `paper/build/` (not in git), compiles it with tectonic, copies the PDF here and writes `build.json`. It stops on a placeholder without a value, a number typed by hand outside `TYPED`, a citation missing from the `.bib`, a character the font lacks, an email address, and an en or em dash. Without `--draft` it also stops on text in square brackets that the author still has to fill in, such as "[To be completed by the author.]"; with `--draft` it builds the PDF and lists that text under `draft` in `build.json`, and `--check` names it. tectonic writes the date in `BUILD_DATE` of `build.py` where it would write the time of the run, so a rebuild from the same inputs with the same tools reproduces the SHA-256 that `build.json` records. Change that date when the text changes.

## Check it

These checks need neither pandoc nor tectonic, and CI runs all three.

```bash
uv run paper/render.py --check
uv run paper/build.py --check
uvx pytest -q tests/test_paper_build.py
```

The first fails when `report.md` or `values.csv` no longer matches the template and the records. The second and third fail when the Markdown, the `.bib`, the header, the filter, the build script, a figure or the PDF has changed since the last build.

## Reviews of the draft

No human expert has reviewed this report. On 2026-12-21 separate Claude agents reviewed the draft of the report and its build, for its methods and for the honesty of its claims. These are AI reviews. Each finding was checked against the records before the text changed, and these changes followed.

- The fetches of pages of this project by web runs are now named by kind from the records (`report.OWN_KINDS`): the servers' repositories on GitHub, their listings on Glama and the author's analysis repository central-asia-yll. The earlier text named pages in the ToolUniverse repository, which only a second run fetched.
- The text says that the kinds of question and their rules were defined by the author of the servers and correspond to their tools, that the YLL rules are the default rules of who-europe-mcp's YLL tool, and that the random draw chose only the parameters within these kinds.
- The web condition is described with what Claude Code's documentation says about WebFetch, a second model that reads the page and answers the agent's prompt, and Table 3 lists `--allowedTools`, `--model` and `--effort`.
- The abstract names the readings made with an AI assistant, the machine's sleep and the kinds of question chosen by the author. The title speaks of four sources, and the text says that years of life lost are computed from one of them.
- The statements on the incorrect answers with the servers now follow `text_readings.json`: every reply gave its count as the database's figure, and the counts of replies that say that the count follows Health Canada's search, or that tie only their counting of duplicates to it, are computed. The statement on the active-ingredient answers says for how many the extract gave a different count.
- The text now says that the author built the servers with Claude Code, that the first published scoring said "read by a person" and was corrected in `f2a9511`, that the run used `run.py` as committed in `e942275`, that the dates in DESIGN.md, checks.md and validation.json are local dates (UTC+5), and that one run counted as awake ran with the lid closed. Intervals and bounds are worded as 95 % intervals and as bounds on what they bound, and two statements of the Discussion are limited to this evaluation.
- `build.py` stops on text that the author has to fill in unless the build is a draft.
- The paragraph on the web run that fetched central-asia-yll now says that its reply lists that repository's `data/README.md` among its sources and cites it for the years that Tajikistan lacks in HFA-MDB, which that file stated at the time of the run, and that the reading of the reply in `text_readings.json` names a page of this project among the listings that its NO DATA was inferred from. It also names the other correct run that fetched a page of this project, which asked who-europe-mcp's README for the cause list of its question.
- The second web run of `yll-04` is no longer said to corroborate the loss values from outside. The text gives the sources of the deaths and of the loss values as its reply gives them, says that the run had asked two pages of this project for the loss values before it read WHO's table through a text-extraction proxy, limits the outside check to the deaths by age and the calculation, and says that this run is the whole difference between the web counts of Table 4 and Table 13.
- The paragraph on the comparison with Health Canada's search now says that the search equalled the extract for the answers on brand names and serious reports and for one of the answers on active ingredients (`ingredient_extract_same`), where it had said "for 6 answers" and so contradicted itself.

The text in square brackets of the Declarations (the release tag, the funding and the author contributions) is left for the author to fill in, so the PDF built now is a draft.
