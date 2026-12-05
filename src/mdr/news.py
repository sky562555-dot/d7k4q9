"""걸러진 종목의 뉴스. since 이전 기사는 버린다(오늘 것이 아닌 뉴스는 신뢰도를 떨어뜨린다)."""
from __future__ import annotations

import calendar
from datetime import date, datetime, timezone
from urllib.parse import quote

from mdr.days import KST

GOOGLE_NEWS = "https://news.google.com/rss/search?q={query}&hl=ko&gl=KR&ceid=KR:ko"


def fetch_feed(url: str):
    import feedparser

    return feedparser.parse(url)


def yf_news(ticker: str) -> list[dict]:
    import yfinance as yf

    return yf.Ticker(ticker).news or []


def _item(title: str, url: str, source: str, when: datetime | None) -> dict | None:
    if not title or not url or not url.startswith("https://") or when is None:
        return None
    return {
        "title": title.strip(),
        "url": url,
        "source": (source or "").strip(),
        "published": when.astimezone(KST).replace(microsecond=0).isoformat(),
    }


def _finish(items: list[dict | None], since: date, limit: int) -> list[dict]:
    kept = [i for i in items if i and i["published"][:10] >= since.isoformat()]
    kept.sort(key=lambda i: i["published"], reverse=True)
    seen, out = set(), []
    for item in kept:
        if item["url"] in seen:
            continue
        seen.add(item["url"])
        out.append(item)
    return out[:limit]


def kr_news(name: str, since: date, limit: int) -> list[dict]:
    feed = fetch_feed(GOOGLE_NEWS.format(query=quote(f"{name} when:2d", safe="")))
    items = []
    for entry in feed.entries:
        source = (entry.get("source") or {}).get("title", "")
        title = entry.get("title", "")
        if source and title.endswith(f" - {source}"):
            title = title[: -len(source) - 3]
        parsed = entry.get("published_parsed")
        when = datetime.fromtimestamp(calendar.timegm(parsed), tz=timezone.utc) if parsed else None
        items.append(_item(title, entry.get("link", ""), source, when))
    return _finish(items, since, limit)


def _parse_time(value) -> datetime | None:
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value, tz=timezone.utc)
        if isinstance(value, str) and value:
            when = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return when if when.tzinfo else when.replace(tzinfo=timezone.utc)
    except (ValueError, OSError, OverflowError):
        pass
    return None


def us_news(ticker: str, since: date, limit: int) -> list[dict]:
    items = []
    for raw in yf_news(ticker):
        if not isinstance(raw, dict):
            continue
        content = raw.get("content")
        if isinstance(content, dict):  # 새 yfinance 모양
            url = ((content.get("canonicalUrl") or {}).get("url")
                   or (content.get("clickThroughUrl") or {}).get("url") or "")
            items.append(_item(
                content.get("title", ""), url,
                (content.get("provider") or {}).get("displayName", ""),
                _parse_time(content.get("pubDate")),
            ))
        elif "title" in raw:  # 옛 모양
            items.append(_item(
                raw.get("title", ""), raw.get("link", ""), raw.get("publisher", ""),
                _parse_time(raw.get("providerPublishTime")),
            ))
    return _finish(items, since, limit)


def collect_news(stocks: list[dict], since: date, limit: int) -> dict[str, list[dict]]:
    """종목별 뉴스. 한 종목이 실패해도 그 종목만 빈 목록으로 남긴다."""
    out: dict[str, list[dict]] = {}
    for stock in stocks:
        ticker = stock["ticker"]
        if ticker in out:
            continue
        try:
            if stock.get("market") == "US":
                out[ticker] = us_news(ticker, since, limit)
            else:
                out[ticker] = kr_news(stock["name"], since, limit)
        except Exception:
            out[ticker] = []
    return out
