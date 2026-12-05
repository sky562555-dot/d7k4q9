import json
from datetime import date

import pandas as pd

from helpers import fake_download
from mdr import kr, us
from mdr.kr import fetch_flows, fetch_kr, kr_sectors, kr_universe, last_session

CFG = {
    "screen": {"top_n": 10, "big_move_pct": 5.0, "volume_ratio": 3.0, "max_missing_ratio": 0.20},
    "kr": {"top_n_per_market": 50},
}
SESSION = date(2026, 12, 4)


def classifications(market: str) -> pd.DataFrame:
    """pykrx get_market_sector_classifications 모양: 60종목, 시가총액이 클수록 번호가 작다."""
    base = 0 if market == "KOSPI" else 100000
    codes = [f"{base + i:06d}" for i in range(1, 61)]
    return pd.DataFrame(
        {
            "종목명": [f"{market}{i}" for i in range(1, 61)],
            "업종명": ["전기전자" if i % 2 else "금융" for i in range(1, 61)],
            "종가": [1000 + i for i in range(1, 61)],
            "등락률": [1.0 if i % 2 else -1.0 for i in range(1, 61)],
            "시가총액": [10_000_000 - i * 1000 for i in range(1, 61)],
        },
        index=pd.Index(codes, name="종목코드"),
    )


def patch_krx(monkeypatch, fail=False):
    def fake(ymd, market):
        assert ymd == "20261204"
        if fail:
            raise RuntimeError("KRX 로그인 실패")
        return classifications(market)

    monkeypatch.setattr(kr, "krx_classifications", fake)


def test_top50_per_market_by_market_cap(monkeypatch, tmp_path):
    patch_krx(monkeypatch)
    uni, source = kr_universe(SESSION, CFG, tmp_path / "kr_universe.json")
    assert source == "krx"
    assert (uni.market == "KOSPI").sum() == 50 and (uni.market == "KOSDAQ").sum() == 50
    assert "000051" not in set(uni.ticker) and "000050" in set(uni.ticker)
    assert list(uni.columns) == ["ticker", "name", "market", "sector"]


def test_ticker_keeps_leading_zeros(monkeypatch, tmp_path):
    patch_krx(monkeypatch)
    uni, _ = kr_universe(SESSION, CFG, tmp_path / "u.json")
    assert uni.ticker.iloc[0] == "000001" and all(len(t) == 6 for t in uni.ticker)


def test_universe_cached_then_reused_when_krx_fails(monkeypatch, tmp_path):
    cache = tmp_path / "kr_universe.json"
    patch_krx(monkeypatch)
    first, _ = kr_universe(SESSION, CFG, cache)
    assert json.loads(cache.read_text(encoding="utf-8"))["session_date"] == "2026-12-04"
    patch_krx(monkeypatch, fail=True)
    again, source = kr_universe(SESSION, CFG, cache)
    assert source == "cache" and list(again.ticker) == list(first.ticker)
    assert again.ticker.iloc[0] == "000001"


def test_no_krx_and_no_cache_gives_empty(monkeypatch, tmp_path):
    patch_krx(monkeypatch, fail=True)
    uni, source = kr_universe(SESSION, CFG, tmp_path / "none.json")
    assert source == "none" and len(uni) == 0


def test_fetch_kr_uses_yahoo_suffixes_and_keeps_codes(monkeypatch):
    uni = pd.DataFrame({
        "ticker": ["005930", "247540"], "name": ["삼성전자", "에코프로비엠"],
        "market": ["KOSPI", "KOSDAQ"], "sector": ["전기전자", "화학"],
    })
    asked = []
    data = fake_download({"005930.KS": [100.0] * 23 + [70000.0, 71400.0], "247540.KQ": [100.0] * 23 + [200.0, 190.0]})

    def fake(tickers, period):
        asked.extend(tickers)
        return data

    monkeypatch.setattr(us, "yf_download", fake)
    df, session = fetch_kr(uni, CFG)
    assert asked == ["005930.KS", "247540.KQ"]
    row = df.set_index("ticker").loc["005930"]
    assert round(row.change_pct, 2) == 2.0 and row.market == "KOSPI" and row["name"] == "삼성전자"
    assert session == date(2026, 12, 4)


def test_fetch_kr_empty_universe(monkeypatch):
    empty = pd.DataFrame(columns=["ticker", "name", "market", "sector"])
    df, session = fetch_kr(empty, CFG)
    assert len(df) == 0 and session is None


def test_last_session_from_kospi_index(monkeypatch):
    monkeypatch.setattr(us, "yf_download", lambda t, p: fake_download({"^KS11": [2500.0, 2510.0]}))
    assert last_session() == date(2026, 12, 4)


def net(rows):
    return pd.DataFrame(
        {"종목명": [r[1] for r in rows], "순매수거래대금": [r[2] for r in rows]},
        index=pd.Index([r[0] for r in rows], name="티커"),
    )


def test_flows_sorted_and_limited(monkeypatch):
    def fake(ymd, market, investor):
        sign = 1 if investor == "외국인" else 2
        offset = 0 if market == "KOSPI" else 500
        rows = [(f"{offset + i:06d}", f"종목{offset + i}", sign * (i - 15) * 1000) for i in range(1, 31)]
        return net(rows)

    monkeypatch.setattr(kr, "krx_net_purchases", fake)
    f = fetch_flows(SESSION)
    assert set(f) == {"foreign_buy", "foreign_sell", "inst_buy", "inst_sell"}
    assert len(f["foreign_buy"]) == 10 and len(f["foreign_sell"]) == 10
    assert f["foreign_buy"][0]["net_value"] >= f["foreign_buy"][1]["net_value"] > 0
    assert all(x["net_value"] < 0 for x in f["foreign_sell"])
    assert f["foreign_sell"][0]["net_value"] <= f["foreign_sell"][1]["net_value"]
    assert f["inst_buy"][0]["net_value"] == 2 * f["foreign_buy"][0]["net_value"]
    assert set(f["foreign_buy"][0]) == {"ticker", "name", "net_value"}
    assert isinstance(f["foreign_buy"][0]["net_value"], int) and len(f["foreign_buy"][0]["ticker"]) == 6


def test_flows_failure_gives_empty_lists(monkeypatch):
    def boom(ymd, market, investor):
        raise RuntimeError("KRX")

    monkeypatch.setattr(kr, "krx_net_purchases", boom)
    assert fetch_flows(SESSION) == {"foreign_buy": [], "foreign_sell": [], "inst_buy": [], "inst_sell": []}


def test_sectors_are_cap_weighted_from_kospi(monkeypatch):
    def fake(ymd, market):
        assert market == "KOSPI"
        return pd.DataFrame(
            {"종목명": ["A", "B", "C"], "업종명": ["전기전자", "전기전자", "금융"],
             "종가": [1, 1, 1], "등락률": [2.0, -1.0, 0.5], "시가총액": [300, 100, 50]},
            index=["000001", "000002", "000003"],
        )

    monkeypatch.setattr(kr, "krx_classifications", fake)
    out = kr_sectors(SESSION)
    assert out == [{"name": "전기전자", "change_pct": 1.25}, {"name": "금융", "change_pct": 0.5}]


def test_sectors_failure_gives_empty(monkeypatch):
    patch_krx(monkeypatch, fail=True)
    assert kr_sectors(SESSION) == []
