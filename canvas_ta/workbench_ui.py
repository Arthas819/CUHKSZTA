"""Setup, grade export and feedback delivery panels for the local workbench."""
from __future__ import annotations

from .i18n import t, translate, current_language, initialize_ui_language

from dataclasses import asdict
import os
from pathlib import Path

import streamlit as st

from .config import DEFAULT_GRADING_PROMPT, Settings, normalize_thinking
from .feedback_mail import MailSettings, prepare_messages, send_messages
from .file_picker import PickerUnavailable, pick_path
from .gradebook import (csv_bytes, fill_bb_template, grade_rows, read_roster, read_table,
                        result_records, roster_index)
from .local_setup import (PROJECT_ROOT, build_settings, discover_saved_assignments,
                          load_project, load_review_settings, save_project, validate_project)
from .local_pipeline import run_local_pipeline
from .grading_jobs import ACTIVE, get_job, start_job


def scroll_to_top() -> None:
    # Application-owned code only: never interpolate student data into scripts.
    st.html("""<script>
    requestAnimationFrame(() => {
        document.querySelectorAll('[data-testid="stMain"], [data-testid="stAppViewContainer"]')
            .forEach(main => main.scrollTo({top: 0, behavior: 'instant'}));
        window.scrollTo({top: 0, behavior: 'instant'});
    });
    </script>""", unsafe_allow_javascript=True)


def _job_entries(job):
    saved = job.snapshot()["saved_paths"]
    from .gradebook import result_entries
    return [(path, record) for path, record in result_entries(job.settings.assignment_results_dir)
            if str(path.resolve()) in saved]


def _job_status(state):
    labels = {"running": t('正在批改'), "pausing": t('正在暂停，等待当前请求完成'),
        "paused": t('已暂停'), "stopping": t('正在停止，等待当前请求完成'),
        "stopped": t('已停止'), "completed": t('已完成'), "failed": t('批改失败')}
    return labels[state]


def _back_to_grading_setup(settings):
    st.session_state.draft_settings = asdict(settings)
    st.session_state.pop("active_settings", None)
    for key in list(st.session_state):
        if key.startswith(("setup_", "grading_run_")):
            del st.session_state[key]
    for key in ("workbench_mode", "run_notice", "review_job_filter"):
        st.session_state.pop(key, None)
    st.session_state.setup_mode = "grade"
    _select_setup_step(4)


@st.fragment(run_every=1)
def _grading_dashboard(job_id):
    initialize_ui_language()
    job = get_job(job_id)
    snapshot = job.snapshot()
    state = snapshot["state"]
    entries = _job_entries(job)
    records = [record for _, record in entries]
    status, completed = st.columns(2)
    status.metric(t('任务状态'), _job_status(state))
    completed.metric(t('已保存的学生结果'), len(entries))
    event = snapshot["event"]
    if event.get("message"):
        st.info(t(event["message"]))
    total = event.get("total", 0)
    if total:
        st.progress(min(1.0, len(entries) / total))
    st.caption(t('暂停和停止在当前 API 请求结束后生效；已完成结果会保留。'))
    pause, stop, review = st.columns(3)
    if state in {"paused", "pausing"}:
        if pause.button(t('继续批改'), key="grading_resume", use_container_width=True):
            job.control.resume()
            st.rerun()
    elif pause.button(t('暂停批改'), key="grading_pause", disabled=state not in ACTIVE or state == "stopping",
                      use_container_width=True):
        job.control.pause()
        st.rerun()
    if stop.button(t('停止本次批改'), key="grading_stop", disabled=state not in ACTIVE or state == "stopping",
                   use_container_width=True):
        job.control.stop()
        st.rerun()
    if review.button(t('查看已完成结果（{v0}）', v0=len(entries)), key="grading_review_completed",
                     disabled=not entries, use_container_width=True):
        st.session_state.workbench_mode = "grade"
        st.session_state.review_job_filter = job.id
        st.session_state.grading_auto_open = False
        st.session_state.review_scroll_top = True
        st.session_state.pop("quick_student_selector", None)
        st.session_state.idx = 0
        st.rerun()
    if state == "failed":
        st.error(t(snapshot["error"]))
    if state in {"failed", "stopped"}:
        if st.button(t('重试批改'), key="grading_retry", type="primary"):
            st.session_state.grading_run_requested = True
            st.rerun()
    if state == "completed":
        st.success(t('批改任务已完成，已保存 {v0} 份学生结果。', v0=len(entries)) if not job.options["ocr_only"]
                   else t('识别已完成，可返回设置开始评分。'))
        if st.session_state.get("grading_auto_open") and not job.options["ocr_only"]:
            st.session_state.grading_auto_open = False
            st.session_state.workbench_mode = "grade"
            st.session_state.review_job_filter = job.id
            st.session_state.review_scroll_top = True
            st.rerun()
    if records:
        table = grade_rows(records)
        statuses = {"Approved": t('已审核'), "Pending review": t('待审核'), "Error": t('错误')}
        st.dataframe([row | {"Status": statuses.get(row["Status"], row["Status"])} for row in table],
                     column_config={column: t(column) for column in table[0]}, use_container_width=True)
    if st.button(t('停止并退出批改') if state in ACTIVE else t('返回批改设置'), key="grading_back_to_setup"):
        if state in ACTIVE:
            job.control.stop()
        _back_to_grading_setup(job.settings)
        st.rerun()


