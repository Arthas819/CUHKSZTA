from __future__ import annotations

import json
from datetime import datetime
from dataclasses import asdict
from io import BytesIO
from functools import lru_cache
from pathlib import Path
import re

import streamlit as st

try:
    import fitz  # type: ignore
except Exception:
    fitz = None

try:
    from docx import Document  # type: ignore
except Exception:
    Document = None

# Streamlit executes this file as a script, so add the project root explicitly.
import sys
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from canvas_ta.i18n import t, initialize_ui_language, language_buttons
from canvas_ta.local_pipeline import run_local_pipeline
from canvas_ta.gradebook import result_entries
from canvas_ta.workbench_ui import setup_page, export_panel, apply_workbench_style

initialize_ui_language()
logo_path = project_root / "Logo" / "zh-hans_logo.png"
st.set_page_config(page_title=t('CUHKSZTA · AI 作业批改'), page_icon=str(logo_path), layout="wide")
apply_workbench_style()
brand, heading = st.columns([2.2, 1], gap="medium", vertical_alignment="center")
with brand:
    if logo_path.exists():
        st.image(str(logo_path), width=697)
with heading:
    st.title(t('CUHKSZTA · AI 作业批改'))
    language_buttons()
settings = setup_page()
results_dir = settings.assignment_results_dir
course_label = f"{settings.course_id} {settings.course_name}".strip()
assignment_label = f"{settings.assignment_id} {settings.assignment_name}".strip()
summary = st.session_state.get("project_summary", {})
summary_text = ""
if isinstance(summary, dict):
    if summary.get("mode") == "review":
        summary_text = t("{v0} 份已保存结果 · 审阅模式", v0=summary["count"])
    elif "count" in summary:
        summary_text = t("{v0} 名学生 · {v1} 个附件", v0=summary["count"], v1=summary["files"])
st.caption(t('课程 {v0} · 作业 {v1} · ', v0=course_label, v1=assignment_label) + summary_text)
st.caption(t('结果目录：{v0}', v0=results_dir.resolve()))

with st.sidebar:
    review_mode = st.session_state.get("workbench_mode") == "review"
    st.header(t('审阅已批改作业') if review_mode else t('批改与审核'))
    if st.button(t('返回启动页 / 更换作业'), key="workbench_change_project", use_container_width=True):
        st.session_state.draft_settings = asdict(st.session_state.active_settings)
        del st.session_state.active_settings
        st.session_state.pop("workbench_mode", None)
        # Clear project-specific controls before loading another homework.
        for key in list(st.session_state):
            if key.startswith(("student_", "setup_")) or key in {"idx", "quick_student_selector"}:
                del st.session_state[key]
        st.rerun()
    if not review_mode:
        include_approved = st.checkbox(t('重新批改已审核学生'), value=False, key='grading_include_approved')
        reuse_valid_results = st.checkbox(t('复用已有正常评分结果'), value=True,
            help=t('输入与评分配置一致时复用；失败结果会重试。'), key='grading_reuse_results')
        ocr_only = st.checkbox(t('仅识别，不评分'), value=False, key='grading_ocr_only')
        if st.button(t('开始本地批改'), type="primary", use_container_width=True, key='grading_start'):
            progress_slot = st.empty()
            progress_bar = st.progress(0)
            def on_progress(event: dict) -> None:
                progress_slot.info(str(event.get("message", "")))
                total = event.get("total", 0)
                if total:
                    progress_bar.progress(min(1.0, event.get("current", 0) / total))
            try:
                if settings.ocr_provider == "mineru" and not settings.mineru_api_key:
                    raise ValueError(t('请在设置页填写 MinerU API Key'))
                if settings.ocr_provider == "vision" and not (settings.vision_api_key or settings.llm_api_key):
                    raise ValueError(t('请在设置页填写多模态 OCR API Key'))
                if not ocr_only and not settings.llm_api_key:
                    raise ValueError(t('请在设置页填写评分 API Key'))
                with st.spinner(t('正在识别与批改…')):
                    paths = run_local_pipeline(settings=settings, ocr_only=ocr_only,
                        skip_approved=not include_approved, reuse_valid_results=reuse_valid_results,
                        progress_callback=on_progress)
                failures = 0 if ocr_only else sum(bool(json.loads(p.read_text(encoding="utf-8")).get("error")) for p in paths)
                if failures:
                    st.session_state.run_notice = t('批改结束，{v0} 份需重试或人工处理。', v0=failures)
                else:
                    st.session_state.run_notice = t('{v0}完成，处理 {v1} 份结果。', v0=t('识别') if ocr_only else t('批改'), v1=len(paths))
                st.rerun()
            except Exception as exc:
                error = str(exc)
                for secret in (settings.llm_api_key, settings.mineru_api_key, settings.vision_api_key):
                    if secret:
                        error = error.replace(secret, "[REDACTED]")
                st.error(t(error))
    else:
        st.caption(t('当前为审阅模式，可修改成绩、保存评语并标记审核通过。'))
    st.divider()
    standard_window_height = st.slider(t('标准答案滑窗高度'), 120, 720, 320, 20, key='review_reference_height')
    student_window_height = st.slider(t('学生作业滑窗高度'), 240, 900, 520, 20, key='review_submission_height')
    st.caption(t('AI 提供参考评分；请对照原件审核后导出或发送评语。'))

