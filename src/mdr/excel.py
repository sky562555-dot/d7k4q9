"""메일에 붙이는 엑셀. 숫자는 report(raw)에서 그대로 온다."""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from mdr.mailer import DISCLAIMER

MOVER_HEADER = ["종목코드", "종목명", "시장", "섹터", "종가", "등락률(%)", "거래량", "거래량 배수", "표시", "움직인 이유", "출처"]
FLAG_KO = {
    "top_gainer": "상승 상위", "top_loser": "하락 상위", "big_move": "±5% 이상",
    "volume_spike": "거래량 급증", "high_52w": "52주 신고가", "low_52w": "52주 신저가",
}
FLOW_LABELS = [
    ("foreign_buy", "외국인 순매수"), ("foreign_sell", "외국인 순매도"),
    ("inst_buy", "기관 순매수"), ("inst_sell", "기관 순매도"),
]
HEAD_FILL = PatternFill("solid", fgColor="E8EEF4")
BOLD = Font(bold=True)
LINK = Font(color="0563C1", underline="single")


def _put(ws, row: int, col: int, value, link: str | None = None):
    cell = ws.cell(row=row, column=col)
    if value is None:
        return cell
    if isinstance(value, str):
        value = ILLEGAL_CHARACTERS_RE.sub("", value)
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"  # '='로 시작하는 글이 수식이 되지 않게 한다
    if link and link.startswith("https://"):
        cell.hyperlink = link
        cell.font = LINK
    return cell


def _table(ws, header: list[str], rows: list[list], links: dict[tuple[int, int], str] | None = None,
           empty_text: str | None = None, widths: list[int] | None = None) -> None:
    for col, title in enumerate(header, 1):
        cell = _put(ws, 1, col, title)
        cell.font, cell.fill = BOLD, HEAD_FILL
    if not rows and empty_text:
        _put(ws, 2, 1, empty_text)
    for r, row in enumerate(rows, 2):
        for c, value in enumerate(row, 1):
            _put(ws, r, c, value, (links or {}).get((r, c)))
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(header))}{max(len(rows) + 1, 2)}"
    for col, width in enumerate(widths or [], 1):
        ws.column_dimensions[get_column_letter(col)].width = width


def _movers(ws, market: dict, reasons: dict) -> None:
    rows, links = [], {}
    for r, s in enumerate(market["movers"], 2):
        reason = reasons.get(s["ticker"]) or {}
        sources = reason.get("sources") or []
        rows.append([
            s["ticker"], s["name"], s["market"], s.get("sector", ""), s["close"], s["change_pct"],
            s.get("volume"), s.get("volume_ratio"), ", ".join(FLAG_KO.get(f, f) for f in s["flags"]),
            reason.get("text"), sources[0] if sources else None,
        ])
        if sources:
            links[(r, 11)] = sources[0]
    empty = "휴장" if market.get("closed") else "해당 종목 없음"
    _table(ws, MOVER_HEADER, rows, links, empty, [10, 22, 9, 14, 12, 10, 14, 10, 26, 60, 40])
    for row in ws.iter_rows(min_row=2, min_col=10, max_col=10):
        row[0].alignment = Alignment(wrap_text=True, vertical="top")


def _summary(ws, report: dict) -> None:
    c = report["commentary"]
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 14
    _put(ws, 1, 1, f"시장 일일 보고서 {report['date']}").font = Font(bold=True, size=14)
    row = 3
    _put(ws, row, 1, "오늘의 3줄 요약").font = BOLD
    for text in c["headline"]:
        row += 1
        _put(ws, row, 1, text)
    row += 2
    for col, title in enumerate(["시장 온도", "값", "등락률(%)"], 1):
        cell = _put(ws, row, col, title)
        cell.font, cell.fill = BOLD, HEAD_FILL
    for t in report["temperature"]:
        row += 1
        _put(ws, row, 1, t["name"])
        _put(ws, row, 2, t["value"])
        _put(ws, row, 3, t["change_pct"])
    for title, key in [("미국", "us_summary"), ("한국", "kr_summary"), ("반도체", "semis_summary"),
                       ("기관 전망", "institutions_summary")]:
        if c.get(key):
            row += 2
            _put(ws, row, 1, title).font = BOLD
            row += 1
            _put(ws, row, 1, c[key])
    row += 2
    _put(ws, row, 1, f"미국 장 {report['us']['session_date']} · 한국 장 {report['kr']['session_date']} 기준")
    row += 1
    _put(ws, row, 1, DISCLAIMER)


