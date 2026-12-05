from datetime import date
from pathlib import Path

import feedparser

from mdr import news
from mdr.news import collect_news, kr_news, us_news

XML = Path(__file__).parent.joinpath("fixtures", "google_news.xml").read_text(encoding="utf-8")
SINCE = date(2026, 12, 7)


def patch_feed(monkeypatch):
    seen = []
    monkeypatch.setattr(news, "fetch_feed", lambda url: (seen.append(url), feedparser.parse(XML))[1])
    return seen


def test_old_articles_dropped(monkeypatch):
    patch_feed(monkeypatch)
    out = kr_news("삼성전자", since=SINCE, limit=10)
    assert out and all(n["published"][:10] >= "2026-12-07" for n in out)
    assert "지난주 삼성전자 소식" not in [n["title"] for n in out]


def test_limit_shape_and_newest_first(monkeypatch):
    patch_feed(monkeypatch)
    out = kr_news("삼성전자", since=SINCE, limit=3)
    assert len(out) == 3
    assert set(out[0]) == {"title", "url", "source", "published"}
    assert out[0] == {
        "title": "삼성전자, HBM 공급 확대",
        "url": "https://news.google.com/rss/articles/A1",
        "source": "한국경제",
        "published": "2026-12-08T08:10:00+09:00",
    }


def test_non_https_links_dropped(monkeypatch):
    patch_feed(monkeypatch)
    assert all(n["url"].startswith("https://") for n in kr_news("삼성전자", since=SINCE, limit=10))


def test_query_is_url_encoded(monkeypatch):
    seen = patch_feed(monkeypatch)
    kr_news("LG에너지솔루션 & Co", since=SINCE, limit=1)
    assert " " not in seen[0] and "&%20" not in seen[0] and "%26" in seen[0]


def test_us_news_handles_both_yfinance_shapes(monkeypatch):
    items = [
        {"content": {"title": "Nvidia beats", "pubDate": "2026-12-07T21:30:00Z",
                     "provider": {"displayName": "Reuters"},
                     "canonicalUrl": {"url": "https://example.com/a"}}},
        {"title": "Old shape", "link": "https://example.com/b", "publisher": "Bloomberg",
         "providerPublishTime": 1796677200},  # 2026-12-07T21:00:00Z
        {"content": {"title": "Too old", "pubDate": "2026-12-01T00:00:00Z",
                     "provider": {"displayName": "X"}, "canonicalUrl": {"url": "https://example.com/c"}}},
        {"content": None},
    ]
    monkeypatch.setattr(news, "yf_news", lambda ticker: items)
    out = us_news("NVDA", since=SINCE, limit=5)
    assert [n["title"] for n in out] == ["Nvidia beats", "Old shape"]
    assert out[0]["source"] == "Reuters" and out[0]["published"] == "2026-12-08T06:30:00+09:00"


def test_one_ticker_failure_gives_empty_list(monkeypatch):
    patch_feed(monkeypatch)

    def boom(ticker):
        raise RuntimeError("network")

    monkeypatch.setattr(news, "yf_news", boom)
    stocks = [
        {"ticker": "NVDA", "name": "Nvidia", "market": "US"},
        {"ticker": "005930", "name": "삼성전자", "market": "KOSPI"},
    ]
    out = collect_news(stocks, since=SINCE, limit=2)
    assert out["NVDA"] == [] and len(out["005930"]) == 2
