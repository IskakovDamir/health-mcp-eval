import json

from round2.published import records, scan_block, single_code, structured, years_in


def test_single_code():
    assert single_code("G93") == "G93"
    assert single_code("I21-I21") == "I21"
    assert single_code("104:I219") == "I21"
    assert single_code("I20-I25") is None
    assert single_code("all") is None


def test_years_and_ranges():
    assert years_in("from 2004 to 2006, and 2019") == {2004, 2005, 2006, 2019}
    assert years_in("no year here, 12345") == set()


def test_scan_block_finds_cells_and_skips_range_ends():
    lookups, indicators = scan_block("Kazakhstan 2013: G93 rose; chapter G00-G99 too; physicians per 100 000")
    assert ("KAZ", 2013, "G93") in lookups
    assert ("KAZ", 2013, "G00") not in lookups and ("KAZ", 2013, "G99") not in lookups
    assert ("KAZ", 2013, "HFA_494") in indicators


def test_scan_block_needs_country_and_year():
    assert scan_block("G93 in 2013") == (set(), set())
    assert scan_block("Uzbek data on G93") == (set(), set())


def test_structured_sources():
    manifest = 'path,sha256,retrieved_at,tool,arguments,source_files\nx,y,z,get_deaths_by_age,"{""cause"": ""G93"", ""country"": ""KGZ"", ""sex"": ""ALL"", ""year"": 2015}",f\n'
    assert structured("data/manifest.csv", manifest) == {("KGZ", 2015, "G93")}
    table = "iso3,chapter,year,icd_list,rank,code,deaths\nDEU,I00-I99,2019,104,1,I251,100\n"
    assert structured("data/derived/leading_codes.csv", table) == {("DEU", 2019, "I25")}
    question = json.dumps({"draw": {"wmd_code": 4182, "year": 2016, "icd10": "J18"}})
    assert structured("questions.jsonl", question + "\n") == {("KAZ", 2016, "J18")}


def test_records_split_large_documents():
    small = {"country": "KAZ", "year": 2015, "code": "I21"}
    assert list(records(small)) == [json.dumps(small)]
    large = {"rows": [small] * 200}
    assert all(len(r) < 4000 for r in records(large))


def test_cells_of_the_previous_index_are_kept(monkeypatch, tmp_path):
    from round2 import published

    monkeypatch.setattr(published, "REPOSITORIES", [])
    previous = {"made_at": "then", "sources": [], "lookup_cells": [["KAZ", 2015, "I21", ["repo@abc:REPORT.md"]]],
                "indicator_cells": [["UZB", 2010, "HFA_25", ["repo@abc:README.md"]]]}  # fmt: skip
    out = published.build(tmp_path, previous=previous)
    assert out["lookup_cells"] == previous["lookup_cells"] and out["indicator_cells"] == previous["indicator_cells"]
    assert out["previous_index"]["cells_kept_that_the_current_files_no_longer_hold"] == {
        "lookup_cells": 1,
        "indicator_cells": 1,
    }
