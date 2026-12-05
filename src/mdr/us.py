"""미국 종목(S&P500 + 나스닥100) 가격 가져오기."""
from __future__ import annotations

import io
from datetime import date

import pandas as pd

UA = {"User-Agent": "Mozilla/5.0 (compatible; market-daily)"}
SP500_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
NDX_URL = "https://en.wikipedia.org/wiki/Nasdaq-100"
CHUNK = 100

SECTOR_KO = {
    "Information Technology": "기술",
    "Financials": "금융",
    "Health Care": "헬스케어",
    "Consumer Discretionary": "임의소비재",
    "Consumer Staples": "필수소비재",
    "Energy": "에너지",
    "Industrials": "산업재",
    "Materials": "소재",
    "Utilities": "유틸리티",
    "Real Estate": "부동산",
    "Communication Services": "커뮤니케이션",
}

COLUMNS = [
    "ticker", "name", "market", "sector", "close", "change_pct",
    "volume", "avg_volume_20d", "high_52w", "low_52w",
]


class MissingDataError(RuntimeError):
    """가격 자료가 빠진 종목이 허용 비율을 넘었다."""


def yf_download(tickers: list[str], period: str) -> pd.DataFrame:
    """yfinance에서 (종목, 항목) 두 단 열의 일별 자료를 받는다. 테스트에서 바꿔 끼운다."""
    import yfinance as yf

    frames = []
    for i in range(0, len(tickers), CHUNK):
        part = yf.download(
            tickers[i : i + CHUNK], period=period, group_by="ticker",
            auto_adjust=False, threads=True, progress=False,
        )
        if not isinstance(part.columns, pd.MultiIndex):
            part.columns = pd.MultiIndex.from_product([tickers[i : i + CHUNK][:1], part.columns])
        frames.append(part)
    return pd.concat(frames, axis=1) if frames else pd.DataFrame()


def _find_table(html: str, symbol_col: str) -> pd.DataFrame:
    try:
        tables = pd.read_html(io.StringIO(html))
    except ValueError:  # 표가 하나도 없음
        tables = []
    for table in tables:
        if symbol_col in table.columns:
            return table
    raise ValueError(f"'{symbol_col}' 열이 있는 표를 찾지 못함")


def parse_universe(sp_html: str, ndx_html: str | None = None, extra: list | None = None) -> pd.DataFrame:
    """ticker, name, sector 표. S&P500 표는 필수, 나스닥100 표는 있으면 합친다.

    extra는 [기호, 이름, 섹터] 목록(설정의 us_extra). 먼저 나온 이름을 우선한다.
    """
    sp = _find_table(sp_html, "Symbol").rename(
        columns={"Symbol": "ticker", "Security": "name", "GICS Sector": "sector"}
    )
    parts = [sp[["ticker", "name", "sector"]]]
    try:
        ndx = _find_table(ndx_html or "", "Ticker").rename(columns={"Ticker": "ticker", "Company": "name"})
        for col in ("GICS Sector", "ICB Industry", "Sector"):
            if col in ndx.columns:
                ndx = ndx.rename(columns={col: "sector"})
                break
        if "sector" not in ndx.columns:
            ndx["sector"] = ""
        parts.append(ndx[["ticker", "name", "sector"]])
    except ValueError:
        pass  # 위키 쪽에서 구성 종목 표가 빠진 경우: S&P500과 extra만 쓴다
    if extra:
        parts.append(pd.DataFrame([list(row)[:3] for row in extra], columns=["ticker", "name", "sector"]))
    both = pd.concat(parts, ignore_index=True)
    both["ticker"] = both["ticker"].astype(str).str.strip().str.replace(".", "-", regex=False)
    both["sector"] = both["sector"].fillna("").map(lambda v: SECTOR_KO.get(str(v), str(v)))
    return both.drop_duplicates("ticker", keep="first").reset_index(drop=True)


def us_universe(cfg: dict | None = None) -> pd.DataFrame:
    import requests

    sp = requests.get(SP500_URL, headers=UA, timeout=30)
    sp.raise_for_status()
    try:
        ndx_html = requests.get(NDX_URL, headers=UA, timeout=30).text
    except requests.RequestException:
        ndx_html = None
    return parse_universe(sp.text, ndx_html, (cfg or {}).get("us_extra"))


def summarize(data: pd.DataFrame, ticker: str, before: date | None = None) -> dict | None:
    """한 종목의 마지막 종가·등락률·거래량 통계. 자료가 모자라면 None.

    before(보고서 날짜)가 있으면 그 날짜 이후의 봉은 버린다: 장중에 돌렸을 때 끝나지 않은 봉이 섞이지 않게.
    """
    if data.empty or ticker not in data.columns.get_level_values(0):
        return None
    frame = data[ticker]
    if "Close" not in frame.columns:
        return None
    closes = frame["Close"].dropna()
    if before is not None and len(closes):
        closes = closes[[d.date() < before for d in closes.index]]
    if len(closes) < 2 or float(closes.iloc[-2]) == 0:
        return None
    volumes = frame["Volume"].reindex(closes.index) if "Volume" in frame.columns else pd.Series(dtype=float)
    last, prev = float(closes.iloc[-1]), float(closes.iloc[-2])
    earlier = volumes.iloc[:-1].dropna().tail(20)
    return {
        "last_date": closes.index[-1].date(),
        "close": last,
        "change_pct": (last / prev - 1.0) * 100.0,
        "volume": float(volumes.iloc[-1]) if len(volumes) and pd.notna(volumes.iloc[-1]) else float("nan"),
        "avg_volume_20d": float(earlier.mean()) if len(earlier) else float("nan"),
        "high_52w": float(closes.max()),
        "low_52w": float(closes.min()),
    }


def fetch_us(universe: pd.DataFrame, cfg: dict, before: date | None = None) -> tuple[pd.DataFrame, date]:
    """(Task 3 입력 열을 갖춘 표, 마지막 거래일). 자료가 빠진 종목은 건너뛴다."""
    tickers = list(universe["ticker"])
    data = yf_download(tickers, "1y")
    stats = {t: summarize(data, t, before) for t in tickers}
    last_dates = [s["last_date"] for s in stats.values() if s]
    if not last_dates:
        raise MissingDataError("미국 가격 자료를 하나도 받지 못함")
    session = pd.Series(last_dates).mode().max()

    rows = []
    for rec in universe.to_dict("records"):
        s = stats.get(rec["ticker"])
        if not s or s["last_date"] != session:
            continue
        rows.append({
            "ticker": rec["ticker"], "name": rec["name"], "market": "US", "sector": rec.get("sector", ""),
            "close": s["close"], "change_pct": s["change_pct"], "volume": s["volume"],
            "avg_volume_20d": s["avg_volume_20d"], "high_52w": s["high_52w"], "low_52w": s["low_52w"],
        })

    missing = 1.0 - len(rows) / len(tickers)
    if missing > float(cfg["screen"]["max_missing_ratio"]):
        raise MissingDataError(f"미국 종목 {len(tickers)}개 중 {len(tickers) - len(rows)}개 자료 누락({missing:.0%})")
    return pd.DataFrame(rows, columns=COLUMNS), session
