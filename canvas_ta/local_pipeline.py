"""Canvas-independent local PDF -> MinerU OCR -> grading -> original review UI."""
from __future__ import annotations

from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import re
from typing import Callable
from zoneinfo import ZoneInfo

from .config import Settings
from .grader import Grader
from .llm_client import LLMClient
from .mineru_client import MinerUClient, file_hash, write_json
from .pipeline import _write_result_with_history


# MinerU 支持 PDF 与常见图片格式；一份提交可能被拆成多个附件。
SUBMISSION_SUFFIXES = {".pdf", ".png", ".jpg", ".jpeg"}

# 评分温度：低温度偶发退化输出（只回一个题项），因此校验失败后逐级调高重试。
GRADING_TEMPERATURES = (0.1, 0.7, 1.0)


def student_name(path: Path) -> str:
    """提交文件名约定为 `姓名_学号_...`，同一学生的多个附件共享同一姓名前缀。"""
    return path.stem.split("_", 1)[0]


def student_id(path: Path) -> str:
    match = re.search(r"_(\d{6,})(?:[_\s]|$)", path.stem)
    return match.group(1) if match else ""


def group_student_files(files: list[Path]) -> dict[str, list[Path]]:
    """把一个学生的多份附件（分页扫描件等）归到同一个批改单元。"""
    groups: dict[str, list[Path]] = {}
    for path in files:
        groups.setdefault(student_name(path), []).append(path)
    for name, group in groups.items():
        ids = {student_id(p) for p in group} - {""}
        if len(ids) > 1:
            raise ValueError(f"姓名前缀相同但学号不一致，无法判定为同一学生: {name} -> {sorted(ids)}")
    return dict(sorted(groups.items()))


def normalize_submission(source: Path, scratch_dir: Path, *, max_ratio: float = 3.0) -> Path:
    """把异常超长的单页提交（手机长截图拼成的页面）切成常规多页后再交给 OCR。

    MinerU 对纵横比过大的页面会返回空结果。切分件沿用原文件名并写到 scratch 目录，
    因此调用方按文件名取 OCR 结果的逻辑不变；无需切分时原样返回，不产生多余文件。
    """
    if source.suffix.lower() != ".pdf":
        return source
    try:
        import fitz  # type: ignore
    except Exception:
        return source

    with fitz.open(source) as document:
        if not any(page.rect.height > page.rect.width * max_ratio for page in document):
            return source
        scratch_dir.mkdir(parents=True, exist_ok=True)
        target = scratch_dir / source.name
        if target.exists() and target.stat().st_mtime >= source.stat().st_mtime:
            return target  # 复用已有切分件，避免字节变化导致 OCR 缓存失效
        with fitz.open() as output:
            for page in document:
                rect = page.rect
                ratio = max(rect.width, rect.height) / max(1.0, min(rect.width, rect.height))
                if ratio <= max_ratio or rect.width >= rect.height:
                    output.insert_pdf(document, from_page=page.number, to_page=page.number)
                    continue
                count = max(2, math.ceil(ratio / 2))
                step = rect.height / count
                for index in range(count):
                    clip = fitz.Rect(rect.x0, rect.y0 + index * step, rect.x1, rect.y0 + (index + 1) * step)
                    output.new_page(width=rect.width, height=step).show_pdf_page(
                        fitz.Rect(0, 0, rect.width, step), document, page.number, clip=clip)
            output.save(target)
    return target


def grading_text(metadata: dict, skipped_pages: set[int]) -> str:
    """Render page-indexed OCR blocks while keeping the raw MinerU markdown intact."""
    candidates = [Path(p) for p in metadata["content_lists"] if p.endswith("_content_list.json")]
    if not candidates:
        if skipped_pages:
            raise ValueError("OCR 缺少逐页内容列表，无法可靠排除封面")
        return Path(metadata["markdown_path"]).read_text(encoding="utf-8")
    blocks = json.loads(candidates[0].read_text(encoding="utf-8"))
    pages: dict[int, list[str]] = {}
    for block in blocks:
        page = block["page_idx"] + 1
        if page in skipped_pages:
            continue
        kind = block.get("type")
        if kind == "text":
            content = block.get("text", "")
        elif kind == "equation":
            content = block.get("text", "")
        elif kind == "table":
            content = block.get("table_body", "")
        elif kind == "image":
            caption = block.get("image_caption", block.get("img_caption", []))
            if isinstance(caption, str):
                caption = [caption]
            content = "[图片区域未完整转写，需人工查看原件] " + " ".join(caption)
        else:
            content = block.get("text", "")
        if content:
            pages.setdefault(page, []).append(content)
    text = "\n\n".join(f"===== 原PDF第{page}页 =====\n" + "\n\n".join(content) for page, content in sorted(pages.items()))
    if not text.strip():
        raise ValueError("排除指定页后没有可评分 OCR 内容")
    return text


