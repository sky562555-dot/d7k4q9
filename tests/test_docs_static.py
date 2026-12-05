import json
from pathlib import Path

from mdr.mailer import DISCLAIMER
from mdr.schema import validate_commentary, validate_raw

DOCS = Path(__file__).resolve().parents[1] / "docs"


def test_no_innerhtml_with_data():
    js = (DOCS / "app.js").read_text(encoding="utf-8")
    for banned in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
        assert banned not in js


def test_disclaimer_present():
    assert DISCLAIMER in (DOCS / "index.html").read_text(encoding="utf-8")


def test_no_external_scripts_or_styles():
    html = (DOCS / "index.html").read_text(encoding="utf-8")
    assert "http://" not in html and "https://" not in html


def test_links_only_for_https():
    js = (DOCS / "app.js").read_text(encoding="utf-8")
    assert 'startsWith("https://")' in js and 'rel = "noopener noreferrer"' in js


def _check(rep):
    raw = {k: v for k, v in rep.items() if k != "commentary"}
    assert validate_raw(raw) == [] and validate_commentary(rep["commentary"], raw) == []


def test_sample_report_is_valid():
    _check(json.loads((Path(__file__).parent / "fixtures" / "report_sample.json").read_text(encoding="utf-8")))


def test_index_lists_only_existing_reports():
    dates = json.loads((DOCS / "data" / "index.json").read_text(encoding="utf-8"))["dates"]
    assert dates == sorted(dates, reverse=True) and "2026-01-01" not in dates
    for d in dates:
        rep = json.loads((DOCS / "data" / d / "report.json").read_text(encoding="utf-8"))
        assert rep["date"] == d
        _check(rep)
