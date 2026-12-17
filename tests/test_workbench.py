"""Behavioral checks with synthetic students, fake APIs, and fake SMTP only."""
from dataclasses import replace
import json
from pathlib import Path
import smtplib

import fitz
import pytest

from canvas_ta.config import Settings
from canvas_ta.feedback_mail import MailSettings, prepare_messages, send_messages
from canvas_ta.gradebook import (csv_bytes, fill_bb_template, grade_rows, read_roster,
                                read_table, roster_index)
from canvas_ta.local_pipeline import grading_text, run_local_pipeline
from canvas_ta.local_setup import build_settings, save_project, validate_project
from canvas_ta.vision_ocr import VisionOCRClient


def record(sid="200000001", approved=True, score=85):
    return {"student_name": "Test Student", "user_id": sid, "approved": approved,
            "course_id": "TEST101", "assignment_id": "A1", "grading": {
                "total_score": score, "overall_comment": "Q2: check the sign.",
                "items": [{"question_no": "1", "score": score, "max_score": 100}]}}


def project(tmp_path, provider="vision"):
    submissions = tmp_path / "submissions"
    submissions.mkdir()
    source = submissions / "Test Student_200000001_A1.pdf"
    with fitz.open() as pdf:
        pdf.new_page()
        pdf.new_page()
        pdf.save(source)
    answer = tmp_path / "answer.md"
    answer.write_text("## 1.\nreference", encoding="utf-8")
    rubric = tmp_path / "rubric.json"
    rubric.write_text(json.dumps({"items": [{"question_no": "1", "max_score": 100}]}))
    return build_settings({"course_id": "TEST101", "assignment_id": "A1", "submissions_dir": str(submissions),
        "answer_path": str(answer), "rubric_file": str(rubric), "results_dir": str(tmp_path / "results"),
        "ocr_provider": provider, "llm_api_key": "fake", "vision_api_key": "fake-vision"}), source


def test_project_separates_courses_and_rejects_path_escape(tmp_path):
    settings, _ = project(tmp_path)
    assert validate_project(settings) == (1, 1)
    assert settings.assignment_results_dir == tmp_path / "results/course_TEST101/assignment_A1"
    other = replace(settings, course_id="TEST102")
    assert settings.assignment_results_dir != other.assignment_results_dir
    with pytest.raises(ValueError):
        replace(settings, assignment_id="../../escape").assignment_results_dir
    missing = replace(settings, answer_path=str(tmp_path / "missing.md"))
    with pytest.raises(ValueError, match="参考答案"):
        validate_project(missing)


def test_saved_project_excludes_secrets(tmp_path, monkeypatch):
    import canvas_ta.local_setup as setup
    monkeypatch.setattr(setup, "CONFIG_PATH", tmp_path / "settings.json")
    save_project({"course_id": "TEST101", "llm_api_key": "secret", "vision_api_key": "other-secret",
                  "mineru_api_key": "secret", "password": "smtp-secret", "grading_prompt": "Use partial credit.\nKeep comments short."})
    saved = json.loads(setup.CONFIG_PATH.read_text())
    assert saved == {"course_id": "TEST101", "grading_prompt": "Use partial credit.\nKeep comments short."}


def test_export_keeps_failed_scores_blank_and_flags_pending():
    failed = record("200000002") | {"error": "OCR failed", "approved": False}
    rows = grade_rows([record(), record("200000003", approved=False), failed])
    assert [row["Grade"] for row in rows] == [85, 85, ""]
    assert [row["Status"] for row in rows] == ["Approved", "Pending review", "Error"]
    headers, parsed, _ = read_table(csv_bytes(rows))
    assert "Feedback" in headers and parsed[0]["Student ID"] == "200000001"


def test_bb_preserves_template_and_only_updates_approved():
    template = b'Username\tStudent ID\tHomework [123]\tOther\r\nu1\t200000001\t0\tkeep\r\nu2\t200000002\t75\tstay\r\n'
    records = [record(), record("200000002", approved=False), record("200000003")]
    raw, matched, missing = fill_bb_template(template, records, "Student ID", "Homework [123]")
    headers, rows, delim = read_table(raw)
    assert headers == ["Username", "Student ID", "Homework [123]", "Other"]
    assert matched == 1 and missing == ["200000003"] and delim == "\t"
    assert rows[0]["Homework [123]"] == "85" and rows[0]["Other"] == "keep"
    assert rows[1]["Homework [123]"] == "75"
    with pytest.raises(ValueError, match="重复"):
        fill_bb_template(template, [record(), record()], "Student ID", "Homework [123]")


