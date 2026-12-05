"""그날의 큰 뉴스 후보. 언론사가 공개한 RSS에서 제목·링크·시각만 모은다(본문은 받지 않는다)."""
from __future__ import annotations

import calendar
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from mdr.news import _item

UA = {"User-Agent": "Mozilla/5.0 (compatible; market-daily)"}
_TRACKING = re.compile(r"^(utm_|at_)")


def fetch(url: str) -> bytes:
    import requests

    res = requests.get(url, headers=UA, timeout=20)
    res.raise_for_status()
    return res.content


def _clean_url(url: str) -> str:
    """방문 추적용 꼬리표(utm_*, at_*)를 뗀다. 기사를 가리키는 값은 남긴다."""
    try:
        parts = urlsplit(url)
        query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not _TRACKING.match(k)]
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))
    except ValueError:
        return url


def parse_feed(content: bytes, name: str, lang: str) -> list[dict]:
    import feedparser

    out = []
    for entry in feedparser.parse(content).entries if content else []:
        parsed = entry.get("published_parsed") or entry.get("updated_parsed")
        when = datetime.fromtimestamp(calendar.timegm(parsed), tz=timezone.utc) if parsed else None
        item = _item(" ".join(str(entry.get("title", "")).split()), _clean_url(str(entry.get("link", ""))), name, when)
        if item:
            item["lang"] = lang
            out.append(item)
    return out


def _title_key(title: str) -> str:
    return " ".join(title.lower().split())


def collect_issues(cfg: dict, now: datetime, fetch=fetch) -> list[dict]:
    """최근 기사 목록(최신순). 피드 하나가 실패해도 나머지로 계속한다."""
    limits = cfg.get("issues") or {}
    per_feed, max_items = int(limits.get("per_feed", 12)), int(limits.get("max_items", 80))
    oldest = now - timedelta(hours=int(limits.get("hours", 24)))
    gathered: list[dict] = []
    for feed in cfg.get("issue_feeds") or []:
        name = str(feed[0]) if feed else "?"
        try:
            name, url, lang = feed[:3]
            readable = not (len(feed) > 3 and feed[3] is False)   # 넷째 값 false: 본문을 열지 않는 곳
            items = parse_feed(fetch(url), name, lang)
            for item in items:
                item["readable"] = readable
        except Exception as exc:  # 피드 하나 때문에 수집 전체가 죽지 않게
            print(f"[issues] {name} 실패: {type(exc).__name__}")
            continue
        fresh = [i for i in items if oldest <= datetime.fromisoformat(i["published"]) <= now]
        fresh.sort(key=lambda i: datetime.fromisoformat(i["published"]), reverse=True)
        gathered += fresh[:per_feed]

    gathered.sort(key=lambda i: datetime.fromisoformat(i["published"]), reverse=True)
    seen_urls, seen_titles, out = set(), set(), []
    for item in gathered:
        key = _title_key(item["title"])
        if item["url"] in seen_urls or key in seen_titles:
            continue
        seen_urls.add(item["url"])
        seen_titles.add(key)
        out.append(item)
    return out[:max_items]
