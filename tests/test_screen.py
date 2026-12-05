import math

import pandas as pd
import pytest

from mdr.screen import flag_stocks, to_stock_dicts

CFG = {"top_n": 10, "big_move_pct": 5.0, "volume_ratio": 3.0, "max_missing_ratio": 0.20}


def make_row(ticker, change_pct, *, volume=100, avg=100, close=50.0, high=100.0, low=10.0):
    return {
        "ticker": ticker,
        "name": ticker,
        "market": "US",
        "sector": "기술",
        "close": close,
        "change_pct": change_pct,
        "volume": volume,
        "avg_volume_20d": avg,
        "high_52w": high,
        "low_52w": low,
    }


@pytest.fixture
def df():
    rows = [
        make_row("UP7", 7.0),
        make_row("EXACT5", 5.0),
        make_row("UP4", 4.9),
    ]
    # 상승 12개(0.50~1.60), 하락 13개(-0.50~-1.70) → UP7·EXACT5·UP4 포함 상승 15, 하락 13
    rows += [make_row(f"G{i}", 0.5 + i * 0.1) for i in range(12)]
    rows += [make_row(f"L{i}", -0.5 - i * 0.1) for i in range(13)]
    rows += [
        make_row("QUIET", 0.01),
        make_row("VOL3", 0.02, volume=300, avg=100),
        make_row("HIGH", 0.03, close=100.0, high=100.0),
        make_row("LOW", -0.01, close=10.0, low=10.0),
        make_row("ZEROAVG", 0.04, volume=500, avg=0),
        make_row("NANAVG", 0.05, volume=500, avg=float("nan")),
    ]
    return pd.DataFrame(rows)


def flags_of(out, ticker):
    return out.loc[out.ticker == ticker, "flags"].iloc[0]


def test_top_n_and_big_move(df):
    out = flag_stocks(df, CFG)
    assert sum("top_gainer" in f for f in out["flags"]) == 10
    assert sum("top_loser" in f for f in out["flags"]) == 10
    assert "big_move" in flags_of(out, "UP7")
    assert "big_move" in flags_of(out, "EXACT5")
    assert "big_move" not in flags_of(out, "UP4")
    assert "top_gainer" in flags_of(out, "UP4")


def test_big_move_applies_to_drops(df):
    df.loc[df.ticker == "L0", "change_pct"] = -5.0
    assert "big_move" in flags_of(flag_stocks(df, CFG), "L0")


def test_flat_day_has_no_fake_gainers():
    down = pd.DataFrame([make_row(f"D{i}", -0.1 * (i + 1)) for i in range(15)])
    out = flag_stocks(down, CFG)
    assert not any("top_gainer" in f for f in out["flags"])
    assert sum("top_loser" in f for f in out["flags"]) == 10


def test_volume_spike_and_52w(df):
    out = flag_stocks(df, CFG)
    assert flags_of(out, "VOL3") == ["volume_spike"]
    assert out.loc[out.ticker == "VOL3", "volume_ratio"].iloc[0] == 3.0
    assert flags_of(out, "HIGH") == ["high_52w"]
    assert flags_of(out, "LOW") == ["low_52w"]


def test_zero_average_volume_does_not_crash(df):
    out = flag_stocks(df, CFG)
    assert "ZEROAVG" not in set(out.ticker)
    assert "NANAVG" not in set(out.ticker)


def test_unflagged_rows_dropped(df):
    assert "QUIET" not in set(flag_stocks(df, CFG).ticker)


def test_sorted_by_absolute_move(df):
    out = flag_stocks(df, CFG)
    moves = [abs(x) for x in out.change_pct]
    assert moves == sorted(moves, reverse=True)
    assert out.ticker.iloc[0] == "UP7"


def test_empty_input_returns_empty():
    empty = pd.DataFrame(columns=list(make_row("X", 0).keys()))
    assert len(flag_stocks(empty, CFG)) == 0
    assert to_stock_dicts(flag_stocks(empty, CFG)) == []


def test_to_stock_dicts_shape_and_json_safe(df):
    df.loc[df.ticker == "UP7", "avg_volume_20d"] = float("nan")
    items = to_stock_dicts(flag_stocks(df, CFG))
    first = items[0]
    assert set(first) == {
        "ticker", "name", "market", "sector", "close", "change_pct",
        "volume", "volume_ratio", "flags",
    }
    assert first["ticker"] == "UP7" and first["volume_ratio"] is None
    assert isinstance(first["volume"], int) and isinstance(first["close"], float)
    for item in items:
        for value in item.values():
            assert not (isinstance(value, float) and math.isnan(value))
