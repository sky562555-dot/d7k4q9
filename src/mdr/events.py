"""실적, 목표가·투자의견 변경, 공시. 한 종목이 실패해도 그 종목만 건너뛴다."""
from __future__ import annotations

import math
from datetime import date, timedelta

import pandas as pd

DART_LIST = "https://opendart.fss.or.kr/api/list.json"
DART_VIEW = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept_no}"
YAHOO_ANALYSIS = "https://finance.yahoo.com/quote/{ticker}/analysis/"
UPCOMING_DAYS = 4  # 마지막 거래일 뒤 4일(주말을 넘겨 다음 거래일까지)
DART_MAX_PAGES = 20


def http_get_json(url: str, params: dict) -> dict:
    import requests

    resp = requests.get(url, params=params, timeout=30)
    resp.raise_for_status()
    return resp.json()


def yf_upgrades(ticker: str):
    import yfinance as yf

    return yf.Ticker(ticker).upgrades_downgrades


def yf_earnings_dates(ticker: str):
    import yfinance as yf

    return yf.Ticker(ticker).get_earnings_dates(limit=8)


def _num(value):
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else f


def _text(value) -> str:
    return "" if value is None or (isinstance(value, float) and math.isnan(value)) else str(value)


def us_rating_changes(stocks: list[dict], session: date) -> list[dict]:
    out = []
    for stock in stocks:
        ticker = stock["ticker"]
        try:
            frame = yf_upgrades(ticker)
            if frame is None or len(frame) == 0:
                continue
            days = pd.to_datetime(frame.index).date
            for when, (_, row) in zip(days, frame.iterrows()):
                if when != session:
                    continue
                out.append({
                    "ticker": ticker, "name": stock["name"],
                    "firm": _text(row.get("Firm")), "action": _text(row.get("Action")),
                    "from_grade": _text(row.get("FromGrade")), "to_grade": _text(row.get("ToGrade")),
                    "target_price": _num(row.get("currentPriceTarget")),
                    "url": YAHOO_ANALYSIS.format(ticker=ticker),
                })
        except Exception as exc:
            print(f"[events] 투자의견 {ticker} 실패: {type(exc).__name__}")
    return out


def us_earnings(stocks: list[dict], session: date) -> tuple[list[dict], list[dict]]:
    """(마지막 거래일에 발표한 실적, 그 뒤 4일 안에 발표 예정인 실적). 날짜는 미국 현지 날짜."""
    reported, upcoming = [], []
    last = session + timedelta(days=UPCOMING_DAYS)
    for stock in stocks:
        ticker = stock["ticker"]
        try:
            frame = yf_earnings_dates(ticker)
            if frame is None or len(frame) == 0:
                continue
            index = pd.DatetimeIndex(frame.index)
            for stamp, (_, row) in zip(index, frame.iterrows()):
                when = stamp.date()
                item = {
                    "ticker": ticker, "name": stock["name"], "date": when.isoformat(),
                    "eps_actual": _num(row.get("Reported EPS")), "eps_estimate": _num(row.get("EPS Estimate")),
                }
                if when == session:
                    reported.append(item)
                elif session < when <= last:
                    item["eps_actual"] = None
                    upcoming.append(item)
        except Exception as exc:
            print(f"[events] 실적 {ticker} 실패: {type(exc).__name__}")
    upcoming.sort(key=lambda e: e["date"])
    return reported, upcoming


def kr_disclosures(stocks: list[dict], session: date, api_key: str | None) -> list[dict]:
    """대상 종목이 session 날짜에 낸 공시(DART). 키가 없거나 실패하면 빈 목록."""
    if not api_key:
        return []
    names = {s["ticker"]: s["name"] for s in stocks}
    ymd = session.strftime("%Y%m%d")
    out = []
    try:
        page = 1
        while page <= DART_MAX_PAGES:
            doc = http_get_json(DART_LIST, {
                "crtfc_key": api_key, "bgn_de": ymd, "end_de": ymd,
                "page_no": str(page), "page_count": "100",
            })
            if doc.get("status") != "000":
                if doc.get("status") != "013":  # 013 = 조회된 자료 없음
                    print(f"[events] 공시 응답 상태 {doc.get('status')}")
                break
            for row in doc.get("list") or []:
                code = str(row.get("stock_code") or "").strip()
                if code not in names or not row.get("rcept_no"):
                    continue
                out.append({
                    "ticker": code, "name": names[code], "title": str(row.get("report_nm", "")).strip(),
                    "url": DART_VIEW.format(rcept_no=row["rcept_no"]), "filed_at": session.isoformat(),
                })
            if page >= int(doc.get("total_page") or 1):
                break
            page += 1
    except Exception as exc:
        print(f"[events] 공시 실패: {type(exc).__name__}")
        return []
    return out


def kr_research(stocks: list[dict], session: date) -> list[dict]:
    """한국 증권사 리포트 목록. 네이버 증권이 자동 수집을 금지해(robots.txt) 쓰지 않는다."""
    return []
