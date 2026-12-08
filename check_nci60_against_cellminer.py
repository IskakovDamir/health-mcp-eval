# /// script
# requires-python = ">=3.11"
# dependencies = ["pandas>=2.2", "numpy>=1.26", "httpx>=0.27", "openpyxl>=3.1", "xlrd>=2.0"]
# ///
"""Check the ground-truth correlation code against CellMiner's own Pattern comparison output.

Usage: uv run evaluation/check_nci60_against_cellminer.py <folder with the NSC_PatternComparison.xls files>

The folder holds CellMiner's reply to the Pattern comparison request of 2026-12-08 (reference 860121730) for NSC
609699, 125973 and 119875, kept outside git. The script recomputes, with the code in truth/nci60.py, the Pearson
correlation of each compound with every gene transcript and prints how far it lies from CellMiner's value.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from truth.common import download  # noqa: E402
from truth.nci60 import BASE, TISSUE, TRANSCRIPT, ZSCORE, _excel, _pearson  # noqa: E402

# Columns of the "Gene transcript levels (microarrays)" block in CellMiner's Pattern comparison sheet.
R_COL, GENE_COL = 23, 25


def main() -> None:
    folder = Path(sys.argv[1])
    z = _excel(download(BASE + ZSCORE, "cellminer"), ".xlsx", 8)
    t = _excel(download(BASE + TRANSCRIPT, "cellminer"), ".xls", 10)
    lines = [c for c in z.columns if isinstance(c, str) and ":" in c and c.split(":", 1)[0] in TISSUE]
    z = z.rename(columns={"NSC # b": "nsc"})
    z["nsc"] = z["nsc"].astype(int)
    z[lines] = z[lines].apply(pd.to_numeric, errors="coerce")
    t = t.rename(columns={"Gene name d": "gene"})
    t = t[t["gene"].notna() & ~t["gene"].duplicated(keep=False)]
    t[lines] = t[lines].apply(pd.to_numeric, errors="coerce")
    genes = t["gene"].astype(str).to_numpy()
    gmat = t[lines].to_numpy(dtype=float)
    results = {}
    for path in sorted(folder.glob("*_PatternComparison.xls")):
        nsc = int(path.name.split("_")[0])
        # Sheet "All" lists every gene; sheet "Significant" only those that pass CellMiner's significance cut.
        ref = pd.read_excel(path, sheet_name="All", header=None, skiprows=13, usecols=[R_COL, GENE_COL], engine="xlrd")
        ref.columns = ["r", "gene"]
        ref = ref.dropna().drop_duplicates("gene", keep=False).set_index("gene")["r"].astype(float)
        # CellMiner correlated its own registered pattern (sheet "Input pattern"), from database version 2.14.1.
        pattern = pd.read_excel(path, sheet_name="Input pattern", header=None, skiprows=12, engine="xlrd")
        pattern = pd.Series(pd.to_numeric(pattern[1], errors="coerce").to_numpy(), index=pattern[0])
        inputs = {
            "z_scores_2.16": z.loc[z["nsc"] == nsc, lines].to_numpy(dtype=float)[0],
            "cellminer_input_pattern": pattern.reindex(lines).to_numpy(dtype=float),
        }
        results[nsc] = {}
        for label, x in inputs.items():
            rv, _ = _pearson(x, gmat)
            ours = pd.Series(rv, index=genes)
            common = ref.index.intersection(ours.index)
            diff = (ours[common] - ref[common]).abs()
            results[nsc][label] = {
                "genes_compared": int(len(common)),
                "within_0.005": int((diff <= 0.005).sum()),
                "max_abs_difference": round(float(diff.max()), 4),
                "median_abs_difference": round(float(diff.median()), 5),
                "top_gene_cellminer": str(ref[common].idxmax()),
                "top_gene_ours": str(ours[common].idxmax()),
            }
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
