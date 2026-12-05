from datetime import date

from mdr.config import load_calendar, load_config


def test_config_has_spec_thresholds():
    c = load_config()
    assert c["screen"] == {
        "top_n": 10,
        "big_move_pct": 5.0,
        "volume_ratio": 3.0,
        "max_missing_ratio": 0.20,
    }
    assert len(c["us_sectors"]) == 11
    assert len(c["temperature"]) == 10
    assert c["kr"]["top_n_per_market"] == 50
    assert c["news"]["per_ticker"] == 3


def test_kr_semis_codes_stay_strings():
    assert load_config()["semis"]["kr"][0] == "005930"


def test_calendar_window(tmp_path):
    p = tmp_path / "calendar.yaml"
    p.write_text(
        "events:\n"
        "  - {date: 2026-12-20, country: US, title: 늦은 일정}\n"
        "  - {date: 2026-12-10, country: US, title: CPI}\n"
        "  - {date: 2026-12-08, country: KR, title: 오늘 일정}\n"
        "  - {date: 2026-12-07, country: US, title: 지난 일정}\n"
        "  - {date: 2026-12-15, country: US, title: FOMC}\n",
        encoding="utf-8",
    )
    out = load_calendar(date(2026, 12, 8), days_ahead=7, path=p)
    assert out == [
        {"date": "2026-12-08", "country": "KR", "title": "오늘 일정"},
        {"date": "2026-12-10", "country": "US", "title": "CPI"},
        {"date": "2026-12-15", "country": "US", "title": "FOMC"},
    ]


def test_calendar_missing_file_is_empty(tmp_path):
    assert load_calendar(date(2026, 12, 8), path=tmp_path / "none.yaml") == []
