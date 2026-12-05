"""GitHub 서버에서 자료 출처 세 곳에 접속되는지 시험한다. 결과는 SPIKE_RESULT.txt에 남는다."""
from __future__ import annotations

import io
import traceback
from datetime import date, timedelta

UA = {"User-Agent": "Mozilla/5.0 (compatible; market-daily-spike)"}


def report(name: str, fn) -> None:
    try:
        print(f"[{name}] OK: {fn()}")
    except Exception as exc:  # 시험 목적: 어떤 오류든 한 줄로 남긴다
        last = traceback.format_exc().strip().splitlines()[-1]
        print(f"[{name}] FAIL: {type(exc).__name__}: {last[:300]}")


def spike_pykrx() -> str:
    """mdr.kr 이 쓰는 두 호출의 실제 모양을 확인한다(KRX_ID/KRX_PW 필요)."""
    import os

    from pykrx import stock

    if not os.environ.get("KRX_ID") or not os.environ.get("KRX_PW"):
        raise RuntimeError("KRX_ID/KRX_PW 비밀값이 없음")
    day = date.today()
    for _ in range(10):
        day -= timedelta(days=1)
        ymd = day.strftime("%Y%m%d")
        try:
            cls = stock.get_market_sector_classifications(ymd, market="KOSPI")
        except Exception:
            continue
        if len(cls) and "시가총액" in cls.columns and float(cls["시가총액"].sum()) > 0:
            flows = stock.get_market_net_purchases_of_equities(ymd, ymd, "KOSPI", "외국인")
            return (f"{day} classifications rows={len(cls)} cols={list(cls.columns)} "
                    f"index0={cls.index[0]!r} | flows rows={len(flows)} cols={list(flows.columns)}")
    raise RuntimeError("최근 10일 동안 종목 자료가 비어 있음")


def spike_yfinance() -> str:
    import pandas as pd
    import requests
    import yfinance as yf

    html = requests.get(
        "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", headers=UA, timeout=30
    ).text
    table = pd.read_html(io.StringIO(html))[0]
    tickers = [t.replace(".", "-") for t in table["Symbol"].astype(str)]
    data = yf.download(tickers, period="5d", group_by="ticker", threads=True, progress=False)
    have = sum(
        1 for t in tickers if t in data.columns.get_level_values(0) and data[t]["Close"].notna().any()
    )
    return f"tickers={len(tickers)} with_close={have} ratio={have / len(tickers):.2%}"


def spike_naver() -> str:
    import pandas as pd
    import requests

    robots = requests.get("https://finance.naver.com/robots.txt", headers=UA, timeout=30)
    blocked = [
        line.strip()
        for line in robots.text.splitlines()
        if line.lower().startswith("disallow") and ("/research" in line or line.strip().endswith(": /"))
    ]
    page = requests.get(
        "https://finance.naver.com/research/company_list.naver", headers=UA, timeout=30
    )
    page.encoding = "euc-kr"
    rows = 0
    if page.status_code == 200:
        tables = pd.read_html(io.StringIO(page.text))
        rows = max((len(t.dropna(how="all")) for t in tables), default=0)
    return f"status={page.status_code} rows={rows} robots_status={robots.status_code} robots_disallow={blocked}"


if __name__ == "__main__":
    report("pykrx", spike_pykrx)
    report("yfinance", spike_yfinance)
    report("naver_research", spike_naver)
