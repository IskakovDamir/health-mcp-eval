# /// script
# requires-python = ">=3.11"
# ///
"""Build paper/report.pdf from paper/report.template.md, and record what it was built from.

Usage:
    uv run --with pypandoc_binary==1.17 paper/build.py           # render, convert, compile, record
    uv run --with pypandoc_binary==1.17 paper/build.py --draft   # the same, with text that the author has to fill in
    uv run paper/build.py --check                                 # fails if paper/build.json no longer matches the files

The build needs pandoc, which the pypandoc_binary wheel brings, and tectonic on PATH (or its path in $TECTONIC).
tectonic downloads the TeX packages it needs on the first run and caches them ($TECTONIC_CACHE_DIR sets where). The
check needs neither.

1. paper/render.py writes paper/report.md from the template and the stored records. It fails on a placeholder that
   report.py does not define and on a number typed by hand outside the forms of its TYPED.
2. The build stops on an email address or an en or em dash in the report or the .bib, and on a citation without a
   .bib. Comments go to the issue tracker of the repository. It also stops on text in square brackets that the author
   still has to fill in, such as "[To be completed by the author.]", unless it is run with --draft, and then
   paper/build.json lists that text under "draft".
3. pandoc turns paper/report.md into LaTeX in paper/build/ (not in git): citeproc with paper/references.bib in
   pandoc's built-in Chicago author-date style, the filter paper/filter.lua and the header paper/header.tex, on A4
   paper in 11pt. It fails on any warning, such as a citation key missing from the .bib.
4. tectonic compiles the LaTeX in the repository root, where it finds the figures (-Z search-path), and the PDF is
   copied to paper/report.pdf. A character that the font lacks fails the build.
5. paper/build.json records the SHA-256 of every input (the Markdown, the .bib, the header, the filter, this script
   and each figure that the text shows), the SHA-256 of the PDF, the date of the build and the versions of pandoc,
   tectonic and tectonic's bundle. tests/test_paper_build.py runs the same comparison as --check in CI, so a PDF older
   than its inputs fails CI.

Every page of the PDF carries "Technical report. Not peer reviewed." (paper/header.tex) and its page number, and the
title page carries BUILD_DATE. tectonic writes BUILD_DATE (through SOURCE_DATE_EPOCH) where it would write the time of
the run, so a rebuild from the same inputs with the same tools gives the SHA-256 that build.json records. Change
BUILD_DATE when the text changes.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import UTC, date, datetime
from pathlib import Path

PAPER = Path(__file__).resolve().parent
ROOT = PAPER.parent
TEMPLATE = PAPER / "report.template.md"
REPORT = PAPER / "report.md"
BIB = PAPER / "references.bib"
HEADER = PAPER / "header.tex"
FILTER = PAPER / "filter.lua"
SCRIPT = Path(__file__).resolve()
PDF = PAPER / "report.pdf"
RECORD = PAPER / "build.json"
BUILD = PAPER / "build"
PYPANDOC = "pypandoc_binary==1.17"
COMMAND = f"uv run --with {PYPANDOC} paper/build.py"
BUILD_DATE = date(2026, 12, 22)  # the date on the title page, and SOURCE_DATE_EPOCH for tectonic
NOTICE = "Technical report. Not peer reviewed."  # set on every page by paper/header.tex

IMAGE = re.compile(r"!\[(?:[^\[\]]|\[[^\[\]]*\])*\]\(\s*<?([^)\s>]+)")  # the path of a Markdown image
CITATION = re.compile(r"(?<![\w.])@\w")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
DASH = re.compile("[\u2012\u2013\u2014\u2015]")
CODE = re.compile(r"```.*?```|`[^`\n]*`", re.DOTALL)
OPEN = re.compile(r"\[(?:To be |the tag )[^\]\n]*\]")  # text in square brackets that the author still has to fill in
PANDOC_OPTIONS = [
    "--from=markdown",
    "--to=latex",
    "--standalone",
    "--citeproc",  # before the filter, so that the filter also sees the reference list
    f"--lua-filter={FILTER.relative_to(ROOT)}",
    f"--include-in-header={HEADER.relative_to(ROOT)}",
    "--metadata=link-citations:true",
    "--metadata=lang:en-GB",
    "--variable=documentclass:article",
    "--variable=fontsize:11pt",
    "--variable=papersize:a4",
    "--variable=geometry:margin=2.5cm",
    "--variable=colorlinks:true",
    "--variable=linkcolor:black",
    "--variable=citecolor:black",
    "--variable=urlcolor:NavyBlue",
    "--fail-if-warnings",
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def name(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def resolve(src: str) -> Path:
    """An image path as paper/filter.lua reads it: beside paper/report.md, as GitHub does, or from the root."""
    if src.startswith("/"):
        return Path(src)
    if src.startswith("../"):
        return (ROOT / src[3:]).resolve()
    beside = (PAPER / src).resolve()
    return beside if beside.exists() else (ROOT / src).resolve()


def figures(markdown: str) -> list[Path]:
    """The image files that the report shows, in the order of the text."""
    return list(dict.fromkeys(resolve(src) for src in IMAGE.findall(CODE.sub(" ", markdown))))


def inputs() -> dict[str, str]:
    """The SHA-256 of every file the PDF is built from, by its path in the repository."""
    paths = [REPORT, *([BIB] if BIB.exists() else []), HEADER, FILTER, SCRIPT, *figures(REPORT.read_text())]
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        raise SystemExit(f"inputs of the PDF are missing: {missing}")
    return {name(path): sha256(path) for path in paths}


def stale() -> list[str]:
    """What differs between paper/build.json and the files as they are now (empty if the PDF is current)."""
    recorded = json.loads(RECORD.read_text())
    now = inputs()
    problems = [f"{path}: a new input since the PDF was built" for path in now if path not in recorded["inputs"]]
    problems += [f"{path}: no longer an input" for path in recorded["inputs"] if path not in now]
    problems += [
        f"{path}: changed since the PDF was built"
        for path, digest in now.items()
        if path in recorded["inputs"] and recorded["inputs"][path] != digest
    ]
    for path, digest in recorded["output"].items():
        if not (ROOT / path).exists() or sha256(ROOT / path) != digest:
            problems.append(f"{path}: differs from the PDF that the build recorded")
    return problems


def emails(*paths: Path) -> list[str]:
    """Email addresses in the files of the report: comments go to the repository's issue tracker."""
    return [f"{name(p)}: {m}" for p in paths if p.exists() for m in EMAIL.findall(CODE.sub(" ", p.read_text()))]