def validate_grading(grading: dict, rubric: list[dict], grade_cap: float | None = None) -> dict:
    """Require every question and authoritative maxima; derive the total locally."""
    expected = {str(x["question_no"]): float(x["max_score"]) for x in rubric}
    if len(expected) != len(rubric):
        raise ValueError("rubric 存在重复题号")
    items = grading.get("items")
    if not isinstance(items, list) or len(items) != len(expected):
        raise ValueError("评分结果题目数量与 rubric 不一致")
    seen: set[str] = set()
    for item in items:
        number = str(item.get("question_no"))
        if number not in expected or number in seen:
            raise ValueError(f"评分结果包含重复或未知题号: {number}")
        seen.add(number)
        score = item.get("score")
        if isinstance(score, bool) or not isinstance(score, (int, float)):
            raise ValueError(f"题 {number} 得分不是数字")
        if not math.isfinite(score) or not 0 <= score <= expected[number]:
            raise ValueError(f"题 {number} 得分越界")
        if item.get("max_score") != expected[number]:
            raise ValueError(f"题 {number} 满分与 rubric 不一致")
        item["standard_answer"] = ""
    grading["items"] = sorted(items, key=lambda x: list(expected).index(str(x["question_no"])))
    grading["model_total_score"] = grading.get("total_score")
    raw_total = sum(item["score"] for item in items)
    grading["raw_total_score"] = raw_total
    # 部分作业印刷分之和大于 100，官方规则为记录分 = min(原始分, 上限)。
    grading["total_score"] = min(raw_total, grade_cap) if grade_cap else raw_total
    grading.setdefault("overall_comment", "")
    return grading


def grade_with_retry(grader: Grader, *, text: str, reference: str, rubric: list[dict],
                     grade_cap: float | None, record: Callable[[int, dict], None]) -> dict:
    """评分并按 rubric 校验；模型偶发只回一个题项时提高温度重试。

    低温度下这种退化输出是确定性的，原样重试必然复现，因此每次调高温度。
    """
    last_error: ValueError | None = None
    for attempt, temperature in enumerate(GRADING_TEMPERATURES):
        grader.last_response = None
        try:
            raw = grader.grade_answer(text, reference, total_questions=len(rubric), rubric=rubric,
                                      grade_cap=grade_cap, temperature=temperature)
        finally:
            if grader.last_response:
                record(attempt, grader.last_response)
        try:
            return validate_grading(raw, rubric, grade_cap)
        except ValueError as exc:
            last_error = exc
    raise last_error


