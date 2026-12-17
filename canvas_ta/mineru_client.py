"""MinerU precise API: local upload, asynchronous polling, persistent OCR cache."""
from __future__ import annotations

from .i18n import t
from .job_control import checkpoint

import hashlib
import json
from pathlib import Path
import stat
import time
from typing import Callable
import zipfile

import requests

from .config import Settings


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# MinerU 限制每分钟最多提交 50 个文件，超限直接返回 HTTP 429，因此必须分批。
MAX_FILES_PER_BATCH = 50
BATCH_CREATE_ATTEMPTS = 3
BATCH_RETRY_SECONDS = 60.0


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.chmod(0o600)
    temporary.replace(path)


def extract_zip(archive: Path, directory: Path) -> None:
    """Reject paths and links escaping the result directory before extracting."""
    root = directory.resolve()
    with zipfile.ZipFile(archive) as bundle:
        entries = bundle.infolist()
        if sum(item.file_size for item in entries) > 512 * 1024 * 1024:
            raise ValueError(t('MinerU 结果解压后超过 512MB'))
        for item in entries:
            target = (root / item.filename).resolve()
            if not target.is_relative_to(root) or stat.S_ISLNK(item.external_attr >> 16):
                raise ValueError(t('MinerU 结果 ZIP 包含不安全路径或符号链接'))
        directory.mkdir(parents=True, exist_ok=True)
        bundle.extractall(directory)


class MinerUClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        if not settings.mineru_api_key:
            raise ValueError(t('缺少 MINERU_API_KEY'))
        self.options = {"model_version": settings.mineru_model_version,
                        "enable_formula": True, "enable_table": True, "language": "ch"}

    def _api(self, method: str, route: str, **kwargs) -> dict:
        checkpoint()
        try:
            response = requests.request(method, self.settings.mineru_base_url + route,
                headers={"Authorization": "Bearer " + self.settings.mineru_api_key},
                timeout=60, **kwargs)
        except requests.RequestException:
            raise RuntimeError(t('MinerU 网络请求失败，可重新运行以恢复任务')) from None
        if not response.ok:
            raise RuntimeError(f"MinerU API HTTP {response.status_code}")
        data = response.json()
        if data.get("code") != 0:
            message = str(data.get("msg", t("未知错误"))).replace(self.settings.mineru_api_key, "[REDACTED]")
            raise RuntimeError(f"MinerU API code={data.get('code')}: {message}")
        return data["data"]

    def extract_files(self, files: list[Path], workspace: Path,
                      progress: Callable[[str], None] = print,
                      prepared_batch: Path | None = None) -> dict[str, dict]:
        """按 MinerU 的单批文件数上限拆分提交，再合并各批结果。"""
        outputs: dict[str, dict] = {}
        for start in range(0, len(files), MAX_FILES_PER_BATCH):
            chunk = files[start:start + MAX_FILES_PER_BATCH]
            # 每批各存一份续跑状态，否则后一批会覆盖前一批，重跑时只能重新提交。
            key = hashlib.sha256("|".join(sorted(p.name for p in chunk)).encode()).hexdigest()[:16]
            outputs.update(self._extract_batch(chunk, workspace, progress, prepared_batch,
                                               workspace / f"batch_state_{key}.json"))
        return outputs

    def _create_batch(self, files: list[Path]) -> dict:
        """创建批量任务；429 表示提交频率超限，等待后重试。"""
        payload = {**self.options,
                   "files": [{"name": p.name, "data_id": p.stem, "is_ocr": True} for p in files]}
        for attempt in range(BATCH_CREATE_ATTEMPTS):
            try:
                return self._api("POST", "/api/v4/file-urls/batch", json=payload)
            except RuntimeError as exc:
                if "HTTP 429" not in str(exc) or attempt == BATCH_CREATE_ATTEMPTS - 1:
                    raise
                time.sleep(BATCH_RETRY_SECONDS)

    def _extract_batch(self, files: list[Path], workspace: Path,
                       progress: Callable[[str], None] = print,
                       prepared_batch: Path | None = None,
                       state_path: Path | None = None) -> dict[str, dict]:
        workspace.mkdir(parents=True, exist_ok=True)
        if len({p.name for p in files}) != len(files):
            raise ValueError(t('MinerU 批次中存在重复文件名'))
        signature = [{"file_name": p.name, "sha256": file_hash(p), "source": str(p.resolve())} for p in files]
        outputs: dict[str, dict] = {}
        for record in signature:
            destination = workspace / (Path(record["file_name"]).stem + "_" + record["sha256"][:10])
            metadata_path = destination / "cache.json"
            if metadata_path.exists():
                meta = json.loads(metadata_path.read_text())
                if meta.get("sha256") == record["sha256"] and meta.get("options") == self.options:
                    markdown = Path(meta["markdown_path"])
                    if markdown.is_file() and markdown.read_text(encoding="utf-8").strip():
                        outputs[record["file_name"]] = meta
                        progress(t('MinerU 缓存命中: {v0}', v0=record['file_name']))
        if len(outputs) == len(files):
            return outputs

        state_path = state_path or workspace / "batch_state.json"
        state = json.loads(state_path.read_text()) if state_path.exists() else {}
        valid_state = state.get("files") == signature and state.get("options") == self.options
        if not valid_state:
            batch = None
            uploaded: list[str] = []
            if prepared_batch and prepared_batch.is_file():
                prepared_manifest = prepared_batch.parent / "batch_manifest.json"
                if prepared_manifest.is_file():
                    manifest = json.loads(prepared_manifest.read_text())
                    if manifest.get("files") == [dict(x, uploaded=True) for x in signature] and manifest.get("model_version") == self.settings.mineru_model_version:
                        batch = json.loads(prepared_batch.read_text())["data"]
                        uploaded = [p.name for p in files]
            if batch is None:
                batch = self._create_batch(files)
            state = {"files": signature, "options": self.options, "batch": batch, "uploaded": uploaded}
            write_json(state_path, state)

        batch = state["batch"]
        for path, url in zip(files, batch["file_urls"], strict=True):
            checkpoint()
            if path.name in state["uploaded"]:
                continue
            try:
                with path.open("rb") as handle:
                    response = requests.put(url, data=handle, timeout=120)
            except requests.RequestException:
                raise RuntimeError(t('MinerU 文件上传网络失败: {v0}', v0=path.name)) from None
            if not response.ok:
                raise RuntimeError(t('MinerU 文件上传失败: {v0}, HTTP {v1}', v0=path.name, v1=response.status_code))
            state["uploaded"].append(path.name)
            write_json(state_path, state)
            progress(t('MinerU 已上传: {v0}', v0=path.name))

        deadline = time.monotonic() + self.settings.mineru_timeout
        last_status = ""
        while True:
            data = self._api("GET", "/api/v4/extract-results/batch/" + batch["batch_id"])
            results = data.get("extract_result", [])
            status = ", ".join(f"{r['file_name']}={r['state']}" for r in results)
            if status != last_status:
                progress(t('MinerU 任务: ') + status)
                last_status = status
            failed = [r for r in results if r["state"] == "failed"]
            if failed:
                raise RuntimeError(t('MinerU OCR 失败: ') + "; ".join(f"{r['file_name']}: {r.get('err_msg', '')}" for r in failed))
            if len(results) == len(files) and all(r["state"] == "done" for r in results):
                break
            if time.monotonic() >= deadline:
                raise TimeoutError(t("MinerU 任务等待超时；再次运行会继续同一批任务"))
            time.sleep(max(1, min(30, self.settings.mineru_poll_seconds)))

        results_by_name = {r["file_name"]: r for r in results}
        for record in signature:
            name = record["file_name"]
            checkpoint()
            if name in outputs:
                continue
            destination = workspace / (Path(name).stem + "_" + record["sha256"][:10])
            destination.mkdir(parents=True, exist_ok=True)
            archive = destination / "result.zip"
            try:
                response = requests.get(results_by_name[name]["full_zip_url"], timeout=120)
            except requests.RequestException:
                raise RuntimeError(t('MinerU 结果下载网络失败: {v0}', v0=name)) from None
            if not response.ok:
                raise RuntimeError(t('MinerU 结果下载失败: {v0}, HTTP {v1}', v0=name, v1=response.status_code))
            archive.write_bytes(response.content)
            extracted = destination / "extracted"
            extract_zip(archive, extracted)
            candidates = sorted(extracted.rglob("full.md"), key=lambda p: len(p.parts))
            markdown = candidates[0] if candidates else None
            if markdown is None or not markdown.read_text(encoding="utf-8").strip():
                # 内容级失败（例如畸形长图页）：只跳过这一份，不中断同批其他提交。
                progress(t('MinerU 未识别出文本，已跳过: {v0}', v0=name))
                continue
            metadata = {**record, "options": self.options, "batch_id": batch["batch_id"],
                        "markdown_path": str(markdown.resolve()), "archive_path": str(archive.resolve()),
                        "content_lists": [str(p.resolve()) for p in extracted.rglob("*content_list*.json")]}
            write_json(destination / "cache.json", metadata)
            outputs[name] = metadata
            progress(t('MinerU OCR 已保存: {v0}', v0=name))
        return outputs