def dashes(*paths: Path) -> list[str]:
    """Lines of the files of the report that hold an en or em dash, which the writing rules exclude."""
    return [f"{name(p)}:{i}" for p in paths if p.exists() for i, line in enumerate(p.read_text().split("\n"), 1)
            if DASH.search(line)]  # fmt: skip


def open_items(*paths: Path) -> list[str]:
    """Text in square brackets that the author still has to fill in, by file and line."""
    return [f"{name(p)}:{i}: {m}" for p in paths if p.exists() for i, line in enumerate(p.read_text().split("\n"), 1)
            for m in OPEN.findall(line)]  # fmt: skip


def tectonic_bundle() -> dict[str, str]:
    """The bundle of TeX files that tectonic used, by its address and digest, as its cache records them."""
    cache = os.environ.get("TECTONIC_CACHE_DIR")
    folder = Path(cache) / "bundles" / "hashes" if cache else None
    if not folder or not folder.is_dir():
        return {}
    found = {}
    for path in sorted(folder.iterdir()):
        if path.suffix == ".tar":  # files named after the address, with ":" and "/" written as ",58," and ",47,"
            address = path.name.replace(",58,", ":").replace(",47,", "/")
            found[address] = path.read_text().strip()
    return found


def run(command: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False, env=env)
    if result.returncode != 0:
        print(result.stdout, result.stderr, sep="\n", file=sys.stderr)
        raise SystemExit(f"failed: {' '.join(map(str, command))}")
    return result


def tectonic() -> str:
    found = os.environ.get("TECTONIC") or shutil.which("tectonic")
    if not found:
        raise SystemExit("tectonic is not on PATH; install it (https://tectonic-typesetting.github.io) or set TECTONIC")
    return found


