from .i18n import t

import os
from dataclasses import dataclass, field
from pathlib import Path


def _as_bool(value: str, default: bool = False) -> bool:
    normalized = (value or "").strip().lower()
    if not normalized:
        return default
    return normalized in {"1", "true", "yes", "y", "on"}


def normalize_thinking(value: str) -> str:
    normalized = (value or "").strip().lower()
    if normalized in {"abled", "enabled", "true", "1", "on"}:
        return "enabled"
    if normalized in {"disabled", "false", "0", "off"}:
        return "disabled"
    if not normalized:
        return ""
    raise ValueError(t('思考模式必须是 enabled、disabled 或空白'))


def _as_optional_int(value: str) -> int | None:
    raw = (value or "").strip()
    if not raw:
        return None
    return int(raw)


def _as_float(value: str, default: float) -> float:
    raw = (value or "").strip()
    if not raw:
        return default
    return float(raw)


def _load_dotenv_with_library(dotenv_path: Path) -> bool:
    try:
        from dotenv import load_dotenv  # type: ignore
    except Exception:
        return False

    # Use project .env as source of truth to avoid stale shell-level variables.
    load_dotenv(dotenv_path=dotenv_path, override=True, encoding="utf-8")
    return True


def _load_dotenv_file(dotenv_path: Path) -> None:
    if not dotenv_path.exists():
        return

    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")

        if key and key not in os.environ:
            os.environ[key] = value


def _first_file(path: Path) -> Path:
    files = sorted(p for p in path.glob("*") if p.is_file())
    return files[0] if files else Path("")


def _assignment_answer_file(path: Path, assignment_id: int) -> Path:
    key = str(assignment_id)
    candidates = sorted(
        (p for p in path.glob("*") if p.is_file() and key in p.name),
        key=lambda p: p.name.lower(),
    )
    return candidates[0] if candidates else Path("")


_PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_GRADING_PROMPT = (
    "你是一位严谨、公平的课程助教。请根据参考答案和评分细则逐题评分。\n"
    "接受正确的等价解法，并按评分细则给予合理的步骤分；同一错误的后续传播不要重复扣分。\n"
    "对识别不清的内容标记需要人工复核，不要猜测学生写了什么。\n"
    "评语简短、具体：指出错误题号和主要错误点；全部正确时给一句简短肯定。"
)
_DOTENV_PATH = _PROJECT_ROOT / ".env"
if not _load_dotenv_with_library(_DOTENV_PATH):
    _load_dotenv_file(_DOTENV_PATH)


