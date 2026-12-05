"""raw.json과 commentary.json 검사. 문제 목록을 돌려주고, 비어 있으면 통과다."""
from __future__ import annotations

import math
import re
from datetime import date

NO_REASON = "뚜렷한 이유 확인 안 됨"

RAW_KEYS = ["date", "generated_at", "temperature", "us", "kr", "semis", "calendar", "news"]
US_KEYS = ["session_date", "closed", "sectors", "movers", "earnings_reported", "earnings_upcoming", "rating_changes"]
KR_KEYS = ["session_date", "closed", "sectors", "movers", "flows", "disclosures", "rating_changes"]
FLOW_KEYS = ["foreign_buy", "foreign_sell", "inst_buy", "inst_sell"]
STOCK_KEYS = ["ticker", "name", "market", "sector", "close", "change_pct", "volume", "volume_ratio", "flags"]
SUMMARY_KEYS = ["us_summary", "kr_summary", "semis_summary", "institutions_summary"]
BANNED = ["매수하세요", "매도하세요", "사세요", "파세요", "매수 추천", "매도 추천"]
BANNED_RE = re.compile(r"(?<![가-힣])(매수|매도)[를은는도]?\s*(추천|권장|권유)|(?<![가-힣])(사야|팔아야)\s*(한다|합니다|됩니다|된다)")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
UNENCODABLE_RE = re.compile(r"[\ud800-\udfff]")          # 짝 없는 대리 문자: 파일·엑셀에 쓸 수 없다
ONE_LINE_RE = re.compile(r"[\r\n\t\u2028\u2029\u202a-\u202e]")   # 제목 줄에 들어가면 메일 본문 모양을 바꾼다
TOP_KEYS = {"date", "model", "headline", *SUMMARY_KEYS, "reasons", "headline_sources", "issues"}
REASON_KEYS = {"text", "sources"}
ISSUE_KEYS = {"title_ko", "summary", "category", "basis", "sources"}
ISSUE_CATEGORIES = ["정책·금리", "환율·원자재", "AI·반도체", "기업", "국내", "해외"]
ISSUE_BASIS = ("본문", "제목")
ISSUE_MAX, ISSUE_TITLE_MAX, ISSUE_SUMMARY_MAX, SOURCES_MAX = 10, 100, 400, 3


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_iso_date(value) -> bool:
    try:
        return isinstance(value, str) and len(value) == 10 and bool(date.fromisoformat(value))
    except ValueError:
        return False


def _is_https(value) -> bool:
    return isinstance(value, str) and value.startswith("https://")


def _check_stocks(where: str, stocks, problems: list[str]) -> None:
    if not isinstance(stocks, list):
        problems.append(f"{where}: 목록이 아님")
        return
    for s in stocks:
        if not isinstance(s, dict) or not isinstance(s.get("ticker"), str) or not s.get("ticker"):
            problems.append(f"{where}: ticker 없는 항목")
            continue
        t = s["ticker"]
        missing = [k for k in STOCK_KEYS if k not in s]
        if missing:
            problems.append(f"{where} {t}: 항목 없음 {missing}")
        if not _is_number(s.get("close")):
            problems.append(f"{where} {t}: close가 숫자가 아님")
        if not _is_number(s.get("change_pct")):
            problems.append(f"{where} {t}: change_pct가 숫자가 아님")
        if not isinstance(s.get("flags"), list):
            problems.append(f"{where} {t}: flags가 목록이 아님")


def _check_urls(where: str, items, problems: list[str]) -> None:
    if not isinstance(items, list):
        problems.append(f"{where}: 목록이 아님")
        return
    for item in items:
        if not isinstance(item, dict):
            problems.append(f"{where}: 항목 모양이 틀림")
        elif item.get("url") and not _is_https(item.get("url")):
            problems.append(f"{where} {item.get('ticker', '')}: https 주소가 아님")


