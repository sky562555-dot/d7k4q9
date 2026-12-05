import json

import pytest

from helpers import sample_commentary, sample_raw
from mdr import brief
from mdr.merge import write_json
from mdr.schema import validate_commentary


def test_every_allowed_url_gets_one_short_id():
    raw = sample_raw()
    refs = brief.source_ids(raw)
    assert set(refs.values()) == {u for u in _urls(raw)}
    assert all(k.startswith("s") and k[1:].isdigit() for k in refs) and len(set(refs.values())) == len(refs)
    assert refs == brief.source_ids(raw)          # 다시 불러도 같은 번호


def _urls(raw):
    from mdr.schema import allowed_urls
    return allowed_urls(raw)


def test_brief_text_lists_movers_with_ids_but_no_urls():
    raw = sample_raw()
    text = brief.render(raw)
    assert "NVDA" in text and "005930" in text and "https://" not in text
    assert all(f"[{k}]" in text for k in brief.source_ids(raw))


def test_build_turns_ids_into_urls_and_result_validates(tmp_path):
    raw = sample_raw()
    by_url = {u: k for k, u in brief.source_ids(raw).items()}
    draft = sample_commentary()
    for reason in draft["reasons"].values():
        reason["sources"] = [by_url[u] for u in reason["sources"]]
    for issue in draft["issues"]:
        issue["sources"] = [by_url[u] for u in issue["sources"]]
    draft["headline_sources"] = [[by_url[u] for u in line] for line in draft["headline_sources"]]
    day = tmp_path / "data" / raw["date"]
    write_json(day / "raw.json", raw)
    write_json(day / "draft.json", draft)
    assert brief.main(["build", raw["date"], "--root", str(tmp_path)]) == 0
    built = json.loads((day / "commentary.json").read_text(encoding="utf-8"))
    assert built == sample_commentary() and validate_commentary(built, raw) == []


def test_build_refuses_unknown_id_and_writes_nothing(tmp_path, capsys):
    raw = sample_raw()
    draft = sample_commentary()
    draft["reasons"]["NVDA"]["sources"] = ["s999"]
    day = tmp_path / "data" / raw["date"]
    write_json(day / "raw.json", raw)
    write_json(day / "draft.json", draft)
    assert brief.main(["build", raw["date"], "--root", str(tmp_path)]) == 1
    assert not (day / "commentary.json").exists() and "s999" in capsys.readouterr().out


def test_build_reports_validation_problems_and_writes_nothing(tmp_path, capsys):
    raw = sample_raw()
    draft = sample_commentary()
    draft["headline"] = ["하나"]
    for reason in draft["reasons"].values():
        reason["sources"] = []
        reason["text"] = "뚜렷한 이유 확인 안 됨"
    day = tmp_path / "data" / raw["date"]
    write_json(day / "raw.json", raw)
    write_json(day / "draft.json", draft)
    assert brief.main(["build", raw["date"], "--root", str(tmp_path)]) == 1
    assert not (day / "commentary.json").exists() and "headline" in capsys.readouterr().out


def test_show_says_when_both_markets_are_closed(tmp_path, capsys):
    raw = sample_raw(kr_closed=True)
    raw["us"]["closed"] = True
    raw["us"]["movers"] = []
    write_json(tmp_path / "data" / raw["date"] / "raw.json", raw)
    assert brief.main(["show", raw["date"], "--root", str(tmp_path)]) == 3
    assert "휴장" in capsys.readouterr().out


# ---- 이슈 후보 ----

def _ids_draft(raw):
    by_url = {u: k for k, u in brief.source_ids(raw).items()}
    draft = sample_commentary()
    for reason in draft["reasons"].values():
        reason["sources"] = [by_url[u] for u in reason["sources"]]
    for issue in draft["issues"]:
        issue["sources"] = [by_url[u] for u in issue["sources"]]
    draft["headline_sources"] = [[by_url[u] for u in line] for line in draft["headline_sources"]]
    return draft, by_url


def test_issue_candidates_get_ids_after_existing_ones():
    raw = sample_raw()
    without = dict(raw)
    del without["issues"]
    old, new = brief.source_ids(without), brief.source_ids(raw)
    assert {k: new[k] for k in old} == old                              # 기존 번호는 그대로
    assert [new[f"s{len(old) + 1}"], new[f"s{len(old) + 2}"]] == [i["url"] for i in raw["issues"]]


def test_brief_lists_issue_candidates_by_id_with_source_and_language():
    raw = sample_raw()
    text = brief.render(raw)
    by_url = {u: k for k, u in brief.source_ids(raw).items()}
    assert "## 이슈 후보" in text and "https://" not in text
    line = next(l for l in text.splitlines() if "Chip export rules tightened" in l)
    assert f"[{by_url['https://example.com/issue/chips']}]" in line and "Example Wire" in line and "en" in line


def test_brief_without_issue_candidates_says_none():
    raw = sample_raw()
    raw["issues"] = []
    assert "이슈 후보 없음" in brief.render(raw)


def test_build_refuses_unknown_id_in_issue_or_headline_sources(tmp_path, capsys):
    raw = sample_raw()
    for spoil in ("issue", "headline"):
        draft, _ = _ids_draft(raw)
        if spoil == "issue":
            draft["issues"][0]["sources"] = ["s999"]
        else:
            draft["headline_sources"][2] = ["s998"]
        day = tmp_path / spoil / "data" / raw["date"]
        write_json(day / "raw.json", raw)
        write_json(day / "draft.json", draft)
        assert brief.main(["build", raw["date"], "--root", str(tmp_path / spoil)]) == 1
        assert not (day / "commentary.json").exists()
    out = capsys.readouterr().out
    assert "s999" in out and "s998" in out


def test_build_survives_malformed_issue_shapes(tmp_path):
    raw = sample_raw()
    for n, bad in enumerate(("글", [3], [{"sources": "s1"}], [{"sources": [["s1"]]}])):
        draft, _ = _ids_draft(raw)
        draft["issues"] = bad
        draft["headline_sources"] = bad
        day = tmp_path / str(n) / "data" / raw["date"]
        write_json(day / "raw.json", raw)
        write_json(day / "draft.json", draft)
        assert brief.main(["build", raw["date"], "--root", str(tmp_path / str(n))]) == 1
        assert not (day / "commentary.json").exists()


def test_url_command_prints_addresses_for_ids_and_flags_unknown(tmp_path, capsys):
    raw = sample_raw()
    by_url = {u: k for k, u in brief.source_ids(raw).items()}
    write_json(tmp_path / "data" / raw["date"] / "raw.json", raw)
    chips = by_url["https://example.com/issue/chips"]
    assert brief.main(["url", raw["date"], chips, "s999", "--root", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert f"{chips} https://example.com/issue/chips" in out and "s999 없는 번호" in out
    assert brief.main(["url", raw["date"], chips, "--root", str(tmp_path)]) == 0
    assert brief.main(["url", "2026-01-02", chips, "--root", str(tmp_path)]) == 2      # raw.json 없음