def test_roster_requires_unique_ids_and_keeps_leading_zeroes(tmp_path):
    path = tmp_path / "roster.csv"
    path.write_text("学号,邮箱\n0000123,test@example.edu\n", encoding="utf-8-sig")
    headers, rows = read_roster(path)
    assert roster_index(rows, *headers) == {"0000123": "test@example.edu"}
    with pytest.raises(ValueError, match="重复"):
        roster_index(rows + rows, *headers)


def test_xlsx_numeric_ids_and_chinese_headers(tmp_path):
    from openpyxl import Workbook
    book = Workbook()
    sheet = book.active
    sheet.append(["学号", "邮箱"])
    sheet.append([200000001, "test@example.edu"])
    path = tmp_path / "roster.xlsx"
    book.save(path)
    headers, rows = read_roster(path)
    assert roster_index(rows, *headers) == {"200000001": "test@example.edu"}


def test_csv_protects_generated_feedback_formulas():
    raw = csv_bytes([{"Name": "=HYPERLINK(\"bad\")", "Grade": 85}])
    _, rows, _ = read_table(raw)
    assert rows[0]["Name"].startswith("'=") and rows[0]["Grade"] == "85"


def test_mail_rejects_missing_email_and_excludes_unreviewed():
    with pytest.raises(ValueError, match="邮箱"):
        prepare_messages([record()], {}, "teacher@example.edu")
    messages = prepare_messages([record(), record("200000002", approved=False)],
                                {"200000001": "student@example.edu"}, "teacher@example.edu")
    assert len(messages) == 1
    assert "85" in messages[0]["body"] and "Q2" in messages[0]["body"]
    assert "200000002" not in messages[0]["body"]


def test_mail_ledger_skips_success_retries_failures(tmp_path, monkeypatch):
    sent = []
    fail = {"second@example.edu"}
    class FakeSMTP:
        def __init__(self, host, port, **kwargs):
            assert host == "smtp.example.edu" and port == 587
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def starttls(self, context):
            pass
        def login(self, username, password):
            assert username == "teacher"
        def send_message(self, message):
            address = message["To"]
            if address in fail:
                raise smtplib.SMTPRecipientsRefused({address: (550, b"no")})
            sent.append(address)
            return {}
    monkeypatch.setattr("canvas_ta.feedback_mail.smtplib.SMTP", FakeSMTP)
    records = [record(), record("200000002")]
    emails = {"200000001": "first@example.edu", "200000002": "second@example.edu"}
    messages = prepare_messages(records, emails, "teacher@example.edu")
    config = MailSettings("smtp.example.edu", 587, "teacher@example.edu", "teacher", "password")
    ledger = tmp_path / "mail/ledger.json"
    assert send_messages(messages, config, ledger) == {"sent": 1, "skipped": 0, "failed": 1}
    fail.clear()
    assert send_messages(messages, config, ledger) == {"sent": 1, "skipped": 1, "failed": 0}
    assert sent == ["first@example.edu", "second@example.edu"]
    assert "password" not in ledger.read_text()
    records[0]["grading"]["overall_comment"] = "Updated feedback"
    assert prepare_messages(records, emails, config.sender)[0]["key"] != messages[0]["key"]


def test_vision_processes_every_page_and_resumes_successful_pages(tmp_path, monkeypatch):
    settings, source = project(tmp_path)
    calls = []
    fail_once = [True]
    client = VisionOCRClient(settings)
    def extract(content):
        calls.append(content)
        if len(calls) == 2 and fail_once[0]:
            fail_once[0] = False
            raise RuntimeError("temporary timeout")
        return {"raw_text": "recognized student answer"}
    monkeypatch.setattr(client.extractor, "_extract_vision_from_content", extract)
    workspace = tmp_path / "ocr"
    assert client.extract_files([source], workspace, progress=lambda _: None) == {}
    outputs = client.extract_files([source], workspace, progress=lambda _: None)
    assert len(calls) == 3  # Only the failed page is retried.
    meta = outputs[source.name]
    assert "原PDF第2页" in grading_text(meta, set())
    assert "原PDF第1页" not in grading_text(meta, {1})
    client.extract_files([source], workspace, progress=lambda _: None)
    assert len(calls) == 3
    assert client.settings.llm_api_key == "fake-vision"


