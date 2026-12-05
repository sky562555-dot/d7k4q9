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
