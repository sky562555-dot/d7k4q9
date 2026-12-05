import pytest

from helpers import sample_commentary, sample_raw
from mdr.schema import validate_commentary

RAW = sample_raw()


def test_valid_commentary_passes():
    assert validate_commentary(sample_commentary(), RAW) == []
    assert validate_commentary(sample_commentary(kr_closed=True), sample_raw(kr_closed=True)) == []


@pytest.mark.parametrize("mutate, word", [
    (lambda c: c.update(date="2025-12-31"), "date"),
    (lambda c: c.update(headline=["a", "b"]), "headline"),
    (lambda c: c.update(headline=["a", "b", " "]), "headline"),
    (lambda c: c.update(us_summary=None), "us_summary"),
    (lambda c: c.pop("semis_summary"), "semis_summary"),
    (lambda c: c["reasons"].update(ZZZZ={"text": "x", "sources": []}), "ZZZZ"),
    (lambda c: c["reasons"]["NVDA"].update(sources=["https://evil.example/x"]), "NVDA"),
    (lambda c: c["reasons"]["NVDA"].update(text="추측", sources=[]), "NVDA"),
    (lambda c: c["reasons"]["NVDA"].update(text=""), "NVDA"),
    (lambda c: c["reasons"].update(NVDA="그냥 글"), "NVDA"),
    (lambda c: c.update(reasons=[]), "reasons"),
    (lambda c: c.update(us_summary="지금 사세요"), "사세요"),
    (lambda c: c["reasons"]["NVDA"].update(text="매수 추천 종목"), "매수 추천"),
    (lambda c: c["headline"].__setitem__(0, "오늘은 파세요"), "파세요"),
])
def test_invalid_commentary_reports(mutate, word):
    c = sample_commentary()
    mutate(c)
    problems = validate_commentary(c, RAW)
    assert any(word in p for p in problems), problems


def test_non_dict_or_missing_keys_do_not_raise():
    assert validate_commentary([], RAW) != []
    assert validate_commentary({}, RAW) != []
    assert validate_commentary(None, RAW) != []
    assert validate_commentary("text", RAW) != []


def test_semis_only_stock_may_have_reason():
    c = sample_commentary()
    c["reasons"]["AMD"] = {"text": "뚜렷한 이유 확인 안 됨", "sources": []}
    assert validate_commentary(c, RAW) == []


def test_disclosure_url_is_an_allowed_source():
    c = sample_commentary()
    c["reasons"]["005930"]["sources"] = ["https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251230000001"]
    assert validate_commentary(c, RAW) == []


def test_non_string_source_is_a_problem_not_a_crash():
    raw, c = sample_raw(), sample_commentary()
    c["reasons"]["NVDA"]["sources"] = [{"url": "https://example.com/news/nvda1"}]
    assert any("NVDA" in p for p in validate_commentary(c, raw))


@pytest.mark.parametrize("text", ["지금 매수를 추천", "매수 권장", "매도를 권유합니다", "지금 사야 한다", "팔아야 합니다"])
def test_recommendation_wording_variants_are_banned(text):
    raw, c = sample_raw(), sample_commentary()
    c["headline"][0] = text
    assert any("금지 문구" in p for p in validate_commentary(c, raw))


def test_blank_summary_rejected_unless_that_market_is_closed():
    raw, c = sample_raw(), sample_commentary()
    c["us_summary"] = "  "
    assert any("us_summary" in p for p in validate_commentary(c, raw))
    raw, c = sample_raw(kr_closed=True), sample_commentary(kr_closed=True)
    c["kr_summary"] = ""
    assert validate_commentary(c, raw) == []


def test_control_characters_are_rejected():
    raw, c = sample_raw(), sample_commentary()
    c["us_summary"] = "상승\x0b마감"
    assert any("제어 문자" in p for p in validate_commentary(c, raw))


@pytest.mark.parametrize("text", ["되사야 할 물량이 남았다", "순매수 권장 종목은 없다", "공매도 권유 논란", "매수세가 유입됐다", "매도 물량이 쏟아졌다"])
def test_ordinary_market_prose_is_not_banned(text):
    raw, c = sample_raw(), sample_commentary()
    c["headline"][0] = text
    assert validate_commentary(c, raw) == []