def validate_raw(raw) -> list[str]:
    if not isinstance(raw, dict):
        return ["raw: 객체가 아님"]
    problems = [f"raw: '{k}' 없음" for k in RAW_KEYS if k not in raw]
    if problems:
        return problems

    if not _is_iso_date(raw["date"]):
        problems.append("raw: date 형식이 YYYY-MM-DD가 아님")

    if not isinstance(raw["temperature"], list):
        problems.append("temperature: 목록이 아님")
    else:
        for t in raw["temperature"]:
            if not isinstance(t, dict) or not {"key", "name", "value", "change_pct"} <= set(t):
                problems.append("temperature: 항목 모양이 틀림")
            elif any(t[k] is not None and not _is_number(t[k]) for k in ("value", "change_pct")):
                problems.append(f"temperature {t['key']}: 숫자가 아님")

    for name, keys in (("us", US_KEYS), ("kr", KR_KEYS)):
        market = raw[name]
        if not isinstance(market, dict):
            problems.append(f"{name}: 객체가 아님")
            continue
        missing = [k for k in keys if k not in market]
        if missing:
            problems.append(f"{name}: 항목 없음 {missing}")
            continue
        if not _is_iso_date(market["session_date"]):
            problems.append(f"{name}: session_date 형식이 틀림")
        elif _is_iso_date(raw["date"]) and market["session_date"] >= raw["date"]:
            problems.append(f"{name}: session_date가 보고서 날짜보다 앞이 아님(끝나지 않은 장)")
        if not isinstance(market["closed"], bool):
            problems.append(f"{name}: closed가 참/거짓이 아님")
        _check_stocks(f"{name}.movers", market["movers"], problems)
        if market["closed"] is True and market["movers"]:
            problems.append(f"{name}: closed인데 movers가 비어 있지 않음")
        _check_urls(f"{name}.rating_changes", market["rating_changes"], problems)

    kr = raw["kr"] if isinstance(raw["kr"], dict) else {}
    if "flows" in kr:
        flows = kr["flows"]
        if not isinstance(flows, dict) or any(not isinstance(flows.get(k), list) for k in FLOW_KEYS):
            problems.append("kr.flows: 모양이 틀림")
    if "disclosures" in kr:
        _check_urls("kr.disclosures", kr["disclosures"], problems)

    semis = raw["semis"]
    if not isinstance(semis, dict) or "stocks" not in semis:
        problems.append("semis: 모양이 틀림")
    else:
        _check_stocks("semis.stocks", semis["stocks"], problems)

    if not isinstance(raw["calendar"], list):
        problems.append("calendar: 목록이 아님")

    news = raw["news"]
    if not isinstance(news, dict):
        problems.append("news: 객체가 아님")
    else:
        for ticker, items in news.items():
            if not isinstance(items, list):
                problems.append(f"news {ticker}: 목록이 아님")
                continue
            for item in items:
                if not isinstance(item, dict) or not _is_https(item.get("url")) or not item.get("title"):
                    problems.append(f"news {ticker}: 제목이 없거나 https 주소가 아님")

    if "issues" in raw:  # 예전 raw.json에는 없다
        if not isinstance(raw["issues"], list):
            problems.append("issues: 목록이 아님")
        else:
            for item in raw["issues"]:
                if (not isinstance(item, dict) or not _is_https(item.get("url"))
                        or not isinstance(item.get("title"), str) or not item["title"].strip()
                        or not isinstance(item.get("source"), str)):
                    problems.append("issues: 제목·언론사가 없거나 https 주소가 아님")
    return problems


def allowed_tickers(raw: dict) -> set[str]:
    stocks = raw["us"]["movers"] + raw["kr"]["movers"] + raw["semis"]["stocks"]
    return {s["ticker"] for s in stocks}


def issue_urls(raw: dict) -> set[str]:
    return {item["url"] for item in raw.get("issues") or []}


def unreadable_urls(raw: dict) -> set[str]:
    """본문을 열지 않는 언론사의 기사. 표시가 없는 예전 자료는 읽을 수 있는 것으로 본다."""
    return {item["url"] for item in raw.get("issues") or [] if item.get("readable") is False}


def _url_list(value, low: int, allowed: set[str]) -> bool:
    return (isinstance(value, list) and low <= len(value) <= SOURCES_MAX
            and all(isinstance(u, str) and u in allowed for u in value) and len(set(value)) == len(value))


def _check_issues(c: dict, raw: dict, problems: list[str], texts: list[tuple[str, str]],
                  one_line: list[tuple[str, str]]) -> None:
    """이슈와 3줄 요약의 근거. 두 항목 모두 없어도 된다(예전 형식)."""
    if "issues" in c:
        issues, urls = c["issues"], issue_urls(raw)
        if not isinstance(issues, list) or len(issues) > ISSUE_MAX:
            problems.append(f"issues: 목록이 아니거나 {ISSUE_MAX}건을 넘음")
        else:
            for n, item in enumerate(issues, 1):
                where = f"issues {n}번"
                if not isinstance(item, dict):
                    problems.append(f"{where}: 항목 모양이 틀림")
                    continue
                extra = sorted(set(item) - ISSUE_KEYS)
                if extra:
                    problems.append(f"{where}: 모르는 항목 {extra} (정해진 항목만 실을 수 있음)")
                title, text = item.get("title_ko"), item.get("summary")
                if not isinstance(title, str) or not title.strip() or len(title) > ISSUE_TITLE_MAX:
                    problems.append(f"{where}: title_ko는 1~{ISSUE_TITLE_MAX}자여야 함")
                else:
                    texts.append((where, title))
                    one_line.append((where, title))
                if not isinstance(text, str) or not text.strip() or len(text) > ISSUE_SUMMARY_MAX:
                    problems.append(f"{where}: summary는 1~{ISSUE_SUMMARY_MAX}자여야 함")
                else:
                    texts.append((where, text))
                if item.get("category") not in ISSUE_CATEGORIES:
                    problems.append(f"{where}: category는 {ISSUE_CATEGORIES} 중 하나여야 함")
                if item.get("basis") not in ISSUE_BASIS:
                    problems.append(f"{where}: basis는 '본문' 또는 '제목'이어야 함")
                if not _url_list(item.get("sources"), 1, urls):
                    problems.append(f"{where}: sources는 이슈 후보에 있는 기사 1~{SOURCES_MAX}개여야 함")
                elif item.get("basis") == "본문" and set(item["sources"]) <= unreadable_urls(raw):
                    problems.append(f"{where}: 출처가 모두 본문을 열지 않는 곳인데 basis가 '본문'임('제목'이어야 함)")
    if "headline_sources" in c:
        lines, urls = c["headline_sources"], allowed_urls(raw)
        if not isinstance(lines, list) or len(lines) != 3 or any(not _url_list(line, 0, urls) for line in lines):
            problems.append(f"headline_sources: 3줄 각각 raw에 있는 기사 0~{SOURCES_MAX}개의 목록이어야 함")


