import json
from datetime import date

import pytest

from helpers import sample_commentary, sample_raw
from mdr import publish
from mdr.merge import write_json
from mdr.publish import main, run

D = date(2026, 1, 1)
ENV = {"GMAIL_USER": "me@x.com", "GMAIL_APP_PASSWORD": "pw", "OWNER_EMAIL": "me@x.com",
       "RECIPIENTS": "a@x.com, b@x.com", "DASHBOARD_URL": "https://example.github.io/repo/"}


@pytest.fixture
def sent(monkeypatch):
    box = []
    monkeypatch.setattr(publish.mailer, "send", lambda msg, to, user, pw: box.append((msg, to, user, pw)))
    return box


def seed(root, raw=True, commentary=True, c=None):
    day = root / "data" / "2026-01-01"
    if raw:
        write_json(day / "raw.json", sample_raw())
    if commentary:
        write_json(day / "commentary.json", c or sample_commentary())


def test_happy_path_writes_report_index_sent_and_mails_once(tmp_path, sent):
    seed(tmp_path)
    assert run(D, ENV, tmp_path) == "sent"
    rep = json.loads((tmp_path / "docs/data/2026-01-01/report.json").read_text(encoding="utf-8"))
    assert rep["commentary"]["headline"][0] == "미국 기술주 강세" and rep["us"]["movers"][0]["ticker"] == "NVDA"
    assert json.loads((tmp_path / "docs/data/index.json").read_text(encoding="utf-8")) == {"dates": ["2026-01-01"]}
    marker = json.loads((tmp_path / "data/2026-01-01/sent.json").read_text(encoding="utf-8"))
    assert marker["recipient_count"] == 3 and "@" not in json.dumps(marker)
    assert len(sent) == 1
    msg, to, user, pw = sent[0]
    assert to == ["me@x.com", "a@x.com", "b@x.com"] and (user, pw) == ("me@x.com", "pw")
    assert "https://example.github.io/repo/?date=2026-01-01" in msg.get_body(preferencelist=("plain",)).get_content()
    assert not list((tmp_path / "data/2026-01-01").glob("*.xlsx"))


def test_second_run_does_not_mail_again(tmp_path, sent):
    seed(tmp_path)
    run(D, ENV, tmp_path)
    assert run(D, ENV, tmp_path) == "already_sent" and len(sent) == 1


def test_missing_commentary(tmp_path, sent):
    seed(tmp_path, commentary=False)
    assert run(D, ENV, tmp_path) == "no_commentary" and sent == []
    assert not (tmp_path / "docs").exists()


def test_missing_raw(tmp_path, sent):
    seed(tmp_path, raw=False)
    assert run(D, ENV, tmp_path) == "no_commentary" and sent == []


def test_invalid_commentary_publishes_nothing(tmp_path, sent):
    stale = sample_commentary()
    stale["date"] = "2025-12-31"
    seed(tmp_path, c=stale)
    assert run(D, ENV, tmp_path) == "invalid"
    assert sent == [] and not (tmp_path / "docs").exists()
    assert not (tmp_path / "data/2026-01-01/sent.json").exists()


def test_broken_json_commentary_is_invalid(tmp_path, sent):
    seed(tmp_path, commentary=False)
    (tmp_path / "data/2026-01-01/commentary.json").write_text("{not json", encoding="utf-8")
    assert run(D, ENV, tmp_path) == "invalid" and sent == []


def test_smtp_failure_leaves_no_sent_marker(tmp_path, monkeypatch):
    seed(tmp_path)

    def boom(*a):
        raise RuntimeError("smtp down")

    monkeypatch.setattr(publish.mailer, "send", boom)
    with pytest.raises(RuntimeError):
        run(D, ENV, tmp_path)
    assert not (tmp_path / "data/2026-01-01/sent.json").exists()


def test_empty_recipients_sends_to_owner_only(tmp_path, sent):
    seed(tmp_path)
    run(D, dict(ENV, RECIPIENTS=""), tmp_path)
    assert sent[0][1] == ["me@x.com"]


def test_missing_mail_settings_is_an_error_before_writing(tmp_path, sent):
    seed(tmp_path)
    with pytest.raises(KeyError):
        run(D, {"DASHBOARD_URL": "https://example.github.io/repo/"}, tmp_path)
    assert not (tmp_path / "docs").exists()


def test_main_exit_codes(tmp_path, sent, monkeypatch):
    for k, v in ENV.items():
        monkeypatch.setenv(k, v)
    seed(tmp_path, commentary=False)
    assert main(["--date", "2026-01-01", "--root", str(tmp_path)]) == 0
    stale = sample_commentary()
    stale["date"] = "2025-12-31"
    write_json(tmp_path / "data/2026-01-01/commentary.json", stale)
    assert main(["--date", "2026-01-01", "--root", str(tmp_path)]) == 1


def test_blank_secret_is_an_error_before_anything(tmp_path, sent):
    seed(tmp_path)
    for key in ("GMAIL_USER", "GMAIL_APP_PASSWORD", "OWNER_EMAIL"):
        with pytest.raises(RuntimeError):
            run(D, dict(ENV, **{key: "  "}), tmp_path)
    assert sent == [] and not (tmp_path / "docs").exists()


def test_mail_failure_leaves_no_dashboard_files(tmp_path, monkeypatch):
    seed(tmp_path)
    def boom(*a):
        raise RuntimeError("SMTPAuthenticationError")
    monkeypatch.setattr(publish.mailer, "send", boom)
    with pytest.raises(RuntimeError):
        run(D, ENV, tmp_path)
    assert not (tmp_path / "docs").exists() and not (tmp_path / "data/2026-01-01/sent.json").exists()


def test_raw_filed_under_another_date_is_invalid(tmp_path, sent):
    day = tmp_path / "data" / "2026-01-02"
    write_json(day / "raw.json", sample_raw())
    write_json(day / "commentary.json", sample_commentary())
    assert run(date(2026, 1, 2), ENV, tmp_path) == "invalid" and sent == []


def test_refused_recipients_are_not_counted(tmp_path, monkeypatch):
    seed(tmp_path)
    monkeypatch.setattr(publish.mailer, "send", lambda msg, to, user, pw: 1)
    run(D, ENV, tmp_path)
    assert json.loads((tmp_path / "data/2026-01-01/sent.json").read_text(encoding="utf-8"))["recipient_count"] == 2


def test_nan_in_commentary_is_invalid_before_any_mail(tmp_path, sent):
    c = sample_commentary()
    c["extra"] = float("nan")
    day = tmp_path / "data" / "2026-01-01"
    write_json(day / "raw.json", sample_raw())
    (day / "commentary.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    assert run(D, ENV, tmp_path) == "invalid" and sent == []
