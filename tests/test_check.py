import json
from datetime import date

import pytest

from helpers import sample_commentary, sample_raw
from mdr import check
from mdr.check import diagnose, run
from mdr.merge import write_json

D = date(2026, 1, 1)  # 목요일
ENV = {"GMAIL_USER": "me@x.com", "GMAIL_APP_PASSWORD": "pw", "OWNER_EMAIL": "me@x.com", "RECIPIENTS": "a@x.com"}


@pytest.fixture
def sent(monkeypatch):
    box = []
    monkeypatch.setattr(check.mailer, "send", lambda msg, to, user, pw: box.append((msg, to)))
    return box


def body(msg):
    return msg.get_body(preferencelist=("plain",)).get_content()


def day(root):
    return root / "data" / "2026-01-01"


def test_sent_day_is_ok(tmp_path, sent):
    write_json(day(tmp_path) / "sent.json", {"sent_at": "x", "recipient_count": 1})
    assert run(D, ENV, tmp_path) == "ok" and sent == []


def test_no_raw_alerts_collection_failure(tmp_path, sent):
    assert run(D, ENV, tmp_path) == "alerted"
    assert "수집 실패" in body(sent[0][0])
    assert json.loads((day(tmp_path) / "alert.json").read_text(encoding="utf-8"))["reason"].startswith("수집 실패")


def test_no_commentary_alerts_writer(tmp_path, sent):
    write_json(day(tmp_path) / "raw.json", sample_raw())
    assert run(D, ENV, tmp_path) == "alerted" and "글쓰기 미실행" in body(sent[0][0])


def test_stale_commentary_alerts_validation(tmp_path, sent):
    write_json(day(tmp_path) / "raw.json", sample_raw())
    stale = sample_commentary()
    stale["date"] = "2025-12-31"
    write_json(day(tmp_path) / "commentary.json", stale)
    assert run(D, ENV, tmp_path) == "alerted" and "글 검사 실패" in body(sent[0][0])


def test_broken_commentary_json_alerts_validation(tmp_path, sent):
    write_json(day(tmp_path) / "raw.json", sample_raw())
    (day(tmp_path) / "commentary.json").write_text("{", encoding="utf-8")
    assert "글 검사 실패" in diagnose(D, tmp_path)


def test_valid_but_unsent_alerts_publish_failure(tmp_path, sent):
    write_json(day(tmp_path) / "raw.json", sample_raw())
    write_json(day(tmp_path) / "commentary.json", sample_commentary())
    assert run(D, ENV, tmp_path) == "alerted" and "발행 실패" in body(sent[0][0])


def test_alert_goes_to_owner_only(tmp_path, sent):
    run(D, ENV, tmp_path)
    assert sent[0][1] == ["me@x.com"]


def test_alert_only_once(tmp_path, sent):
    run(D, ENV, tmp_path)
    assert run(D, ENV, tmp_path) == "already_alerted" and len(sent) == 1


def test_monday_is_skipped(tmp_path, sent):
    assert run(date(2026, 12, 7), ENV, tmp_path) == "not_report_day" and sent == []


def test_diagnose_none_when_sent(tmp_path):
    write_json(day(tmp_path) / "sent.json", {"sent_at": "x", "recipient_count": 1})
    assert diagnose(D, tmp_path) is None


def test_crash_while_diagnosing_still_alerts(tmp_path, monkeypatch):
    box = []
    monkeypatch.setattr(check.mailer, "send", lambda msg, to, user, pw: box.append(msg))
    monkeypatch.setattr(check, "diagnose", lambda d, root: (_ for _ in ()).throw(TypeError("x")))
    env = {"GMAIL_USER": "me@x.com", "GMAIL_APP_PASSWORD": "pw", "OWNER_EMAIL": "me@x.com"}
    assert check.run(date(2026, 1, 1), env, tmp_path) == "alerted"
    assert "점검 오류" in box[0].get_content()


def test_no_alert_when_both_markets_were_closed(tmp_path, monkeypatch):
    raw = sample_raw(kr_closed=True)
    raw["us"]["closed"] = True
    raw["us"]["movers"] = []
    write_json(tmp_path / "data/2026-01-01/raw.json", raw)
    assert diagnose(date(2026, 1, 1), tmp_path) is None