def allowed_urls(raw: dict) -> set[str]:
    urls = {item["url"] for items in raw["news"].values() for item in items} | issue_urls(raw)
    for group in (raw["us"]["rating_changes"], raw["kr"]["rating_changes"], raw["kr"]["disclosures"]):
        urls |= {item["url"] for item in group if item.get("url")}
    return urls


def validate_commentary(c, raw: dict) -> list[str]:
    """raw는 validate_raw를 통과한 것이어야 한다."""
    if not isinstance(c, dict):
        return ["commentary: 객체가 아님"]
    problems: list[str] = []
    texts: list[tuple[str, str]] = []
    one_line: list[tuple[str, str]] = []

    extra = sorted(str(k) for k in set(c) - TOP_KEYS)
    if extra:
        problems.append(f"commentary: 모르는 항목 {extra} (정해진 항목만 실을 수 있음)")

    if c.get("date") != raw["date"]:
        problems.append(f"commentary: date가 {raw['date']}가 아님({c.get('date')!r})")

    headline = c.get("headline")
    if (not isinstance(headline, list) or len(headline) != 3
            or any(not isinstance(h, str) or not h.strip() for h in headline)):
        problems.append("commentary: headline은 비어 있지 않은 글 3개여야 함")
    else:
        texts += [("headline", h) for h in headline]
        one_line += [("headline", h) for h in headline]

    for key in SUMMARY_KEYS:
        if not isinstance(c.get(key), str):
            problems.append(f"commentary: {key}가 글이 아님")
        else:
            texts.append((key, c[key]))
    for key, name in (("us_summary", "us"), ("kr_summary", "kr")):
        if isinstance(c.get(key), str) and not c[key].strip() and not raw[name]["closed"]:
            problems.append(f"commentary: {key}가 비어 있음(장이 열린 날)")

    reasons = c.get("reasons")
    if not isinstance(reasons, dict):
        problems.append("commentary: reasons가 객체가 아님")
    else:
        tickers, urls = allowed_tickers(raw), allowed_urls(raw)
        for ticker, reason in reasons.items():
            if ticker not in tickers:
                problems.append(f"reasons {ticker}: raw에 없는 종목")
                continue
            if (not isinstance(reason, dict) or not isinstance(reason.get("text"), str)
                    or not reason["text"].strip() or not isinstance(reason.get("sources"), list)
                    or any(not isinstance(u, str) for u in reason["sources"])):
                problems.append(f"reasons {ticker}: text·sources 모양이 틀림")
                continue
            texts.append((f"reasons {ticker}", reason["text"]))
            extra = sorted(set(reason) - REASON_KEYS)
            if extra:
                problems.append(f"reasons {ticker}: 모르는 항목 {extra} (정해진 항목만 실을 수 있음)")
            unknown = [u for u in reason["sources"] if u not in urls]
            if unknown:
                problems.append(f"reasons {ticker}: raw에 없는 출처 주소 {len(unknown)}개")
            if not reason["sources"] and reason["text"] != NO_REASON:
                problems.append(f"reasons {ticker}: 출처가 없으면 글은 '{NO_REASON}'이어야 함")

    _check_issues(c, raw, problems, texts, one_line)

    for where, text in one_line:
        if ONE_LINE_RE.search(text):
            problems.append(f"{where}: 한 줄이어야 함(줄바꿈·탭·방향 표시 문자가 들어 있음)")

    for where, text in texts:
        for word in BANNED:
            if word in text:
                problems.append(f"{where}: 금지 문구 '{word}'")
        found = BANNED_RE.search(text)
        if found and not any(word in text for word in BANNED):
            problems.append(f"{where}: 금지 문구 '{found.group(0)}'")
        if CONTROL_RE.search(text):
            problems.append(f"{where}: 제어 문자가 들어 있음")
        if UNENCODABLE_RE.search(text):
            problems.append(f"{where}: 쓸 수 없는 글자(깨진 문자)가 들어 있음")
    return problems
