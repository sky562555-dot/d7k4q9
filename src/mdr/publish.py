"""[실행] 글이 올라오면 검사하고, 대시보드 자료·엑셀·메일을 만든다. 메일은 하루 한 번만 나간다.

    python -m mdr.publish [--date YYYY-MM-DD] [--root 폴더]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections.abc import Mapping
from datetime import date
from pathlib import Path

from mdr import mailer
from mdr.days import data_dir, now_kst_iso, today_kst
from mdr.excel import build_workbook
from mdr.merge import build_report, read_json, update_index, write_json
from mdr.schema import validate_commentary, validate_raw


def load_inputs(d: date, root: Path) -> tuple[dict | None, object | None, list[str]]:
    """(raw, commentary, 문제 목록). 파일이 없으면 None. 깨진 파일은 문제로 돌려준다."""
    day = data_dir(d, root)
    raw_path, c_path = day / "raw.json", day / "commentary.json"
    if not raw_path.exists():
        return None, None, []
    try:
        raw = read_json(raw_path)
    except ValueError:
        return None, None, ["raw.json: JSON이 깨짐"]
    problems = validate_raw(raw)
    if not problems and raw["date"] != d.isoformat():
        problems = [f"raw.json: date가 폴더 날짜({d})와 다름"]
    if problems:
        return raw, None, problems
    if not c_path.exists():
        return raw, None, []
    try:
        commentary = read_json(c_path)
    except ValueError:
        return raw, "broken", ["commentary.json: JSON이 깨짐"]
    return raw, commentary, validate_commentary(commentary, raw)


def need(env: Mapping[str, str], key: str) -> str:
    """GitHub Actions는 등록하지 않은 비밀값을 빈 글로 넘긴다."""
    value = env[key].strip()
    if not value:
        raise RuntimeError(f"{key} 값이 비어 있음")
    return value


def run(d: date, env: Mapping[str, str], root: Path = Path(".")) -> str:
    root = Path(root)
    day = data_dir(d, root)
    if (day / "sent.json").exists():
        return "already_sent"
    raw, commentary, problems = load_inputs(d, root)
    if problems:
        print("발행 중단, 검사 실패:")
        for p in problems[:30]:
            print(" -", p)
        return "invalid"
    if raw is None or commentary is None:
        return "no_commentary"

    user, password = need(env, "GMAIL_USER"), need(env, "GMAIL_APP_PASSWORD")
    recipients = mailer.parse_recipients(env.get("RECIPIENTS"), need(env, "OWNER_EMAIL"))
    dashboard_url = need(env, "DASHBOARD_URL")

    # 메일이 나간 뒤에만 대시보드에 올린다: 메일은 실패했는데 화면에만 보고서가 뜨는 일을 막는다
    report = build_report(raw, commentary)
    try:
        json.dumps(report, allow_nan=False)
    except ValueError:
        print("발행 중단: 글에 NaN 같은 쓸 수 없는 값이 있음")
        return "invalid"

    with tempfile.TemporaryDirectory() as tmp:
        xlsx = build_workbook(report, Path(tmp) / "report.xlsx")
        msg = mailer.build_report_message(report, xlsx, user, dashboard_url)
        refused = mailer.send(msg, recipients, user, password) or 0
    write_json(day / "sent.json", {"sent_at": now_kst_iso(), "recipient_count": len(recipients) - refused})
    write_json(root / "docs" / "data" / d.isoformat() / "report.json", report)
    update_index(root / "docs" / "data" / "index.json", d)
    return "sent"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    d = date.fromisoformat(args.date) if args.date else today_kst()
    result = run(d, os.environ, Path(args.root))
    print(f"{d}: {result}")
    return 1 if result == "invalid" else 0


if __name__ == "__main__":
    sys.exit(main())