def grading_page(settings: Settings) -> None:
    st.subheader(t('AI 批改进度'))
    st.caption(t('课程 {v0} · 作业 {v1}', v0=settings.course_id, v1=settings.assignment_id))
    st.write(t('学生提交：'), str(settings.assignment_download_dir.resolve()))
    if st.session_state.pop("grading_run_requested", False):
        job = start_job(settings, st.session_state.grading_run_options, current_language(), run_local_pipeline)
        st.session_state.grading_job_id = job.id
        st.session_state.active_settings = job.settings
        st.session_state.grading_auto_open = True
        scroll_to_top()
    job = get_job(st.session_state.get("grading_job_id"))
    if job is None:
        st.info(t('当前没有批改任务，请返回设置重新开始。'))
        if st.button(t('返回批改设置'), key="grading_back_to_setup"):
            _back_to_grading_setup(settings)
            st.rerun()
    else:
        _grading_dashboard(job.id)
    st.stop()


@st.fragment(run_every=1)
def grading_review_banner(job_id):
    initialize_ui_language()
    job = get_job(job_id)
    if job is None:
        return
    snapshot = job.snapshot()
    st.info(t('批改任务：{v0} · 已保存 {v1} 份结果', v0=_job_status(snapshot["state"]), v1=len(snapshot["saved_paths"])))
    progress, refresh = st.columns(2)
    if progress.button(t('返回批改进度与控制'), key="review_back_to_grading", use_container_width=True):
        st.session_state.active_settings = job.settings
        st.session_state.workbench_mode = "grading"
        st.session_state.grading_auto_open = False
        st.rerun()
    if refresh.button(t('刷新已完成结果'), key="review_refresh_completed", use_container_width=True):
        st.rerun()


@st.fragment(run_every=1)
def _startup_job_banner(job_id):
    initialize_ui_language()
    job = get_job(job_id)
    if job is None:
        return
    if job.snapshot()["state"] not in ACTIVE:
        st.rerun()
    st.info(t('仍有后台批改任务，请先返回进度页继续或停止，再开始新任务。'))
    if st.button(t('返回批改进度与控制'), key="setup_return_to_grading"):
        st.session_state.active_settings = job.settings
        st.session_state.workbench_mode = "grading"
        st.session_state.grading_auto_open = False
        st.rerun()



def path_input(label: str, value: str, key: str, directory: bool = False,
               suffixes: tuple[str, ...] = ()) -> str:
    """Select a local path in a native desktop dialog, or type it directly."""
    pending_key = key + "_pending"
    if pending_key in st.session_state:
        st.session_state[key] = st.session_state.pop(pending_key)
    if key not in st.session_state:
        st.session_state[key] = value
    field, browse = st.columns([5, 1], gap="small", vertical_alignment="bottom")
    with field:
        selected_path = st.text_input(label, key=key,
            placeholder=t('点击右侧浏览选择，或直接粘贴路径'))
    with browse:
        choose = st.button(t('浏览…'), key=key + "_choose", use_container_width=True,
                           help=t('打开系统文件夹选择窗口') if directory else t('打开系统文件选择窗口'))
    if choose:
        try:
            with st.spinner(t('请在系统窗口中选择文件夹…') if directory else t('请在系统窗口中选择文件…')):
                selected = pick_path(title=label, initial=Path(selected_path) if selected_path else PROJECT_ROOT,
                                     directory=directory, suffixes=suffixes)
            if selected is not None:
                st.session_state[pending_key] = selected
                st.rerun()
        except PickerUnavailable as exc:
            st.error(t(str(exc)))
    return selected_path


