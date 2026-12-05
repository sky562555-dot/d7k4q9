"""테스트용 가짜 yfinance 응답 만들기."""
from __future__ import annotations

import numpy as np
import pandas as pd


def fake_download(closes: dict[str, list[float]], volumes: dict[str, list[float]] | None = None,
                  end: str = "2026-12-04") -> pd.DataFrame:
    """yf.download(group_by="ticker") 모양의 DataFrame. 각 목록의 마지막 값이 end 날짜다."""
    n = max(len(v) for v in closes.values())
    index = pd.bdate_range(end=end, periods=n)
    frames = {}
    for ticker, values in closes.items():
        pad = [np.nan] * (n - len(values))
        vol = (volumes or {}).get(ticker, [1000.0] * len(values))
        vpad = [np.nan] * (n - len(vol))
        frames[(ticker, "Close")] = pd.Series(pad + list(values), index=index, dtype=float)
        frames[(ticker, "Volume")] = pd.Series(vpad + list(vol), index=index, dtype=float)
    df = pd.DataFrame(frames)
    df.columns = pd.MultiIndex.from_tuples(df.columns)
    return df


def stock(ticker, name, market, change, flags, sector="기술", close=100.0):
    return {"ticker": ticker, "name": name, "market": market, "sector": sector, "close": close,
            "change_pct": change, "volume": 1000, "volume_ratio": 1.2, "flags": list(flags)}


def sample_raw(kr_closed: bool = False) -> dict:
    """검사를 통과하는 raw.json 견본. 날짜 2026-01-01."""
    kr_movers = [] if kr_closed else [stock("005930", "삼성전자", "KOSPI", 5.2, ["top_gainer", "big_move"], "전기전자", 71000.0)]
    return {
        "date": "2026-01-01",
        "generated_at": "2026-01-01T06:20:00+09:00",
        "temperature": [
            {"key": k, "name": n, "value": 100.0 + i, "change_pct": round(0.3 * i - 1, 2)}
            for i, (k, n) in enumerate([
                ("sp500", "S&P500"), ("nasdaq", "나스닥"), ("dow", "다우"), ("sox", "필라델피아 반도체"),
                ("kospi", "코스피"), ("kosdaq", "코스닥"), ("usdkrw", "원/달러"),
                ("us10y", "미국 10년 금리"), ("wti", "WTI 유가"), ("vix", "VIX"),
            ])
        ],
        "us": {
            "session_date": "2025-12-31", "closed": False,
            "sectors": [{"name": "기술", "change_pct": 1.2}, {"name": "에너지", "change_pct": -0.8}],
            "movers": [
                stock("NVDA", "Nvidia", "US", 6.1, ["top_gainer", "big_move"], close=140.5),
                stock("XYZ", "Xyz Corp", "US", -5.5, ["top_loser", "big_move"], "금융", 20.0),
            ],
            "earnings_reported": [],
            "earnings_upcoming": [{"ticker": "MU", "name": "Micron", "date": "2026-01-02", "eps_actual": None, "eps_estimate": 1.5}],
            "rating_changes": [{"ticker": "NVDA", "name": "Nvidia", "firm": "Example Securities", "action": "up",
                                "from_grade": "Hold", "to_grade": "Buy", "target_price": 160.0,
                                "url": "https://example.com/rating/nvda"}],
        },
        "kr": {
            "session_date": "2025-12-30", "closed": kr_closed,
            "sectors": [] if kr_closed else [{"name": "전기전자", "change_pct": 2.1}],
            "movers": kr_movers,
            "flows": {"foreign_buy": [] if kr_closed else [{"ticker": "005930", "name": "삼성전자", "net_value": 120000000000}],
                      "foreign_sell": [], "inst_buy": [], "inst_sell": []},
            "disclosures": [] if kr_closed else [{"ticker": "005930", "name": "삼성전자", "title": "자기주식취득결정",
                                                  "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251230000001",
                                                  "filed_at": "2025-12-30"}],
            "rating_changes": [],
        },
        "semis": {"index_change_pct": 1.9, "stocks": [
            stock("NVDA", "Nvidia", "US", 6.1, ["top_gainer", "big_move"], close=140.5),
            stock("AMD", "AMD", "US", 0.4, [], close=120.0),
            stock("005930", "삼성전자", "KOSPI", 5.2, ["top_gainer", "big_move"], "전기전자", 71000.0),
        ]},
        "calendar": [{"date": "2026-01-03", "country": "US", "title": "고용 보고서"}],
        "news": {
            "NVDA": [{"title": "Nvidia jumps on AI demand", "url": "https://example.com/news/nvda1",
                      "source": "Example News", "published": "2026-01-01T05:00:00+09:00"}],
            "XYZ": [],
            "AMD": [],
            "005930": [{"title": "삼성전자 자사주 매입", "url": "https://example.com/news/sec1",
                        "source": "예시일보", "published": "2025-12-31T18:00:00+09:00"}],
        },
        "issues": [
            {"title": "한은, 기준금리 동결", "url": "https://example.com/issue/rate", "source": "예시경제",
             "lang": "ko", "published": "2026-01-01T05:30:00+09:00"},
            {"title": "Chip export rules tightened", "url": "https://example.com/issue/chips", "source": "Example Wire",
             "lang": "en", "published": "2026-01-01T03:10:00+09:00"},
        ],
    }


def sample_commentary(kr_closed: bool = False) -> dict:
    reasons = {
        "NVDA": {"text": "AI 수요 기대와 투자의견 상향이 겹쳤다.",
                 "sources": ["https://example.com/news/nvda1", "https://example.com/rating/nvda"]},
        "XYZ": {"text": "뚜렷한 이유 확인 안 됨", "sources": []},
    }
    if not kr_closed:
        reasons["005930"] = {"text": "자사주 매입 결정이 전해졌다.", "sources": ["https://example.com/news/sec1"]}
    return {
        "date": "2026-01-01", "model": "claude-sonnet-5-5",
        "headline": ["미국 기술주 강세", "반도체 지수 상승", "이번 주 고용 보고서 대기"],
        "us_summary": "기술 섹터가 상승을 이끌었다.",
        "kr_summary": "" if kr_closed else "전기전자 업종이 올랐다.",
        "semis_summary": "반도체 지수가 올랐다.",
        "institutions_summary": "Example Securities가 Nvidia 의견을 올렸다.",
        "reasons": reasons,
        "headline_sources": [["https://example.com/news/nvda1"], ["https://example.com/issue/chips"], []],
        "issues": [
            {"title_ko": "미국, 반도체 수출 규정 강화", "summary": "미국 정부가 반도체 수출 규정을 더 조였다. 장비 업체에 영향이 있을 수 있다.",
             "category": "AI·반도체", "basis": "본문", "sources": ["https://example.com/issue/chips"]},
        ],
    }
