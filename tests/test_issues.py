from datetime import datetime, timedelta, timezone

from mdr import issues

NOW = datetime(2026, 12, 8, 21, 30, tzinfo=timezone.utc)   # 한국 시간 12/9 06:30
CFG = {"issues": {"max_items": 80, "per_feed": 12, "hours": 24},
       "issue_feeds": [["가신문", "https://a.example/rss", "ko"], ["B News", "https://b.example/rss", "en"]]}


def rss(items):
    body = "".join(
        f"<item><title>{t}</title><link>{u}</link>" + (f"<pubDate>{w}</pubDate>" if w else "") + "</item>"
        for t, u, w in items)
    return f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>x</title>{body}</channel></rss>'.encode()


def when(hours_ago):
    return (NOW - timedelta(hours=hours_ago)).strftime("%a, %d %b %Y %H:%M:%S GMT")


def test_parse_feed_makes_items_with_source_and_language():
    out = issues.parse_feed(rss([("금리 동결", "https://a.example/1", when(1)), ("환율 급등", "https://a.example/2", when(2))]),
                            "가신문", "ko")
    assert out[0] == {"title": "금리 동결", "url": "https://a.example/1", "source": "가신문", "lang": "ko",
                      "published": "2026-12-09T05:30:00+09:00"}
    assert len(out) == 2


def test_parse_feed_drops_items_without_https_title_or_time():
    out = issues.parse_feed(rss([("http 기사", "http://a.example/1", when(1)), ("", "https://a.example/2", when(1)),
                                 ("시각 없음", "https://a.example/3", None), ("정상", "https://a.example/4", when(1))]),
                            "가신문", "ko")
    assert [i["title"] for i in out] == ["정상"]


def test_parse_feed_strips_tracking_tags_but_keeps_real_query():
    out = issues.parse_feed(rss([("a", "https://a.example/1?at_medium=RSS&amp;at_campaign=rss", when(1)),
                                 ("b", "https://a.example/view?id=7&amp;utm_source=rss", when(1))]), "가신문", "ko")
    assert [i["url"] for i in out] == ["https://a.example/1", "https://a.example/view?id=7"]


def test_parse_feed_returns_empty_for_broken_content():
    assert issues.parse_feed(b"<html>not a feed", "가신문", "ko") == []
    assert issues.parse_feed(b"", "가신문", "ko") == []


def feeds(mapping):
    def fetch(url):
        value = mapping[url]
        if isinstance(value, Exception):
            raise value
        return value
    return fetch


def test_collect_drops_old_and_sorts_newest_first():
    fetch = feeds({"https://a.example/rss": rss([("어제 것", "https://a.example/old", when(25)), ("세 시간 전", "https://a.example/3h", when(3))]),
                   "https://b.example/rss": rss([("One hour ago", "https://b.example/1h", when(1))])})
    out = issues.collect_issues(CFG, NOW, fetch)
    assert [i["url"] for i in out] == ["https://b.example/1h", "https://a.example/3h"]
    assert out[0]["source"] == "B News" and out[0]["lang"] == "en"


def test_collect_caps_per_feed_and_total():
    many_a = rss([(f"가 {n}", f"https://a.example/{n}", when(1 + n / 100)) for n in range(30)])
    many_b = rss([(f"B {n}", f"https://b.example/{n}", when(1 + n / 100)) for n in range(30)])
    cfg = {**CFG, "issues": {"max_items": 15, "per_feed": 12, "hours": 24}}
    out = issues.collect_issues(cfg, NOW, feeds({"https://a.example/rss": many_a, "https://b.example/rss": many_b}))
    assert len(out) == 15
    assert sum(i["source"] == "가신문" for i in out) <= 12 and sum(i["source"] == "B News" for i in out) <= 12
    assert "https://a.example/0" in [i["url"] for i in out]            # 피드 안에서는 최신 것이 남는다


def test_collect_removes_same_url_and_same_title():
    fetch = feeds({"https://a.example/rss": rss([("Fed  holds rates", "https://a.example/1", when(2)), ("다른 기사", "https://same.example/x", when(3))]),
                   "https://b.example/rss": rss([("fed holds RATES", "https://b.example/9", when(1)), ("또 같은 주소", "https://same.example/x", when(1))])})
    out = issues.collect_issues(CFG, NOW, fetch)
    assert [i["url"] for i in out] == ["https://b.example/9", "https://same.example/x"]


def test_one_dead_feed_does_not_stop_the_rest():
    fetch = feeds({"https://a.example/rss": OSError("down"), "https://b.example/rss": rss([("ok", "https://b.example/1", when(1))])})
    assert [i["url"] for i in issues.collect_issues(CFG, NOW, fetch)] == ["https://b.example/1"]


def test_all_feeds_dead_or_no_feeds_gives_empty_list():
    fetch = feeds({"https://a.example/rss": OSError("down"), "https://b.example/rss": b"<broken"})
    assert issues.collect_issues(CFG, NOW, fetch) == []
    assert issues.collect_issues({}, NOW, fetch) == []


def test_future_dated_items_are_dropped():
    fetch = feeds({"https://a.example/rss": rss([("내일 것", "https://a.example/f", when(-5)), ("ok", "https://a.example/1", when(1))]),
                   "https://b.example/rss": b""})
    assert [i["url"] for i in issues.collect_issues(CFG, NOW, fetch)] == ["https://a.example/1"]
