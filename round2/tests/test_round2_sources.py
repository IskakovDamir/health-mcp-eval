"""The comparison of the sources before the first session and after the last."""

from round2 import sources


def test_changed_sources_are_listed():
    questions = [
        {"id": "c01-ca", "pair_id": "c01", "stratum": "common", "indicator": "HFA_25", "answer": 2.5},
        {"id": "c01-ref", "pair_id": "c01", "stratum": "common", "indicator": "HFA_25", "answer": 1.6},
        {"id": "c02-ca", "pair_id": "c02", "stratum": "common", "indicator": "HFA_25", "answer": 3.0},
    ]
    files = {"morticd10_part1.zip": {"last_modified": "Wed, 02 Sep 2026", "content_length": "1"}}
    before = {"raw_files": files, "values": {"c01-ca": {"HFA_25": 2.5}, "c01-ref": {"HFA_25": 1.6},
                                             "c02-ca": {"HFA_25": 3.0}}}  # fmt: skip
    after = {"raw_files": {"morticd10_part1.zip": {"last_modified": "Mon, 04 Jan 2027", "content_length": "2"}},
             "values": {"c01-ca": {"HFA_25": 2.5}, "c01-ref": {"HFA_25": 1.7}, "c02-ca": {}}}  # fmt: skip
    changed = sources.changed_common(questions, before, after)
    assert [(c["id"], c["after"]) for c in changed] == [("c01-ref", 1.7), ("c02-ca", None)]
    assert sources.raw_files_changed(before, after) == ["morticd10_part1.zip"]
    assert sources.raw_files_changed(before, before) == []
