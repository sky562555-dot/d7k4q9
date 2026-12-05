import copy

from helpers import sample_raw
from mdr.schema import NO_REASON, validate_raw


def test_sample_raw_is_valid():
    assert validate_raw(sample_raw()) == []
    assert validate_raw(sample_raw(kr_closed=True)) == []


def test_no_reason_constant():
    assert NO_REASON == "뚜렷한 이유 확인 안 됨"


def test_empty_and_non_dict_report_problems():
    assert validate_raw({}) != []
    assert validate_raw([]) != []
    assert validate_raw(None) != []


def test_missing_top_level_key_named():
    raw = sample_raw()
    del raw["semis"]
    assert any("semis" in p for p in validate_raw(raw))


def test_nan_or_missing_close_names_ticker():
    raw = sample_raw()
    raw["us"]["movers"][0]["close"] = float("nan")
    assert any("NVDA" in p for p in validate_raw(raw))
    raw = sample_raw()
    raw["us"]["movers"][0]["change_pct"] = None
    assert any("NVDA" in p for p in validate_raw(raw))


def test_closed_market_must_have_no_movers():
    raw = sample_raw()
    raw["kr"]["closed"] = True
    assert any("kr" in p and "closed" in p for p in validate_raw(raw))


def test_non_https_news_url_reported():
    raw = sample_raw()
    raw["news"]["NVDA"][0]["url"] = "javascript:alert(1)"
    assert any("NVDA" in p for p in validate_raw(raw))


def test_bad_date_reported():
    raw = sample_raw()
    raw["date"] = "01/01/2026"
    assert any("date" in p for p in validate_raw(raw))


def test_validate_does_not_mutate():
    raw = sample_raw()
    before = copy.deepcopy(raw)
    validate_raw(raw)
    assert raw == before


def test_session_on_or_after_report_date_is_rejected():
    from helpers import sample_raw
    raw = sample_raw()
    raw["us"]["session_date"] = raw["date"]
    assert any("session_date" in p for p in validate_raw(raw))


def test_issues_are_optional_but_checked_when_present():
    raw = sample_raw()
    assert raw["issues"] and validate_raw(raw) == []
    del raw["issues"]
    assert validate_raw(raw) == []                     # 예전 raw.json
    raw["issues"] = "없음"
    assert any("issues" in p for p in validate_raw(raw))
    for bad in ({"title": "", "url": "https://a.example/1", "source": "가"},
                {"title": "제목", "url": "http://a.example/1", "source": "가"},
                {"title": "제목", "url": "https://a.example/1"},
                "글"):
        raw["issues"] = [bad]
        assert any("issues" in p for p in validate_raw(raw)), bad
