from datetime import date

import pandas as pd

from mdr import events
from mdr.events import kr_disclosures, kr_research, us_earnings, us_rating_changes

SESSION = date(2026, 12, 4)
STOCKS = [{"ticker": "NVDA", "name": "Nvidia"}, {"ticker": "MU", "name": "Micron"}]


def dart_page(rows, total_page=1, status="000"):
    return {"status": status, "message": "정상", "total_page": total_page, "list": rows}


def dart_row(code, name, title, rcept):
    return {"corp_name": name, "stock_code": code, "report_nm": title, "rcept_no": rcept, "rcept_dt": "20261204"}


def test_dart_filters_to_universe_and_builds_url(monkeypatch):
    calls = []

    def fake(url, params):
        calls.append(params)
        return dart_page([
            dart_row("005930", "삼성전자", "자기주식취득결정", "20261204000123"),
            dart_row("999999", "다른회사", "주요사항보고서", "20261204000124"),
            dart_row("", "비상장사", "감사보고서", "20261204000125"),
        ])

    monkeypatch.setattr(events, "http_get_json", fake)
    out = kr_disclosures([{"ticker": "005930", "name": "삼성전자"}], SESSION, "KEY")
    assert out == [{
        "ticker": "005930", "name": "삼성전자", "title": "자기주식취득결정",
        "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261204000123", "filed_at": "2026-12-04",
    }]
    assert calls[0]["bgn_de"] == "20261204" and calls[0]["end_de"] == "20261204"


def test_dart_reads_all_pages(monkeypatch):
    def fake(url, params):
        page = int(params["page_no"])
        return dart_page([dart_row("005930", "삼성전자", f"공시{page}", f"2026120400000{page}")], total_page=3)

    monkeypatch.setattr(events, "http_get_json", fake)
    out = kr_disclosures([{"ticker": "005930", "name": "삼성전자"}], SESSION, "KEY")
    assert [d["title"] for d in out] == ["공시1", "공시2", "공시3"]


def test_dart_without_key_returns_empty(monkeypatch):
    monkeypatch.setattr(events, "http_get_json", lambda u, p: (_ for _ in ()).throw(AssertionError("호출 금지")))
    assert kr_disclosures([{"ticker": "005930", "name": "삼성전자"}], SESSION, None) == []
    assert kr_disclosures([{"ticker": "005930", "name": "삼성전자"}], SESSION, "") == []


def test_dart_error_status_returns_empty_not_crash(monkeypatch):
    monkeypatch.setattr(events, "http_get_json", lambda u, p: {"status": "013", "message": "조회된 데이타가 없습니다."})
    assert kr_disclosures([{"ticker": "005930", "name": "삼성전자"}], SESSION, "KEY") == []

    def boom(u, p):
        raise RuntimeError("HTTP 500")

    monkeypatch.setattr(events, "http_get_json", boom)
    assert kr_disclosures([{"ticker": "005930", "name": "삼성전자"}], SESSION, "KEY") == []


def test_kr_research_is_disabled():
    assert kr_research([{"ticker": "005930", "name": "삼성전자"}], SESSION) == []


def test_rating_changes_only_on_session_date(monkeypatch):
    frame = pd.DataFrame(
        {"Firm": ["Example Sec", "Old Sec"], "ToGrade": ["Buy", "Sell"], "FromGrade": ["Hold", "Hold"],
         "Action": ["up", "down"], "currentPriceTarget": [160.0, 90.0]},
        index=pd.to_datetime(["2026-12-04 13:30:00", "2026-12-03 10:00:00"]),
    )
    monkeypatch.setattr(events, "yf_upgrades", lambda t: frame if t == "NVDA" else None)
    out = us_rating_changes(STOCKS, SESSION)
    assert out == [{
        "ticker": "NVDA", "name": "Nvidia", "firm": "Example Sec", "action": "up",
        "from_grade": "Hold", "to_grade": "Buy", "target_price": 160.0,
        "url": "https://finance.yahoo.com/quote/NVDA/analysis/",
    }]


def test_rating_changes_without_target_column_and_one_failure(monkeypatch):
    frame = pd.DataFrame(
        {"Firm": ["Example Sec"], "ToGrade": ["Buy"], "FromGrade": [""], "Action": ["init"]},
        index=pd.to_datetime(["2026-12-04"]),
    )

    def fake(t):
        if t == "NVDA":
            raise RuntimeError("yahoo")
        return frame

    monkeypatch.setattr(events, "yf_upgrades", fake)
    out = us_rating_changes(STOCKS, SESSION)
    assert [r["ticker"] for r in out] == ["MU"] and out[0]["target_price"] is None


def test_earnings_split_into_reported_and_upcoming(monkeypatch):
    def fake(t):
        if t == "NVDA":
            return pd.DataFrame(
                {"EPS Estimate": [1.2, 1.0], "Reported EPS": [1.35, 0.9]},
                index=pd.to_datetime(["2026-12-04 16:05:00", "2026-09-01 16:05:00"]).tz_localize("America/New_York"),
            )
        return pd.DataFrame(
            {"EPS Estimate": [1.5, 1.4], "Reported EPS": [float("nan"), float("nan")]},
            index=pd.to_datetime(["2026-12-07 16:05:00", "2026-12-20 16:05:00"]).tz_localize("America/New_York"),
        )

    monkeypatch.setattr(events, "yf_earnings_dates", fake)
    reported, upcoming = us_earnings(STOCKS, SESSION)
    assert reported == [{"ticker": "NVDA", "name": "Nvidia", "date": "2026-12-04", "eps_actual": 1.35, "eps_estimate": 1.2}]
    assert upcoming == [{"ticker": "MU", "name": "Micron", "date": "2026-12-07", "eps_actual": None, "eps_estimate": 1.5}]


def test_earnings_failure_and_none_are_skipped(monkeypatch):
    def fake(t):
        if t == "NVDA":
            raise RuntimeError("yahoo")
        return None

    monkeypatch.setattr(events, "yf_earnings_dates", fake)
    assert us_earnings(STOCKS, SESSION) == ([], [])