def run_local_pipeline(*, settings: Settings | None = None, ocr_only: bool = False,
                       reuse_valid_results: bool = True, skip_approved: bool = True,
                       progress_callback: Callable[[dict], None] | None = None) -> list[Path]:
    s = settings or Settings()
    if s.ocr_provider != "mineru":
        raise ValueError("本地入口当前要求 OCR_PROVIDER=mineru")
    if not ocr_only and s.grading_profile != "rubric":
        raise ValueError("本地评分入口要求 GRADING_PROFILE=rubric")
    files = sorted(
        p for p in s.assignment_download_dir.glob("*")
        if p.is_file() and p.suffix.lower() in SUBMISSION_SUFFIXES
    )
    if not files:
        raise ValueError(f"本地目录没有可批改的提交文件: {s.assignment_download_dir}")
    students = group_student_files(files)
    if not ocr_only and (not s.rubric_file.is_file() or not s.answer_file.is_file()):
        raise ValueError("缺少本次参考答案或 rubric 文件")
    s.ensure_dirs()
    directory = s.assignment_results_dir
    run_id = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d_%H%M%S")

    def event(message: str, current: int = 0, stage: str = "grading"):
        if progress_callback:
            progress_callback({"stage": stage, "current": current, "total": len(students), "message": message})
        else:
            print(message, flush=True)

    # 畸形超长页先切分再 OCR；切分件沿用原文件名，源文件与指纹仍用原件。
    ocr_files = [normalize_submission(path, s.results_dir / "ocr" / "_normalized") for path in files]
    ocr = MinerUClient(s).extract_files(ocr_files, s.results_dir / "ocr", progress=event,
                prepared_batch=s.results_dir / "upload_batch.json")
    if ocr_only:
        return [Path(x["markdown_path"]) for x in ocr.values()]
    rubric_doc = json.loads(s.rubric_file.read_text(encoding="utf-8"))
    rubric = rubric_doc["items"]
    grade_cap = rubric_doc.get("recorded_grade_cap")
    reference = s.answer_file.read_text(encoding="utf-8")
    grader = Grader(s, LLMClient(s))
    signature = hashlib.sha256(json.dumps({"rubric": rubric, "reference": reference, "grade_cap": grade_cap,
        "model": s.grading_model, "profile": "rubric", "ocr_options": MinerUClient(s).options,
        "thinking": s.llm_thinking, "skipped_pages": s.local_skip_pages}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    paths = []
    for index, (name, sources) in enumerate(students.items(), start=1):
        path = directory / f"{name}.json"
        fingerprint = {"source_sha256": hashlib.sha256(
            "".join(file_hash(source) for source in sources).encode()).hexdigest(),
            "grading_signature": signature}
        existing = json.loads(path.read_text()) if path.is_file() else {}
        if skip_approved and existing.get("approved"):
            event(f"跳过已审核结果: {name}", index)
            paths.append(path)
            continue
        if reuse_valid_results and not existing.get("error") and existing.get("input_fingerprint") == fingerprint and existing.get("grading", {}).get("items"):
            event(f"复用本次输入对应的评分结果: {name}", index)
            paths.append(path)
            continue
        missing = [source.name for source in sources if source.name not in ocr]
        if missing:
            # OCR 没产出文本（例如畸形扫描件）：记录后继续批改其余学生，由人工看原件。
            event(f"{name} 的 OCR 未产出文本，已跳过评分: {', '.join(missing)}", index, "saved")
            source_files = [str(source.resolve()) for source in sources]
            _write_result_with_history(latest_dir=directory, history_dir=s.assignment_history_dir,
                run_id=run_id, student_name=name, data={
                    "student_name": name, "user_id": student_id(sources[0]) or None,
                    "assignment_id": s.assignment_id, "run_id": run_id, "approved": False,
                    "files": [source.name for source in sources],
                    "student_source_files": source_files, "parsed_source_files": source_files,
                    "extract_route": "mineru", "submission_source": "local_mineru",
                    "student_answer_text": "", "ocr_failed_files": missing,
                    "needs_manual_review": True, "needs_retry": True,
                    "error": "MinerU 未返回可用识别文本，请人工批改原件: " + ", ".join(missing)})
            paths.append(path)
            continue
        metas = [ocr[source.name] for source in sources]
        skipped = {int(x.strip()) for x in s.local_skip_pages.split(",") if x.strip()}
        page_texts = [grading_text(meta, skipped) for meta in metas]
        # 多附件学生的每个附件单独分段，避免不同附件的页码互相混淆。
        text = page_texts[0] if len(page_texts) == 1 else "\n\n".join(
            f"===== 附件 {source.name} =====\n{page_text}"
            for source, page_text in zip(sources, page_texts, strict=True)
        )
        source_paths = [str(source.resolve()) for source in sources]
        grading_input = Path(metas[0]["markdown_path"]).parent.parent / "grading_input.md"
        grading_input.write_text(text, encoding="utf-8")
        data = {"student_name": name, "user_id": student_id(sources[0]) or None, "assignment_id": s.assignment_id,
                "run_id": run_id, "files": [source.name for source in sources], "approved": False,
                "student_source_files": source_paths, "parsed_source_files": source_paths,
                "extract_route": "mineru", "student_answer_text": text, "ocr_metadata": metas[0],
                "ocr_markdown_file": str(metas[0]["markdown_path"]), "submission_source": "local_mineru",
                "grading_input_file": str(grading_input), "excluded_pages": sorted(skipped),
                "grading_model": s.grading_model, "grading_profile": "rubric", "input_fingerprint": fingerprint,
                "reference_answer_file": str(s.answer_file.resolve()), "rubric_file": str(s.rubric_file.resolve()),
                "needs_manual_review": True}
        event(f"DeepSeek 正在批改: {name}", index)

        def record(attempt: int, response: dict) -> None:
            suffix = "" if attempt == 0 else f".retry{attempt}"
            write_json(directory / "model_responses" / run_id / f"{name}{suffix}.json", response)

        try:
            data["grading"] = grade_with_retry(grader, text=text, reference=reference, rubric=rubric,
                                               grade_cap=grade_cap, record=record)
            data["usage"] = (grader.last_response or {}).get("usage", {})
            data["needs_retry"] = False
            max_total = sum(float(x["max_score"]) for x in rubric)
            summary = (f"原始 {data['grading']['raw_total_score']:g}/{max_total:g}，"
                       f"记录分 {data['grading']['total_score']:g}"
                       if grade_cap else f"{data['grading']['total_score']:g}/{max_total:g}")
            event(f"{name} 评分完成: {summary}（待人工审核）", index, "saved")
        except Exception as exc:
            error = str(exc)
            for secret in (s.llm_api_key, s.mineru_api_key):
                if secret:
                    error = error.replace(secret, "[REDACTED]")
            data["error"] = error
            data["needs_retry"] = True
            event(f"{name} 评分失败，OCR 已保留: {error}", index, "saved")
        _write_result_with_history(latest_dir=directory, history_dir=s.assignment_history_dir,
                                   run_id=run_id, student_name=name, data=data)
        paths.append(path)
    event("本地批改流程结束", len(students), "done")
    return paths
