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


def test_issue_tab_comes_first_and_modal_exists():
    html = (DOCS / "index.html").read_text(encoding="utf-8")
    assert 'id="panel-issue"' in html and '<dialog id="modal"' in html
    assert html.index('data-tab="issue"') < html.index('data-tab="us"')


def test_app_renders_issues_and_headline_sources_from_report_only():
    js = (DOCS / "app.js").read_text(encoding="utf-8")
    for needed in ("headline_sources", "title_ko", "showModal", "원문 보기", "제목 기준"):
        assert needed in js, needed
    assert js.count("fetch(") == 1 and "getJSON(`data/" in js          # 기사 사이트에 직접 요청하지 않는다


def test_sample_report_has_issues_in_new_format():
    rep = json.loads((Path(__file__).parent / "fixtures" / "report_sample.json").read_text(encoding="utf-8"))
    assert len(rep["commentary"]["issues"]) == 2 and len(rep["commentary"]["headline_sources"]) == 3
    assert any("<script>" in i["title_ko"] for i in rep["commentary"]["issues"])   # 화면에 글자 그대로 보여야 한다


def test_footer_says_how_text_was_written():
    html = (DOCS / "index.html").read_text(encoding="utf-8")
    assert "이슈 요약은" in html and "본문" in html
