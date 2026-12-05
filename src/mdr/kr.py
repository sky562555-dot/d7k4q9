"""한국 시장: 시총 상위 종목, 가격, 수급, 업종.

종목 목록·수급·업종은 한국거래소(pykrx, 환경 변수 KRX_ID/KRX_PW 로그인)에서,
가격 통계는 yfinance(.KS/.KQ)에서 가져온다. 한국거래소가 실패하면 마지막으로
저장해 둔 종목 목록을 쓰고, 수급·업종은 빈 목록이 된다.
"""
from __future__ import annotations

import contextlib
import io
import json
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from mdr import us

MARKETS = ("KOSPI", "KOSDAQ")
SUFFIX = {"KOSPI": ".KS", "KOSDAQ": ".KQ"}
UNIVERSE_COLUMNS = ["ticker", "name", "market", "sector"]
INVESTORS = (("foreign", "외국인"), ("inst", "기관합계"))
INDEX_CODES = {"kospi": "1001", "kosdaq": "2001"}


def _quiet():
    """pykrx는 로그인할 때 아이디를 화면에 찍는다. 공개 저장소 로그에 남지 않게 막는다."""
    return contextlib.redirect_stdout(io.StringIO())


def krx_classifications(ymd: str, market: str) -> pd.DataFrame:
    """종목코드 색인, 열: 종목명·업종명·종가·등락률·시가총액. 테스트에서 바꿔 끼운다."""
    with _quiet():
        from pykrx import stock

        return stock.get_market_sector_classifications(ymd, market=market)


def krx_net_purchases(ymd: str, market: str, investor: str) -> pd.DataFrame:
    """종목코드 색인, 열: 종목명·순매수거래대금 등."""
    with _quiet():
        from pykrx import stock

        return stock.get_market_net_purchases_of_equities(ymd, ymd, market, investor)


def krx_index_ohlcv(from_ymd: str, to_ymd: str, code: str) -> pd.DataFrame:
    """날짜 색인, 열: 종가 등."""
    with _quiet():
        from pykrx import stock

        return stock.get_index_ohlcv_by_date(from_ymd, to_ymd, code)


def index_quote(session: date, key: str) -> tuple[float, float] | None:
    """한국거래소에서 본 지수의 (종가, 등락률). session 날짜 값이 없거나 실패하면 None."""
    try:
        frame = krx_index_ohlcv((session - timedelta(days=14)).strftime("%Y%m%d"), session.strftime("%Y%m%d"), INDEX_CODES[key])
        closes = pd.to_numeric(frame["종가"], errors="coerce").dropna()
        if len(closes) < 2 or pd.Timestamp(closes.index[-1]).date() != session or float(closes.iloc[-2]) == 0:
            return None
        last, prev = float(closes.iloc[-1]), float(closes.iloc[-2])
        return round(last, 2), round((last / prev - 1.0) * 100.0, 2)
    except Exception as exc:
        print(f"[kr] 지수({key}) 실패: {type(exc).__name__}")
        return None


def _code(value) -> str:
    return str(value).strip().zfill(6)


def last_session(before: date | None = None) -> date | None:
    """마지막 거래일. 지수 자료가 하루 늦는 날이 있어 코스피 지수와 삼성전자 중 더 최근 날짜를 쓴다."""
    symbols = ["^KS11", "005930.KS"]
    data = us.yf_download(symbols, "1mo")
    dates = [q["last_date"] for q in (us.summarize(data, s, before) for s in symbols) if q]
    return max(dates) if dates else None


def _from_krx(session: date, top_n: int, extra: list[str]) -> pd.DataFrame:
    ymd = session.strftime("%Y%m%d")
    parts = []
    for market in MARKETS:
        df = krx_classifications(ymd, market)
        if df is None or len(df) == 0 or "시가총액" not in df.columns:
            raise RuntimeError(f"{market} 종목 자료가 비어 있음")
        ranked = df.sort_values("시가총액", ascending=False)
        codes = [_code(i) for i in ranked.index]
        keep = [i < top_n or code in extra for i, code in enumerate(codes)]  # 설정의 반도체 종목은 순위 밖이어도 넣는다
        top = ranked[keep]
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
        extra = [_code(c) for c in (cfg.get("semis") or {}).get("kr", [])]
        uni = _from_krx(session, int(cfg["kr"]["top_n_per_market"]), extra)
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(
            json.dumps({"session_date": session.isoformat(), "stocks": uni.to_dict("records")},
                       ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8",
        )
        return uni, "krx"
    except Exception as exc:
        print(f"[kr] 한국거래소 종목 목록 실패: {type(exc).__name__}")
    try:
        stocks = json.loads(cache_path.read_text(encoding="utf-8"))["stocks"]
        uni = pd.DataFrame(stocks, columns=UNIVERSE_COLUMNS).astype(str)
        uni["ticker"] = uni["ticker"].map(_code)
        if len(uni):
            return uni, "cache"
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return pd.DataFrame(columns=UNIVERSE_COLUMNS), "none"


def fetch_kr(universe: pd.DataFrame, cfg: dict, before: date | None = None) -> tuple[pd.DataFrame, date | None]:
    """(Task 3 입력 열을 갖춘 표, 마지막 거래일). 자료가 빠진 종목은 건너뛴다.

    빠진 종목이 허용 비율을 넘으면 몇 종목만으로 순위를 매기지 않고 빈 표를 돌려준다.
    """
    if len(universe) == 0:
        return pd.DataFrame(columns=us.COLUMNS), None
    records = universe.to_dict("records")
    symbols = [r["ticker"] + SUFFIX[r["market"]] for r in records]
    data = us.yf_download(symbols, "1y")
    stats = [us.summarize(data, s, before) for s in symbols]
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
    missing = 1.0 - len(rows) / len(records)
    if missing > float((cfg.get("screen") or {}).get("max_missing_ratio", 0.2)):
        print(f"[kr] 가격 자료 누락 {len(records) - len(rows)}/{len(records)}: 한국 표를 비움")
        return pd.DataFrame(columns=us.COLUMNS), None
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
            print(f"[kr] 수급({investor}) 실패: {type(exc).__name__}")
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
        print(f"[kr] 업종 실패: {type(exc).__name__}")
        return []