def apply_workbench_style() -> None:
    st.markdown("""
<style>
.stApp { background: color-mix(in srgb, var(--background-color, #fff) 96%, #65427d); }
.block-container { max-width: 1240px; padding-top: 5rem; padding-bottom: 1.2rem; }
[data-testid="stAppDeployButton"] { display: none; }
[data-testid="stHeadingWithActionElements"] h1 { font-size: 1.7rem; padding: 0; }
[data-testid="stTabs"] [data-baseweb="tab-list"] { gap: 1.4rem; }
[data-testid="stTabs"] [aria-selected="true"] { color: #65427d; font-weight: 700; }
@media (max-width: 640px) {
    .block-container { padding-top: 4.5rem; }
    [data-testid="stTabs"] [data-baseweb="tab-list"] { gap: .6rem; }
}
/* Larger setup controls and instructions, without enlarging the grading editor. */
.st-key-setup_flow [data-testid="stMarkdownContainer"] p,
.st-key-setup_flow [data-testid="stWidgetLabel"] p,
.st-key-setup_flow button p,
.st-key-setup_flow [data-baseweb="select"] {
    font-size: 18px; line-height: 1.55;
}
.st-key-setup_flow [data-testid="stCaptionContainer"] p { font-size: 16px; line-height: 1.55; }
.st-key-setup_flow input, .st-key-setup_flow textarea { font-size: 18px; line-height: 1.55; }
.st-key-setup_flow [role="tab"] { min-height: 48px; }
.st-key-setup_flow [role="tab"] p { font-size: 17px; }
.st-key-setup_flow [data-baseweb="tab-list"] { gap: 1rem; }
.st-key-setup_flow code { font-size: 16px; }
.st-key-setup_flow [data-testid="stVerticalBlock"] { gap: .5rem; }
.setup-heading { display: flex; align-items: center; gap: 12px; margin-bottom: 8px; }
.setup-number {
    background: #eee7f5; color: #56306d; border-radius: 10px;
    padding: 6px 10px; font-size: 1rem; font-weight: 700;
}
.setup-heading h3 { font-size: 1.4rem; margin: 0; padding: 0; color: var(--text-color, #392447); }
[data-testid="stVerticalBlockBorderWrapper"] > div { border-radius: 16px; background: var(--background-color, #fff); }
[data-testid="stTextInput"] input, [data-testid="stTextArea"] textarea { border-radius: 9px; }
button[kind="primary"] { background-color: #57316e; border-color: #57316e; border-radius: 10px; }
button[kind="primary"]:hover { background-color: #71458a; border-color: #71458a; }
</style>
""", unsafe_allow_html=True)


def apply_review_style() -> None:
    """Use the available screen width for reading and editing student work."""
    st.markdown("""
<style>
.block-container {
    max-width: 1920px;
    padding-left: clamp(1rem, 2vw, 3rem);
    padding-right: clamp(1rem, 2vw, 3rem);
    padding-bottom: 3rem;
}
[data-testid="stMarkdownContainer"] p,
[data-testid="stMarkdownContainer"] li,
[data-testid="stWidgetLabel"] p,
[data-testid="stSelectbox"] [data-baseweb="select"] div { font-size: 19px; line-height: 1.6; }
[data-testid="stTextInput"] input,
[data-testid="stNumberInput"] input,
[data-testid="stTextArea"] textarea { font-size: 20px; line-height: 1.6; }
[data-testid="stButton"] button p,
[data-testid="stDownloadButton"] button p,
[role="tab"] p { font-size: 18px; line-height: 1.5; }
[data-testid="stCaptionContainer"] p { font-size: 16px; line-height: 1.6; }
[data-testid="stCode"] code { font-size: 17px; }
[data-testid="stHeadingWithActionElements"] h2 { font-size: 1.8rem; }
[data-testid="stHeadingWithActionElements"] h3 { font-size: 1.5rem; }
</style>
""", unsafe_allow_html=True)


def _section(number: str, title: str) -> None:
    # Titles are application-owned strings, never student or user input.
    st.markdown(f'<div class="setup-heading"><span class="setup-number">{number}</span>'
                f'<h3>{title}</h3></div>', unsafe_allow_html=True)


SETUP_STEPS = ["01 课程作业", "02 文件路径", "03 模型设置", "04 评分提示词", "05 开始批改"]


def _select_setup_step(index: int) -> None:
    st.session_state.setup_navigation = translate(SETUP_STEPS[index], language=st.session_state.get("ui_language", "zh"))


