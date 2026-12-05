"""한국 시장: 시총 상위 종목, 가격, 수급, 업종.

종목 목록·수급·업종은 한국거래소(pykrx, 환경 변수 KRX_ID/KRX_PW 로그인)에서,
가격 통계는 yfinance(.KS/.KQ)에서 가져온다. 한국거래소가 실패하면 마지막으로
저장해 둔 종목 목록을 쓰고, 수급·업종은 빈 목록이 된다.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pandas as pd

from mdr import us

MARKETS = ("KOSPI", "KOSDAQ")
SUFFIX = {"KOSPI": ".KS", "KOSDAQ": ".KQ"}
UNIVERSE_COLUMNS = ["ticker", "name", "market", "sector"]
INVESTORS = (("foreign", "외국인"), ("inst", "기관합계"))


def krx_classifications(ymd: str, market: str) -> pd.DataFrame:
    """종목코드 색인, 열: 종목명·업종명·종가·등락률·시가총액. 테스트에서 바꿔 끼운다."""
    from pykrx import stock

    return stock.get_market_sector_classifications(ymd, market=market)


def krx_net_purchases(ymd: str, market: str, investor: str) -> pd.DataFrame:
    """종목코드 색인, 열: 종목명·순매수거래대금 등."""
    from pykrx import stock

    return stock.get_market_net_purchases_of_equities(ymd, ymd, market, investor)


def _code(value) -> str:
    return str(value).strip().zfill(6)


def last_session() -> date | None:
    """코스피 지수의 마지막 거래일."""
    quote = us.summarize(us.yf_download(["^KS11"], "1mo"), "^KS11")
    return quote["last_date"] if quote else None


def _from_krx(session: date, top_n: int) -> pd.DataFrame:
    ymd = session.strftime("%Y%m%d")
    parts = []
    for market in MARKETS:
        df = krx_classifications(ymd, market)
        if df is None or len(df) == 0 or "시가총액" not in df.columns:
            raise RuntimeError(f"{market} 종목 자료가 비어 있음")
        top = df.sort_values("시가총액", ascending=False).head(top_n)
        parts.append(pd.DataFrame({
            "ticker": [_code(i) for i in top.index],
            "name": top["종목명"].astype(str).to_list(),
            "market": market,
            "sector": top["업종명"].fillna("").astype(str).to_list(),
        }))
    return pd.concat(parts, ignore_index=True)[UNIVERSE_COLUMNS]


def kr_universe(session: date, cfg: dict, cache_path: Path) -> tuple[pd.DataFrame, str]:
    """(종목 목록, 출처). 출처는 "krx" / "cache" / "none"."""
    cache_path = Path(cache_path)
    try:
        uni = _from_krx(session, int(cfg["kr"]["top_n_per_market"]))
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(
            json.dumps({"session_date": session.isoformat(), "stocks": uni.to_dict("records")},
                       ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8",
        )
        return uni, "krx"
    except Exception as exc:
        print(f"[kr] 한국거래소 종목 목록 실패: {type(exc).__name__}: {str(exc)[:200]}")
    try:
        stocks = json.loads(cache_path.read_text(encoding="utf-8"))["stocks"]
        uni = pd.DataFrame(stocks, columns=UNIVERSE_COLUMNS).astype(str)
        uni["ticker"] = uni["ticker"].map(_code)
        if len(uni):
            return uni, "cache"
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return pd.DataFrame(columns=UNIVERSE_COLUMNS), "none"


def fetch_kr(universe: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, date | None]:
    """(Task 3 입력 열을 갖춘 표, 마지막 거래일). 자료가 빠진 종목은 건너뛴다."""
    if len(universe) == 0:
        return pd.DataFrame(columns=us.COLUMNS), None
    records = universe.to_dict("records")
    symbols = [r["ticker"] + SUFFIX[r["market"]] for r in records]
    data = us.yf_download(symbols, "1y")
    stats = [us.summarize(data, s) for s in symbols]
    last_dates = [s["last_date"] for s in stats if s]
    if not last_dates:
        return pd.DataFrame(columns=us.COLUMNS), None
    session = pd.Series(last_dates).mode().max()
    rows = []
    for rec, s in zip(records, stats):
        if not s or s["last_date"] != session:
            continue
        rows.append({
            "ticker": rec["ticker"], "name": rec["name"], "market": rec["market"], "sector": rec["sector"],
            "close": s["close"], "change_pct": s["change_pct"], "volume": s["volume"],
            "avg_volume_20d": s["avg_volume_20d"], "high_52w": s["high_52w"], "low_52w": s["low_52w"],
        })
    return pd.DataFrame(rows, columns=us.COLUMNS), session


def fetch_flows(session: date, top: int = 10) -> dict:
    """외국인·기관 순매수 상위와 순매도 상위(코스피+코스닥). 실패하면 빈 목록."""
    ymd = session.strftime("%Y%m%d")
    out = {}
    for key, investor in INVESTORS:
        buy, sell = [], []
        try:
            frames = [krx_net_purchases(ymd, market, investor) for market in MARKETS]
            both = pd.concat(frames)
            value = pd.to_numeric(both["순매수거래대금"], errors="coerce")
            items = [
                {"ticker": _code(code), "name": str(name), "net_value": int(v)}
                for code, name, v in zip(both.index, both["종목명"], value) if pd.notna(v)
            ]
            buy = sorted((i for i in items if i["net_value"] > 0), key=lambda i: -i["net_value"])[:top]
            sell = sorted((i for i in items if i["net_value"] < 0), key=lambda i: i["net_value"])[:top]
        except Exception as exc:
            print(f"[kr] 수급({investor}) 실패: {type(exc).__name__}: {str(exc)[:200]}")
        out[f"{key}_buy"], out[f"{key}_sell"] = buy, sell
    return out


def kr_sectors(session: date) -> list[dict]:
    """코스피 업종별 등락률(시가총액 가중 평균). 실패하면 빈 목록."""
    try:
        df = krx_classifications(session.strftime("%Y%m%d"), "KOSPI")
        cap = pd.to_numeric(df["시가총액"], errors="coerce")
        change = pd.to_numeric(df["등락률"], errors="coerce")
        ok = cap.notna() & change.notna() & (cap > 0) & df["업종명"].notna()
        work = pd.DataFrame({"sector": df["업종명"][ok].astype(str), "cap": cap[ok], "weighted": (cap * change)[ok]})
        grouped = work.groupby("sector")[["cap", "weighted"]].sum()
        result = (grouped["weighted"] / grouped["cap"]).sort_values(ascending=False)
        return [{"name": name, "change_pct": round(float(v), 2)} for name, v in result.items()]
    except Exception as exc:
        print(f"[kr] 업종 실패: {type(exc).__name__}: {str(exc)[:200]}")
        return []
