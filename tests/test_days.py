from datetime import date
from pathlib import Path

from mdr.days import data_dir, is_report_day, previous_report_date, today_kst


def test_report_days_are_tue_to_sat():
    # 2026-12-06(일) ~ 2026-12-12(토)
    assert [is_report_day(date(2026, 12, d)) for d in range(6, 13)] == [
        False, False, True, True, True, True, True,
    ]


def test_previous_report_date_skips_sun_mon():
    assert previous_report_date(date(2026, 12, 8)) == date(2026, 12, 5)  # 화 → 직전 토


def test_previous_report_date_midweek():
    assert previous_report_date(date(2026, 12, 10)) == date(2026, 12, 9)


def test_data_dir_uses_iso_date():
    assert data_dir(date(2026, 12, 8)) == Path("data") / "2026-12-08"
    assert data_dir(date(2026, 12, 8), Path("root")) == Path("root") / "data" / "2026-12-08"


def test_today_kst_is_a_date():
    assert isinstance(today_kst(), date)
