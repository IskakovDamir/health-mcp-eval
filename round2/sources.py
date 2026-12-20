# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx>=0.27", "certifi>=2024.2.2"]
# ///
"""Record the state of the sources before the first session and after the last, and list the questions whose value
changed in between (AMENDMENT.draft.md, "Runs").

Usage:
  uv run round2/sources.py snapshot --questions round2/main/questions.jsonl --out round2/main/sources_before.json
  uv run round2/sources.py snapshot --questions round2/main/questions.jsonl --out round2/main/sources_after.json
  uv run round2/sources.py compare --questions round2/main/questions.jsonl --before round2/main/sources_before.json \\
      --after round2/main/sources_after.json [--raw-after <folder with WHO's raw files downloaded again>] \\
      --out round2/main/changed.json

A snapshot holds, read fresh and never from the draw's cache: the Last-Modified and Content-Length that WHO's server
gives for each raw file of the WHO Mortality Database, and for every common-indicator question the value that
WHO/Europe's API and the World Bank's API give now for its country and year, with each answer's update date. It
sends one request per indicator and per World Bank series, one at a time, and a HEAD request per raw file.

compare lists every question whose answer is no longer what the source gives: a common question when the API's value
differs from the stored answer in either snapshot, a lookup when a raw file changed and the count computed again from
the new files (--raw-after, with check_answers.py) differs. analysis.py reads the list (--changed) and reports the
result without those pairs as a sensitivity analysis.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from round2 import common, hfa, wmd  # noqa: E402
from round2.common import now  # noqa: E402


def snapshot(questions: list[dict[str, Any]], scratch: Path) -> dict[str, Any]:
    import httpx

    common.CACHE = scratch  # a new, empty folder: every answer is read fresh
    files = {}
    for name in [*wmd.PARTS, wmd.CODES_FILE]:
        head = httpx.head(wmd.BASE_URL + name, headers={"User-Agent": common.USER_AGENT}, timeout=60)
        files[name] = {"last_modified": head.headers.get("last-modified"),
                       "content_length": head.headers.get("content-length")}  # fmt: skip
    values: dict[str, dict[str, Any]] = {}
    updated: dict[str, Any] = {}
    asked = [q for q in questions if q["stratum"] == "common"]
    for code in sorted({q["indicator"] for q in asked}):
        series = hfa.who_series(code)
        updated[code] = series.source.get("data_updated_on")
        for q in asked:
            if q["indicator"] == code:
                values.setdefault(q["id"], {})[code] = series.values.get((q["country"], q["year"]))
    scales = {
        i["world_bank_series"]["code"]: (i["world_bank_series"]["scale"], i["world_bank_series"]["offset"])
        for i in json.loads((HERE / "indicators.json").read_text())["indicators"]
        if i["world_bank_series"]
    }
    for code in sorted({o["series"] for q in asked for o in q["other_values"] if o["series"] in scales}):
        series = hfa.world_bank_series(code, *scales[code])
        updated[code] = series.source.get("lastupdated")
        for q in asked:
            if any(o["series"] == code for o in q["other_values"]):
                values.setdefault(q["id"], {})[code] = series.values.get((q["country"], q["year"]))
    return {"made_at": now(), "raw_files": files, "updated": updated, "values": values}


def changed_common(questions: list[dict[str, Any]], before: dict[str, Any], after: dict[str, Any]) -> list[dict]:
    out = []
    for q in questions:
        if q["stratum"] != "common":
            continue
        found = [s["values"].get(q["id"], {}).get(q["indicator"]) for s in (before, after)]
        if any(v is None or abs(v - q["answer"]) > 1e-9 for v in found):
            out.append({"id": q["id"], "pair_id": q["pair_id"], "answer": q["answer"], "before": found[0],
                        "after": found[1], "source": q["indicator"]})  # fmt: skip
    return out


def raw_files_changed(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    return sorted(name for name, head in after["raw_files"].items() if before["raw_files"].get(name) != head)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["snapshot", "compare"])
    ap.add_argument("--questions", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--before", type=Path)
    ap.add_argument("--after", type=Path)
    ap.add_argument("--raw-after", type=Path, help="WHO's raw files downloaded again, when compare says they changed")
    args = ap.parse_args()
    questions = [json.loads(x) for x in args.questions.read_text().splitlines() if x.strip()]
    if args.action == "snapshot":
        scratch = args.out.with_name(args.out.stem + "-answers")
        state = snapshot(questions, scratch)
        args.out.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n")
        print(f"{args.out}: {len(state['values'])} questions, updated {state['updated']}")
        return
    before, after = (json.loads(p.read_text()) for p in (args.before, args.after))
    changed = changed_common(questions, before, after)
    files = raw_files_changed(before, after)
    lookups = [q for q in questions if q["stratum"] == "lookup"]
    if files and lookups:
        if not args.raw_after:
            sys.exit(f"WHO's raw files changed ({files}); download them again and give --raw-after")
        import check_answers

        for q in lookups:
            found = check_answers.check_lookup(q, args.raw_after)
            if not found["equal"]:
                changed.append({"id": q["id"], "pair_id": q["pair_id"], "answer": q["answer"], "before": q["answer"],
                                "after": found["found"], "source": "WHO Mortality Database"})  # fmt: skip
    out = {"made_at": now(), "raw_files_changed": files, "updated_before": before["updated"],
           "updated_after": after["updated"], "questions": changed}  # fmt: skip
    args.out.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(f"{len(changed)} questions changed; raw files changed: {files or 'none'}")


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    main()