def _step_navigation(index: int) -> None:
    previous, following = st.columns(2, gap="large")
    if index > 0:
        previous.button(t('← 上一步'), key=f"setup_previous_{index}",
            on_click=_select_setup_step, args=(index - 1,), use_container_width=True)
    if index < len(SETUP_STEPS) - 1:
        following.button(t('下一步：{v0} →', v0=t(SETUP_STEPS[index + 1])[3:]), key=f"setup_next_{index}",
            on_click=_select_setup_step, args=(index + 1,), use_container_width=True)


def _choose_workflow() -> str:
    if "setup_mode" not in st.session_state:
        st.subheader(t('请选择工作方式'))
        grading, review = st.columns(2, gap="large")
        with grading:
            with st.container(border=True):
                st.markdown(t('### 批改新作业'))
                st.write(t('选择学生提交、参考答案和评分细则，配置识别与评分模型，再开始批改。'))
                if st.button(t('批改新作业 →'), type="primary", key="setup_choose_grade", use_container_width=True):
                    st.session_state.setup_mode = "grade"
                    st.rerun()
        with review:
            with st.container(border=True):
                st.markdown(t('### 审阅已批改作业'))
                st.write(t('打开已保存的成绩，查看原件、修改分数与评语、标记审核通过。无需配置 API。'))
                if st.button(t('审阅已批改作业 →'), type="primary", key="setup_choose_review", use_container_width=True):
                    st.session_state.setup_mode = "review"
                    st.rerun()
        st.stop()
    title, back = st.columns([3, 1], vertical_alignment="center")
    title.markdown(t('**当前：') + (t('批改新作业') if st.session_state.setup_mode == "grade" else t('审阅已批改作业')) + "**")
    if back.button(t('← 重新选择'), key="setup_change_mode", use_container_width=True):
        del st.session_state.setup_mode
        st.rerun()
    return st.session_state.setup_mode


def _review_setup(values: dict) -> None:
    st.info(t('选择成绩保存位置，再选择已批改作业。课程号、作业号和原件位置会自动从结果中读取。'))
    root_value = path_input(t('成绩保存位置（结果根目录或单个作业文件夹）'),
        str(st.session_state.get("setup_review_last_root", values["results_dir"])), "setup_review_root", True)
    st.session_state.setup_review_last_root = root_value
    root = Path(root_value).expanduser()
    if not root_value.strip() or not root.is_dir():
        st.info(t('请选择已有的成绩保存文件夹，例如 Results 或 Results/live_deepseek_test。'))
        return
    assignments = discover_saved_assignments(root)
    if not assignments:
        st.info(t('此位置未找到学生评分结果。请选择原批改时保存的结果目录。'))
        return
    details = {directory: result_records(directory) for directory in assignments}

    def label(directory: Path) -> str:
        first = details[directory][0]
        course = first.get("course_name") or first.get("course_id") or t('本地课程')
        homework = first.get("assignment_name") or t('作业 {v0}', v0=first.get('assignment_id', ''))
        return t('{v0} · {v1} · {v2} 份 · {v3}', v0=course, v1=homework, v2=len(details[directory]), v3=directory.relative_to(root.resolve()))

    assignment_labels = {directory: label(directory) for directory in assignments}
    directory = st.selectbox(t('选择已批改作业'), assignments, format_func=assignment_labels.__getitem__, key="setup_review_assignment")
    records = details[directory]
    try:
        settings = load_review_settings(directory)
    except ValueError as exc:
        st.error(t(str(exc)))
        return
    total, approved = st.columns(2)
    total.metric(t('已保存的学生结果'), len(records))
    approved.metric(t('已审核'), sum(bool(record.get("approved")) for record in records))
    st.caption(t('结果文件夹：{v0}', v0=directory))
    if st.button(t('打开审阅页面'), type="primary", key="setup_open_review", use_container_width=True):
        st.session_state.active_settings = settings
        st.session_state.workbench_mode = "review"
        st.session_state.project_summary = {"mode": "review", "count": len(records)}
        st.rerun()


