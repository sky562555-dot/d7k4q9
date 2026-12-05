from datetime import date

import pytest

from helpers import sample_commentary, sample_raw
from mdr import mailer
from mdr.mailer import build_alert_message, build_report_message, parse_recipients, send
from mdr.merge import build_report

URL = "https://example.github.io/repo/"
REPORT = build_report(sample_raw(), sample_commentary())


def body(msg):
    return msg.get_body(preferencelist=("plain",)).get_content()


@pytest.fixture
def xlsx(tmp_path):
    p = tmp_path / "r.xlsx"
    p.write_bytes(b"PK\x03\x04fake")
    return p


@pytest.mark.parametrize("raw, expected", [
    ("a@x.com, b@x.com,", ["me@x.com", "a@x.com", "b@x.com"]),
    (" a@x.com ;b@x.com\n", ["me@x.com", "a@x.com", "b@x.com"]),
    ("a@x.com,A@x.com,me@x.com", ["me@x.com", "a@x.com"]),
    ("", ["me@x.com"]),
    (None, ["me@x.com"]),
    ("not-an-address", ["me@x.com"]),
    ("a@x.com\nb@x.com", ["me@x.com", "a@x.com", "b@x.com"]),
])
def test_parse_recipients(raw, expected):
    assert parse_recipients(raw, "me@x.com") == expected


def test_recipients_never_in_headers(xlsx):
    msg = build_report_message(REPORT, xlsx, "me@x.com", URL)
    assert msg["To"] == "me@x.com" and msg["Bcc"] is None and msg["Cc"] is None
    assert msg["From"] == "me@x.com"


def test_report_message_parts(xlsx):
    msg = build_report_message(REPORT, xlsx, "me@x.com", URL)
    assert msg["Subject"] == "[시장 일일 보고서] 2026-01-01"
    assert [a.get_filename() for a in msg.iter_attachments()] == ["시장일일보고서_2026-01-01.xlsx"]
    text = body(msg)
    assert URL + "?date=2026-01-01" in text
    assert "미국 기술주 강세" in text and "S&P500" in text
    assert "투자 판단은 본인 책임이며, 이 자료는 정보 제공용입니다." in text


def test_send_passes_bcc_to_smtp_only(monkeypatch, xlsx):
    calls = {}

    class FakeSMTP:
        def __init__(self, host, port, **kw):
            calls["addr"] = (host, port)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def login(self, user, password):
            calls["login"] = (user, password)

        def send_message(self, msg, to_addrs=None):
            calls["to"] = to_addrs
            calls["headers"] = dict(msg.items())

    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", FakeSMTP)
    msg = build_report_message(REPORT, xlsx, "me@x.com", URL)
    send(msg, ["me@x.com", "a@x.com"], "me@x.com", "pw")
    assert calls["addr"] == ("smtp.gmail.com", 465) and calls["login"] == ("me@x.com", "pw")
    assert calls["to"] == ["me@x.com", "a@x.com"]
    assert "a@x.com" not in str(calls["headers"])


def test_alert_message():
    m = build_alert_message(date(2026, 12, 8), "글쓰기 미실행", "me@x.com")
    assert m["Subject"] == "[시장 일일 보고서] 2026-12-08 보고서 없음"
    assert "글쓰기 미실행" in body(m) and "오늘 보고서는 발행되지 않았습니다." in body(m)
    assert m["To"] == "me@x.com"


def test_smtp_error_never_carries_addresses(monkeypatch):
    import smtplib
    from email.message import EmailMessage
    from mdr import mailer

    class Boom:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def login(self, u, p): pass
        def send_message(self, msg, to_addrs):
            raise smtplib.SMTPRecipientsRefused({"friend@x.com": (550, b"no")})
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", Boom)
    with pytest.raises(RuntimeError) as err:
        mailer.send(EmailMessage(), ["friend@x.com"], "me@x.com", "pw")
    assert "friend@x.com" not in str(err.value) and err.value.__cause__ is None and err.value.__suppress_context__


def test_send_returns_number_refused(monkeypatch, capsys):
    from email.message import EmailMessage
    from mdr import mailer

    class Partial:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def login(self, u, p): pass
        def send_message(self, msg, to_addrs): return {"b@x.com": (550, b"no")}
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", Partial)
    assert mailer.send(EmailMessage(), ["a@x.com", "b@x.com"], "me@x.com", "pw") == 1
    assert "@" not in capsys.readouterr().out


def test_report_mail_lists_todays_issues(xlsx):
    body = build_report_message(REPORT, xlsx, "me@x.com", URL).get_body(preferencelist=("plain",)).get_content()
    assert "■ 오늘의 이슈" in body and "- [AI·반도체] 미국, 반도체 수출 규정 강화" in body
    assert body.index("■ 오늘의 3줄 요약") < body.index("■ 오늘의 이슈") < body.index("■ 시장 온도")
    assert "https://example.com/issue/chips" not in body      # 주소는 대시보드에서


def test_report_mail_without_issues_has_no_issue_section(xlsx):
    for mutate in (lambda c: c.pop("issues"), lambda c: c.update(issues=[])):
        c = sample_commentary()
        mutate(c)
        msg = build_report_message(build_report(sample_raw(), c), xlsx, "me@x.com", URL)
        assert "오늘의 이슈" not in msg.get_body(preferencelist=("plain",)).get_content()