@pytest.mark.parametrize("provider", ["mineru", "vision"])
def test_end_to_end_local_pipeline_without_platform_or_cloud(tmp_path, monkeypatch, provider):
    settings, source = project(tmp_path, provider)
    from shutil import copyfile
    copyfile(source, source.parent / "Other Student_200000002_A1.pdf")
    calls = []
    class OCR:
        options = {"provider": provider}
        def __init__(self, settings):
            pass
        def extract_files(self, files, workspace, **kwargs):
            assert files == [source]
            workspace.mkdir(parents=True, exist_ok=True)
            md = workspace / "full.md"
            md.write_text("student work")
            return {source.name: {"markdown_path": str(md), "content_lists": []}}
    class Grader:
        last_response = None
        def __init__(self, *args):
            pass
        def grade_answer(self, *args, **kwargs):
            calls.append(args)
            return record()["grading"]
    monkeypatch.setattr("canvas_ta.local_pipeline.MinerUClient", OCR)
    monkeypatch.setattr("canvas_ta.local_pipeline.VisionOCRClient", OCR)
    monkeypatch.setattr("canvas_ta.local_pipeline.Grader", Grader)
    paths = run_local_pipeline(settings=settings, student_selector="200000001", progress_callback=lambda _: None)
    assert len(paths) == 1
    data = json.loads(paths[0].read_text())
    assert data["course_id"] == "TEST101" and data["extract_route"] == provider
    assert data["grading"]["total_score"] == 85 and not data["approved"]
    run_local_pipeline(settings=settings, student_selector="200000001", progress_callback=lambda _: None)
    assert len(calls) == 1  # Reuse unchanged input, independent of OCR provider.
    run_local_pipeline(settings=replace(settings, feedback_language="中文" if settings.feedback_language == "English" else "English"), student_selector="200000001", progress_callback=lambda _: None)
    assert len(calls) == 2
    run_local_pipeline(settings=replace(settings, grading_prompt="Require rigorous justification."), student_selector="200000001", progress_callback=lambda _: None)
    assert len(calls) == 3
    assert "canvas_ta.canvas_service" not in __import__("sys").modules


def test_stop_after_model_response_saves_result_and_retry_reuses_it(tmp_path, monkeypatch):
    from shutil import copyfile
    from canvas_ta.job_control import JobStopped, RunControl, control_context

    settings, source = project(tmp_path)
    copyfile(source, source.parent / "Second Student_200000002_A1.pdf")
    control = RunControl()
    calls = []
    published = []

    class OCR:
        options = {"provider": "vision"}

        def __init__(self, settings):
            pass

        def extract_files(self, files, workspace, **kwargs):
            workspace.mkdir(parents=True, exist_ok=True)
            md = workspace / "full.md"
            md.write_text("student work")
            return {p.name: {"markdown_path": str(md), "content_lists": []} for p in files}

    class Grader:
        last_response = None

        def __init__(self, *args):
            pass

        def grade_answer(self, *args, **kwargs):
            calls.append("grade")
            if len(calls) == 1:
                control.stop()  # A user clicks Stop while the response is in flight.
            return record()["grading"]

    def progress(event):
        if event.get("result_path"):
            path = Path(event["result_path"])
            assert json.loads(path.read_text())["grading"]["total_score"] == 85
            published.append(path)

    monkeypatch.setattr("canvas_ta.local_pipeline.VisionOCRClient", OCR)
    monkeypatch.setattr("canvas_ta.local_pipeline.Grader", Grader)
    with control_context(control), pytest.raises(JobStopped):
        run_local_pipeline(settings=settings, progress_callback=progress)
    assert len(calls) == 1 and len(published) == 1
    paths = run_local_pipeline(settings=settings, progress_callback=progress)
    assert len(paths) == 2 and len(calls) == 2  # The first result is reused.


