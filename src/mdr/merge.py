"""raw + commentary → report.json, 그리고 발행된 날짜 목록."""
from __future__ import annotations

import copy
import json
from datetime import date
from pathlib import Path


def build_report(raw: dict, commentary: dict) -> dict:
    report = copy.deepcopy(raw)
    report["commentary"] = copy.deepcopy(commentary)
    return report


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=1) + "\n", encoding="utf-8")


def read_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def update_index(index_path: Path, d: date) -> None:
    dates: list[str] = []
    try:
        loaded = read_json(index_path).get("dates", [])
        dates = [x for x in loaded if isinstance(x, str)]
    except (OSError, ValueError, AttributeError):
        pass
    dates = sorted(set(dates) | {d.isoformat()}, reverse=True)
    write_json(Path(index_path), {"dates": dates})