if "run_notice" in st.session_state:
    st.info(st.session_state.pop("run_notice"))
export_panel(settings)


def _safe_float(value: object, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _clamp_score(value: float, *, max_score: float) -> float:
    upper = max(0.0, max_score)
    return min(max(0.0, value), upper)


def _score_ratio(score: float, max_score: float) -> float:
    if max_score <= 0:
        return 0.0
    return max(0.0, min(1.0, score / max_score))


def _interpolate_color_hex(ratio: float) -> str:
    # Pleasant palette: low=#e76f51, mid=#e9c46a, high=#2a9d8f
    low = (231, 111, 81)
    mid = (233, 196, 106)
    high = (42, 157, 143)

    if ratio <= 0.5:
        t = ratio / 0.5
        start, end = low, mid
    else:
        t = (ratio - 0.5) / 0.5
        start, end = mid, high

    r = int(start[0] + (end[0] - start[0]) * t)
    g = int(start[1] + (end[1] - start[1]) * t)
    b = int(start[2] + (end[2] - start[2]) * t)
    return f"#{r:02x}{g:02x}{b:02x}"


def _render_score_bar(score: float, max_score: float) -> None:
    ratio = _score_ratio(score, max_score)
    width = int(ratio * 100)
    bar_color = _interpolate_color_hex(ratio)
    st.markdown(
        f"""
<div style="margin: 2px 0 10px 0;">
  <div style="display:flex; justify-content:space-between; font-size:12px; color:#5b5f66;">
    <span>{t('得分热度')}</span>
    <span>{width}%</span>
  </div>
  <div style="height:10px; background:#eef1f5; border-radius:999px; overflow:hidden;">
    <div style="height:100%; width:{width}%; background:{bar_color}; transition:width .25s ease;"></div>
  </div>
</div>
""",
        unsafe_allow_html=True,
    )


def _heat_badge_text(score: float, max_score: float) -> str:
    ratio = _score_ratio(score, max_score)
    pct = int(ratio * 100)
    if pct >= 85:
        icon = "🟢"
    elif pct >= 70:
        icon = "🟡"
    elif pct >= 50:
        icon = "🟠"
    else:
        icon = "🔴"
    return f"{icon} {pct}%"


@lru_cache(maxsize=1)
def _load_standard_answer_text() -> str:
    answer_file = settings.answer_file
    if not answer_file.exists() or not answer_file.is_file():
        return ""

    suffix = answer_file.suffix.lower()
    if suffix in {".txt", ".md", ".tex"}:
        try:
            return answer_file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return answer_file.read_text(encoding="gb18030", errors="ignore")
    return ""


@lru_cache(maxsize=1)
def _standard_answer_map() -> dict[str, str]:
    text = _load_standard_answer_text().strip()
    if not text:
        return {}

    normalized = text.replace("\r\n", "\n")
    lines = normalized.split("\n")
    headers: list[tuple[str, int]] = []

    markdown_q = re.compile(r"^\s*#{1,6}\s*([0-9]+(?:\.[0-9]+)*)\b")
    chinese_q = re.compile(r"^\s*题\s*([0-9]+(?:\.[0-9]+)*)\s*[：:.、．]?")

    for i, line in enumerate(lines):
        m1 = markdown_q.match(line)
        if m1:
            headers.append((m1.group(1), i))
            continue
        m2 = chinese_q.match(line)
        if m2:
            headers.append((m2.group(1), i))

    if not headers:
        return {}

    result: dict[str, str] = {}
    for i, (q_no, line_idx) in enumerate(headers):
        if not q_no:
            continue
        start_line = line_idx + 1
        end_line = headers[i + 1][1] if i + 1 < len(headers) else len(lines)
        chunk = "\n".join(lines[start_line:end_line]).strip()
        if chunk:
            result[q_no] = chunk
    return result


def _normalize_markdown_math_blocks(text: str) -> str:
    # Convert legacy block math markers `[` ... `]` into streamlit-friendly `$$` blocks.
    output: list[str] = []
    for line in text.replace("\r\n", "\n").split("\n"):
        stripped = line.strip()
        if stripped == "[":
            output.append("$$")
        elif stripped == "]":
            output.append("$$")
        else:
            output.append(line)
    return "\n".join(output)


def _render_standard_answer_window(text: str, height: int) -> None:
    rendered = _normalize_markdown_math_blocks(text)
    try:
        with st.container(height=height, border=True):
            st.markdown(rendered)
    except TypeError:
        # Fallback for older Streamlit versions without `height` in container.
        st.markdown(rendered)


def _render_scroll_window(height: int, renderer) -> None:
    try:
        with st.container(height=height, border=True):
            renderer()
    except TypeError:
        renderer()


def _resolve_standard_answer_for_item(item: dict, item_idx: int | None = None) -> str:
    direct = str(item.get("standard_answer", "") or "").strip()
    if direct:
        return direct

    q_no = str(item.get("question_no", "") or "").strip()
    mapping = _standard_answer_map()

    if q_no:
        exact = mapping.get(q_no, "")
        if exact:
            return exact

        # Common mismatch: grader returns 1..8, standard answer uses 2.1..2.8.
        for key, value in mapping.items():
            if key.split(".")[-1] == q_no:
                return value

    if item_idx is not None and 0 <= item_idx < len(mapping):
        ordered_keys = list(mapping.keys())
        return mapping.get(ordered_keys[item_idx], "")

    return ""


def _ensure_grading_template(data: dict) -> dict:
    grading = data.setdefault("grading", {})
    items = grading.get("items")
    if not isinstance(items, list) or not items:
        rubric = (json.loads(settings.rubric_file.read_text(encoding="utf-8"))["items"]
                  if settings.rubric_file.is_file() else [{"question_no": "1", "max_score": 100}])
        grading["items"] = [dict(question_no=str(item["question_no"]), score=0,
                                 max_score=item["max_score"], standard_answer="",
                                 deduction_reason="", comment="") for item in rubric]

    if "overall_comment" not in grading:
        grading["overall_comment"] = ""

    if "total_score" not in grading:
        grading["total_score"] = sum(_safe_float(item.get("score"), 0.0) for item in grading["items"])

    return grading


def _render_pdf(file_path: Path) -> None:
    if fitz is None:
        st.info(t('当前环境缺少 PyMuPDF，无法内嵌预览 PDF。可先下载后本地查看。'))
        st.download_button(t('下载原始 PDF'), data=file_path.read_bytes(), file_name=file_path.name, key=f'source_pdf_download_{file_path.resolve()}')
        return

    try:
        with fitz.open(file_path) as doc:
            total_pages = len(doc)
            if total_pages == 0:
                st.warning(t('该 PDF 没有可预览页面。'))
                return

            max_preview_pages = 20
            pages_to_show = min(total_pages, max_preview_pages)
            if total_pages > max_preview_pages:
                st.caption(t('PDF 共 {v0} 页，当前仅预览前 {v1} 页。', v0=total_pages, v1=max_preview_pages))

            for page_index in range(pages_to_show):
                page = doc[page_index]
                pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
                st.image(pix.tobytes("png"), caption=t('第 {v0} 页', v0=page_index + 1), use_container_width=True)

    except Exception as exc:
        st.warning(t('PDF 预览失败：{v0}', v0=exc))
        st.download_button(t('下载原始 PDF'), data=file_path.read_bytes(), file_name=file_path.name, key=f'source_pdf_error_download_{file_path.resolve()}')


def _render_docx(file_path: Path) -> None:
    if Document is None:
        st.info(t('当前环境缺少 python-docx，无法内嵌预览 docx，可下载后本地打开。'))
        st.download_button(t('下载原始 DOCX'), data=file_path.read_bytes(), file_name=file_path.name, key=f'source_docx_download_{file_path.resolve()}')
        return
    doc = Document(BytesIO(file_path.read_bytes()))
    raw_text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    st.text_area(t('原始 DOCX 文本'), value=raw_text, height=520, disabled=True, key=f'source_docx_text_{file_path.resolve()}')


def _render_source_file(file_path: Path) -> None:
    if not file_path.exists():
        st.warning(t('附件文件不存在: {v0}', v0=file_path))
        return

    suffix = file_path.suffix.lower()
    st.caption(t('文件: {v0} ({v1})', v0=file_path.name, v1=suffix or t('未知类型')))

    if suffix in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}:
        st.image(str(file_path), use_container_width=True)
        return

    if suffix == ".pdf":
        _render_pdf(file_path)
        return

    if suffix in {".txt", ".md", ".csv", ".json", ".py"}:
        text = file_path.read_text(encoding="utf-8", errors="ignore")
        st.text_area(t('原始文本'), value=text, height=520, disabled=True, key=f'source_plain_text_{file_path.resolve()}')
        return

    if suffix == ".docx":
        _render_docx(file_path)
        return

    st.info(t('该文件类型暂不支持内嵌预览，可下载后查看。'))
    st.download_button(t('下载原始附件'), data=file_path.read_bytes(), file_name=file_path.name, key=f'source_attachment_download_{file_path.resolve()}')


