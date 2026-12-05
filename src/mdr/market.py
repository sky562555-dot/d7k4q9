"""시장 온도(지수·환율·금리·유가·VIX)와 미국 섹터 등락."""
from __future__ import annotations

from mdr import us


def _quotes(symbols: list[str]) -> dict[str, dict | None]:
    try:
        data = us.yf_download(symbols, "1mo")
    except Exception:  # 한 번의 실패가 보고서 전체를 막지 않게 한다
        return {s: None for s in symbols}
    return {s: us.summarize(data, s) for s in symbols}


def fetch_temperature(cfg: dict) -> list[dict]:
    rows = cfg["temperature"]
    quotes = _quotes([symbol for _, _, symbol in rows])
    out = []
    for key, name, symbol in rows:
        q = quotes.get(symbol)
        out.append({
            "key": key,
            "name": name,
            "value": round(q["close"], 4) if q else None,
            "change_pct": round(q["change_pct"], 2) if q else None,
        })
    return out


def fetch_us_sectors(cfg: dict) -> list[dict]:
    rows = cfg["us_sectors"]
    quotes = _quotes([etf for _, etf in rows])
    return [
        {"name": name, "change_pct": round(quotes[etf]["change_pct"], 2) if quotes.get(etf) else None}
        for name, etf in rows
    ]
