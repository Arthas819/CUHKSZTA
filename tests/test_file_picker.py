"""Native picker contracts; never open an interactive dialog in tests."""
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from canvas_ta import file_picker


def desktop(monkeypatch, *, zenity=True):
    monkeypatch.setattr(file_picker.sys, "platform", "linux")
    monkeypatch.setenv("DISPLAY", ":test")
    monkeypatch.setattr(file_picker.shutil, "which", lambda name: "/usr/bin/zenity" if zenity else None)


def test_native_directory_picker_preserves_unicode_and_spaces(tmp_path, monkeypatch):
    desktop(monkeypatch)
    chosen = tmp_path / "课程 作业"
    chosen.mkdir()
    captured = {}

    def run(command, **kwargs):
        captured.update(command=command, options=kwargs)
        return SimpleNamespace(returncode=0, stdout=str(chosen) + "\n")

    monkeypatch.setattr(file_picker.subprocess, "run", run)
    assert file_picker.pick_path(title="学生提交文件夹", initial=tmp_path / "missing/deeper", directory=True) == str(chosen)
    assert "--directory" in captured["command"]
    assert f"--filename={tmp_path}{os.sep}" in captured["command"]
    assert captured["options"]["encoding"] == "utf-8"
    assert "shell" not in captured["options"]


def test_native_file_picker_filters_and_accepts_uppercase_suffix(tmp_path, monkeypatch):
    desktop(monkeypatch)
    chosen = tmp_path / "参考答案.MD"
    chosen.write_text("reference")
    captured = []

    def run(command, **kwargs):
        captured.extend(command)
        return SimpleNamespace(returncode=0, stdout=str(chosen) + "\n")

    monkeypatch.setattr(file_picker.subprocess, "run", run)
    assert file_picker.pick_path(title="答案", initial=chosen, directory=False, suffixes=(".md", ".txt")) == str(chosen)
    assert "--directory" not in captured
    assert any("*.md *.MD *.txt *.TXT" in argument for argument in captured)


def test_native_picker_cancel_does_not_return_a_replacement(tmp_path, monkeypatch):
    desktop(monkeypatch)
    monkeypatch.setattr(file_picker.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout=""))
    assert file_picker.pick_path(title="选择", initial=tmp_path, directory=True) is None


def test_tk_fallback_runs_in_its_own_process(tmp_path, monkeypatch):
    desktop(monkeypatch, zenity=False)
    chosen = tmp_path / "答案.json"
    chosen.write_text("{}")
    captured = []

    def run(command, **kwargs):
        captured.extend(command)
        return SimpleNamespace(returncode=0, stdout=json.dumps(str(chosen)))

    monkeypatch.setattr(file_picker.subprocess, "run", run)
    assert file_picker.pick_path(title="评分细则", initial=tmp_path, directory=False, suffixes=(".json",)) == str(chosen)
    assert captured[:2] == [file_picker.sys.executable, "-c"]
    options = json.loads(captured[-1])
    assert options["title"] == "评分细则" and options["directory"] is False
    assert options["initialdir"] == str(tmp_path)


def test_wrong_file_type_is_rejected(tmp_path, monkeypatch):
    desktop(monkeypatch)
    chosen = tmp_path / "wrong.txt"
    chosen.write_text("text")
    monkeypatch.setattr(file_picker.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=str(chosen) + "\n"))
    with pytest.raises(file_picker.PickerUnavailable, match="支持的文件格式"):
        file_picker.pick_path(title="评分细则", initial=tmp_path, directory=False, suffixes=(".json",))


def test_headless_environment_uses_clear_manual_path_fallback(tmp_path, monkeypatch):
    desktop(monkeypatch)
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)

    def no_dialog(*args, **kwargs):
        raise AssertionError("No desktop process should be launched without a display")

    monkeypatch.setattr(file_picker.subprocess, "run", no_dialog)
    with pytest.raises(file_picker.PickerUnavailable, match="粘贴完整路径"):
        file_picker.pick_path(title="选择文件夹", initial=tmp_path, directory=True)


def test_dialog_failure_is_reported(tmp_path, monkeypatch):
    desktop(monkeypatch)
    monkeypatch.setattr(file_picker.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(returncode=2, stdout=""))
    with pytest.raises(file_picker.PickerUnavailable, match="无法打开系统选择窗口"):
        file_picker.pick_path(title="选择文件夹", initial=tmp_path, directory=True)
