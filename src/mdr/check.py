"""[실행] 07:25 점검. 보고서가 안 나갔으면 보고서는 보내지 않고 본인에게 알림만 보낸다.

    python -m mdr.check [--date YYYY-MM-DD] [--root 폴더]
"""
from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Mapping
from datetime import date
from pathlib import Path

from mdr import mailer
from mdr.days import data_dir, is_report_day, now_kst_iso, today_kst
from mdr.merge import write_json
from mdr.publish import load_inputs, need

NO_RAW = "수집 실패: 오늘 자료가 만들어지지 않았습니다."
NO_COMMENTARY = "글쓰기 미실행: Claude 예약 작업이 글을 올리지 않았습니다(구독 사용량 한도 또는 실행 실패)."
BAD_COMMENTARY = "글 검사 실패: "
NOT_SENT = "발행 실패: 메일 전송 또는 발행 단계가 끝나지 않았습니다."


def diagnose(d: date, root: Path = Path(".")) -> str | None:
    """발행됐으면 None, 아니면 이유."""
    root = Path(root)
    if (data_dir(d, root) / "sent.json").exists():
        return None
    raw, commentary, problems = load_inputs(d, root)
    if raw is not None and not problems and raw["us"]["closed"] and raw["kr"]["closed"]:
        return None  # 두 시장 모두 휴장: 보고서가 없는 것이 정상
    if raw is None or (problems and commentary is None):
        return NO_RAW if not problems else NO_RAW + " (" + "; ".join(problems[:3]) + ")"
    if commentary is None:
        return NO_COMMENTARY
    if problems:
        return BAD_COMMENTARY + "; ".join(problems[:3])
    return NOT_SENT


def run(d: date, env: Mapping[str, str], root: Path = Path(".")) -> str:
    root = Path(root)
    if not is_report_day(d):
        return "not_report_day"
    try:
        reason = diagnose(d, root)
    except Exception as exc:  # 점검이 죽어도 알림은 나가야 한다
        reason = f"점검 오류: {type(exc).__name__}"
    if reason is None:
        return "ok"
    marker = data_dir(d, root) / "alert.json"
    if marker.exists():
        return "already_alerted"
    user = need(env, "GMAIL_USER")
    msg = mailer.build_alert_message(d, reason, user)
    mailer.send(msg, [need(env, "OWNER_EMAIL")], user, need(env, "GMAIL_APP_PASSWORD"))
    write_json(marker, {"sent_at": now_kst_iso(), "reason": reason})
    return "alerted"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    d = date.fromisoformat(args.date) if args.date else today_kst()
    result = run(d, os.environ, Path(args.root))
    print(f"{d}: {result}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