def build(draft: bool) -> None:
    try:
        import pypandoc
    except ImportError:
        raise SystemExit(f"pandoc comes from {PYPANDOC}; run: {COMMAND}") from None
    pandoc = pypandoc.get_pandoc_path()
    print(run([sys.executable, name(PAPER / "render.py")]).stdout, end="")
    markdown = REPORT.read_text()
    found = emails(TEMPLATE, REPORT, BIB)
    if found:
        raise SystemExit(f"an email address is in the report; use the repository's issue tracker: {found}")
    found = dashes(TEMPLATE, REPORT, BIB)
    if found:
        raise SystemExit(f"an en or em dash is in the report or its references: {found}")
    unfilled = open_items(REPORT)
    if unfilled and not draft:
        raise SystemExit(f"text that the author has to fill in is in the report; fill it in, or build a draft with "
                         f"--draft: {unfilled}")  # fmt: skip
    if CITATION.search(CODE.sub(" ", markdown)) and not BIB.exists():
        raise SystemExit(f"the report cites sources and {name(BIB)} does not exist")
    BUILD.mkdir(exist_ok=True)
    tex = BUILD / "report.tex"
    bibliography = [f"--bibliography={name(BIB)}"] if BIB.exists() else []
    when = f"--metadata=date:{BUILD_DATE.day} {BUILD_DATE:%B %Y}"
    run([pandoc, name(REPORT), *PANDOC_OPTIONS, *bibliography, when, f"--output={name(tex)}"])
    epoch = int(datetime(BUILD_DATE.year, BUILD_DATE.month, BUILD_DATE.day, tzinfo=UTC).timestamp())
    environment = {**os.environ, "SOURCE_DATE_EPOCH": str(epoch), "TZ": "UTC"}  # the same PDF in every time zone
    run([tectonic(), "--keep-logs", "--chatter=minimal", "-Z", "search-path=.", f"--outdir={name(BUILD)}", name(tex)],
        env=environment)  # fmt: skip
    log = (BUILD / "report.log").read_text(errors="replace")
    missing = sorted(set(re.findall(r"Missing character: There is no (.+?) in font", log)))
    if missing:
        raise SystemExit(f"the font has no glyph for {missing}; see {name(BUILD / 'report.log')}")
    overfull = re.findall(r"Overfull \\hbox \((\d+(?:\.\d+)?)pt too wide\)", log)
    wide = [float(points) for points in overfull if float(points) > 1]
    if wide:
        print(f"note: {len(wide)} lines run into the margin by more than 1pt (at most {max(wide):.1f}pt)")
    shutil.copyfile(BUILD / "report.pdf", PDF)
    record = {
        "built_by": COMMAND + (" --draft" if draft else ""),
        "checked_by": "tests/test_paper_build.py and paper/build.py --check",
        "build_date": BUILD_DATE.isoformat(),
        "source_date_epoch": epoch,
        "inputs": inputs(),
        "output": {name(PDF): sha256(PDF)},
        "tools": {
            "pandoc": pypandoc.get_pandoc_version(),
            "pypandoc_binary": PYPANDOC.split("==")[1],
            "tectonic": run([tectonic(), "--version"]).stdout.split()[-1],
            "tectonic_bundle": tectonic_bundle() or "not found in $TECTONIC_CACHE_DIR",
            "citation_style": "pandoc's built-in Chicago Manual of Style author-date",
        },
        "draft": unfilled,
    }
    RECORD.write_text(json.dumps(record, indent=2) + "\n")
    print(f"wrote {name(PDF)} and {name(RECORD)} ({len(record['inputs'])} inputs)")
    if unfilled:
        print(f"note: a draft; text that the author has to fill in: {unfilled}")


def main() -> None:
    if "--check" not in sys.argv:
        build(draft="--draft" in sys.argv)
        return
    if not RECORD.exists():
        raise SystemExit(f"{name(RECORD)} does not exist; run: {COMMAND}")
    problems = stale()
    for problem in problems:
        print(problem)
    if problems:
        raise SystemExit(f"the PDF is out of date; run: {COMMAND}")
    print(f"{name(PDF)} was built from the current inputs")
    unfilled = json.loads(RECORD.read_text()).get("draft")
    if unfilled:
        print(f"note: the PDF is a draft; text that the author has to fill in: {unfilled}")


if __name__ == "__main__":
    main()