def _student_status_text(data: dict) -> str:
    if bool(data.get("approved", False)):
        return t('✅已审核')
    if data.get("error"):
        return t('⚠️待处理')
    return t('📝待审核')


def _save_current_file(
    current_path: Path,
    data: dict,
    key_prefix: str,
    *,
    force_approved: bool = False,
) -> None:
    grading = _ensure_grading_template(data)
    items = grading.get("items", [])

    for i, item in enumerate(items):
        score_key = f"{key_prefix}_item_{i}_score"
        max_score = max(0.0, _safe_float(item.get("max_score"), 100.0))
        raw_score = _safe_float(
            st.session_state.get(score_key, _safe_float(item.get("score"), 0.0)),
            0.0,
        )
        item["score"] = _clamp_score(raw_score, max_score=max_score)
        item["deduction_reason"] = st.session_state.get(
            f"{key_prefix}_item_{i}_reason", item.get("deduction_reason", "")
        )
        item["comment"] = st.session_state.get(
            f"{key_prefix}_item_{i}_comment", item.get("comment", "")
        )

    grading["overall_comment"] = st.session_state.get(
        f"{key_prefix}_overall_comment", grading.get("overall_comment", "")
    )
    total_key = f"{key_prefix}_total_score"
    total_raw = _safe_float(
        st.session_state.get(total_key, _safe_float(grading.get("total_score"), 0.0)),
        0.0,
    )
    grading["total_score"] = max(0.0, total_raw)
    grading["raw_total_score"] = sum(item["score"] for item in items)

    if data.get("error"):
        data["manual_review_override"] = True

    approved_from_widget = bool(st.session_state.get(f"{key_prefix}_approved", False))
    data["approved"] = True if force_approved else approved_from_widget
    if str(data.get("submission_source", "")).startswith("local_"):
        data["needs_manual_review"] = not data["approved"]
    data["teacher_last_modified"] = datetime.now().isoformat(timespec="seconds")

    current_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

