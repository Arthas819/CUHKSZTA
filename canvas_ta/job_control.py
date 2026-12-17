"""Cooperative controls at request boundaries, independent of Streamlit."""
from contextlib import contextmanager
from contextvars import ContextVar
from threading import Condition


class JobStopped(BaseException):
    """Control flow that OCR and grading error handlers must not swallow."""


class RunControl:
    def __init__(self):
        self._condition = Condition()
        self._pause = False
        self._stop = False
        self._paused = False

    def pause(self):
        with self._condition:
            self._pause = True

    def resume(self):
        with self._condition:
            self._pause = False
            self._condition.notify_all()

    def stop(self):
        with self._condition:
            self._stop = True
            self._condition.notify_all()

    def state(self):
        with self._condition:
            if self._stop:
                return "stopping"
            if self._paused:
                return "paused"
            return "pausing" if self._pause else "running"

    def checkpoint(self):
        with self._condition:
            while self._pause and not self._stop:
                self._paused = True
                self._condition.wait()
            self._paused = False
            if self._stop:
                raise JobStopped()


_CONTROL = ContextVar("grading_control", default=None)


def checkpoint():
    control = _CONTROL.get()
    if control is not None:
        control.checkpoint()


@contextmanager
def control_context(control):
    token = _CONTROL.set(control)
    try:
        yield
    finally:
        _CONTROL.reset(token)