def test_ui_setup_review_save_and_switch(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    import canvas_ta.local_setup as setup
    settings, source = project(tmp_path)
    monkeypatch.setattr(setup, "CONFIG_PATH", tmp_path / "preferences.json")
    result_dir = settings.assignment_results_dir
    result_dir.mkdir(parents=True)
    data = record(approved=False) | {"submission_source": "local_vision", "extract_route": "vision",
                                    "student_source_files": [str(source)]}
    result = result_dir / "Test Student.json"
    result.write_text(json.dumps(data))
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "canvas_ta/review_ui.py", default_timeout=20).run()
    assert not app.exception
    assert not app.tabs
    app.button(key="setup_choose_grade").click().run()
    assert not app.exception
    assert len(app.tabs) == 5
    assert not any(b.key in {"setup_enter", "setup_start_grading"} for b in app.button)
    for index in range(3):
        app.button(key=f"setup_next_{index}").click().run()
        assert not app.exception
        assert not any(b.key in {"setup_enter", "setup_start_grading"} for b in app.button)
    assert app.session_state.setup_navigation == "04 评分提示词"
    app.selectbox(key="setup_provider").select("mineru").run()
    assert not any(t.label.startswith("OCR API") for t in app.text_input)
    app.text_input(key="setup_mineru_api_key").set_value("test-mineru-key").run()
    app.selectbox(key="setup_provider").select("vision").run()
    assert not app.exception
    assert not any(t.label.startswith("MinerU") for t in app.text_input)
    app.text_input(key="setup_vision_model").set_value("test-vision-model").run()
    app.selectbox(key="setup_provider").select("mineru").run()
    assert app.text_input(key="setup_mineru_api_key").value == "test-mineru-key"
    app.selectbox(key="setup_provider").select("vision").run()
    assert app.text_input(key="setup_vision_model").value == "test-vision-model"
    app.text_area(key="setup_grading_prompt").set_value("Give partial credit. Explain errors briefly.").run()
    monkeypatch.setattr("canvas_ta.workbench_ui.pick_path", lambda **kwargs: str(settings.assignment_download_dir))
    app.button(key="setup_submissions_choose").click().run()
    assert not app.exception
    assert app.text_input(key="setup_submissions").value == str(settings.assignment_download_dir)

    app.text_input(key="setup_course_name").set_value("Test Course")
    app.text_input(key="setup_assignment_name").set_value("First Homework")
    app.text_input(key="setup_course").set_value("TEST101")
    app.text_input(key="setup_assignment").set_value("A1")
    app.text_input(key="setup_submissions").set_value(str(settings.assignment_download_dir))
    app.text_input(key="setup_answer").set_value(str(settings.answer_file))
    app.text_input(key="setup_rubric").set_value(str(settings.rubric_file))
    app.text_input(key="setup_results").set_value(str(settings.results_dir))
    app.button(key="setup_next_3").click().run()
    assert not app.exception
    assert app.session_state.setup_navigation == "05 开始批改"
    assert not app.button(key="setup_enter").disabled
    assert any("找到 1 份已保存" in message.value for message in app.success)
    app.checkbox(key="setup_remember").uncheck()
    app.button(key="setup_enter").click().run()
    assert not app.exception
    assert app.session_state.active_settings.course_id == "TEST101"
    assert app.session_state.active_settings.course_name == "Test Course"
    assert app.session_state.active_settings.assignment_name == "First Homework"
    assert app.session_state.active_settings.grading_prompt == "Give partial credit. Explain errors briefly."
    assert not setup.CONFIG_PATH.exists()
    next(n for n in app.number_input if n.label == "总分（可手动修改）").set_value(88)
    next(t for t in app.text_area if t.label == "总评（可编辑）").set_value("Q2: corrected sign.")
    app.button(key="review_save_approve").click().run()
    assert not app.exception
    saved = json.loads(result.read_text())
    assert saved["approved"] and saved["grading"]["total_score"] == 88
    assert saved["grading"]["overall_comment"] == "Q2: corrected sign."
    assert not saved["needs_manual_review"]
    # Export is rendered before the grading editor and must refresh after a save.
    frame = app.dataframe[0].value
    assert frame.iloc[0]["Grade"] == 88 and frame.iloc[0]["Status"] == "已审核"
    app.button(key="workbench_change_project").click().run()
    assert not app.tabs
    app.button(key="setup_choose_grade").click().run()
    assert not app.exception
    assert not any(b.key in {"setup_enter", "setup_start_grading"} for b in app.button)
    assert app.text_input(key="setup_course").value == "TEST101"
    assert app.text_area(key="setup_grading_prompt").value == "Give partial credit. Explain errors briefly."
    for index in range(3):
        app.button(key=f"setup_next_{index}").click().run()
    app.button(key="setup_reset_prompt").click().run()
    from canvas_ta.config import DEFAULT_GRADING_PROMPT
    assert app.text_area(key="setup_grading_prompt").value == DEFAULT_GRADING_PROMPT
    assert app.text_input(key="setup_submissions").value == str(settings.assignment_download_dir)