if not results_dir.exists():
    st.warning(t('本次作业尚无结果。请在左侧点击“开始本地批改”。'))
    st.stop()

result_files = [path for path, _ in result_entries(results_dir)]
if not result_files:
    st.warning(t('本次作业尚无评分结果。请在左侧开始批改。'))
    st.stop()

if "idx" not in st.session_state:
    st.session_state.idx = 0

student_names = [p.stem for p in result_files]
student_status_map: dict[str, str] = {}
for file_path in result_files:
    try:
        result_data = json.loads(file_path.read_text(encoding="utf-8"))
    except Exception:
        result_data = {}
    student_status_map[file_path.stem] = _student_status_text(result_data)

current_idx = min(max(int(st.session_state.idx), 0), len(result_files) - 1)
if (
    "quick_student_selector" not in st.session_state
    or st.session_state.quick_student_selector not in student_names
):
    st.session_state.quick_student_selector = student_names[current_idx]

col_nav_1, col_nav_2, col_nav_3 = st.columns([1, 2, 1])
with col_nav_1:
    if st.button(t('⬅ 上一个'), use_container_width=True, key='review_previous_student'):
        st.session_state.idx = max(0, st.session_state.idx - 1)
        st.session_state.quick_student_selector = student_names[st.session_state.idx]
        st.rerun()
