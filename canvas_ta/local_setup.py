"""Local project configuration. API secrets stay in the active browser session."""
from __future__ import annotations

from .i18n import t

from dataclasses import replace
import json
import os
from pathlib import Path

from .config import Settings
from .gradebook import result_records
from .local_pipeline import SUBMISSION_SUFFIXES, group_student_files, load_rubric
from .mineru_client import write_json

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "local_settings.json"
PUBLIC_FIELDS = {"course_id", "assignment_id", "submissions_dir", "results_dir", "answer_path",
                 "rubric_file", "ocr_provider", "mineru_base_url", "mineru_model_version",
                 "llm_api_url", "grading_model", "vision_api_url", "vision_model", "local_skip_pages",
                 "feedback_language", "grading_prompt", "course_name", "assignment_name",
                 "vision_thinking", "grading_thinking", "vision_max_tokens", "grading_max_tokens",
                 "vision_reasoning_effort", "grading_reasoning_effort"}


def load_project() -> dict:
    if not CONFIG_PATH.is_file():
        return {}
    return {k: v for k, v in json.loads(CONFIG_PATH.read_text(encoding="utf-8")).items() if k in PUBLIC_FIELDS}


def build_settings(values: dict, base: Settings | None = None) -> Settings:
    updates = {k: v for k, v in values.items() if k in PUBLIC_FIELDS | {
        "llm_api_key", "mineru_api_key", "vision_api_key"}}
    for field in ("results_dir", "rubric_file"):
        if field in updates:
            updates[field] = Path(updates[field]).expanduser()
    for field in ("vision_max_tokens", "grading_max_tokens"):
        if field in updates:
            updates[field] = int(updates[field])
            if updates[field] < 1:
                raise ValueError(t('输出 Token 上限必须大于零'))
    for field in ("submissions_dir", "answer_path"):
        if field in updates:
            updates[field] = str(Path(updates[field]).expanduser()) if updates[field] else ""
    return replace(base or Settings(), **updates, workflow_mode="local", grading_profile="rubric",
                   llm_provider="custom")


def validate_project(settings: Settings) -> tuple[int, int]:
    settings.validate_identifiers()
    if not str(settings.course_id).strip():
        raise ValueError(t('请填写课程号'))
    if not settings.submissions_dir or not settings.assignment_download_dir.is_dir():
        raise ValueError(t('请选择存在的提交文件夹'))
    if not settings.answer_path or not settings.answer_file.is_file():
        raise ValueError(t('请选择参考答案文件（Markdown 或文本）'))
    if settings.answer_file.suffix.lower() not in {".txt", ".md"}:
        raise ValueError(t('参考答案请使用 Markdown 或文本文件'))
    if not settings.rubric_file.is_file():
        raise ValueError(t('请选择评分细则 JSON 文件'))
    load_rubric(settings.rubric_file)
    skipped = [int(x.strip()) for x in settings.local_skip_pages.split(",") if x.strip()]
    if any(x < 1 for x in skipped):
        raise ValueError(t('排除页码从 1 开始'))
    files = sorted(p for p in settings.assignment_download_dir.iterdir()
                   if p.is_file() and p.suffix.lower() in SUBMISSION_SUFFIXES and not p.name.startswith("."))
    if not files:
        raise ValueError(t('提交文件夹中没有 PDF、JPG 或 PNG 文件'))
    return len(group_student_files(files)), len(files)


def save_project(values: dict) -> None:
    write_json(CONFIG_PATH, {k: str(v) for k, v in values.items() if k in PUBLIC_FIELDS})


def discover_saved_assignments(root: Path) -> list[Path]:
    """Find current student results, excluding histories and intermediate artifacts."""
    excluded = {"history", "ocr", "model_responses", "grading_inputs", "mail"}
    found = []
    for location, directories, files in os.walk(root):
        directories[:] = sorted(name for name in directories if name not in excluded and not name.startswith("."))
        directory = Path(location)
        if any(name.lower().endswith(".json") for name in files) and result_records(directory):
            found.append(directory.resolve())
            directories[:] = []
    return sorted(found)


def load_review_settings(directory: Path, base: Settings | None = None) -> Settings:
    """Recover the review context from results; no API keys or original inputs required."""
    directory = directory.expanduser().resolve()
    records = result_records(directory)
    if not records:
        raise ValueError(t('此文件夹中没有可审阅的学生结果 JSON'))
    first = records[0]
    identities = {(str(r.get("course_id") or ""), str(r.get("assignment_id") or "")) for r in records}
    if len(identities) > 1:
        raise ValueError(t('文件夹包含不同课程或作业的结果，请选择单个作业的文件夹'))
    course_id, assignment_id = next(iter(identities))
    sources = first.get("student_source_files") or first.get("parsed_source_files") or []
    results_root = directory.parent
    if directory.parent.name == f"course_{course_id}" and directory.name == f"assignment_{assignment_id}":
        results_root = directory.parent.parent
    return replace(base or Settings(), workflow_mode="local", grading_profile="rubric",
        course_id=course_id or "local", assignment_id=assignment_id or "review",
        course_name=first.get("course_name", ""), assignment_name=first.get("assignment_name", ""),
        results_dir=results_root, review_results_path=str(directory),
        submissions_dir=str(Path(sources[0]).parent) if sources else "",
        answer_path=first.get("reference_answer_file") or str(directory / "reference_not_available.md"),
        rubric_file=Path(first.get("rubric_file") or directory / "rubric_not_available.json"),
        grading_model=first.get("grading_model", ""),
        grading_prompt=first.get("grading_prompt", (base or Settings()).grading_prompt),
        ocr_provider=first.get("extract_route", "vision"))
