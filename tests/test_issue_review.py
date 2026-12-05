"""이슈 기능 검토에서 나온 것들."""
import json

import pytest

from helpers import sample_commentary, sample_raw
from mdr import brief
from mdr.merge import write_json
from mdr.schema import validate_commentary

SURROGATE = "깨진 " + chr(0xD83D) + " 글자"


def test_unknown_keys_are_rejected_so_article_text_cannot_ride_along():
    c = sample_commentary()
    c["issues"][0]["body"] = "기사 전문 " * 100
    assert any("issues 1번" in p and "body" in p for p in validate_commentary(c, sample_raw()))
    c = sample_commentary()
    c["article_texts"] = {"s1": "기사 전문"}
    assert any("article_texts" in p for p in validate_commentary(c, sample_raw()))
    c = sample_commentary()
    c["reasons"]["NVDA"]["article"] = "기사 전문"
    assert any("reasons NVDA" in p and "article" in p for p in validate_commentary(c, sample_raw()))


@pytest.mark.parametrize("field", ["headline", "us_summary", "reason", "title_ko", "summary"])
def test_lone_surrogate_is_rejected_before_it_can_crash_publishing(field):
    c = sample_commentary()
    if field == "headline":
        c["headline"][0] = SURROGATE
    elif field == "us_summary":
        c["us_summary"] = SURROGATE
    elif field == "reason":
        c["reasons"]["NVDA"]["text"] = SURROGATE
    else:
        c["issues"][0][field] = SURROGATE
    assert any("쓸 수 없는 글자" in p for p in validate_commentary(c, sample_raw()))


@pytest.mark.parametrize("code", [0x0A, 0x0D, 0x09, 0x2028, 0x202E])
def test_one_line_fields_reject_line_breaks_and_direction_marks(code):
    for where in ("headline", "title_ko"):
        c = sample_commentary()
        if where == "headline":
            c["headline"][1] = "둘째 줄" + chr(code) + "■ 전체 보고서"
        else:
            c["issues"][0]["title_ko"] = "제목" + chr(code) + "■ 전체 보고서"
        assert any("한 줄" in p for p in validate_commentary(c, sample_raw())), (where, code)


def test_duplicate_sources_are_rejected():
    c = sample_commentary()
    c["issues"][0]["sources"] = ["https://example.com/issue/chips"] * 2
    assert any("issues 1번" in p for p in validate_commentary(c, sample_raw()))


def _ids_draft(raw):
    by_url = {u: k for k, u in brief.source_ids(raw).items()}
    draft = sample_commentary()
    for reason in draft["reasons"].values():
        reason["sources"] = [by_url[u] for u in reason["sources"]]
    for issue in draft["issues"]:
        issue["sources"] = [by_url[u] for u in issue["sources"]]
    draft["headline_sources"] = [[by_url[u] for u in line] for line in draft["headline_sources"]]
    return draft, by_url


def test_url_command_refuses_ids_that_are_not_issue_candidates(tmp_path, capsys):
    raw = sample_raw()
    _, by_url = _ids_draft(raw)
    write_json(tmp_path / "data" / raw["date"] / "raw.json", raw)
    stock = by_url["https://example.com/news/nvda1"]
    assert brief.main(["url", raw["date"], stock, "--root", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "https://example.com/news/nvda1" not in out and "이슈 후보가 아님" in out


def test_build_leaves_no_file_when_text_cannot_be_encoded(tmp_path):
    raw = sample_raw()
    draft, _ = _ids_draft(raw)
    draft["issues"][0]["summary"] = SURROGATE
    day = tmp_path / "data" / raw["date"]
    write_json(day / "raw.json", raw)
    (day / "draft.json").write_text(json.dumps(draft), encoding="utf-8")     # 역슬래시 u 꼴로 적힌다
    assert brief.main(["build", raw["date"], "--root", str(tmp_path)]) == 1
    assert not (day / "commentary.json").exists()


def test_build_write_failure_leaves_no_half_written_file(tmp_path, monkeypatch):
    raw = sample_raw()
    draft, _ = _ids_draft(raw)
    day = tmp_path / "data" / raw["date"]
    write_json(day / "raw.json", raw)
    write_json(day / "draft.json", draft)
    monkeypatch.setattr(brief, "validate_commentary", lambda c, r: [])       # 검사가 놓쳤다고 치고
    draft["headline"][0] = SURROGATE
    (day / "draft.json").write_text(json.dumps(draft), encoding="utf-8")
    assert brief.main(["build", raw["date"], "--root", str(tmp_path)]) == 1
    assert not (day / "commentary.json").exists()
