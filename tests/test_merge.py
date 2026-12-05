import copy
import json
from datetime import date

from helpers import sample_commentary, sample_raw
from mdr.merge import build_report, update_index


def test_report_keeps_raw_numbers_untouched():
    raw, good = sample_raw(), sample_commentary()
    before = copy.deepcopy(raw)
    rep = build_report(raw, good)
    assert {k: v for k, v in rep.items() if k != "commentary"} == before
    assert rep["commentary"] == good and raw == before


def test_index_newest_first_no_duplicates(tmp_path):
    p = tmp_path / "docs" / "data" / "index.json"
    update_index(p, date(2026, 1, 2))
    update_index(p, date(2026, 1, 6))
    update_index(p, date(2026, 1, 3))
    update_index(p, date(2026, 1, 6))
    assert json.loads(p.read_text(encoding="utf-8")) == {"dates": ["2026-01-06", "2026-01-03", "2026-01-02"]}


def test_index_recovers_from_broken_file(tmp_path):
    p = tmp_path / "index.json"
    p.write_text("not json", encoding="utf-8")
    update_index(p, date(2026, 1, 2))
    assert json.loads(p.read_text(encoding="utf-8")) == {"dates": ["2026-01-02"]}