with col_nav_3:
    if st.button(t('下一个 ➡'), use_container_width=True, key='review_next_student'):
        st.session_state.idx = min(len(result_files) - 1, st.session_state.idx + 1)
        st.session_state.quick_student_selector = student_names[st.session_state.idx]
        st.rerun()
with col_nav_2:
    st.markdown(f"**{st.session_state.idx + 1} / {len(result_files)}**")

selected_name = st.selectbox(
    t('快速定位学生'),
    options=student_names,
    format_func=lambda name: f"{name}  [{student_status_map.get(name, t('📝待审核'))}]",
    key="quick_student_selector",
    help=t('可输入姓名快速筛选并跳转。'),
)
selected_idx = student_names.index(selected_name)
if selected_idx != st.session_state.idx:
    st.session_state.idx = selected_idx
    st.rerun()

current_file = result_files[st.session_state.idx]
data = json.loads(current_file.read_text(encoding="utf-8"))
key_prefix = f"student_{current_file.resolve()}_{current_file.stat().st_mtime_ns}"

st.subheader(data.get("student_name", t('未命名学生')))

left, right = st.columns(2)

with left:
    st.markdown(t('### 学生作业'))
    source_files = [Path(p) for p in data.get("parsed_source_files", []) if p]
    if not source_files:
        source_files = [Path(p) for p in data.get("student_source_files", []) if p]
    if not source_files and data.get("student_source_file"):
        source_files = [Path(data["student_source_file"])]

    if not source_files:
        st.warning(t('未记录到原始附件路径'))
    elif len(source_files) == 1:
        _render_scroll_window(student_window_height, lambda: _render_source_file(source_files[0]))
    else:
        tab_titles = [p.name for p in source_files]
        tabs = st.tabs(tab_titles)
        for tab, src in zip(tabs, source_files):
            with tab:
                _render_scroll_window(
                    student_window_height,
                    lambda src=src: _render_source_file(src),
                )

