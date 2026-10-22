"""Critical local integration contracts, without cloud requests or student writes."""
import io
import json
from pathlib import Path
import shutil
from types import SimpleNamespace
import zipfile

import pytest

from canvas_ta.local_pipeline import (
    grade_with_retry,
    grading_text,
    group_student_files,
    normalize_submission,
    validate_grading,
)
from canvas_ta.mineru_client import MAX_FILES_PER_BATCH, MinerUClient, extract_zip


def settings():
    return SimpleNamespace(mineru_api_key="test-token", mineru_base_url="https://example.invalid",
                           mineru_model_version="vlm", mineru_timeout=10, mineru_poll_seconds=1)


def zipped(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return stream.getvalue()


@pytest.mark.parametrize("name", ["../escape.txt", "/absolute.txt", "nested/../../escape.txt"])
def test_zip_rejects_escape_before_any_extraction(tmp_path, name):
    archive = tmp_path / "result.zip"
    archive.write_bytes(zipped({"full.md": "valid", name: "invalid"}))
    with pytest.raises(ValueError, match="不安全"):
        extract_zip(archive, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_upload_resume_cache_and_changed_content(tmp_path, monkeypatch):
    source = tmp_path / "student.pdf"
    source.write_bytes(b"pdf-v1")
    client = MinerUClient(settings())
    calls, uploads = [], []

    def api(method, route, **kwargs):
        calls.append(method)
        if method == "POST":
            assert kwargs["json"]["files"][0]["is_ocr"] is True
            return {"batch_id": "batch", "file_urls": ["https://upload.invalid/signed"]}
        return {"extract_result": [{"file_name": source.name, "state": "done",
                                     "full_zip_url": "https://download.invalid/signed"}]}

    def put(url, **kwargs):
        assert "headers" not in kwargs
        uploads.append(kwargs["data"].read())
        return SimpleNamespace(ok=True)

    attempts = 0

    def get(url, **kwargs):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return SimpleNamespace(ok=False, status_code=503)
        return SimpleNamespace(ok=True, content=zipped({"full.md": "recognized", "x_content_list.json": "[]"}))

    monkeypatch.setattr(client, "_api", api)
    monkeypatch.setattr("canvas_ta.mineru_client.requests.put", put)
    monkeypatch.setattr("canvas_ta.mineru_client.requests.get", get)
    workspace = tmp_path / "ocr"
    with pytest.raises(RuntimeError, match="下载失败"):
        client.extract_files([source], workspace, progress=lambda _: None)
    result = client.extract_files([source], workspace, progress=lambda _: None)
    assert calls == ["POST", "GET", "GET"]  # Same batch; no repeat upload.
    assert uploads == [b"pdf-v1"]
    assert Path(result[source.name]["markdown_path"]).read_text() == "recognized"
    client.extract_files([source], workspace, progress=lambda _: None)
    assert calls == ["POST", "GET", "GET"]  # Cache makes no API calls.
    source.write_bytes(b"pdf-v2")
    client.extract_files([source], workspace, progress=lambda _: None)
    assert calls[-2:] == ["POST", "GET"]
    assert uploads == [b"pdf-v1", b"pdf-v2"]


def sample():
    return {"total_score": 100, "items": [
        {"question_no": "2", "score": 4, "max_score": 10, "standard_answer": "model summary"},
        {"question_no": "1", "score": 3, "max_score": 20, "standard_answer": "model summary"}]}


RUBRIC = [{"question_no": "1", "max_score": 20}, {"question_no": "2", "max_score": 10}]


def test_recalculate_total_and_use_authoritative_reference():
    result = validate_grading(sample(), RUBRIC)
    assert result["total_score"] == 7
    assert result["model_total_score"] == 100
    assert [x["question_no"] for x in result["items"]] == ["1", "2"]
    assert all(x["standard_answer"] == "" for x in result["items"])


@pytest.mark.parametrize("score", [-1, 21, float("nan"), float("inf"), True, "5"])
def test_reject_invalid_score(score):
    result = sample()
    result["items"][1]["score"] = score
    with pytest.raises(ValueError):
        validate_grading(result, RUBRIC)


@pytest.mark.parametrize("change", ["duplicate", "missing", "wrong_maximum"])
def test_reject_broken_question_schema(change):
    result = sample()
    if change == "duplicate":
        result["items"][0]["question_no"] = "1"
    elif change == "missing":
        result["items"].pop()
    else:
        result["items"][0]["max_score"] = 20
    with pytest.raises(ValueError):
        validate_grading(result, RUBRIC)


def test_remove_cover_keep_page_numbers_and_image_warning(tmp_path):
    path = tmp_path / "x_content_list.json"
    blocks = [{"type": "table", "page_idx": 0, "table_body": "OLD-GRADES"},
              {"type": "equation", "page_idx": 1, "text": "correct-formula"},
              {"type": "image", "page_idx": 2, "image_caption": "caption"}]
    path.write_text(json.dumps(blocks))
    meta = {"content_lists": [str(path)]}
    rendered = grading_text(meta, {1})
    assert "OLD-GRADES" not in rendered
    assert "原PDF第2页" in rendered and "correct-formula" in rendered
    assert "原PDF第3页" in rendered and "未完整转写" in rendered
    assert "caption" in rendered
    assert json.loads(path.read_text()) == blocks  # Raw OCR remains intact.


def test_cover_exclusion_requires_page_evidence(tmp_path):
    path = tmp_path / "full.md"
    path.write_text("cover\nanswer")
    with pytest.raises(ValueError, match="逐页"):
        grading_text({"content_lists": [], "markdown_path": str(path)}, {1})


def chunked_client(tmp_path, monkeypatch, count):
    files = []
    for index in range(count):
        path = tmp_path / f"s{index}.pdf"
        path.write_bytes(b"pdf")
        files.append(path)
    client = MinerUClient(settings())
    posted: list[list[str]] = []
    batches: dict[str, list[str]] = {}

    def api(method, route, **kwargs):
        if method == "POST":
            names = [item["name"] for item in kwargs["json"]["files"]]
            posted.append(names)
            batch_id = f"batch{len(posted)}"
            batches[batch_id] = names
            return {"batch_id": batch_id, "file_urls": [f"https://upload.invalid/{n}" for n in names]}
        names = batches[route.rsplit("/", 1)[-1]]
        return {"extract_result": [{"file_name": name, "state": "done",
                                    "full_zip_url": f"https://download.invalid/{name}"} for name in names]}

    monkeypatch.setattr(client, "_api", api)
    monkeypatch.setattr("canvas_ta.mineru_client.requests.put",
                        lambda url, **kwargs: SimpleNamespace(ok=True))
    monkeypatch.setattr("canvas_ta.mineru_client.requests.get",
                        lambda url, **kwargs: SimpleNamespace(ok=True, content=zipped({"full.md": "ok"})))
    return client, files, posted


def test_split_batches_above_mineru_file_limit(tmp_path, monkeypatch):
    """MinerU 单批最多 50 个文件，超出必须拆成多批提交。"""
    client, files, posted = chunked_client(tmp_path, monkeypatch, MAX_FILES_PER_BATCH * 2 + 20)
    result = client.extract_files(files, tmp_path / "ocr", progress=lambda _: None)
    assert [len(chunk) for chunk in posted] == [MAX_FILES_PER_BATCH, MAX_FILES_PER_BATCH, 20]
    assert len(result) == len(files)


def test_batch_state_is_kept_per_chunk(tmp_path, monkeypatch):
    """每批各存续跑状态：重跑时不应重新提交任何批次。

    若状态被后一批覆盖（旧行为），缺缓存的那一批会被当成新任务重新提交。
    """
    client, files, posted = chunked_client(tmp_path, monkeypatch, MAX_FILES_PER_BATCH + 20)
    workspace = tmp_path / "ocr"
    client.extract_files(files, workspace, progress=lambda _: None)
    assert len(posted) == 2
    shutil.rmtree(next(path for path in workspace.glob(f"{files[0].stem}_*") if path.is_dir()))
    client.extract_files(files, workspace, progress=lambda _: None)
    assert len(posted) == 2  # 沿用原批次，不重新提交


def test_retry_after_mineru_rate_limit(tmp_path, monkeypatch):
    """429 是提交频率超限，等待后应自动重试而不是直接失败。"""
    source = tmp_path / "student.pdf"
    source.write_bytes(b"pdf")
    client = MinerUClient(settings())
    attempts = []

    def api(method, route, **kwargs):
        if method == "POST":
            attempts.append(method)
            if len(attempts) == 1:
                raise RuntimeError("MinerU API HTTP 429")
            return {"batch_id": "batch", "file_urls": ["https://upload.invalid/signed"]}
        return {"extract_result": [{"file_name": source.name, "state": "done",
                                    "full_zip_url": "https://download.invalid/signed"}]}

    monkeypatch.setattr(client, "_api", api)
    monkeypatch.setattr("canvas_ta.mineru_client.time.sleep", lambda _: None)
    monkeypatch.setattr("canvas_ta.mineru_client.requests.put",
                        lambda url, **kwargs: SimpleNamespace(ok=True))
    monkeypatch.setattr("canvas_ta.mineru_client.requests.get",
                        lambda url, **kwargs: SimpleNamespace(ok=True, content=zipped({"full.md": "ok"})))
    result = client.extract_files([source], tmp_path / "ocr", progress=lambda _: None)
    assert attempts == ["POST", "POST"]
    assert Path(result[source.name]["markdown_path"]).read_text() == "ok"


def test_grading_retries_with_higher_temperature():
    """低温度下模型偶发只回一个题项，应提高温度重试而不是判该生失败。"""
    responses = [
        {"total_score": 0, "items": [{"question_no": "1", "score": 0, "max_score": 20}]},
        {"total_score": 7, "items": [{"question_no": "2", "score": 4, "max_score": 10},
                                     {"question_no": "1", "score": 3, "max_score": 20}]},
    ]
    temperatures: list[float] = []

    class FakeGrader:
        def __init__(self):
            self.last_response = None

        def grade_answer(self, *args, **kwargs):
            self.last_response = {"usage": {}}
            temperatures.append(kwargs["temperature"])
            return responses[len(temperatures) - 1]

    recorded: list[int] = []
    result = grade_with_retry(FakeGrader(), text="student", reference="reference", rubric=RUBRIC,
                              grade_cap=None, record=lambda attempt, _: recorded.append(attempt))
    assert temperatures == [0.1, 0.7]
    assert result["total_score"] == 7
    assert recorded == [0, 1]  # 两次响应都留档


def test_grading_gives_up_after_all_temperatures():
    class AlwaysBroken:
        last_response = None

        def grade_answer(self, *args, **kwargs):
            return {"total_score": 0, "items": [{"question_no": "1", "score": 0, "max_score": 20}]}

    with pytest.raises(ValueError, match="数量"):
        grade_with_retry(AlwaysBroken(), text="s", reference="r", rubric=RUBRIC,
                         grade_cap=None, record=lambda *_: None)


def test_recorded_grade_cap_applies_to_raw_total():
    result = validate_grading(sample(), RUBRIC, grade_cap=5)
    assert result["raw_total_score"] == 7
    assert result["total_score"] == 5


def submission(tmp_path, name):
    path = tmp_path / name
    path.write_bytes(b"x")
    return path


def test_group_multi_part_submissions_by_student(tmp_path):
    """一个学生提交多个附件（如分页扫描）时应合并为一个批改单元。"""
    paths = [
        submission(tmp_path, "ZHANG San_200000001_Assignment 1.pdf"),
        submission(tmp_path, "ZHANG San_200000001_Assignment 1_1.pdf"),
        submission(tmp_path, "LI Si_200000002_Assignment 1.jpg"),
    ]
    groups = group_student_files(sorted(paths))
    assert list(groups) == ["LI Si", "ZHANG San"]
    assert [p.name for p in groups["ZHANG San"]] == [
        "ZHANG San_200000001_Assignment 1.pdf",
        "ZHANG San_200000001_Assignment 1_1.pdf",
    ]


def test_group_rejects_same_name_with_different_student_id(tmp_path):
    paths = [
        submission(tmp_path, "LI Wei_200000002_Assignment 1.pdf"),
        submission(tmp_path, "LI Wei_200000003_Assignment 1.pdf"),
    ]
    with pytest.raises(ValueError, match="学号"):
        group_student_files(sorted(paths))


def test_split_long_page_submission(tmp_path):
    """手机长截图拼成的超长单页会让 MinerU 返回空结果，应先切分再 OCR。"""
    fitz = pytest.importorskip("fitz")
    source = tmp_path / "WANG Wu_200000004_Assignment 1.pdf"
    with fitz.open() as document:
        document.new_page(width=600, height=4200)
        document.save(source)
    target = normalize_submission(source, tmp_path / "normalized")
    assert target != source and target.name == source.name
    with fitz.open(target) as split:
        assert len(split) == 4
        assert all(page.rect.height <= page.rect.width * 3 for page in split)
    with fitz.open(source) as original:  # 原件不动
        assert len(original) == 1


def test_normal_submission_is_not_rewritten(tmp_path):
    fitz = pytest.importorskip("fitz")
    source = tmp_path / "ZHAO Liu_200000005_Assignment 1.pdf"
    with fitz.open() as document:
        document.new_page(width=595, height=842)
        document.save(source)
    scratch = tmp_path / "normalized"
    assert normalize_submission(source, scratch) == source
    assert not scratch.exists()
