"""Page-by-page multimodal OCR with resumable, content-addressed caching."""
from __future__ import annotations

from dataclasses import replace
import hashlib
import json
from pathlib import Path
from typing import Callable

import fitz

from .config import Settings
from .i18n import t
from .job_control import checkpoint
from .extractor import AnswerExtractor
from .llm_client import LLMClient
from .mineru_client import file_hash, write_json


class VisionOCRClient:
    def __init__(self, settings: Settings):
        self.settings = replace(settings, llm_api_key=settings.vision_api_key or settings.llm_api_key,
                                llm_api_url=settings.vision_api_url or settings.llm_api_url,
                                llm_provider="custom" if settings.vision_api_url else settings.llm_provider)
        self.extractor = AnswerExtractor(self.settings, LLMClient(self.settings))
        self.options = {"provider": "vision", "model": settings.vision_model,
                        "endpoint": self.settings.resolved_llm_api_url,
                        "dpi": settings.vision_render_dpi, "width": settings.vision_max_width,
                        "target_kb": settings.vision_image_target_kb,
                        "quality": settings.vision_jpeg_quality,
                        "thinking": settings.resolved_vision_thinking,
                        "reasoning_effort": settings.vision_reasoning_effort,
                        "max_tokens": settings.vision_max_tokens, "prompt_version": 2}

    def extract_files(self, files: list[Path], workspace: Path,
                      progress: Callable[[str], None] = print,
                      prepared_batch: Path | None = None) -> dict[str, dict]:
        outputs = {}
        for source in files:
            checkpoint()
            digest = file_hash(source)
            key = hashlib.sha256(json.dumps([digest, self.options], sort_keys=True).encode()).hexdigest()[:20]
            destination = workspace / f"{source.stem}_{key}"
            cache = destination / "cache.json"
            if cache.is_file():
                meta = json.loads(cache.read_text(encoding="utf-8"))
                if all(Path(p).is_file() for p in [meta["markdown_path"], *meta["content_lists"]]):
                    outputs[source.name] = meta
                    progress(t("多模态 OCR 缓存命中: {v0}", v0=source.name))
                    continue
            try:
                blocks = []
                # Keep only one rendered page in memory; never truncate long submissions.
                with fitz.open(source) as document:
                    for index, page in enumerate(document):
                        checkpoint()
                        page_cache = destination / f"page_{index + 1}.json"
                        if page_cache.is_file():
                            block = json.loads(page_cache.read_text(encoding="utf-8"))
                        else:
                            progress(t("多模态 OCR: {v0}，第 {v1}/{v2} 页", v0=source.name, v1=index + 1, v2=len(document)))
                            raw = self.extractor._render_page_to_jpeg_bytes(page)
                            result = self.extractor._extract_vision_from_content([
                                {"type": "text", "text": self.extractor._vision_prompt()},
                                {"type": "image_url", "image_url": {
                                    "url": self.extractor._bytes_to_data_url(raw)}}])
                            text = self.extractor.stringify_vision_result(result)
                            if not text.strip():
                                raise ValueError(t("第 {v0} 页识别结果为空，请人工检查", v0=index + 1))
                            block = {"type": "text", "page_idx": index, "text": text}
                            response = getattr(self.extractor, "last_vision_response", {})
                            block["usage"] = response.get("usage", {})
                            block["model"] = response.get("model", self.settings.vision_model)
                            write_json(page_cache, block)
                        blocks.append(block)
                if not blocks:
                    raise ValueError(t("提交文件没有页面"))
                content_list = destination / "vision_content_list.json"
                write_json(content_list, blocks)
                markdown = destination / "full.md"
                markdown.write_text("\n\n".join(
                    f"===== 原PDF第{x['page_idx'] + 1}页 =====\n{x['text']}" for x in blocks), encoding="utf-8")
                meta = {"sha256": digest, "options": self.options, "markdown_path": str(markdown.resolve()),
                        "content_lists": [str(content_list.resolve())], "page_count": len(blocks),
                        "pages": [{"page_idx": x["page_idx"], "usage": x.get("usage", {}),
                                   "model": x.get("model", self.settings.vision_model)} for x in blocks]}
                write_json(cache, meta)
                outputs[source.name] = meta
            except Exception as exc:
                # Successful pages survive a retry; the pipeline records this student for review.
                error = str(exc)
                for secret in (self.settings.llm_api_key, self.settings.vision_api_key):
                    if secret:
                        error = error.replace(secret, "[REDACTED]")
                write_json(destination / "error.json", {"error": error, "type": type(exc).__name__})
                progress(t("多模态 OCR 失败: {v0}；{v1}；已保留成功页，可重试或人工批改", v0=source.name, v1=error))
        return outputs
