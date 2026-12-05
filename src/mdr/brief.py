"""[실행] 글쓰기 작업자를 위한 도구. 표준 라이브러리만 쓴다(설치 없이 돈다).

    python3 -m mdr.brief show  <날짜> [--root 폴더]   raw.json을 읽기 쉬운 글로 보여 준다(출처는 번호로)
    python3 -m mdr.brief build <날짜> [--root 폴더]   draft.json의 출처 번호를 주소로 바꿔 commentary.json을 만든다
    python3 -m mdr.brief url   <날짜> s301 s305 …      이슈 후보 번호의 주소를 보여 준다(본문을 읽을 때). 종목 기사 번호는 거절

출처 주소는 길고 뜻 없는 글자라 손으로 옮기면 틀린다. 작업자는 번호(s1, s2 …)만 쓰고,
주소로 바꾸는 일과 검사는 build가 한다. 검사에 떨어지면 commentary.json을 만들지 않는다.

종료 값: 0 성공, 1 문제 있음, 2 raw.json 없음, 3 두 시장 모두 휴장(쓸 것 없음).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from mdr.schema import issue_urls, unreadable_urls, validate_commentary, validate_raw

FLAG_KO = {
    "top_gainer": "상승 상위", "top_loser": "하락 상위", "big_move": "±5% 이상",
    "volume_spike": "거래량 급증", "high_52w": "52주 신고가", "low_52w": "52주 신저가",
}


def _sources(raw: dict) -> list[tuple[str, str]]:
    """(주소, 붙은 종목) 목록. 순서가 번호를 정하므로 바꾸지 않는다."""
    out = []
    for ticker in sorted(raw["news"]):
        out += [(item["url"], ticker) for item in raw["news"][ticker]]
    for group in (raw["us"]["rating_changes"], raw["kr"]["rating_changes"], raw["kr"]["disclosures"]):
        out += [(item["url"], item.get("ticker", "")) for item in group if item.get("url")]
    out += [(item["url"], "") for item in raw.get("issues") or []]  # 맨 뒤: 앞 번호가 바뀌지 않게
    return out


def source_ids(raw: dict) -> dict[str, str]:
    """번호 → 주소. 같은 주소는 번호 하나."""
    ids: dict[str, str] = {}
    seen: set[str] = set()
    for url, _ in _sources(raw):
        if url not in seen:
            seen.add(url)
            ids[f"s{len(ids) + 1}"] = url
    return ids


def _pct(value) -> str:
    return "-" if value is None else f"{value:+.2f}%"


def _stock_lines(stocks: list[dict], raw: dict, by_url: dict[str, str]) -> list[str]:
    lines = []
    for s in stocks:
        flags = ", ".join(FLAG_KO.get(f, f) for f in s["flags"])
        lines.append(f"- {s['ticker']} {s['name']} ({s['market']}, {s.get('sector', '')}) 종가 {s['close']:,.2f} "
                     f"등락 {_pct(s['change_pct'])}" + (f" [{flags}]" if flags else ""))
        for item in raw["news"].get(s["ticker"], []):
            lines.append(f"    [{by_url[item['url']]}] {item['title']} ({item.get('source', '')})")
    return lines


def render(raw: dict) -> str:
    by_url = {url: key for key, url in source_ids(raw).items()}
    us, kr = raw["us"], raw["kr"]
    out = [f"# {raw['date']} 자료", "", "## 시장 온도 (이름, 값, 등락률, 값의 날짜)"]
    for t in raw["temperature"]:
        value = "-" if t["value"] is None else f"{t['value']:,.2f}"
        out.append(f"- {t['name']}: {value} ({_pct(t['change_pct'])}) {t.get('date') or ''}")

    out += ["", f"## 미국 — 장 {us['session_date']}" + (" · 휴장" if us["closed"] else "")]
    if not us["closed"]:
        out.append("섹터: " + ", ".join(f"{s['name']} {_pct(s['change_pct'])}" for s in us["sectors"]))
        out += ["", "### us.movers"] + _stock_lines(us["movers"], raw, by_url)

    out += ["", f"## 한국 — 장 {kr['session_date']}" + (" · 휴장" if kr["closed"] else "")
            + (" · 종목 자료 없음" if kr.get("source") == "none" else "")]
    if not kr["closed"]:
        out.append("업종(코스피): " + ", ".join(f"{s['name']} {_pct(s['change_pct'])}" for s in kr["sectors"]))
        for key, label in (("foreign_buy", "외국인 순매수"), ("foreign_sell", "외국인 순매도"),
                           ("inst_buy", "기관 순매수"), ("inst_sell", "기관 순매도")):
            items = kr["flows"].get(key, [])[:5]
            if items:
                out.append(f"{label} 상위: " + ", ".join(f"{i['name']} {i['net_value'] / 1e8:,.0f}억" for i in items))
        out += ["", "### kr.movers"] + _stock_lines(kr["movers"], raw, by_url)

    out += ["", f"## 반도체 — 필라델피아 반도체 지수 {_pct(raw['semis']['index_change_pct'])}", "### semis.stocks"]
    out += _stock_lines(raw["semis"]["stocks"], raw, by_url)

    out += ["", "## 투자의견·목표가 변경 (us.rating_changes)"]
    for x in us["rating_changes"] + kr["rating_changes"]:
        ref = f"[{by_url[x['url']]}] " if x.get("url") in by_url else ""
        out.append(f"- {ref}{x['ticker']} {x['name']}: {x.get('firm', '')} {x.get('action', '')} "
                   f"{x.get('from_grade', '')} → {x.get('to_grade', '')} 목표가 {x.get('target_price')}")
    out += ["", "## 공시 (kr.disclosures)"]
    for d in kr["disclosures"]:
        out.append(f"- [{by_url[d['url']]}] {d['ticker']} {d['name']}: {d['title']}")
    out += ["", "## 실적"]
    for e in us["earnings_reported"]:
        out.append(f"- 발표 {e['ticker']} {e['name']} {e['date']} EPS 실제 {e.get('eps_actual')} / 예상 {e.get('eps_estimate')}")
    for e in us["earnings_upcoming"]:
        out.append(f"- 예정 {e['ticker']} {e['name']} {e['date']} EPS 예상 {e.get('eps_estimate')}")
    out += ["", "## 일정"] + [f"- {e['date']} {e['country']} {e['title']}" for e in raw["calendar"]]

    out += ["", "## 이슈 후보 (번호, 언론사, 언어, 한국 시간, 제목)"]
    candidates = raw.get("issues") or []
    for item in candidates:
        when = item.get("published", "")
        stamp = f"{when[5:7]}/{when[8:10]} {when[11:16]}" if len(when) >= 16 else ""
        blocked = " · 본문 못 읽음" if item.get("readable") is False else ""
        out.append(f"- [{by_url[item['url']]}] {item.get('source', '')} · {item.get('lang', '')} · {stamp}{blocked} · {item['title']}")
    if not candidates:
        out.append("이슈 후보 없음: draft.json의 issues는 빈 목록 []로 둔다.")
    return "\n".join(out) + "\n"


def _load_raw(day: Path) -> dict | None:
    try:
        raw = json.loads((day / "raw.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return raw if validate_raw(raw) == [] else None


def show(day: Path) -> int:
    raw = _load_raw(day)
    if raw is None:
        print("raw.json이 없거나 깨졌음")
        return 2
    if raw["us"]["closed"] and raw["kr"]["closed"]:
        print("두 시장 모두 휴장: 오늘은 쓸 것이 없음. 아무것도 만들지 말고 끝낼 것.")
        return 3
    sys.stdout.write(render(raw))
    return 0


def build(day: Path) -> int:
    raw = _load_raw(day)
    if raw is None:
        print("raw.json이 없거나 깨졌음")
        return 2
    try:
        draft = json.loads((day / "draft.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"draft.json을 읽지 못함: {type(exc).__name__}")
        return 1
    ids = source_ids(raw)
    problems: list[str] = []

    def expand(where: str, holder, key) -> None:
        """holder[key]의 번호 목록을 주소로 바꾼다. 모양이 틀리면 그대로 두고 검사에 맡긴다."""
        try:
            refs = holder[key]
        except (KeyError, IndexError, TypeError):
            return
        if not isinstance(refs, list) or any(not isinstance(r, str) for r in refs):
            return
        unknown = [r for r in refs if r not in ids]
        if unknown:
            problems.append(f"{where}: 없는 출처 번호 {unknown}")
        else:
            holder[key] = [ids[r] for r in refs]

    reasons = draft.get("reasons") if isinstance(draft, dict) else None
    if isinstance(reasons, dict):
        for ticker, reason in reasons.items():
            if isinstance(reason, dict):
                expand(f"reasons {ticker}", reason, "sources")
    issues = draft.get("issues") if isinstance(draft, dict) else None
    if isinstance(issues, list):
        for n, item in enumerate(issues, 1):
            if isinstance(item, dict):
                expand(f"issues {n}번", item, "sources")
    lines = draft.get("headline_sources") if isinstance(draft, dict) else None
    if isinstance(lines, list):
        for n in range(len(lines)):
            expand(f"headline_sources {n + 1}째 줄", lines, n)
    problems = problems or validate_commentary(draft, raw)
    if problems:
        print(f"문제 {len(problems)}건 (commentary.json은 만들지 않음):")
        for p in problems[:40]:
            print(" -", p)
        return 1
    try:  # 먼저 다 만들어 보고 쓴다: 반쯤 쓰인 commentary.json이 남으면 그날 글이 끝난 것으로 보인다
        data = (json.dumps(draft, ensure_ascii=False, allow_nan=False, indent=1) + "\n").encode("utf-8")
    except ValueError as exc:
        print(f"문제 1건 (commentary.json은 만들지 않음):\n - 글에 쓸 수 없는 값이 있음: {type(exc).__name__}")
        return 1
    (day / "commentary.json").write_bytes(data)
    print("[] 검사 통과, commentary.json 작성")
    return 0


def urls(day: Path, refs: list[str]) -> int:
    raw = _load_raw(day)
    if raw is None:
        print("raw.json이 없거나 깨졌음")
        return 2
    ids, readable, blocked = source_ids(raw), issue_urls(raw), unreadable_urls(raw)
    ok = True
    for ref in refs:
        if ref not in ids:
            print(f"{ref} 없는 번호")
        elif ids[ref] not in readable:
            print(f"{ref} 이슈 후보가 아님(종목 기사는 열지 않는다)")
        elif ids[ref] in blocked:
            print(f"{ref} 본문을 열지 않는 곳(제목만 보고 쓰고 basis는 '제목')")
        else:
            print(f"{ref} {ids[ref]}")
            continue
        ok = False
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["show", "build", "url"])
    parser.add_argument("date")
    parser.add_argument("refs", nargs="*")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    day = Path(args.root) / "data" / args.date
    if args.command == "url":
        return urls(day, args.refs)
    return show(day) if args.command == "show" else build(day)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
