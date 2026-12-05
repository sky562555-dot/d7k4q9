import json
from datetime import date

import pandas as pd
import pytest

from mdr import collect, events, issues, kr, market, news, us
from mdr.collect import build_raw, main
from mdr.config import load_config
from mdr.schema import validate_raw

CFG = load_config()
TODAY = date(2026, 12, 8)          # 화
US_SESSION = date(2026, 12, 7)
KR_SESSION = date(2026, 12, 7)


def table(rows):
    cols = us.COLUMNS
    return pd.DataFrame([dict(zip(cols, r)) for r in rows], columns=cols)


US_ROWS = [
    ("NVDA", "Nvidia", "US", "기술", 140.0, 6.0, 900, 100, 140.0, 80.0),
    ("AMD", "AMD", "US", "기술", 120.0, 0.0, 100, 100, 200.0, 80.0),
    ("DOWN", "Down Co", "US", "금융", 20.0, -7.0, 100, 100, 50.0, 10.0),
    ("QUIET", "Quiet Co", "US", "소재", 30.0, 0.0, 100, 100, 50.0, 10.0),
]
KR_ROWS = [
    ("005930", "삼성전자", "KOSPI", "전기전자", 71000.0, 5.5, 100, 100, 90000.0, 50000.0),
    ("000660", "SK하이닉스", "KOSPI", "전기전자", 180000.0, 0.0, 100, 100, 250000.0, 100000.0),
    ("247540", "에코프로비엠", "KOSDAQ", "화학", 150000.0, -6.0, 100, 100, 300000.0, 100000.0),
]


