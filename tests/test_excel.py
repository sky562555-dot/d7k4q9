import pytest
from openpyxl import load_workbook

from helpers import sample_commentary, sample_raw
from mdr.excel import build_workbook
from mdr.merge import build_report

SHEETS = ["요약", "이슈", "미국 급등락", "한국 급등락", "수급", "실적", "목표가 변경", "공시", "일정"]


@pytest.fixture
def wb(tmp_path):
    report = build_report(sample_raw(), sample_commentary())
    return load_workbook(build_workbook(report, tmp_path / "r.xlsx"))


@pytest.fixture
def wb_closed(tmp_path):
    report = build_report(sample_raw(kr_closed=True), sample_commentary(kr_closed=True))
    return load_workbook(build_workbook(report, tmp_path / "c.xlsx"))


def test_sheet_names_and_order(wb):
    assert wb.sheetnames == SHEETS


def test_mover_sheet_header_and_types(wb):
    ws = wb["한국 급등락"]
    assert [c.value for c in ws[1]] == [
        "종목코드", "종목명", "시장", "섹터", "종가", "등락률(%)", "거래량", "거래량 배수", "표시", "움직인 이유", "출처",
    ]
    assert ws["A2"].value == "005930" and ws["A2"].data_type == "s"
    assert ws["E2"].value == 71000.0 and isinstance(ws["F2"].value, (int, float))
    assert ws["J2"].value == "자사주 매입 결정이 전해졌다."
    assert ws["K2"].hyperlink.target == "https://example.com/news/sec1"
    assert ws.freeze_panes == "A2" and ws.auto_filter.ref


def test_stock_without_reason_has_blank_reason(tmp_path):
    c = sample_commentary()
    del c["reasons"]["XYZ"]
    wb = load_workbook(build_workbook(build_report(sample_raw(), c), tmp_path / "x.xlsx"))
    ws = wb["미국 급등락"]
    row = next(r for r in ws.iter_rows(min_row=2) if r[0].value == "XYZ")
    assert row[9].value in (None, "") and row[10].value in (None, "")


def test_closed_market_sheet_says_closed(wb_closed):
    assert wb_closed["한국 급등락"]["A2"].value == "휴장"


def test_summary_has_three_headlines_and_temperature(wb):
    values = [c.value for row in wb["요약"].iter_rows() for c in row if c.value is not None]
    for text in ["미국 기술주 강세", "반도체 지수 상승", "이번 주 고용 보고서 대기", "S&P500", "VIX",
                 "투자 판단은 본인 책임이며, 이 자료는 정보 제공용입니다."]:
        assert text in values
    assert "2026-01-01" in " ".join(str(v) for v in values)


def test_flows_earnings_ratings_disclosures_calendar(wb):
    assert wb["수급"]["A2"].value == "외국인 순매수" and wb["수급"]["B2"].value == "005930"
    assert wb["수급"]["D2"].value == 120000000000
    assert wb["실적"]["B2"].value == "MU" and wb["실적"]["A2"].value == "예정"
    assert wb["목표가 변경"]["B2"].value == "NVDA" and wb["목표가 변경"]["H2"].value == 160.0
    assert wb["공시"]["C2"].value == "자기주식취득결정"
    assert wb["공시"]["D2"].hyperlink.target.startswith("https://dart.fss.or.kr/")
    assert wb["일정"]["C2"].value == "고용 보고서"


def test_formula_like_text_is_not_a_formula(tmp_path):
    raw = sample_raw()
    raw["us"]["movers"][0]["name"] = "=HYPERLINK(\"https://evil.example\")"
    wb = load_workbook(build_workbook(build_report(raw, sample_commentary()), tmp_path / "f.xlsx"))
    cell = wb["미국 급등락"]["B2"]
    assert cell.data_type == "s"  # 글 칸으로 저장돼 엑셀이 수식으로 실행하지 않는다


def test_control_characters_do_not_break_the_workbook(tmp_path):
    rep = build_report(sample_raw(), sample_commentary())
    rep["commentary"]["us_summary"] = "상승\x0b마감"
    wb = load_workbook(build_workbook(rep, tmp_path / "c.xlsx"))
    assert any(c.value == "상승마감" for row in wb["요약"].iter_rows() for c in row)


def test_issue_sheet_rows_and_link(wb):
    ws = wb["이슈"]
    assert [c.value for c in ws[1]] == ["분류", "제목", "요약", "기준", "언론사", "출처"]
    assert [c.value for c in ws[2]][:5] == ["AI·반도체", "미국, 반도체 수출 규정 강화",
                                           "미국 정부가 반도체 수출 규정을 더 조였다. 장비 업체에 영향이 있을 수 있다.", "본문", "Example Wire"]
    assert ws.cell(2, 6).hyperlink.target == "https://example.com/issue/chips"


def test_issue_sheet_without_issues_says_none(tmp_path):
    for c in (sample_commentary(), sample_commentary()):
        pass
    old = sample_commentary()
    del old["issues"], old["headline_sources"]
    empty = sample_commentary()
    empty["issues"] = []
    for n, c in enumerate((old, empty)):
        wb = load_workbook(build_workbook(build_report(sample_raw(), c), tmp_path / f"{n}.xlsx"))
        assert wb["이슈"].cell(2, 1).value == "해당 없음"


def test_formula_like_issue_text_is_not_a_formula(tmp_path):
    c = sample_commentary()
    c["issues"][0]["title_ko"] = "=HYPERLINK(1)"
    ws = load_workbook(build_workbook(build_report(sample_raw(), c), tmp_path / "i.xlsx"))["이슈"]
    assert ws.cell(2, 2).data_type == "s" and ws.cell(2, 2).value == "=HYPERLINK(1)"
