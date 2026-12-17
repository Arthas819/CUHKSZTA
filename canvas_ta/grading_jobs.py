"""Background runs: no worker thread reads or writes Streamlit session state."""
from pathlib import Path
from threading import Lock, Thread
from uuid import uuid4

from .i18n import language_context, t
from .job_control import JobStopped, RunControl, control_context


class GradingJob:
    def __init__(self, settings, options, language, runner):
        self.id = uuid4().hex
        self.settings = settings
        self.options = dict(options)
        self.language = language
        self.runner = runner
        self.control = RunControl()
        self._lock = Lock()
        self._terminal = None
        self._event = {}
        self._saved = set()
        self._error = ""
        self.thread = Thread(target=self._run, name=f"grading-{self.id[:8]}", daemon=True)

    def _redact(self, message):
        for secret in (self.settings.llm_api_key, self.settings.mineru_api_key, self.settings.vision_api_key):
            if secret:
                message = message.replace(secret, "[REDACTED]")
        return message

    def progress(self, event):
        with self._lock:
            self._event = dict(event, message=self._redact(str(event.get("message", ""))))
            if event.get("result_path"):
                self._saved.add(str(Path(event["result_path"]).resolve()))

    def snapshot(self):
        with self._lock:
            return {"state": self._terminal or self.control.state(), "event": dict(self._event),
                    "saved_paths": set(self._saved), "error": self._error}

    def wait(self, timeout=2):
        self.thread.join(timeout)

    def _run(self):
        state = "completed"
        with language_context(self.language), control_context(self.control):
            try:
                checkpoint = self.control.checkpoint
                checkpoint()
                s = self.settings
                if s.ocr_provider == "mineru" and not s.mineru_api_key:
                    raise ValueError(t('请在设置页填写 MinerU API Key'))
                if s.ocr_provider == "vision" and not (s.vision_api_key or s.llm_api_key):
                    raise ValueError(t('请在设置页填写多模态 OCR API Key'))
                if not self.options["ocr_only"] and not s.llm_api_key:
                    raise ValueError(t('请在设置页填写评分 API Key'))
                paths = self.runner(settings=s, ocr_only=self.options["ocr_only"],
                    skip_approved=not self.options["include_approved"],
                    reuse_valid_results=self.options["reuse_valid_results"], progress_callback=self.progress)
                with self._lock:
                    if not self.options["ocr_only"]:
                        self._saved.update(str(Path(p).resolve()) for p in paths)
                if self.control.state() == "stopping":
                    state = "stopped"
            except JobStopped:
                state = "stopped"
            except Exception as exc:
                state = "failed"
                with self._lock:
                    self._error = self._redact(str(exc))
            finally:
                with self._lock:
                    self._terminal = state


_JOBS = {}
_REGISTRY_LOCK = Lock()
ACTIVE = {"running", "pausing", "paused", "stopping"}


def get_job(job_id):
    with _REGISTRY_LOCK:
        return _JOBS.get(job_id)


def active_job_for(directory):
    with _REGISTRY_LOCK:
        return next((job for job in _JOBS.values()
                     if job.settings.assignment_results_dir.resolve() == directory.resolve()
                     and job.snapshot()["state"] in ACTIVE), None)


def start_job(settings, options, language, runner):
    with _REGISTRY_LOCK:
        directory = settings.assignment_results_dir.resolve()
        for job in _JOBS.values():
            if job.settings.assignment_results_dir.resolve() == directory and job.snapshot()["state"] in ACTIVE:
                return job
        job = GradingJob(settings, options, language, runner)
        _JOBS[job.id] = job
        job.thread.start()
        return job