@pytest.fixture
def fakes(monkeypatch, tmp_path):
    state = {"us_session": US_SESSION, "kr_session": KR_SESSION, "kr_source": "krx", "news_for": []}
    monkeypatch.setattr(us, "us_universe", lambda cfg=None: pd.DataFrame({"ticker": [r[0] for r in US_ROWS], "name": [r[1] for r in US_ROWS], "sector": [r[3] for r in US_ROWS]}))
    monkeypatch.setattr(us, "fetch_us", lambda uni, cfg, before=None: (table(US_ROWS), state["us_session"]))
    monkeypatch.setattr(collect, "today_kst", lambda: TODAY)
    monkeypatch.setattr(market, "fetch_temperature", lambda cfg, before=None: [
        {"key": k, "name": n, "value": 100.0, "change_pct": 1.5 if k == "sox" else 0.1} for k, n, _ in cfg["temperature"]])
    monkeypatch.setattr(market, "fetch_us_sectors", lambda cfg, before=None: [{"name": "기술", "change_pct": 1.0}])
    monkeypatch.setattr(kr, "last_session", lambda before=None: state["kr_session"])

    def universe(session, cfg, cache):
        if state["kr_source"] == "none":
            return pd.DataFrame(columns=kr.UNIVERSE_COLUMNS), "none"
        return pd.DataFrame({"ticker": [r[0] for r in KR_ROWS], "name": [r[1] for r in KR_ROWS],
                             "market": [r[2] for r in KR_ROWS], "sector": [r[3] for r in KR_ROWS]}), state["kr_source"]

    monkeypatch.setattr(kr, "kr_universe", universe)
    monkeypatch.setattr(kr, "fetch_kr", lambda uni, cfg, before=None: (table(KR_ROWS), state["kr_session"]) if len(uni) else (table([]), None))
    monkeypatch.setattr(kr, "fetch_flows", lambda session: {"foreign_buy": [{"ticker": "005930", "name": "삼성전자", "net_value": 5}], "foreign_sell": [], "inst_buy": [], "inst_sell": []})
    monkeypatch.setattr(kr, "kr_sectors", lambda session: [{"name": "전기전자", "change_pct": 2.0}])
    monkeypatch.setattr(events, "us_rating_changes", lambda stocks, session: [{"ticker": "NVDA", "name": "Nvidia", "firm": "F", "action": "up", "from_grade": "Hold", "to_grade": "Buy", "target_price": 160.0, "url": "https://finance.yahoo.com/quote/NVDA/analysis/"}])
    monkeypatch.setattr(events, "us_earnings", lambda stocks, session: ([{"ticker": "NVDA", "name": "Nvidia", "date": "2026-12-07", "eps_actual": 1.0, "eps_estimate": 0.9}], [{"ticker": "AMD", "name": "AMD", "date": "2026-12-08", "eps_actual": None, "eps_estimate": 0.5}]))
    monkeypatch.setattr(events, "kr_disclosures", lambda stocks, session, key: [{"ticker": "005930", "name": "삼성전자", "title": "공시", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=1", "filed_at": "2026-12-07"}])

    def collect_news(stocks, since, limit):
        state["news_for"] += [s["ticker"] for s in stocks]
        return {s["ticker"]: [] for s in stocks}

    monkeypatch.setattr(news, "collect_news", collect_news)
    monkeypatch.setattr(issues, "collect_issues", lambda cfg, now: [
        {"title": "금리 동결", "url": "https://a.example/1", "source": "가신문", "lang": "ko", "published": "2026-12-08T05:00:00+09:00"}])
    return state


def test_raw_has_all_top_level_keys(fakes, tmp_path):
    raw = build_raw(TODAY, CFG, None, tmp_path)
    assert set(raw) == {"date", "generated_at", "temperature", "us", "kr", "semis", "calendar", "news", "issues"}
    assert raw["issues"][0]["url"] == "https://a.example/1"
    assert validate_raw(raw) == []
    assert raw["date"] == "2026-12-08" and raw["us"]["session_date"] == "2026-12-07"
    assert [s["ticker"] for s in raw["us"]["movers"]] == ["DOWN", "NVDA"]
    assert {s["ticker"] for s in raw["kr"]["movers"]} == {"005930", "247540"}
    assert raw["kr"]["source"] == "krx" and raw["kr"]["flows"]["foreign_buy"][0]["ticker"] == "005930"
    json.dumps(raw, allow_nan=False)


def test_us_holiday_marks_closed_and_empties_movers(fakes, tmp_path):
    fakes["us_session"] = date(2026, 12, 4)
    prev = {"us": {"session_date": "2026-12-04"}, "kr": {"session_date": "2026-12-04"}}
    raw = build_raw(TODAY, CFG, prev, tmp_path)
    assert raw["us"]["closed"] is True and raw["us"]["movers"] == []
    assert raw["us"]["rating_changes"] == [] and raw["us"]["earnings_reported"] == [] and raw["us"]["sectors"] == []
    assert raw["kr"]["closed"] is False and raw["kr"]["movers"]
    assert all(s["market"] != "US" for s in raw["semis"]["stocks"])
    assert "NVDA" not in raw["news"] and validate_raw(raw) == []


def test_kr_holiday_marks_closed(fakes, tmp_path):
    fakes["kr_session"] = date(2026, 12, 4)
    prev = {"us": {"session_date": "2026-12-04"}, "kr": {"session_date": "2026-12-04"}}
    raw = build_raw(TODAY, CFG, prev, tmp_path)
    assert raw["kr"]["closed"] is True and raw["kr"]["movers"] == []
    assert raw["kr"]["flows"] == {"foreign_buy": [], "foreign_sell": [], "inst_buy": [], "inst_sell": []}
    assert raw["kr"]["disclosures"] == [] and raw["us"]["closed"] is False


def test_semis_included_even_when_quiet(fakes, tmp_path):
    raw = build_raw(TODAY, CFG, None, tmp_path)
    by = {s["ticker"]: s for s in raw["semis"]["stocks"]}
    assert {"NVDA", "AMD", "005930", "000660"} <= set(by)
    assert by["AMD"]["flags"] == [] and "big_move" in by["NVDA"]["flags"]
    assert raw["semis"]["index_change_pct"] == 1.5


def test_news_only_for_flagged_and_semis(fakes, tmp_path):
    raw = build_raw(TODAY, CFG, None, tmp_path)
    assert "QUIET" not in raw["news"] and "QUIET" not in fakes["news_for"]
    assert {"NVDA", "DOWN", "AMD", "005930", "247540", "000660"} <= set(raw["news"])
    assert len(fakes["news_for"]) == len(set(fakes["news_for"]))


def test_kr_source_none_gives_empty_kr_but_valid_raw(fakes, tmp_path):
    fakes["kr_source"] = "none"
    raw = build_raw(TODAY, CFG, None, tmp_path)
    assert raw["kr"]["source"] == "none" and raw["kr"]["movers"] == [] and raw["kr"]["closed"] is False
    assert validate_raw(raw) == [] and raw["us"]["movers"]


def test_main_writes_raw_json(fakes, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.yaml").write_text(open(collect.REPO_CONFIG, encoding="utf-8").read(), encoding="utf-8")
    assert main(["--date", "2026-12-08"]) == 0
    raw = json.loads((tmp_path / "data" / "2026-12-08" / "raw.json").read_text(encoding="utf-8"))
    assert raw["date"] == "2026-12-08"


def test_non_report_day_writes_nothing(fakes, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["--date", "2026-12-07"]) == 0
    assert not (tmp_path / "data").exists()


def test_invalid_raw_is_not_written(fakes, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.yaml").write_text(open(collect.REPO_CONFIG, encoding="utf-8").read(), encoding="utf-8")
    monkeypatch.setattr(collect, "validate_raw", lambda raw: ["문제"])
    assert main(["--date", "2026-12-08"]) == 1
    assert not (tmp_path / "data" / "2026-12-08" / "raw.json").exists()


def test_main_uses_previous_report_to_detect_holiday(fakes, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.yaml").write_text(open(collect.REPO_CONFIG, encoding="utf-8").read(), encoding="utf-8")
    prev = tmp_path / "data" / "2026-12-05"
    prev.mkdir(parents=True)
    (prev / "raw.json").write_text(json.dumps({"us": {"session_date": "2026-12-07"}, "kr": {"session_date": "2026-12-04"}}), encoding="utf-8")
    assert main(["--date", "2026-12-08"]) == 0
    raw = json.loads((tmp_path / "data" / "2026-12-08" / "raw.json").read_text(encoding="utf-8"))
    assert raw["us"]["closed"] is True and raw["kr"]["closed"] is False


def test_lagging_index_is_replaced_from_krx_or_blanked(fakes, tmp_path, monkeypatch):
    monkeypatch.setattr(market, "fetch_temperature", lambda cfg, before=None: [
        {"key": "sox", "name": "필라델피아 반도체", "value": 5000.0, "change_pct": 1.5, "date": "2026-12-07"},
        {"key": "kospi", "name": "코스피", "value": 2500.0, "change_pct": 3.0, "date": "2026-12-04"},
        {"key": "kosdaq", "name": "코스닥", "value": 800.0, "change_pct": 3.0, "date": "2026-12-04"},
    ])
    monkeypatch.setattr(kr, "index_quote", lambda session, key: (2400.0, -4.0) if key == "kospi" else None)
    temp = {t["key"]: t for t in build_raw(TODAY, CFG, None, tmp_path)["temperature"]}
    assert (temp["kospi"]["value"], temp["kospi"]["change_pct"], temp["kospi"]["date"]) == (2400.0, -4.0, "2026-12-07")
    assert temp["kosdaq"]["change_pct"] is None and temp["kosdaq"]["date"] == "2026-12-04"
    assert temp["sox"]["change_pct"] == 1.5


def test_closed_us_market_blanks_semis_index_change(fakes, tmp_path):
    prev = {"us": {"session_date": "2026-12-07"}, "kr": {"session_date": "2026-12-04"}}
    raw = build_raw(TODAY, CFG, prev, tmp_path)
    assert raw["us"]["closed"] is True and raw["semis"]["index_change_pct"] is None


def test_report_day_bars_are_excluded_everywhere(fakes, tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(us, "fetch_us", lambda uni, cfg, before=None: (seen.setdefault("us", before), (table(US_ROWS), US_SESSION))[1])
    monkeypatch.setattr(kr, "last_session", lambda before=None: (seen.setdefault("ks", before), KR_SESSION)[1])
    monkeypatch.setattr(kr, "fetch_kr", lambda uni, cfg, before=None: (seen.setdefault("kr", before), (table(KR_ROWS), KR_SESSION))[1])
    build_raw(TODAY, CFG, None, tmp_path)
    assert seen == {"us": TODAY, "ks": TODAY, "kr": TODAY}


def test_main_refuses_a_date_that_is_not_today(fakes, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(collect, "today_kst", lambda: date(2026, 12, 9))
    assert main(["--date", "2026-12-08"]) == 1
    assert not (tmp_path / "data").exists()


def test_closed_market_indexes_have_no_change(fakes, tmp_path, monkeypatch):
    monkeypatch.setattr(market, "fetch_temperature", lambda cfg, before=None: [
        {"key": "sox", "name": "필라델피아 반도체", "value": 5000.0, "change_pct": 1.5, "date": "2026-12-07"},
        {"key": "kospi", "name": "코스피", "value": 2500.0, "change_pct": 3.0, "date": "2026-12-07"},
    ])
    prev = {"us": {"session_date": "2026-12-07"}, "kr": {"session_date": "2026-12-04"}}
    temp = {t["key"]: t for t in build_raw(TODAY, CFG, prev, tmp_path)["temperature"]}
    assert temp["sox"]["change_pct"] is None and temp["sox"]["value"] == 5000.0
    assert temp["kospi"]["change_pct"] == 3.0


def test_issue_feed_failure_leaves_empty_list_and_report_goes_on(fakes, tmp_path, monkeypatch):
    def boom(cfg, now):
        raise RuntimeError("feed parser blew up")

    monkeypatch.setattr(issues, "collect_issues", boom)
    raw = build_raw(TODAY, CFG, None, tmp_path)
    assert raw["issues"] == [] and raw["us"]["movers"] and validate_raw(raw) == []