with right:
    st.markdown(t('### 教师可编辑评分区'))
    grading = _ensure_grading_template(data)
    if str(data.get("submission_source", "")).startswith("local_"):
        review_status = t('已人工审核') if data.get("approved") else t('待人工复核')
        st.caption(t('OCR: {v0} | 评分: {v1} | {v2}', v0=data.get('extract_route', ''), v1=data.get('grading_model', ''), v2=review_status))
        with st.expander(t('OCR 文本（本次评分输入）')):
            st.text_area(t('OCR 原文'), value=data.get("student_answer_text", ""), height=320, disabled=True, key=f"{key_prefix}_ocr_text")
            st.download_button(t('下载评分输入 Markdown'), data=data.get("student_answer_text", ""), file_name=f"{current_file.stem}_grading_input.md", key=f"{key_prefix}_download_grading_input")
            ocr_file = Path(data.get("ocr_markdown_file", ""))
            if ocr_file.is_file():
                st.download_button(t('下载完整 OCR 原始 Markdown'), data=ocr_file.read_bytes(), file_name=f"{current_file.stem}_ocr_full.md", key=f"{key_prefix}_download_full_ocr")

    if data.get("error"):
        st.error(t('评分错误: {v0}', v0=t(data['error'])))
        if data.get("needs_retry", False):
            st.warning(t('此份作业需要人工处理。可在下方手动评分，或返回启动页选择批改流程后重试。'))

        st.info(t('可在下方手动打分并填写评语，保存并标记审核通过。'))

    items = grading.get("items", [])

    calculated_total = sum(
        _clamp_score(
            _safe_float(st.session_state.get(f"{key_prefix}_item_{i}_score", item.get("score", 0))),
            max_score=max(0.0, _safe_float(item.get("max_score"), 100.0)),
        )
        for i, item in enumerate(items)
    )
    total_key = f"{key_prefix}_total_score"
    total_override_key = f"{key_prefix}_total_score_override"
    total_init = max(0.0, _safe_float(grading.get("total_score"), calculated_total))
    if total_override_key in st.session_state:
        st.session_state[total_key] = max(
            0.0,
            _safe_float(st.session_state.pop(total_override_key), calculated_total),
        )
    if total_key in st.session_state:
        st.session_state[total_key] = max(0.0, _safe_float(st.session_state.get(total_key), total_init))

    col_total_1, col_total_2 = st.columns([2, 1])
    with col_total_1:
        st.number_input(
            t('总分（可手动修改）'),
            min_value=0.0,
            value=total_init,
            step=0.5,
            key=total_key,
        )
    with col_total_2:
        if st.button(t('按各题重算总分'), key=f"{key_prefix}_recalc_total", use_container_width=True):
            rubric_doc = json.loads(settings.rubric_file.read_text(encoding="utf-8")) if settings.rubric_file.is_file() else {}
            cap = rubric_doc.get("recorded_grade_cap", grading.get("recorded_grade_cap"))
            st.session_state[total_override_key] = min(calculated_total, cap) if cap else calculated_total
            st.rerun()

    st.text_area(
        t('总评（可编辑）'),
        value=grading.get("overall_comment", ""),
        height=100,
        key=f"{key_prefix}_overall_comment",
    )

    for idx, item in enumerate(items, start=1):
        max_score = max(0.0, _safe_float(item.get("max_score"), 100.0))
        init_score = _clamp_score(_safe_float(item.get("score"), 0.0), max_score=max_score)
        score_key = f"{key_prefix}_item_{idx - 1}_score"
        current_score = _clamp_score(
            _safe_float(st.session_state.get(score_key, init_score), init_score),
            max_score=max_score,
        )
        if score_key in st.session_state:
            st.session_state[score_key] = current_score
        heat = _heat_badge_text(current_score, max_score)
        with st.expander(t('题 {v0}  |  {v1:g}/{v2:g}  |  {v3}', v0=item.get('question_no', idx), v1=current_score, v2=max_score, v3=heat)):
            st.number_input(
                t('得分（满分 {v0})', v0=item.get('max_score', '-')),
                min_value=0.0,
                max_value=max_score,
                value=current_score,
                step=0.5,
                key=score_key,
            )
            current_score = _clamp_score(
                _safe_float(st.session_state.get(score_key, current_score), current_score),
                max_score=max_score,
            )
            _render_score_bar(current_score, max_score)
            st.text_input(
                t('扣分原因（可编辑）'),
                value=item.get("deduction_reason", ""),
                key=f"{key_prefix}_item_{idx - 1}_reason",
            )
            st.text_area(
                t('评语（可编辑）'),
                value=item.get("comment", ""),
                height=80,
                key=f"{key_prefix}_item_{idx - 1}_comment",
            )

            standard_answer = _resolve_standard_answer_for_item(item, idx - 1)
            if item.get("needs_review") or item.get("uncertainty"):
                st.warning(t('需要人工复核：') + str(item.get("uncertainty", t('请对照原始 PDF 核查 OCR 与评分。'))))
            if item.get("ocr_quote"):
                st.caption(t('评分引用的 OCR 内容'))
                st.code(item["ocr_quote"], language=None)
            st.markdown("---")
            if standard_answer:
                st.markdown(t('**标准答案**'))
                _render_standard_answer_window(standard_answer, standard_window_height)
            else:
                st.caption(t('该题暂无可展示的标准答案（请确认标准答案文件中包含可解析题号）。'))

st.checkbox(
    t('审核通过（允许导出成绩与发送评语）'),
    value=bool(data.get("approved", False)),
    key=f"{key_prefix}_approved",
)

col_action_1, col_action_2 = st.columns(2)
with col_action_1:
    if st.button(t('临时保存教师修改'), use_container_width=True, key='review_save_edits'):
        _save_current_file(current_file, data, key_prefix)
        st.rerun()

with col_action_2:
    if st.button(t('保存并标记审核通过'), use_container_width=True, key='review_save_approve'):
        _save_current_file(current_file, data, key_prefix, force_approved=True)
        st.success(t('已保存并标记为审核通过'))
        st.rerun()