def setup_page() -> Settings:
    if "active_settings" in st.session_state:
        return st.session_state.active_settings
    job = get_job(st.session_state.get("grading_job_id"))
    has_active_job = job is not None and job.snapshot()["state"] in ACTIVE
    if has_active_job:
        _startup_job_banner(job.id)
    with st.container(key="setup_flow"):
        mode = _choose_workflow()
        try:
            values = (asdict(Settings()) | load_project() | st.session_state.get("draft_settings", {})
                      | st.session_state.get("setup_grade_draft", {}))
        except (ValueError, OSError) as exc:
            st.error(t('配置读取失败：{v0}', v0=exc))
            st.stop()
        if mode == "review":
            _review_setup(values)
            st.stop()
        st.markdown(t('按 **1 → 5** 完成设置，最后点击 **开始 AI 批改**；查看已有结果请点击 **查看与审核成绩**。'))
        updates = {}
        setup_tabs = st.tabs([t(step) for step in SETUP_STEPS], key="setup_navigation", on_change="rerun")

        with setup_tabs[0]:
            _section("01", t('课程与作业信息'))
            st.info(t('填写课程号与作业号。查看已有结果时，请使用原批改时的编号；课程名称与作业名称可选填。'))
            course, homework = st.columns(2, gap="large")
            with course:
                updates["course_id"] = st.text_input(t('课程号'), value=str(values["course_id"]),
                    key="setup_course", placeholder=t('例如 AIE6001'), help=t('字母、数字、下划线或连字符。'))
                updates["course_name"] = st.text_input(t('课程名称（可选）'), value=values["course_name"],
                    key="setup_course_name", placeholder=t('例如 人工智能基础'))
            with homework:
                updates["assignment_id"] = st.text_input(t('作业号'), value=str(values["assignment_id"]),
                    key="setup_assignment", placeholder=t('例如 A1'), help=t('字母、数字、下划线或连字符。'))
                updates["assignment_name"] = st.text_input(t('作业名称（可选）'), value=values["assignment_name"],
                    key="setup_assignment_name", placeholder=t('例如 第一次作业：概率与推断'))

            _step_navigation(0)

        with setup_tabs[1]:
            _section("02", t('文件与文件夹'))
            st.info(t('选择学生提交文件夹、参考答案和评分细则。查看已有结果时，结果根目录请选择原批改时的保存位置，例如 Results/live_deepseek_test。'))
            sources, outputs = st.columns(2, gap="large")
            with sources:
                updates["submissions_dir"] = path_input(t('学生提交文件夹'), str(values["submissions_dir"]), "setup_submissions", True)
                st.caption(t('支持 PDF、JPG、JPEG 和 PNG；同一学生多个附件自动合并。'))
            with outputs:
                updates["results_dir"] = path_input(t('结果根目录'), str(values["results_dir"]), "setup_results", True)
                st.caption(t('系统会在此目录下按课程号、作业号找到结果。最后一步会显示实际目录。'))
            answers, rubric = st.columns(2, gap="large")
            with answers:
                updates["answer_path"] = path_input(t('参考答案文件 · Markdown / TXT'), str(values["answer_path"]),
                    "setup_answer", suffixes=(".md", ".txt"))
            with rubric:
                updates["rubric_file"] = path_input(t('评分细则文件 · JSON'), str(values["rubric_file"]),
                    "setup_rubric", suffixes=(".json",))

            _step_navigation(1)

        with setup_tabs[2]:
            _section("03", t('识别与评分模型'))
            st.info(t('左侧选择文字识别方式，右侧设置评分模型。查看已有结果可保留当前配置；运行新的识别或评分时才需要 API Key。'))
            ocr, grading = st.columns(2, gap="large")
            with ocr:
                st.markdown(t('**文字识别（OCR）**'))
                st.caption(t('任选一种，将 PDF 或图片转成文字。'))
                provider_labels = {"mineru": "MinerU", "vision": t("多模态模型")}
                provider = st.selectbox(t('识别方式'), ["mineru", "vision"],
                    index=0 if values["ocr_provider"] == "mineru" else 1,
                    format_func=provider_labels.__getitem__, key="setup_provider")
                updates["ocr_provider"] = provider
                ocr_fields = ("mineru_api_key", "mineru_base_url", "mineru_model_version",
                              "vision_api_url", "vision_api_key", "vision_model")
                ocr_values = st.session_state.setdefault("setup_ocr_values", {k: values[k] for k in ocr_fields})
                updates.update(ocr_values)

                def ocr_input(label: str, field: str, password: bool = False) -> str:
                    key = f"setup_{field}"

                    def remember() -> None:
                        st.session_state.setup_ocr_values[field] = st.session_state[key]

                    return st.text_input(label, value=ocr_values[field], key=key,
                        type="password" if password else "default", on_change=remember)

                if provider == "mineru":
                    updates["mineru_api_key"] = ocr_input("MinerU API Key", "mineru_api_key", password=True)
                    with st.expander(t('MinerU 服务设置')):
                        updates["mineru_base_url"] = ocr_input(t('MinerU 服务地址'), "mineru_base_url")
                        updates["mineru_model_version"] = ocr_input(t('MinerU 模型版本'), "mineru_model_version")
                else:
                    updates["vision_model"] = ocr_input(t('OCR 模型名称（需支持图片输入）'), "vision_model")
                    with st.expander(t('独立 OCR API（可选）')):
                        st.caption(t('地址和 Key 留空时，使用右侧评分 API 的设置。'))
                        updates["vision_api_url"] = ocr_input(t('OCR API 完整地址（空白复用评分地址）'), "vision_api_url")
                        updates["vision_api_key"] = ocr_input(t('OCR API Key（空白复用评分 Key）'), "vision_api_key", password=True)
            with grading:
                st.markdown(t('**作业评分**'))
                st.caption(t('根据识别文字、参考答案和评分细则给分。'))
                updates["grading_model"] = st.text_input(t('评分模型名称'), value=values["grading_model"], key="setup_grading_model")
                updates["llm_api_url"] = st.text_input(t('评分 API 完整地址'), value=values["llm_api_url"] or Settings().resolved_llm_api_url,
                    key="setup_llm_api_url", help=t('填写兼容 Chat Completions 的完整接口地址。'))
                updates["llm_api_key"] = st.text_input(t('评分 API Key'), value=values["llm_api_key"], type="password", key="setup_llm_api_key")
            with st.expander(t('思考模式、输出上限与页码选项')):
                vision_options, grading_options = st.columns(2)
                modes = ["", "enabled", "disabled"]
                mode_labels = {"": t('使用服务默认设置'), "enabled": t('开启思考'), "disabled": t('关闭思考')}
                efforts = ["", "low", "high", "max"]
                effort_labels = {"": t('使用服务默认设置'), "low": t('低'), "high": t('高'), "max": t('最高')}
                with vision_options:
                    updates["vision_thinking"] = st.selectbox(t('OCR 思考模式'), modes,
                        index=modes.index(normalize_thinking(values["vision_thinking"])),
                        format_func=lambda mode: mode_labels[mode], key="setup_vision_thinking")
                    updates["vision_max_tokens"] = st.number_input(t('OCR 输出 Token 上限'), min_value=1,
                        value=int(values["vision_max_tokens"]), step=1000, key="setup_vision_max_tokens")
                    updates["vision_reasoning_effort"] = st.selectbox(t('OCR 思考强度'), efforts,
                        index=efforts.index(values["vision_reasoning_effort"]),
                        format_func=lambda effort: effort_labels[effort], key="setup_vision_effort")
                with grading_options:
                    updates["grading_thinking"] = st.selectbox(t('评分思考模式'), modes,
                        index=modes.index(normalize_thinking(values["grading_thinking"])),
                        format_func=lambda mode: mode_labels[mode], key="setup_grading_thinking")
                    updates["grading_max_tokens"] = st.number_input(t('评分输出 Token 上限'), min_value=1,
                        value=int(values["grading_max_tokens"]), step=1000, key="setup_grading_max_tokens")
                    updates["grading_reasoning_effort"] = st.selectbox(t('评分思考强度'), efforts,
                        index=efforts.index(values["grading_reasoning_effort"]),
                        format_func=lambda effort: effort_labels[effort], key="setup_grading_effort")
                updates["local_skip_pages"] = st.text_input(t('每个附件排除的页码（逗号分隔，可留空）'),
                    value=values["local_skip_pages"], key="setup_skip_pages")
            st.caption(t('API Key 仅保留在当前会话；也可从 .env 读取。'))

            _step_navigation(2)

        with setup_tabs[3]:
            _section("04", t('教师评分提示词'))
            st.info(t('填写要发送给评分模型的判分要求和评语风格；没有额外要求时可保留默认内容。参考答案、学生答案与逐题分值会自动提供。'))
            prompt_actions, language = st.columns([3, 2], gap="large")
            with prompt_actions:
                if st.button(t('恢复默认提示词'), key="setup_reset_prompt"):
                    st.session_state.setup_grading_prompt = DEFAULT_GRADING_PROMPT
            with language:
                languages = ["中文", "English"]
                language_labels = {value: t(value) for value in languages}
                updates["feedback_language"] = st.selectbox(t('学生评语语言'), languages,
                    index=1 if values["feedback_language"] == "English" else 0, key="setup_feedback_language",
                    format_func=language_labels.__getitem__)
            updates["grading_prompt"] = st.text_area(t('发送给评分模型的提示词'), value=values["grading_prompt"],
                key="setup_grading_prompt", height=220,
                placeholder=t('例如：重点检查论证过程；按评分细则给步骤分；评语直接指出题号和错误点。'))
            st.caption(t('提示词会随本次配置保存；修改后，未审核结果会按新要求重新评分。'))

            _step_navigation(3)

        with setup_tabs[4]:
            _section("05", t('检查设置并开始批改'))
            remember = st.checkbox(t('记住本次设置和提示词（不保存 API Key）'), value=True, key="setup_remember")
            if setup_tabs[4].open:
                st.markdown(t('检查下方摘要，然后点击 **开始 AI 批改**。将直接打开批改进度页面并自动开始，完成后进入成绩审阅页面。'))
                settings = None
                records = []
                try:
                    settings = build_settings(updates)
                    count, files = validate_project(settings)
                    records = result_records(settings.assignment_results_dir)
                    course, models = st.columns(2, gap="large")
                    with course:
                        st.markdown(t('**本次课程与作业**'))
                        st.markdown(t('课程：{v0} {v1}  \n作业：{v2} {v3}  \n提交：{v4} 名学生 · {v5} 个附件', v0=settings.course_id, v1=settings.course_name, v2=settings.assignment_id, v3=settings.assignment_name, v4=count, v5=files))
                    with models:
                        st.markdown(t('**识别与评分配置**'))
                        ocr_label = "MinerU" if settings.ocr_provider == "mineru" else settings.vision_model
                        st.markdown(t('识别：{v0}  \n评分：{v1}  \n评语语言：{v2}', v0=ocr_label, v1=settings.grading_model, v2=t(settings.feedback_language)))
                    st.markdown(t('**实际结果目录**'))
                    st.write(str(settings.assignment_results_dir.resolve()))
                    if records:
                        st.success(t('找到 {v0} 份已保存的学生结果，可直接点击“查看与审核成绩”。', v0=len(records)))
                    else:
                        st.info(t('此目录尚无已保存的结果。点击下方“开始 AI 批改”生成成绩与评语。'))
                    with st.expander(t('核对提交、答案与评分细则路径')):
                        st.write(t('学生提交：'), str(settings.assignment_download_dir.resolve()))
                        st.write(t('参考答案：'), str(settings.answer_file.resolve()))
                        st.write(t('评分细则：'), str(settings.rubric_file.resolve()))
                except (ValueError, OSError, KeyError, TypeError) as exc:
                    settings = None
                    st.error(t('请返回前面的步骤检查配置：{v0}', v0=exc))
                with st.expander(t('批改选项')):
                    include_approved = st.checkbox(t('重新批改已审核学生'), value=False, key='grading_include_approved')
                    reuse_valid_results = st.checkbox(t('复用已有正常评分结果'), value=True,
                        help=t('输入与评分配置一致时复用；失败结果会重试。'), key='grading_reuse_results')
                    ocr_only = st.checkbox(t('仅识别，不评分'), value=False, key='grading_ocr_only')
                st.caption(t('开始批改会调用所选 API；查看与审核成绩只打开已保存结果。'))
                launch, review = st.columns(2, gap="large")
                start = launch.button(t('开始 AI 批改'), type="primary", key="setup_start_grading",
                    disabled=settings is None or has_active_job, use_container_width=True)
                enter = review.button(t('查看与审核成绩'), key="setup_enter",
                    disabled=settings is None or not records, use_container_width=True)
                st.button(t('← 上一步'), key="setup_previous_4", on_click=_select_setup_step, args=(3,))
                if (start or enter) and settings is not None:
                    try:
                        if remember:
                            save_project(updates)
                        st.session_state.setup_grade_draft = updates
                        st.session_state.active_settings = settings
                        st.session_state.workbench_mode = "grading" if start else "grade"
                        if start:
                            st.session_state.grading_run_options = {
                                "ocr_only": ocr_only, "include_approved": include_approved,
                                "reuse_valid_results": reuse_valid_results}
                            st.session_state.grading_run_requested = True
                        st.session_state.project_summary = {"mode": "grade", "count": count, "files": files}
                        st.rerun()
                    except OSError as exc:
                        st.error(t('配置保存失败：{v0}', v0=exc))
        st.session_state.setup_grade_draft = updates
        st.stop()


