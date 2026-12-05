import numpy as np

from helpers import fake_download
from mdr import us
from mdr.config import load_config
from mdr.market import fetch_temperature, fetch_us_sectors

CFG = load_config()


def patch(monkeypatch, closes):
    data = fake_download(closes)
    monkeypatch.setattr(
        us, "yf_download",
        lambda tickers, period: data[[t for t in tickers if t in data.columns.get_level_values(0)]],
    )


def all_symbols(value=(100.0, 101.0)):
    return {row[2]: list(value) for row in CFG["temperature"]}


def test_temperature_keys_follow_config(monkeypatch):
    patch(monkeypatch, all_symbols())
    out = fetch_temperature(CFG)
    assert [t["key"] for t in out] == [
        "sp500", "nasdaq", "dow", "sox", "kospi", "kosdaq", "usdkrw", "us10y", "wti", "vix",
    ]
    assert out[0] == {"key": "sp500", "name": "S&P500", "value": 101.0, "change_pct": 1.0, "date": "2026-12-04"}


def test_temperature_item_missing_is_null_not_crash(monkeypatch):
    closes = all_symbols()
    closes["^VIX"] = [np.nan, np.nan]
    del closes["CL=F"]
    patch(monkeypatch, closes)
    out = {t["key"]: t for t in fetch_temperature(CFG)}
    assert out["vix"] == {"key": "vix", "name": "VIX", "value": None, "change_pct": None, "date": None}
    assert out["wti"]["value"] is None and out["sp500"]["value"] == 101.0


def test_us_sectors(monkeypatch):
    closes = {row[1]: [50.0, 49.0] for row in CFG["us_sectors"]}
    patch(monkeypatch, closes)
    out = fetch_us_sectors(CFG)
    assert len(out) == 11 and out[0] == {"name": "기술", "change_pct": -2.0}


def test_temperature_items_carry_their_own_date(monkeypatch):
    from datetime import date
    patch(monkeypatch, all_symbols((99.0, 100.0, 101.0)))
    items = fetch_temperature(CFG)
    assert all(t["date"] == "2026-12-04" for t in items)
    assert all(t["date"] == "2026-12-03" for t in fetch_temperature(CFG, before=date(2026, 12, 4)))
