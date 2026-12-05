"""설정 파일과 경제 일정 파일 읽기."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import yaml


def load_config(path: str | Path = "config.yaml") -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _as_date(value) -> date | None:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def load_calendar(d: date, days_ahead: int = 7, path: str | Path = "calendar.yaml") -> list[dict]:
    """오늘(d)부터 days_ahead일 안의 일정을 날짜순으로 돌려준다."""
    p = Path(path)
    if not p.exists():
        return []
    with open(p, encoding="utf-8") as f:
        doc = yaml.safe_load(f) or {}
    last = d + timedelta(days=days_ahead)
    out = []
    for ev in doc.get("events") or []:
        when = _as_date(ev.get("date"))
        if when is None or not (d <= when <= last):
            continue
        out.append(
            {"date": when.isoformat(), "country": str(ev.get("country", "")), "title": str(ev.get("title", ""))}
        )
    return sorted(out, key=lambda e: e["date"])
