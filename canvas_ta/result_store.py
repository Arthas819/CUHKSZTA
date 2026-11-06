from __future__ import annotations

import json
from pathlib import Path
from typing import Any

def _result_path(results_dir: Path, student_name: str) -> Path:
    return results_dir / f"{student_name}.json"


def _write_result_with_history(
    *,
    latest_dir: Path,
    history_dir: Path,
    run_id: str,
    student_name: str,
    data: dict[str, Any],
) -> Path:
    latest_path = _result_path(latest_dir, student_name)
    latest_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    run_history_dir = history_dir / run_id
    run_history_dir.mkdir(parents=True, exist_ok=True)
    history_path = _result_path(run_history_dir, student_name)
    history_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return latest_path