@pytest.mark.parametrize("language", ["zh", "en"])
def test_start_grading_from_startup_once_and_review_without_api(tmp_path, monkeypatch, language):
    from dataclasses import asdict
    from streamlit.testing.v1 import AppTest
    import canvas_ta.local_setup as setup

    settings, source = project(tmp_path)
    monkeypatch.setattr(setup, "CONFIG_PATH", tmp_path / "preferences.json")
    setup.save_project(asdict(settings))
    calls = []
    fail = [True]

    def pipeline(**kwargs):
        from threading import current_thread
        assert current_thread().name.startswith("grading-")
        calls.append(kwargs)
        if fail[0]:
            raise RuntimeError("temporary failure: " + settings.llm_api_key)
        kwargs["progress_callback"]({"message": "Grading student", "current": 1, "total": 1})
        folder = kwargs["settings"].assignment_results_dir
        folder.mkdir(parents=True, exist_ok=True)
        result = folder / "Test Student.json"
        result.write_text(json.dumps(record(approved=False) | {
            "submission_source": "local_vision", "student_source_files": [str(source)]}))
        return [result]

    def no_api(*args, **kwargs):
        raise AssertionError("The UI test must never call a real service")

    monkeypatch.setattr("canvas_ta.workbench_ui.run_local_pipeline", pipeline)
    monkeypatch.setattr("canvas_ta.llm_client.requests.post", no_api)
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "canvas_ta/review_ui.py", default_timeout=20).run()
    if language == "en":
        app.button(key="ui_lang_en").click().run()
    app.button(key="setup_choose_grade").click().run()
    assert not any(b.key == "setup_start_grading" for b in app.button)
    app.text_input(key="setup_llm_api_key").set_value(settings.llm_api_key)
    app.text_input(key="setup_vision_api_key").set_value(settings.vision_api_key)
    for index in range(4):
        app.button(key=f"setup_next_{index}").click().run()
    assert not app.exception and not calls
    assert app.button(key="setup_start_grading").label == ("Start AI grading" if language == "en" else "开始 AI 批改")
    assert app.button(key="setup_enter").disabled  # No saved grades yet.
    app.checkbox(key="grading_reuse_results").uncheck()
    app.checkbox(key="grading_include_approved").check()
    app.button(key="setup_start_grading").click().run()
    from canvas_ta.grading_jobs import get_job
    get_job(app.session_state.grading_job_id).wait()
    app.run()
    assert not app.exception and len(calls) == 1
    assert app.session_state.workbench_mode == "grading"
    assert not app.tabs  # The request runs after leaving the five-step startup page.
    assert any("[REDACTED]" in error.value for error in app.error)
    app.run()
    assert len(calls) == 1  # A rerender of a failed run cannot spend API credits again.
    fail[0] = False
    app.button(key="grading_retry").click().run()
    get_job(app.session_state.grading_job_id).wait()
    app.run()
    assert not app.exception and len(calls) == 2, [error.value for error in app.error]
    assert calls[-1]["reuse_valid_results"] is False
    assert calls[-1]["skip_approved"] is False
    assert app.session_state.active_settings.course_id == "TEST101"
    assert not any(b.key in {"grading_start", "setup_start_grading"} for b in app.button)
    app.run()
    assert len(calls) == 2  # Rendering/reloading the review page never repeats grading.
    app.button(key="workbench_change_project").click().run()
    app.button(key="setup_choose_grade").click().run()
    for index in range(4):
        app.button(key=f"setup_next_{index}").click().run()
    assert not app.button(key="setup_enter").disabled
    app.button(key="setup_enter").click().run()
    assert not app.exception and len(calls) == 2


