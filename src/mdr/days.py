"""발행 요일과 날짜 계산. 보고서 날짜는 한국 시간 아침의 날짜다."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")

# 화~토(월=0). 일·월 아침은 새로 끝난 장이 없다.
_REPORT_WEEKDAYS = {1, 2, 3, 4, 5}


def today_kst() -> date:
    return datetime.now(KST).date()


def now_kst_iso() -> str:
    return datetime.now(KST).replace(microsecond=0).isoformat()


def is_report_day(d: date) -> bool:
    return d.weekday() in _REPORT_WEEKDAYS


def previous_report_date(d: date) -> date:
    prev = d - timedelta(days=1)
    while not is_report_day(prev):
        prev -= timedelta(days=1)
    return prev


def data_dir(d: date, root: Path = Path(".")) -> Path:
    return Path(root) / "data" / d.isoformat()
