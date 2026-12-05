"""거르는 규칙. 한 번 호출은 한 시장 묶음(미국 전체, 또는 코스피+코스닥)이다."""
from __future__ import annotations

import math

import pandas as pd

STOCK_KEYS = ["ticker", "name", "market", "sector", "close", "change_pct", "volume", "volume_ratio", "flags"]


def annotate(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """flags와 volume_ratio 열을 붙인다. 행은 빼지 않는다."""
    out = df.copy().reset_index(drop=True)
    change = pd.to_numeric(out["change_pct"], errors="coerce")
    volume = pd.to_numeric(out["volume"], errors="coerce")
    avg = pd.to_numeric(out["avg_volume_20d"], errors="coerce")
    close = pd.to_numeric(out["close"], errors="coerce")

    ratio = (volume / avg.where(avg > 0)).astype(float)
    out["volume_ratio"] = ratio

    top_n = int(cfg["top_n"])
    gainers = set(change[change > 0].nlargest(top_n).index)
    losers = set(change[change < 0].nsmallest(top_n).index)

    checks = [
        ("top_gainer", out.index.isin(gainers)),
        ("top_loser", out.index.isin(losers)),
        ("big_move", (change.abs() >= float(cfg["big_move_pct"])).to_numpy()),
        ("volume_spike", (ratio >= float(cfg["volume_ratio"])).to_numpy()),
        ("high_52w", (close >= pd.to_numeric(out["high_52w"], errors="coerce")).to_numpy()),
        ("low_52w", (close <= pd.to_numeric(out["low_52w"], errors="coerce")).to_numpy()),
    ]
    out["flags"] = [[name for name, mask in checks if mask[i]] for i in range(len(out))]
    return out


def flag_stocks(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """annotate 뒤 flags가 빈 행을 빼고, 움직임이 큰 순으로 정렬한다."""
    out = annotate(df, cfg)
    out = out[out["flags"].map(len) > 0]
    change = pd.to_numeric(out["change_pct"], errors="coerce")
    order = change.abs().sort_values(ascending=False, kind="stable").index
    return out.loc[order].reset_index(drop=True)


def _num(value, ndigits: int | None = None):
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, ndigits) if ndigits is not None else f


def to_stock_dicts(df: pd.DataFrame) -> list[dict]:
    """자료 형식의 Stock 목록으로 바꾼다. NaN은 None이 된다."""
    items = []
    for row in df.to_dict("records"):
        volume = _num(row.get("volume"))
        flags = row.get("flags")
        items.append(
            {
                "ticker": str(row["ticker"]),
                "name": str(row["name"]),
                "market": str(row["market"]),
                "sector": "" if row.get("sector") is None or row.get("sector") != row.get("sector") else str(row["sector"]),
                "close": _num(row.get("close"), 4),
                "change_pct": _num(row.get("change_pct"), 2),
                "volume": int(volume) if volume is not None else None,
                "volume_ratio": _num(row.get("volume_ratio"), 2),
                "flags": list(flags) if isinstance(flags, (list, tuple)) else [],
            }
        )
    return items
