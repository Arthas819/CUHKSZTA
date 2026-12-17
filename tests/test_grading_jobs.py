"""Real worker threads and cooperative controls, with no network services."""
from dataclasses import replace
from pathlib import Path
from threading import Event
import time
import pytest
import requests

from canvas_ta.config import Settings
from canvas_ta.grading_jobs import start_job
from canvas_ta.i18n import t
from canvas_ta.job_control import JobStopped, RunControl, checkpoint, control_context
from canvas_ta.mineru_client import write_json


OPTIONS = {"ocr_only": False, "include_approved": False, "reuse_valid_results": True}


def settings_for(tmp_path):
    return replace(Settings(), results_dir=tmp_path, course_id="TEST", assignment_id="A1",
                   ocr_provider="vision", llm_api_key="test-secret", vision_api_key="test-vision")


def wait_state(job, expected):
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if job.snapshot()["state"] == expected:
            return
        time.sleep(.01)
    raise AssertionError(job.snapshot())


def test_pause_resume_stop_keep_completed_work_and_prevent_duplicate_runs(tmp_path):
    settings = settings_for(tmp_path)
    started = Event()
    release_first = Event()
    second_started = Event()
    release_second = Event()
    calls = []

    def runner(*, settings, progress_callback, **kwargs):
        paths = []
        for i in range(3):
            checkpoint()
            calls.append(i)
            (started if i == 0 else second_started).set()
            assert (release_first if i == 0 else release_second).wait(5)
            path = settings.assignment_results_dir / f"Student{i}.json"
            write_json(path, {"student_name": f"Student{i}", "grading": {"total_score": 80}})
            paths.append(path)
            progress_callback({"stage": "saved", "message": "Saved", "result_path": str(path), "total": 3})
        return paths

    job = start_job(settings, OPTIONS, "en", runner)
    try:
        assert started.wait(2)
        assert start_job(settings, OPTIONS, "en", runner) is job
        job.control.pause()
        assert job.snapshot()["state"] == "pausing"
        release_first.set()
        wait_state(job, "paused")
        assert calls == [0] and len(job.snapshot()["saved_paths"]) == 1
        assert all(Path(p).is_file() for p in job.snapshot()["saved_paths"])
        job.control.resume()
        assert second_started.wait(2)
        job.control.stop()
        release_second.set()
        job.wait(2)
        assert job.snapshot()["state"] == "stopped"
        assert calls == [0, 1] and len(job.snapshot()["saved_paths"]) == 2
    finally:
        release_first.set()
        release_second.set()
        job.control.stop()
        job.wait(2)


def test_stopping_a_paused_job_wakes_it_without_starting_more_work(tmp_path):
    entered = Event()
    release = Event()
    calls = []

    def runner(**kwargs):
        entered.set()
        assert release.wait(5)
        checkpoint()
        calls.append("unexpected request")
        return []

    job = start_job(settings_for(tmp_path), OPTIONS, "zh", runner)
    try:
        assert entered.wait(2)
        job.control.pause()
        release.set()
        wait_state(job, "paused")
        job.control.stop()
        job.wait(2)
        assert job.snapshot()["state"] == "stopped" and not calls
    finally:
        release.set()
        job.control.stop()
        job.wait(2)


def test_background_locale_and_errors_are_isolated_and_redacted(tmp_path):
    observed = []

    def runner(progress_callback, **kwargs):
        observed.append(t("课程号"))
        progress_callback({"message": "progress test-secret"})
        raise ValueError("failed test-secret")

    job = start_job(settings_for(tmp_path), OPTIONS, "en", runner)
    job.wait(2)
    snapshot = job.snapshot()
    assert snapshot["state"] == "failed"
    assert observed == ["Course ID"]
    assert snapshot["error"] == "failed [REDACTED]"
    assert snapshot["event"]["message"] == "progress [REDACTED]"


def test_stop_prevents_network_retry_after_current_request(tmp_path, monkeypatch):
    from canvas_ta.llm_client import LLMClient

    control = RunControl()
    calls = []

    def post(*args, **kwargs):
        calls.append("request")
        control.stop()
        raise requests.Timeout()

    monkeypatch.setattr("canvas_ta.llm_client.requests.post", post)
    settings = replace(settings_for(tmp_path), llm_max_retries=2, llm_retry_backoff_seconds=0)
    with control_context(control), pytest.raises(JobStopped):
        LLMClient(settings).chat(model="test", messages=[])
    assert calls == ["request"]