@pytest.mark.parametrize("language", ["zh", "en"])
def test_complete_review_skips_approved_wraps_and_finishes(tmp_path, monkeypatch, language):
    from streamlit.testing.v1 import AppTest
    import canvas_ta.local_setup as setup

    folder = tmp_path / "saved"
    folder.mkdir()
    for index, name in enumerate(("A", "B", "C"), start=1):
        data = record(str(200000000 + index), approved=name == "B") | {"student_name": name}
        (folder / f"{name}.json").write_text(json.dumps(data))
    monkeypatch.setattr(setup, "CONFIG_PATH", tmp_path / "preferences.json")
    setup.save_project({"results_dir": str(folder)})
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "canvas_ta/review_ui.py", default_timeout=20).run()
    if language == "en":
        app.button(key="ui_lang_en").click().run()
    app.button(key="setup_choose_review").click().run()
    app.button(key="setup_open_review").click().run()
    app.selectbox(key="quick_student_selector").select("C").run()
    score_label = "Total score (editable)" if language == "en" else "总分（可手动修改）"
    next(n for n in app.number_input if n.label == score_label).set_value(91)
    app.button(key="review_save_edits").click().run()
    assert app.selectbox(key="quick_student_selector").value == "C"
    assert not json.loads((folder / "C.json").read_text())["approved"]
    app.button(key="review_save_approve").click().run()
    assert not app.exception
    assert app.selectbox(key="quick_student_selector").value == "A"
    saved = json.loads((folder / "C.json").read_text())
    assert saved["approved"] and saved["grading"]["total_score"] == 91
    assert not json.loads((folder / "A.json").read_text())["approved"]
    assert app.session_state.idx == 0
    app.button(key="review_save_approve").click().run()
    assert not app.exception
    assert all(json.loads(p.read_text())["approved"] for p in folder.glob("*.json"))
    expected = "All submissions have been reviewed" if language == "en" else "全部作业已审核完成"
    assert any(expected in message.value for message in app.success)
    assert app.selectbox(key="quick_student_selector").value == "A"


def test_ocr_progress_stays_finished_and_can_return_to_setup(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    import canvas_ta.local_setup as setup

    settings, _ = project(tmp_path)
    monkeypatch.setattr(setup, "CONFIG_PATH", tmp_path / "preferences.json")
    calls = []

    def pipeline(**kwargs):
        calls.append(kwargs)
        assert kwargs["ocr_only"]
        return []

    monkeypatch.setattr("canvas_ta.workbench_ui.run_local_pipeline", pipeline)
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "canvas_ta/review_ui.py", default_timeout=20).run()
    app.session_state.active_settings = settings
    app.session_state.workbench_mode = "grading"
    app.session_state.grading_run_options = {"ocr_only": True, "include_approved": False, "reuse_valid_results": True}
    app.session_state.grading_run_requested = True
    app.run()
    from canvas_ta.grading_jobs import get_job
    get_job(app.session_state.grading_job_id).wait()
    app.run()
    assert not app.exception and len(calls) == 1
    assert not app.tabs and app.session_state.workbench_mode == "grading"
    assert any("识别" in message.value for message in app.success)
    app.button(key="ui_lang_en").click().run()
    assert len(calls) == 1
    assert app.button(key="grading_back_to_setup").label == "Back to grading setup"
    app.button(key="grading_back_to_setup").click().run()
    assert not app.exception and len(calls) == 1
    assert "active_settings" not in app.session_state
    assert app.session_state.setup_navigation == "05 Start grading"
    assert app.text_input(key="setup_llm_api_key").value == settings.llm_api_key
    assert app.text_input(key="setup_submissions").value == settings.submissions_dir


def test_live_grading_controls_and_partial_review_remain_responsive(tmp_path, monkeypatch):
    from threading import Event
    from streamlit.testing.v1 import AppTest
    from canvas_ta.grading_jobs import get_job
    from canvas_ta.job_control import checkpoint
    from canvas_ta.mineru_client import write_json
    import canvas_ta.local_setup as setup

    settings, _ = project(tmp_path)
    monkeypatch.setattr(setup, "CONFIG_PATH", tmp_path / "preferences.json")
    write_json(settings.assignment_results_dir / "Old result.json", record() | {"student_name": "Old result"})
    waiting = Event()
    release = Event()
    calls = []

    def pipeline(settings, progress_callback, **kwargs):
        paths = []
        for index, name in enumerate(("A", "B", "C")):
            checkpoint()
            calls.append(name)
            if name == "B":
                waiting.set()
                assert release.wait(8)
            path = settings.assignment_results_dir / f"{name}.json"
            write_json(path, record(str(200000000 + index), approved=False) | {"student_name": name})
            paths.append(path)
            progress_callback({"stage": "saved", "message": "Saved", "result_path": str(path), "total": 3})
        return paths

    monkeypatch.setattr("canvas_ta.workbench_ui.run_local_pipeline", pipeline)
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "canvas_ta/review_ui.py", default_timeout=20).run()
    app.session_state.active_settings = settings
    app.session_state.workbench_mode = "grading"
    app.session_state.grading_run_options = {"ocr_only": False, "include_approved": False, "reuse_valid_results": True}
    app.session_state.grading_run_requested = True
    app.run()
    job = get_job(app.session_state.grading_job_id)
    try:
        assert waiting.wait(2)
        app.run()
        assert not app.exception
        assert not app.button(key="grading_review_completed").disabled
        app.button(key="grading_pause").click().run()
        assert job.snapshot()["state"] == "pausing"
        app.button(key="grading_review_completed").click().run()
        assert not app.exception
        assert app.selectbox(key="quick_student_selector").options == ["A  [📝待审核]"]
        app.button(key="review_save_approve").click().run()
        assert not app.exception
        assert any("当前已完成" in message.value for message in app.success)
        assert json.loads((settings.assignment_results_dir / "A.json").read_text())["approved"]
        app.button(key="review_back_to_grading").click().run()
        assert not app.exception and app.session_state.workbench_mode == "grading"
        # Exit remains available even while a model request has not returned.
        app.button(key="grading_back_to_setup").click().run()
        assert not app.exception and "active_settings" not in app.session_state
        assert job.snapshot()["state"] == "stopping"
        assert app.button(key="setup_start_grading").disabled
        assert app.button(key="setup_return_to_grading")
        release.set()
        job.wait(2)
        assert job.snapshot()["state"] == "stopped" and calls == ["A", "B"]
        assert len(job.snapshot()["saved_paths"]) == 2
        assert json.loads((settings.assignment_results_dir / "A.json").read_text())["approved"]
    finally:
        release.set()
        job.control.stop()
        job.wait(2)


