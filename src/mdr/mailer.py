"""보고서 메일과 알림 메일. 받는 사람 주소는 머리글에도 로그에도 남기지 않는다."""
from __future__ import annotations

import re
import smtplib
from datetime import date
from email.message import EmailMessage
from pathlib import Path

DISCLAIMER = "투자 판단은 본인 책임이며, 이 자료는 정보 제공용입니다."
SUBJECT = "[시장 일일 보고서] {date}"
ATTACHMENT = "시장일일보고서_{date}.xlsx"
XLSX_TYPE = ("application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet")
_ADDRESS = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")


def parse_recipients(raw: str | None, owner: str) -> list[str]:
    """본인을 맨 앞에 둔 깨끗한 목록. 쉼표·세미콜론·줄바꿈으로 나눈다."""
    owner = owner.strip()
    out, seen = [owner], {owner.lower()}
    for part in re.split(r"[,;\s]+", raw or ""):
        addr = part.strip()
        if not addr or not _ADDRESS.match(addr) or addr.lower() in seen:
            continue
        seen.add(addr.lower())
        out.append(addr)
    return out


def _fmt(value, digits: int = 2, sign: bool = False) -> str:
    if value is None:
        return "-"
    return f"{value:+,.{digits}f}" if sign else f"{value:,.{digits}f}"


def build_report_message(report: dict, xlsx: Path, sender: str, dashboard_url: str) -> EmailMessage:
    day = report["date"]
    c = report["commentary"]
    lines = [f"시장 일일 보고서 {day}", "", "■ 오늘의 3줄 요약"]
    lines += [f"{i}. {text}" for i, text in enumerate(c["headline"], 1)]
    issues = c.get("issues") or []
    if issues:
        lines += ["", "■ 오늘의 이슈"] + [f"- [{i['category']}] {i['title_ko']}" for i in issues]
    lines += ["", "■ 시장 온도"]
    for t in report["temperature"]:
        lines.append(f"- {t['name']}: {_fmt(t['value'])} ({_fmt(t['change_pct'], sign=True)}%)")
    lines += ["", "■ 전체 보고서", f"{dashboard_url}?date={day}", "", DISCLAIMER]

    msg = EmailMessage()
    msg["Subject"] = SUBJECT.format(date=day)
    msg["From"] = sender
    msg["To"] = sender
    msg.set_content("\n".join(lines) + "\n")
    msg.add_attachment(
        Path(xlsx).read_bytes(), maintype=XLSX_TYPE[0], subtype=XLSX_TYPE[1],
        filename=ATTACHMENT.format(date=day),
    )
    return msg


def build_alert_message(d: date, reason: str, sender: str) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = SUBJECT.format(date=d.isoformat()) + " 보고서 없음"
    msg["From"] = sender
    msg["To"] = sender
    msg.set_content(f"오늘 보고서는 발행되지 않았습니다.\n\n이유: {reason}\n")
    return msg


def send(msg: EmailMessage, to_addrs: list[str], user: str, password: str) -> int:
    """to_addrs 전원에게 보낸다. 머리글의 To는 보내는 사람뿐이라 서로의 주소가 보이지 않는다.

    거절된 수신자 수를 돌려준다. 오류 글에는 주소가 들어 있을 수 있어 종류 이름만 남긴다(공개 로그).
    """
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as smtp:
            smtp.login(user, password)
            refused = len(smtp.send_message(msg, to_addrs=to_addrs) or {})
    except smtplib.SMTPException as exc:
        raise RuntimeError(f"메일 전송 실패: {type(exc).__name__}") from None
    print(f"[mail] {msg['Subject']} → {len(to_addrs) - refused}명" + (f" (거절 {refused}명)" if refused else ""))
    return refused