def _issues(ws, report: dict) -> None:
    publisher = {i["url"]: i.get("source", "") for i in report.get("issues") or []}
    rows, links = [], {}
    for r, item in enumerate(report["commentary"].get("issues") or [], 2):
        first = item["sources"][0]
        rows.append([item["category"], item["title_ko"], item["summary"], item["basis"], publisher.get(first, ""), first])
        links[(r, 6)] = first
    _table(ws, ["분류", "제목", "요약", "기준", "언론사", "출처"], rows, links, "해당 없음", [12, 40, 80, 8, 16, 40])
    for row in ws.iter_rows(min_row=2, min_col=2, max_col=3):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")


def build_workbook(report: dict, out: Path) -> Path:
    reasons = report["commentary"].get("reasons") or {}
    us, kr = report["us"], report["kr"]
    wb = Workbook()

    ws = wb.active
    ws.title = "요약"
    _summary(ws, report)
    _issues(wb.create_sheet("이슈"), report)

    _movers(wb.create_sheet("미국 급등락"), us, reasons)
    _movers(wb.create_sheet("한국 급등락"), kr, reasons)

    rows = [[label, f["ticker"], f["name"], f["net_value"]] for key, label in FLOW_LABELS for f in kr["flows"].get(key, [])]
    _table(wb.create_sheet("수급"), ["구분", "종목코드", "종목명", "순매수 금액(원)"], rows,
           empty_text="휴장" if kr.get("closed") else "자료 없음", widths=[16, 10, 22, 20])

    rows = [["발표", e["ticker"], e["name"], e["date"], e.get("eps_actual"), e.get("eps_estimate")] for e in us["earnings_reported"]]
    rows += [["예정", e["ticker"], e["name"], e["date"], None, e.get("eps_estimate")] for e in us["earnings_upcoming"]]
    _table(wb.create_sheet("실적"), ["구분", "종목코드", "종목명", "날짜", "EPS 실제", "EPS 예상"], rows,
           empty_text="해당 없음", widths=[8, 10, 24, 12, 10, 10])

    rows, links = [], {}
    for market_name, market in (("미국", us), ("한국", kr)):
        for x in market["rating_changes"]:
            rows.append([market_name, x["ticker"], x["name"], x.get("firm"), x.get("action"), x.get("from_grade"),
                         x.get("to_grade"), x.get("target_price"), x.get("url")])
            if x.get("url"):
                links[(len(rows) + 1, 9)] = x["url"]
    _table(wb.create_sheet("목표가 변경"), ["시장", "종목코드", "종목명", "증권사", "변경", "이전 의견", "새 의견", "목표가", "출처"],
           rows, links, "해당 없음", [8, 10, 22, 24, 10, 14, 14, 10, 40])

    rows, links = [], {}
    for d in kr["disclosures"]:
        rows.append([d["ticker"], d["name"], d["title"], d["url"]])
        links[(len(rows) + 1, 4)] = d["url"]
    _table(wb.create_sheet("공시"), ["종목코드", "종목명", "제목", "출처"], rows, links,
           "휴장" if kr.get("closed") else "해당 없음", [10, 22, 50, 50])

    rows = [[e["date"], e["country"], e["title"]] for e in report["calendar"]]
    _table(wb.create_sheet("일정"), ["날짜", "나라", "내용"], rows, empty_text="등록된 일정 없음", widths=[12, 8, 50])

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out