@dataclass
class Settings:
    workflow_mode: str = os.getenv("WORKFLOW_MODE", "local").lower()
    ocr_provider: str = os.getenv("OCR_PROVIDER", "mineru").lower()
    mineru_api_key: str = field(default=os.getenv("MINERU_API_KEY", "").strip(), repr=False)
    mineru_base_url: str = os.getenv("MINERU_BASE_URL", "https://mineru.net").rstrip("/")
    mineru_model_version: str = os.getenv("MINERU_MODEL_VERSION", "vlm")
    mineru_poll_seconds: float = _as_float(os.getenv("MINERU_POLL_SECONDS", "5"), 5.0)
    mineru_timeout: int = int(os.getenv("MINERU_TIMEOUT", "1800"))
    grading_profile: str = os.getenv("GRADING_PROFILE", "rubric")
    rubric_file: Path = Path(os.getenv("RUBRIC_FILE", "./Answer/rubric.json"))
    llm_thinking: str = os.getenv("LLM_THINKING", "").strip()
    vision_thinking: str = normalize_thinking(os.getenv("VISION_THINKING", ""))
    grading_thinking: str = normalize_thinking(os.getenv("GRADING_THINKING", ""))
    vision_max_tokens: int = int(os.getenv("VISION_MAX_TOKENS", "4000"))
    vision_reasoning_effort: str = os.getenv("VISION_REASONING_EFFORT", "").strip()
    grading_reasoning_effort: str = os.getenv("GRADING_REASONING_EFFORT", "").strip()
    grading_max_tokens: int = int(os.getenv("GRADING_MAX_TOKENS", "8000"))
    local_skip_pages: str = os.getenv("LOCAL_SKIP_PAGES", "")
    canvas_url: str = os.getenv("CANVAS_URL", "https://canvas.shufe.edu.cn")
    canvas_token: str = field(default=os.getenv("CANVAS_TOKEN", ""), repr=False)
    course_id: str | int = os.getenv("COURSE_ID", "").strip()
    assignment_id: str | int = os.getenv("ASSIGNMENT_ID", "1").strip()
    course_name: str = os.getenv("COURSE_NAME", "").strip()
    assignment_name: str = os.getenv("ASSIGNMENT_NAME", "").strip()

    llm_provider: str = os.getenv("LLM_PROVIDER", "auto").lower()
    llm_api_url: str = os.getenv("LLM_API_URL", "").strip()
    llm_base_url: str = os.getenv(
        "LLM_BASE_URL", os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    ).strip()
    llm_api_key: str = field(default=os.getenv(
        "LLM_API_KEY",
        os.getenv("OPENAI_API_KEY", os.getenv("AZURE_OPENAI_API_KEY", "")),
    ).strip(), repr=False)
    azure_openai_endpoint: str = os.getenv("AZURE_OPENAI_ENDPOINT", "").strip()
    azure_openai_api_version: str = os.getenv("AZURE_OPENAI_API_VERSION", "2024-06-01").strip()
    vision_model: str = os.getenv("VISION_MODEL", "qwen2.5-vl-72b-instruct")
    grading_model: str = os.getenv("GRADING_MODEL", "deepseek-v3.1")
    request_timeout: int = int(os.getenv("REQUEST_TIMEOUT", "180"))
    llm_max_retries: int = int(os.getenv("LLM_MAX_RETRIES", "2"))
    llm_retry_backoff_seconds: float = _as_float(
        os.getenv("LLM_RETRY_BACKOFF_SECONDS", "2.0"),
        2.0,
    )
    max_vision_pages: int = int(os.getenv("MAX_VISION_PAGES", "5"))
    vision_image_target_kb: int = int(os.getenv("VISION_IMAGE_TARGET_KB", "200"))
    vision_render_dpi: int = int(os.getenv("VISION_RENDER_DPI", "160"))
    vision_jpeg_quality: int = int(os.getenv("VISION_JPEG_QUALITY", "72"))
    vision_max_width: int = int(os.getenv("VISION_MAX_WIDTH", "1600"))

    root_dir: Path = Path(os.getenv("ROOT_DIR", "."))
    download_dir: Path = Path(os.getenv("DOWNLOAD_DIR", "./student_submissions"))
    # 可选：直接指向一份已经下载好的提交目录（例如课程导出的 Gradebook），
    # 留空时沿用 DOWNLOAD_DIR/assignment_<id> 的约定。
    submissions_dir: str = os.getenv("SUBMISSIONS_DIR", "").strip()
    results_dir: Path = Path(os.getenv("RESULTS_DIR", "./Results"))
    answer_dir: Path = Path(os.getenv("ANSWER_DIR", "./Answer"))

    deduction_rules: str = os.getenv(
        "DEDUCTION_RULES",
        "请配置扣分细则，例如：总分100分，步骤分，概念错误要明确扣分原因。",
    )
    return_comment_to_canvas: bool = _as_bool(os.getenv("RETURN_COMMENT_TO_CANVAS", "false"))
    total_questions: int | None = _as_optional_int(os.getenv("TOTAL_QUESTIONS", ""))

    answer_path: str = os.getenv("ANSWER_FILE", "").strip()
    feedback_language: str = os.getenv("FEEDBACK_LANGUAGE", "English")
    grading_prompt: str = os.getenv("GRADING_PROMPT", DEFAULT_GRADING_PROMPT)
    vision_api_key: str = field(default=os.getenv("VISION_API_KEY", ""), repr=False)
    vision_api_url: str = os.getenv("VISION_API_URL", "").strip()
    # Review may open a copied result folder without rebuilding its original hierarchy.
    review_results_path: str = ""

    @property
    def resolved_vision_thinking(self) -> str:
        return normalize_thinking(self.vision_thinking or self.llm_thinking)

    @property
    def resolved_grading_thinking(self) -> str:
        return normalize_thinking(self.grading_thinking or self.llm_thinking)

    @property
    def answer_file(self) -> Path:
        configured = self.answer_path.strip()
        if configured:
            configured_path = Path(configured)
            return configured_path

        assignment_matched = _assignment_answer_file(self.answer_dir, self.assignment_id)
        if assignment_matched:
            return assignment_matched

        return Path("")

    @property
    def assignment_tag(self) -> str:
        return f"assignment_{self.assignment_id}"

    @property
    def assignment_download_dir(self) -> Path:
        if self.submissions_dir:
            return Path(self.submissions_dir)
        return self.download_dir / self.assignment_tag

    @property
    def assignment_results_dir(self) -> Path:
        if self.review_results_path:
            return Path(self.review_results_path)
        self.validate_identifiers()
        if self.workflow_mode == "local" and str(self.course_id).strip():
            return self.results_dir / f"course_{self.course_id}" / self.assignment_tag
        return self.results_dir / self.assignment_tag

    @property
    def assignment_history_dir(self) -> Path:
        return self.assignment_results_dir / "history"

    def validate_identifiers(self) -> None:
        import re
        for label, value in (("课程号", self.course_id), ("作业号", self.assignment_id)):
            if not str(value).strip() and label == "课程号":
                continue
            if not re.fullmatch(r"[\w-]+", str(value), flags=re.UNICODE):
                raise ValueError(t('{v0}只能包含字母、数字、下划线或连字符', v0=t(label)))

    def ensure_dirs(self) -> None:
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self.results_dir.mkdir(parents=True, exist_ok=True)
        self.assignment_download_dir.mkdir(parents=True, exist_ok=True)
        self.assignment_results_dir.mkdir(parents=True, exist_ok=True)
        self.assignment_history_dir.mkdir(parents=True, exist_ok=True)

    @property
    def is_azure_openai(self) -> bool:
        if self.llm_provider == "azure":
            return True
        if self.llm_provider in {"openai", "custom"}:
            return False
        return bool(self.azure_openai_endpoint)

    @property
    def resolved_llm_api_url(self) -> str:
        if self.llm_api_url:
            return self.llm_api_url

        base = self.llm_base_url.rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        if base.endswith("/v1"):
            return f"{base}/chat/completions"
        return f"{base}/v1/chat/completions"
