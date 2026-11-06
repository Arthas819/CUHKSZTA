"""Per-session interface translations, independent of student feedback language."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import replace
from functools import lru_cache
import json
from pathlib import Path
import re
from string import Formatter


EN = json.loads((Path(__file__).parent / "locales/en.json").read_text(encoding="utf-8"))
_REVERSE = {english: chinese for chinese, english in EN.items()}
_LANGUAGE: ContextVar[str] = ContextVar("cuhkszta_ui_language", default="zh")


def current_language() -> str:
    return _LANGUAGE.get()


def translate(message: str, *, language: str, **values) -> str:
    """Translate application text only; submissions and saved feedback stay intact."""
    source = _REVERSE.get(message, message)
    template = EN.get(source, source) if language == "en" else source
    if values:
        return template.format(**values)
    if source in EN:
        return template
    # Older saved errors may already contain interpolated values. Recognize only
    # catalogue templates, rather than translating arbitrary student content.
    for pattern, target, formats in _message_patterns(language):
        match = pattern.fullmatch(message)
        if match:
            fields = match.groupdict()
            try:
                for name, specification in formats.items():
                    if specification.endswith(("g", "f", "e", "%")):
                        fields[name] = float(fields[name])
                return target.format(**fields)
            except (ValueError, KeyError):
                continue
    return message


@lru_cache(maxsize=2)
def _message_patterns(language: str):
    patterns = []
    for chinese, english in EN.items():
        source, target = (chinese, english) if language == "en" else (english, chinese)
        parts, formats, names = [], {}, set()
        for literal, name, specification, conversion in Formatter().parse(source):
            parts.append(re.escape(literal))
            if name is not None:
                if name in names:
                    parts.append(f"(?P={name})")
                else:
                    parts.append(f"(?P<{name}>.*?)")
                    names.add(name)
                formats[name] = specification
        if names:
            patterns.append((re.compile("".join(parts), re.DOTALL), target, formats))
    return tuple(patterns)


def t(message: str, **values) -> str:
    return translate(str(message), language=current_language(), **values)


@contextmanager
def language_context(language: str):
    """Keep concurrent sessions and background/CLI operations isolated."""
    token = _LANGUAGE.set(language)
    try:
        yield
    finally:
        _LANGUAGE.reset(token)


def initialize_ui_language() -> None:
    import streamlit as st

    language = st.session_state.get("ui_language", st.query_params.get("lang", "zh"))
    language = language if language in {"zh", "en"} else "zh"
    st.session_state.ui_language = language
    _LANGUAGE.set(language)
    # Adopt the newly requested English default once for an already-open session.
    # Later explicit choices of Chinese feedback are preserved across UI switches.
    if not st.session_state.get("_english_feedback_default_v1"):
        for key in ("draft_settings", "setup_grade_draft"):
            if isinstance(st.session_state.get(key), dict):
                st.session_state[key]["feedback_language"] = "English"
        if "active_settings" in st.session_state:
            st.session_state.active_settings = replace(st.session_state.active_settings, feedback_language="English")
        if "setup_feedback_language" in st.session_state:
            st.session_state.setup_feedback_language = "English"
        st.session_state._english_feedback_default_v1 = True


def _switch_language(language: str) -> None:
    import streamlit as st

    navigation = st.session_state.get("setup_navigation")
    if navigation:
        st.session_state.setup_navigation = translate(navigation, language=language)
    st.session_state.ui_language = language
    st.query_params["lang"] = language


def language_buttons() -> None:
    import streamlit as st

    chinese, english = st.columns(2, gap="small")
    chinese.button("中文", key="ui_lang_zh", type="primary" if current_language() == "zh" else "secondary",
                   on_click=_switch_language, args=("zh",), use_container_width=True)
    english.button("English", key="ui_lang_en", type="primary" if current_language() == "en" else "secondary",
                   on_click=_switch_language, args=("en",), use_container_width=True)
