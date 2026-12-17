from __future__ import annotations

from pathlib import Path
from typing import Any
from .mineru_client import write_json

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
    write_json(latest_path, data)

    run_history_dir = history_dir / run_id
    run_history_dir.mkdir(parents=True, exist_ok=True)
    history_path = _result_path(run_history_dir, student_name)
    write_json(history_path, data)
    return latest_path