@pytest.mark.parametrize("rubric", [{"items": []}, {"items": [{"question_no": "1", "max_score": -5}]},
                                   {"items": [{"question_no": "1", "max_score": 5}], "recorded_grade_cap": True}])
def test_invalid_rubric_rejected_before_cloud_call(tmp_path, monkeypatch, rubric):
    settings, _ = project(tmp_path)
    settings.rubric_file.write_text(json.dumps(rubric))
    def no_cloud(*args):
        raise AssertionError("invalid rubric must fail before any OCR request")
    monkeypatch.setattr("canvas_ta.local_pipeline.VisionOCRClient", no_cloud)
    with pytest.raises(ValueError):
        run_local_pipeline(settings=settings)


def test_custom_teacher_prompt_reaches_grading_model():
    from canvas_ta.grader import Grader
    captured = {}

    class FakeLLM:
        def chat(self, **kwargs):
            captured.update(kwargs)
            return {"choices": [{"message": {"content": json.dumps(record()["grading"])}}]}

        def message_text(self, result):
            return result["choices"][0]["message"]["content"]

    instruction = "Give partial credit for a correct method; point out the exact sign error."
    result = Grader(replace(Settings(), grading_prompt=instruction), FakeLLM()).grade_answer(
        "Student work", "Reference solution", rubric=[{"question_no": "1", "max_score": 100}])
    assert instruction in captured["messages"][0]["content"]
    assert "Student work" in captured["messages"][1]["content"]
    assert "Reference solution" in captured["messages"][1]["content"]
    assert captured["response_format"] == {"type": "json_object"}
    assert result["total_score"] == 85


def test_stage_thinking_and_large_token_limits_reach_api(monkeypatch):
    from types import SimpleNamespace
    from canvas_ta.extractor import AnswerExtractor
    from canvas_ta.grader import Grader
    from canvas_ta.llm_client import LLMClient
    calls = []

    def post(url, **kwargs):
        payload = kwargs["json"]
        calls.append(payload)
        content = {"raw_text": "student transcription"} if isinstance(payload["messages"][-1]["content"], list) else record()["grading"]
        result = {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(content)}}]}
        return SimpleNamespace(status_code=200, raise_for_status=lambda: None, json=lambda: result)

    monkeypatch.setattr("canvas_ta.llm_client.requests.post", post)
    settings = replace(Settings(), llm_api_key="fake-key", llm_thinking="",
                       vision_thinking="abled", grading_thinking="enabled",
                       vision_reasoning_effort="high", grading_reasoning_effort="high",
                       vision_max_tokens=393216, grading_max_tokens=131072)
    llm = LLMClient(settings)
    AnswerExtractor(settings, llm)._extract_vision_from_content([{"type": "text", "text": "transcribe"}])
    Grader(settings, llm).grade_answer("student work", "reference", rubric=[{"question_no": "1", "max_score": 100}])
    assert [call["max_tokens"] for call in calls] == [393216, 131072]
    assert all(call["thinking"] == {"type": "enabled"} for call in calls)
    assert all(call["reasoning_effort"] == "high" for call in calls)
    restored = build_settings({"vision_max_tokens": "393216", "grading_max_tokens": "393216"})
    assert restored.vision_max_tokens == restored.grading_max_tokens == 393216


