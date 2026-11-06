"""Desktop file dialogs for the locally hosted workbench."""
from __future__ import annotations

from .i18n import t

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


class PickerUnavailable(RuntimeError):
    pass


_TK_PICKER_SCRIPT = """
import json
import sys
import tkinter as tk
from tkinter import filedialog

options = json.loads(sys.argv[1])
root = tk.Tk()
root.withdraw()
root.attributes('-topmost', True)
try:
    kwargs = dict(parent=root, title=options['title'], initialdir=options['initialdir'])
    if options['directory']:
        selected = filedialog.askdirectory(**kwargs, mustexist=True)
    else:
        if options['initialfile']:
            kwargs['initialfile'] = options['initialfile']
        if options['patterns']:
            kwargs['filetypes'] = [(options['supported_label'], options['patterns']), (options['all_label'], '*')]
        selected = filedialog.askopenfilename(**kwargs)
    print(json.dumps(selected or None))
finally:
    root.destroy()
"""


def _initial_directory(initial: Path) -> Path:
    initial = initial.expanduser().resolve()
    directory = initial if initial.is_dir() else initial.parent
    while not directory.is_dir() and directory != directory.parent:
        directory = directory.parent
    return directory


def pick_path(*, title: str, initial: Path, directory: bool,
              suffixes: tuple[str, ...] = ()) -> str | None:
    """Return an absolute selected path, or None if cancelled.

    Dialogs run out of process: Tk must never run on Streamlit's script threads.
    Linux uses the desktop's GTK picker when Zenity is available; Tk provides
    native file dialogs on Windows/macOS and a fallback on Linux.
    """
    if sys.platform.startswith("linux") and not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
        raise PickerUnavailable(t('当前环境没有桌面窗口，请在路径框中粘贴完整路径。'))
    initial = initial.expanduser().resolve()
    initial_dir = _initial_directory(initial)
    patterns = " ".join(dict.fromkeys(pattern for suffix in suffixes
                                    for pattern in (f"*{suffix}", f"*{suffix.upper()}")))
    zenity = shutil.which("zenity") if sys.platform.startswith("linux") else None
    if zenity:
        filename = str(initial) if not directory and initial.is_file() else str(initial_dir) + os.sep
        command = [zenity, "--file-selection", f"--title={title}", f"--filename={filename}"]
        if directory:
            command.append("--directory")
        elif patterns:
            command.extend([f"--file-filter={t('支持的文件')} | {patterns}", f"--file-filter={t('所有文件')} | *"])
    else:
        options = {"title": title, "directory": directory, "initialdir": str(initial_dir),
                   "initialfile": initial.name if initial.is_file() else "", "patterns": patterns,
                   "supported_label": t("支持的文件"), "all_label": t("所有文件")}
        command = [sys.executable, "-c", _TK_PICKER_SCRIPT, json.dumps(options)]
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=600)
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        raise PickerUnavailable(t('系统选择窗口未能完成，请重试或在路径框中粘贴完整路径。')) from None
    if zenity and result.returncode == 1 and not result.stdout:
        return None
    if result.returncode != 0:
        raise PickerUnavailable(t('无法打开系统选择窗口，请在路径框中粘贴完整路径。'))
    if zenity:
        selected = result.stdout.removesuffix("\n")
    else:
        try:
            selected = json.loads(result.stdout)
        except (ValueError, TypeError):
            raise PickerUnavailable(t('未能读取选择结果，请在路径框中粘贴完整路径。')) from None
    if not selected:
        return None
    selected_path = Path(selected).expanduser().resolve()
    if directory and not selected_path.is_dir():
        raise PickerUnavailable(t('请选择已存在的文件夹。'))
    if not directory:
        if not selected_path.is_file():
            raise PickerUnavailable(t('请选择已存在的文件。'))
        if suffixes and selected_path.suffix.lower() not in suffixes:
            raise PickerUnavailable(t('请选择支持的文件格式：') + t("、").join(suffixes))
    return str(selected_path)
