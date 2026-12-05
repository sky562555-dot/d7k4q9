"""[실행] 숫자를 모아 data/<날짜>/raw.json 을 만든다.

    python -m mdr.collect [--date YYYY-MM-DD] [--root 폴더]
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

from mdr import events, issues, kr, market, news, screen, us
from mdr.config import load_calendar, load_config
from mdr.days import data_dir, is_report_day, now_kst_iso, previous_report_date, today_kst
from mdr.merge import read_json, write_json
from mdr.schema import validate_raw

REPO_ROOT = Path(__file__).resolve().parents[2]
REPO_CONFIG = REPO_ROOT / "config.yaml"
REPO_CALENDAR = REPO_ROOT / "calendar.yaml"
US_INDEXES = {"sp500", "nasdaq", "dow", "sox"}
KR_INDEXES = {"kospi", "kosdaq"}
EMPTY_FLOWS = {"foreign_buy": [], "foreign_sell": [], "inst_buy": [], "inst_sell": []}


def _same_session(prev_raw: dict | None, name: str, session: date | None) -> bool:
    try:
        return session is not None and prev_raw[name]["session_date"] == session.isoformat()
    except (TypeError, KeyError):
        return False


def _pick(annotated: pd.DataFrame, tickers: list[str]) -> list[dict]:
    if len(annotated) == 0:
        return []
    rows = annotated[annotated["ticker"].isin([str(t) for t in tickers])]
    return screen.to_stock_dicts(rows)


def _dedupe(stocks: list[dict]) -> list[dict]:
    seen, out = set(), []
    for s in stocks:
        if s["ticker"] not in seen:
            seen.add(s["ticker"])
            out.append(s)
    return out


def _fix_lagging_indexes(temperature: list[dict], us_session: date | None, kr_session: date | None,
                         us_closed: bool = False, kr_closed: bool = False) -> None:
    """지수 값이 그 시장의 마지막 거래일보다 오래됐으면 등락률을 비운다(한국 지수는 먼저 한국거래소 값을 찾는다).

    휴장인 시장의 지수도 등락률을 비운다: 지난 거래일의 등락을 오늘 것처럼 읽지 않게.
    """
    for t in temperature:
        if (t["key"] in US_INDEXES and us_closed) or (t["key"] in KR_INDEXES and kr_closed):
            t["change_pct"] = None
            continue
        when = t.get("date")
        if not when:
            continue
        if t["key"] in KR_INDEXES and kr_session and when < kr_session.isoformat():
            quote = kr.index_quote(kr_session, t["key"])
            if quote:
                t["value"], t["change_pct"], t["date"] = quote[0], quote[1], kr_session.isoformat()
            else:
                t["change_pct"] = None
        elif t["key"] in US_INDEXES and us_session and when < us_session.isoformat():
            t["change_pct"] = None


def build_raw(today: date, cfg: dict, prev_raw: dict | None, root: Path = Path(".")) -> dict:
    scr = cfg["screen"]
    limit = int(cfg["news"]["per_ticker"])
    temperature = market.fetch_temperature(cfg, before=today)

    # 미국
    us_df, us_session = us.fetch_us(us.us_universe(cfg), cfg, before=today)
    us_closed = _same_session(prev_raw, "us", us_session)
    us_all = screen.annotate(us_df, scr)
    us_movers = [] if us_closed else screen.to_stock_dicts(screen.flag_stocks(us_df, scr))
    us_semis = [] if us_closed else _pick(us_all, cfg["semis"]["us"])
    us_watch = _dedupe(us_movers + us_semis)
    if us_closed:
        reported, ratings, sectors = [], [], []
        _, upcoming = events.us_earnings(_pick(us_all, cfg["semis"]["us"]), us_session)
    else:
        reported, upcoming = events.us_earnings(us_watch, us_session)
        ratings = events.us_rating_changes(us_watch, us_session)
        sectors = market.fetch_us_sectors(cfg, before=today)

    # 한국
    kr_session = kr.last_session(before=today)
    if kr_session is not None:
        kr_uni, kr_source = kr.kr_universe(kr_session, cfg, Path(root) / "data" / "kr_universe.json")
    else:
        kr_uni, kr_source = pd.DataFrame(columns=kr.UNIVERSE_COLUMNS), "none"
    kr_df, price_session = kr.fetch_kr(kr_uni, cfg, before=today)
    if len(kr_uni) and len(kr_df) == 0:
        kr_source = "none"  # 종목 목록은 있는데 가격을 받지 못함
    kr_session = price_session or kr_session
    kr_closed = _same_session(prev_raw, "kr", kr_session)
    kr_all = screen.annotate(kr_df, scr) if len(kr_df) else kr_df
    if kr_closed or len(kr_df) == 0 or kr_session is None:
        kr_movers, kr_semis, flows, kr_sectors, disclosures = [], [], dict(EMPTY_FLOWS), [], []
    else:
        kr_movers = screen.to_stock_dicts(screen.flag_stocks(kr_df, scr))
        kr_semis = _pick(kr_all, cfg["semis"]["kr"])
        flows = kr.fetch_flows(kr_session)
        kr_sectors = kr.kr_sectors(kr_session)
        disclosures = events.kr_disclosures(kr_uni.to_dict("records"), kr_session, os.environ.get("DART_API_KEY"))
    kr_watch = _dedupe(kr_movers + kr_semis)
    kr_ratings = [] if kr_closed else events.kr_research(kr_watch, kr_session)

    # 뉴스: 걸러진 종목과 반도체 종목만
    all_news: dict[str, list[dict]] = {}
    if us_watch:
        all_news.update(news.collect_news(us_watch, us_session, limit))
    if kr_watch:
        all_news.update(news.collect_news(kr_watch, kr_session, limit))

    # 이슈 후보: 실패해도 보고서는 그대로 나간다
    try:
        issue_items = issues.collect_issues(cfg, datetime.now(timezone.utc))
    except Exception as exc:
        print(f"[issues] 수집 실패: {type(exc).__name__}")
        issue_items = []

    _fix_lagging_indexes(temperature, us_session, kr_session, us_closed, kr_closed)
    sox = None if us_closed else next((t["change_pct"] for t in temperature if t["key"] == "sox"), None)
    fallback_day = previous_report_date(today).isoformat()
    return {
        "date": today.isoformat(),
        "generated_at": now_kst_iso(),
        "temperature": temperature,
        "us": {
            "session_date": us_session.isoformat(), "closed": us_closed, "sectors": sectors,
            "movers": us_movers, "earnings_reported": reported, "earnings_upcoming": upcoming,
            "rating_changes": ratings,
        },
        "kr": {
            "session_date": kr_session.isoformat() if kr_session else fallback_day,
            "closed": kr_closed, "source": kr_source, "sectors": kr_sectors, "movers": kr_movers,
            "flows": flows, "disclosures": disclosures, "rating_changes": kr_ratings,
        },
        "semis": {"index_change_pct": sox, "stocks": us_semis + kr_semis},
        "calendar": load_calendar(today, path=REPO_CALENDAR),
        "news": all_news,
        "issues": issue_items,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    today = date.fromisoformat(args.date) if args.date else today_kst()
    root = Path(args.root)
    if not is_report_day(today):
        print(f"{today}: 발행 요일이 아님(화~토만). 아무것도 하지 않음.")
        return 0
    if today != today_kst():
        print(f"{today}: 오늘 날짜가 아님. 지난 날짜는 다시 모을 수 없음(시세는 항상 지금 기준).")
        return 1

    prev_path = data_dir(previous_report_date(today), root) / "raw.json"
    try:
        prev_raw = read_json(prev_path)
    except (OSError, ValueError):
        prev_raw = None

    raw = build_raw(today, load_config(REPO_CONFIG), prev_raw, root)
    problems = validate_raw(raw)
    if problems:
        print("raw.json 검사 실패:")
        for p in problems[:30]:
            print(" -", p)
        return 1
    out = data_dir(today, root) / "raw.json"
    write_json(out, raw)
    print(f"{out} 저장: 미국 {len(raw['us']['movers'])}종목, 한국 {len(raw['kr']['movers'])}종목, "
          f"한국 출처 {raw['kr']['source']}, 뉴스 {sum(len(v) for v in raw['news'].values())}건, 이슈 후보 {len(raw['issues'])}건")
    return 0


if __name__ == "__main__":
    sys.exit(main())
