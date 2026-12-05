"""시장 온도(지수·환율·금리·유가·VIX)와 미국 섹터 등락."""
from __future__ import annotations

from datetime import date

from mdr import us


def _quotes(symbols: list[str], before: date | None = None) -> dict[str, dict | None]:
    try:
        data = us.yf_download(symbols, "1mo")
    except Exception:  # 한 번의 실패가 보고서 전체를 막지 않게 한다
        return {s: None for s in symbols}
    return {s: us.summarize(data, s, before) for s in symbols}


def fetch_temperature(cfg: dict, before: date | None = None) -> list[dict]:
    """항목마다 그 값의 날짜(date)를 함께 준다: 시장마다 마지막 거래일이 다르다."""
    rows = cfg["temperature"]
    quotes = _quotes([symbol for _, _, symbol in rows], before)
    out = []
    for key, name, symbol in rows:
        q = quotes.get(symbol)
        out.append({
            "key": key,
            "name": name,
            "value": round(q["close"], 4) if q else None,
            "change_pct": round(q["change_pct"], 2) if q else None,
            "date": q["last_date"].isoformat() if q else None,
        })
    return out


def fetch_us_sectors(cfg: dict, before: date | None = None) -> list[dict]:
    rows = cfg["us_sectors"]
    quotes = _quotes([etf for _, etf in rows], before)
    return [
        {"name": name, "change_pct": round(quotes[etf]["change_pct"], 2) if quotes.get(etf) else None}
        for name, etf in rows
    ]
