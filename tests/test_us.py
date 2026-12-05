from datetime import date

import numpy as np
import pandas as pd
import pytest

from helpers import fake_download
from mdr import us
from mdr.us import MissingDataError, fetch_us, parse_universe

CFG = {"screen": {"top_n": 10, "big_move_pct": 5.0, "volume_ratio": 3.0, "max_missing_ratio": 0.20}}

UNIVERSE = pd.DataFrame(
    {
        "ticker": ["AAA", "BBB", "CCC", "DDD", "NANCO"],
        "name": ["Aaa Inc", "Bbb Inc", "Ccc Inc", "Ddd Inc", "Nan Co"],
        "sector": ["기술", "금융", "에너지", "기술", "소재"],
    }
)

BASE = [100.0] * 23


def patch(monkeypatch, closes, volumes=None):
    data = fake_download(closes, volumes)
    monkeypatch.setattr(us, "yf_download", lambda tickers, period: data[[t for t in tickers if t in data.columns.get_level_values(0)]])


def test_change_pct_from_last_two_closes(monkeypatch):
    patch(monkeypatch, {
        "AAA": BASE + [100.0, 102.5],
        "BBB": BASE + [50.0, 49.0],
        "CCC": BASE + [10.0, 10.0],
        "DDD": BASE + [20.0, 21.0],
        "NANCO": BASE + [5.0, 5.0],
    })
    df, session = fetch_us(UNIVERSE, CFG)
    row = df.set_index("ticker").loc["AAA"]
    assert round(row.change_pct, 2) == 2.50
    assert row.close == 102.5 and row.market == "US" and row["name"] == "Aaa Inc"
    assert session == date(2026, 12, 4)
    assert list(df.columns) == [
        "ticker", "name", "market", "sector", "close", "change_pct",
        "volume", "avg_volume_20d", "high_52w", "low_52w",
    ]


def test_average_volume_excludes_last_day_and_52w_range(monkeypatch):
    closes = {t: BASE + [100.0, 100.0] for t in UNIVERSE.ticker}
    closes["AAA"] = [80.0, 120.0] + [100.0] * 21 + [100.0, 110.0]
    volumes = {"AAA": [1.0] * 4 + [100.0] * 20 + [900.0]}
    patch(monkeypatch, closes, volumes)
    df, _ = fetch_us(UNIVERSE, CFG)
    row = df.set_index("ticker").loc["AAA"]
    assert row.avg_volume_20d == 100.0 and row.volume == 900.0
    assert row.high_52w == 120.0 and row.low_52w == 80.0


def test_ticker_with_nan_close_is_skipped(monkeypatch):
    patch(monkeypatch, {
        "AAA": BASE + [100.0, 102.5],
        "BBB": BASE + [50.0, 49.0],
        "CCC": BASE + [10.0, 10.0],
        "DDD": BASE + [20.0, 21.0],
        "NANCO": BASE + [5.0, np.nan],
    })
    df, _ = fetch_us(UNIVERSE, CFG)
    assert "NANCO" not in set(df.ticker) and len(df) == 4


def test_ticker_absent_from_response_is_skipped(monkeypatch):
    patch(monkeypatch, {t: BASE + [1.0, 1.1] for t in ["AAA", "BBB", "CCC", "DDD"]})
    df, _ = fetch_us(UNIVERSE, CFG)
    assert set(df.ticker) == {"AAA", "BBB", "CCC", "DDD"}


def test_newly_listed_with_single_close_is_skipped(monkeypatch):
    closes = {t: BASE + [1.0, 1.1] for t in ["AAA", "BBB", "CCC", "DDD"]}
    closes["NANCO"] = [7.0]
    patch(monkeypatch, closes)
    df, _ = fetch_us(UNIVERSE, CFG)
    assert "NANCO" not in set(df.ticker)


def test_too_many_missing_raises(monkeypatch):
    patch(monkeypatch, {
        "AAA": BASE + [100.0, 102.5],
        "BBB": BASE + [50.0, 49.0],
        "CCC": BASE + [10.0, 10.0],
        "DDD": BASE + [20.0, np.nan],
        "NANCO": BASE + [5.0, np.nan],
    })
    with pytest.raises(MissingDataError):
        fetch_us(UNIVERSE, CFG)


SP_HTML = """<table><tr><th>Symbol</th><th>Security</th><th>GICS Sector</th></tr>
<tr><td>BRK.B</td><td>Berkshire Hathaway</td><td>Financials</td></tr>
<tr><td>NVDA</td><td>Nvidia</td><td>Information Technology</td></tr></table>"""
NDX_HTML = """<table><tr><th>Ticker</th><th>Company</th><th>GICS Sector</th></tr>
<tr><td>NVDA</td><td>Nvidia Corp</td><td>Information Technology</td></tr>
<tr><td>ASML</td><td>ASML Holding</td><td>Information Technology</td></tr></table>"""


def test_universe_merges_dedupes_and_fixes_symbols():
    uni = parse_universe(SP_HTML, NDX_HTML)
    assert list(uni.ticker) == ["BRK-B", "NVDA", "ASML"]
    assert uni.set_index("ticker").loc["NVDA", "name"] == "Nvidia"
    assert uni.set_index("ticker").loc["BRK-B", "sector"] == "금융"
    assert uni.set_index("ticker").loc["ASML", "sector"] == "기술"


def test_universe_survives_missing_nasdaq_table_and_adds_extras():
    extra = [["ASML", "ASML Holding", "기술"], ["NVDA", "중복", "기술"], ["TSM", "Taiwan Semiconductor", "기술"]]
    uni = parse_universe(SP_HTML, "<html><table><tr><th>Year</th></tr><tr><td>2026</td></tr></table></html>", extra)
    assert list(uni.ticker) == ["BRK-B", "NVDA", "ASML", "TSM"]
    assert uni.set_index("ticker").loc["NVDA", "name"] == "Nvidia"
    assert uni.set_index("ticker").loc["TSM", "sector"] == "기술"


def test_universe_requires_sp500_table():
    with pytest.raises(ValueError):
        parse_universe("<html><table><tr><th>Year</th></tr><tr><td>1</td></tr></table></html>", NDX_HTML)


def test_bar_dated_on_or_after_report_day_is_ignored(monkeypatch):
    # 장중에 돌리면 오늘 날짜의 미완성 봉이 온다: 보고서 날짜 이후 봉은 버린다
    patch(monkeypatch, {t: BASE + [100.0, 110.0] for t in UNIVERSE.ticker})
    df, session = fetch_us(UNIVERSE, CFG, before=date(2026, 12, 4))
    assert session == date(2026, 12, 3)
    assert df.set_index("ticker").loc["AAA", "close"] == 100.0