def test_truncated_vision_response_is_not_accepted():
    from canvas_ta.extractor import AnswerExtractor
    class TruncatedLLM:
        def chat(self, **kwargs):
            return {"choices": [{"finish_reason": "length", "message": {"content": '{"raw_text":"partial"}'}}]}
    with pytest.raises(ValueError, match="VISION_MAX_TOKENS"):
        AnswerExtractor(Settings(), TruncatedLLM())._extract_vision_from_content([])


def test_discover_review_folders_excludes_history_and_artifacts(tmp_path):
    from canvas_ta.local_setup import discover_saved_assignments, load_review_settings
    folder = tmp_path / "copied-homework"
    folder.mkdir()
    (folder / "student.json").write_text(json.dumps(record()))
    (folder / "metadata.json").write_text('{"report": true}')
    (folder / "broken.json").write_text('not valid JSON')
    for relative in ("history/run", "ocr/pages", "model_responses/run"):
        excluded = tmp_path / relative
        excluded.mkdir(parents=True)
        (excluded / "student.json").write_text(json.dumps(record()))
    assert discover_saved_assignments(tmp_path) == [folder]
    settings = load_review_settings(folder, replace(Settings(), llm_api_key="", mineru_api_key=""))
    assert settings.assignment_results_dir == folder
    assert not settings.answer_file.is_file() and not settings.rubric_file.is_file()
    assert settings.course_id == "TEST101" and settings.assignment_id == "A1"
    assert not settings.llm_api_key


def test_review_chooser_opens_and_saves_without_inputs_or_api(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    import canvas_ta.local_setup as setup
    folder = tmp_path / "saved/copy-of-graded-work"
    folder.mkdir(parents=True)
    result = folder / "imported-result.json"
    result.write_text(json.dumps(record(approved=False)))
    (folder / "metadata.json").write_text('{"report": true}')
    monkeypatch.setattr(setup, "CONFIG_PATH", tmp_path / "preferences.json")
    setup.CONFIG_PATH.write_text(json.dumps({"results_dir": str(tmp_path / "saved")}))

    def no_cloud(*args, **kwargs):
        raise AssertionError("Opening saved results must not call an API")

    monkeypatch.setattr("canvas_ta.llm_client.requests.post", no_cloud)
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "canvas_ta/review_ui.py", default_timeout=20).run()
    assert not app.exception and not app.tabs
    app.button(key="setup_choose_review").click().run()
    assert not app.exception
    assert not app.tabs
    assert not any("API" in field.label for field in app.text_input)
    assert app.selectbox(key="setup_review_assignment").value == folder
    app.button(key="setup_open_review").click().run()
    assert not app.exception
    assert app.session_state.workbench_mode == "review"
    assert app.session_state.active_settings.assignment_results_dir == folder
    assert not any(button.key in {"grading_start", "setup_start_grading"} for button in app.button)
    next(field for field in app.number_input if field.label == "总分（可手动修改）").set_value(90)
    app.button(key="review_save_approve").click().run()
    assert not app.exception
    saved = json.loads(result.read_text())
    assert saved["approved"] and saved["grading"]["total_score"] == 90
    assert json.loads((folder / "metadata.json").read_text()) == {"report": True}
    app.button(key="workbench_change_project").click().run()
    assert not app.exception and not app.tabs
    assert app.button(key="setup_choose_grade") and app.button(key="setup_choose_review")


def test_switch_startup_modes_retains_grading_draft(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    import canvas_ta.local_setup as setup
    monkeypatch.setattr(setup, "CONFIG_PATH", tmp_path / "preferences.json")
    setup.CONFIG_PATH.write_text(json.dumps({"results_dir": str(tmp_path)}))
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "canvas_ta/review_ui.py", default_timeout=20).run()
    app.button(key="setup_choose_grade").click().run()
    app.text_input(key="setup_course").set_value("DRAFT101").run()
    app.text_area(key="setup_grading_prompt").set_value("Keep this draft instruction.").run()
    app.button(key="setup_change_mode").click().run()
    app.button(key="setup_choose_review").click().run()
    assert not app.exception
    assert not any(field.label == "评分 API Key" for field in app.text_input)
    app.button(key="setup_change_mode").click().run()
    app.button(key="setup_choose_grade").click().run()
    assert not app.exception
    assert app.text_input(key="setup_course").value == "DRAFT101"
    assert app.text_area(key="setup_grading_prompt").value == "Keep this draft instruction."