def export_panel(settings: Settings, records: list[dict] | None = None) -> None:
    with st.expander(t('成绩总表、Blackboard 导出与邮件反馈')):
        if records is None:
            records = result_records(settings.assignment_results_dir)
        if not records:
            st.info(t('批改完成后，所有学生的成绩将在这里汇总。'))
            return
        emails = {}
        roster_path = path_input(t('学生花名册（可选）'), "", "roster_path", suffixes=(".csv", ".tsv", ".xls", ".xlsx"))
        if roster_path:
            try:
                headers, rows = read_roster(Path(roster_path).expanduser())
                id_col = st.selectbox(t('花名册学号列'), headers, key='export_roster_id_column')
                email_col = st.selectbox(t('花名册邮箱列'), headers, index=min(1, len(headers) - 1), key='export_roster_email_column')
                if id_col == email_col:
                    raise ValueError(t('学号列和邮箱列必须不同'))
                emails = roster_index(rows, id_col, email_col)
            except Exception as exc:
                st.error(t('花名册读取失败：{v0}', v0=exc))
        table = grade_rows(records, emails)
        statuses = {"Approved": t("已审核"), "Pending review": t("待审核"), "Error": t("错误")}
        display_table = [row | {"Status": statuses.get(row["Status"], row["Status"])} for row in table]
        st.dataframe(display_table, use_container_width=True,
                     column_config={column: t(column) for column in (table[0] if table else {})})
        st.download_button(t('下载所有学生成绩与评语 CSV'), csv_bytes(table),
                           file_name=f"{settings.course_id}_{settings.assignment_tag}_grades.csv", mime="text/csv", key='export_all_grades')
        st.caption(t('总表包含待审核与失败状态；失败评分留空。Blackboard 导出与邮件仅使用已审核成绩。'))
        template = st.file_uploader(t('上传从 Blackboard 下载的成绩册模板（CSV / TSV）'), type=["csv", "tsv", "txt"], key='export_bb_template')
        if template:
            try:
                columns, _, _ = read_table(template.getvalue())
                id_col = st.selectbox(t('Blackboard 学号列（与提交文件中的学号对应）'), columns, key='export_bb_id_column')
                grade_col = st.selectbox(t('Blackboard 本次作业成绩列'), columns, index=min(1, len(columns) - 1), key='export_bb_grade_column')
                output, matched, missing = fill_bb_template(template.getvalue(), records, id_col, grade_col)
                st.caption(t('匹配到 {v0} 名已审核学生；保留其他列和未匹配学生的原成绩。', v0=matched))
                if missing:
                    st.warning(t('模板中未找到的学号：') + ", ".join(missing))
                st.download_button(t('下载 Blackboard 导入文件'), output,
                                   file_name=f"{settings.course_id}_{settings.assignment_tag}_bb.csv", mime="text/csv",
                                   disabled=matched == 0, key='export_bb_download')
            except (ValueError, KeyError, TypeError) as exc:
                st.error(t('模板处理失败：{v0}', v0=exc))
        st.markdown(t('**发送已审核评语**'))
        st.caption(t('按学号匹配邮箱；每封邮件只发给对应学生。相同内容已发送时自动跳过。'))
        host = st.text_input(t('SMTP 主机'), value=os.getenv("SMTP_HOST", ""), key='mail_host')
        security = st.selectbox(t('SMTP 加密'), ["starttls", "ssl"], key='mail_security')
        port = st.number_input(t('SMTP 端口'), min_value=1, max_value=65535, value=int(os.getenv("SMTP_PORT", "587" if security == "starttls" else "465")), key='mail_port')
        sender = st.text_input(t('发件人邮箱'), value=os.getenv("SMTP_SENDER", ""), key='mail_sender')
        username = st.text_input(t('SMTP 用户名'), value=os.getenv("SMTP_USERNAME", ""), key='mail_username')
        password = st.text_input(t('SMTP 密码或应用密码'), value=os.getenv("SMTP_PASSWORD", ""), type="password", key='mail_password')
        messages = []
        if sender and emails:
            try:
                messages = prepare_messages(records, emails, sender)
                st.write(t('已审核邮件：{v0} 封', v0=len(messages)))
                if messages:
                    selected = st.selectbox(t('预览邮件收件人'), range(len(messages)), format_func=lambda i: messages[i]["to"], key='mail_preview_recipient')
                    st.text(messages[selected]["subject"] + "\n\n" + messages[selected]["body"])
            except ValueError as exc:
                st.error(t(str(exc)))
        if st.button(t('发送以上已审核学生的评语邮件'), disabled=not messages or not host, key='mail_send_approved'):
            try:
                stats = send_messages(messages, MailSettings(host, int(port), sender, username, password, security),
                                      settings.assignment_results_dir / "mail" / "delivery_log.json")
                st.success(t('发送 {v0} 封；已发送跳过 {v1} 封；失败 {v2} 封', v0=stats['sent'], v1=stats['skipped'], v2=stats['failed']))
            except Exception:
                st.error(t('邮件发送未完成，请检查 SMTP 地址、加密、账号及网络；已记录成功邮件，可重试。'))
