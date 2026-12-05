"""읽기 도구가 거부하는 언론사(매일경제, BBC): 제목과 링크만 싣고 본문은 열지 않는다."""
from datetime import datetime, timedelta, timezone

from helpers import sample_commentary, sample_raw
from mdr import brief, issues
from mdr.config import load_config
from mdr.merge import write_json
from mdr.schema import validate_commentary, validate_raw

NOW = datetime(2026, 12, 8, 21, 30, tzinfo=timezone.utc)


def rss(title, url):
    when = (NOW - timedelta(hours=1)).strftime("%a, %d %b %Y %H:%M:%S GMT")
    return (f'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title><item><title>{title}</title>'
            f"<link>{url}</link><pubDate>{when}</pubDate></item></channel></rss>").encode()


def test_feed_marked_unreadable_flags_its_items():
    cfg = {"issue_feeds": [["가신문", "https://a.example/rss", "ko"], ["막힌신문", "https://b.example/rss", "ko", False]]}
    pages = {"https://a.example/rss": rss("가 기사", "https://a.example/1"), "https://b.example/rss": rss("나 기사", "https://b.example/1")}
    out = {i["source"]: i for i in issues.collect_issues(cfg, NOW, pages.__getitem__)}
    assert out["가신문"]["readable"] is True and out["막힌신문"]["readable"] is False
    raw = sample_raw()
    raw["issues"] = list(out.values())
    assert validate_raw(raw) == []


def test_config_marks_maeil_and_bbc_unreadable_only():
    blocked = {row[0] for row in load_config()["issue_feeds"] if len(row) > 3 and row[3] is False}
    assert blocked == {"매일경제", "BBC"}


def _raw_with_blocked():
    raw = sample_raw()
    raw["issues"][0]["readable"] = False          # 한은 금리 기사: 본문을 열 수 없는 곳
    raw["issues"][1]["readable"] = True
    return raw


def test_brief_marks_unreadable_candidates_and_url_command_refuses_them(tmp_path, capsys):
    raw = _raw_with_blocked()
    by_url = {u: k for k, u in brief.source_ids(raw).items()}
    line = next(l for l in brief.render(raw).splitlines() if "한은, 기준금리 동결" in l)
    assert "본문 못 읽음" in line
    assert "본문 못 읽음" not in next(l for l in brief.render(raw).splitlines() if "Chip export" in l)
    write_json(tmp_path / "data" / raw["date"] / "raw.json", raw)
    ref = by_url["https://example.com/issue/rate"]
    assert brief.main(["url", raw["date"], ref, "--root", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "https://example.com/issue/rate" not in out and "본문을 열지 않는 곳" in out


def test_body_basis_needs_a_readable_source():
    raw = _raw_with_blocked()
    c = sample_commentary()
    c["issues"] = [{"title_ko": "한은, 기준금리 동결", "summary": "한국은행이 기준금리를 그대로 뒀다.",
                    "category": "정책·금리", "basis": "본문", "sources": ["https://example.com/issue/rate"]}]
    assert any("issues 1번" in p and "본문" in p for p in validate_commentary(c, raw))
    c["issues"][0]["basis"] = "제목"
    assert validate_commentary(c, raw) == []
    c["issues"][0].update(basis="본문", sources=["https://example.com/issue/chips", "https://example.com/issue/rate"])
    assert validate_commentary(c, raw) == []      # 읽은 기사가 하나라도 있으면 된다


def test_candidates_without_the_flag_count_as_readable():
    assert validate_commentary(sample_commentary(), sample_raw()) == []     # 예전 raw.json
