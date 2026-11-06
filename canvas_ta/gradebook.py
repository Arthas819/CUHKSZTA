"""Grade tables, explicit roster matching and template-preserving BB export."""
from __future__ import annotations

from .i18n import t

import csv
from io import StringIO
import json
import math
from pathlib import Path


def read_table(raw: bytes) -> tuple[list[str], list[dict[str, str]], str]:
    for encoding in ("utf-8-sig", "utf-16", "gb18030"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeError:
            continue
    else:
        raise ValueError(t('表格编码无法识别，请保存为 UTF-8 CSV'))
    try:
        delimiter = csv.Sniffer().sniff(text[:8192], delimiters=",\t;").delimiter
    except csv.Error:
        delimiter = ","
    reader = csv.DictReader(StringIO(text), delimiter=delimiter)
    headers = reader.fieldnames or []
    if not headers or len(set(headers)) != len(headers):
        raise ValueError(t('表格需要非空且不重复的列标题'))
    return headers, list(reader), delimiter


def read_roster(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    if path.suffix.lower() == ".xls":
        import xlrd
        sheet = xlrd.open_workbook(path).sheet_by_index(0)
        values = [sheet.row_values(i) for i in range(sheet.nrows)]
    elif path.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook
        book = load_workbook(path, read_only=True, data_only=True)
        try:
            values = list(book.active.values)
        finally:
            book.close()
    else:
        headers, rows, _ = read_table(path.read_bytes())
        return headers, rows
    def cell(value):
        if value is None:
            return ""
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value).strip()
    if not values:
        raise ValueError(t('花名册为空'))
    headers = [cell(v) for v in values[0]]
    if not all(headers) or len(set(headers)) != len(headers):
        raise ValueError(t('花名册第一行需要非空且不重复的列标题'))
    return headers, [dict(zip(headers, map(cell, row))) for row in values[1:] if any(row)]


def roster_index(rows: list[dict], id_column: str, email_column: str) -> dict[str, str]:
    result = {}
    for row in rows:
        sid = str(row.get(id_column, "")).strip()
        if not sid:
            continue
        if sid in result:
            raise ValueError(t('花名册学号重复: {v0}', v0=sid))
        result[sid] = str(row.get(email_column, "")).strip()
    return result


def result_entries(directory: Path) -> list[tuple[Path, dict]]:
    records = []
    for path in sorted(directory.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict) or not data.get("student_name"):
            continue
        records.append((path, data))
    return records


def result_records(directory: Path) -> list[dict]:
    return [record for _, record in result_entries(directory)]


def valid_score(record: dict) -> bool:
    score = record.get("grading", {}).get("total_score")
    return (isinstance(score, (int, float)) and not isinstance(score, bool)
            and math.isfinite(score) and score >= 0
            and (not record.get("error") or bool(record.get("manual_review_override"))))


def feedback(record: dict) -> str:
    grading = record.get("grading", {})
    comment = str(grading.get("overall_comment", "")).strip()
    if comment:
        return comment
    return "；".join(f"Q{x['question_no']}: {x.get('comment') or x.get('deduction_reason')}"
                    for x in grading.get("items", []) if x.get("comment") or x.get("deduction_reason"))


def grade_rows(records: list[dict], emails: dict[str, str] | None = None) -> list[dict]:
    emails = emails or {}
    return [{"Student ID": str(r.get("user_id") or ""), "Name": r.get("student_name", ""),
             "Email": emails.get(str(r.get("user_id") or ""), ""),
             "Course": r.get("course_id", ""), "Course name": r.get("course_name", ""),
             "Assignment": r.get("assignment_id", ""), "Assignment name": r.get("assignment_name", ""),
             "Grade": r["grading"]["total_score"] if valid_score(r) else "",
             "Status": "Approved" if r.get("approved") else ("Error" if r.get("error") else "Pending review"),
             "Feedback": feedback(r)} for r in records]


def csv_bytes(rows: list[dict], headers: list[str] | None = None, delimiter: str = ",",
              protect_formulas: bool = True) -> bytes:
    stream = StringIO(newline="")
    headers = headers or (list(rows[0]) if rows else ["Student ID", "Name", "Grade", "Feedback"])
    writer = csv.DictWriter(stream, fieldnames=headers, delimiter=delimiter, lineterminator="\r\n")
    writer.writeheader()
    for row in rows:
        if protect_formulas:
            row = {key: ("'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@"))
                         else value) for key, value in row.items()}
        writer.writerow(row)
    return stream.getvalue().encode("utf-8-sig")


def fill_bb_template(raw: bytes, records: list[dict], id_column: str,
                     grade_column: str) -> tuple[bytes, int, list[str]]:
    headers, rows, delimiter = read_table(raw)
    if id_column not in headers or grade_column not in headers or id_column == grade_column:
        raise ValueError(t('请选择不同的学号列和目标成绩列'))
    grades = {}
    for record in records:
        if record.get("approved") and valid_score(record):
            sid = str(record.get("user_id") or "").strip()
            if not sid:
                raise ValueError(t('已审核结果缺少学号，无法匹配 Blackboard'))
            if sid in grades:
                raise ValueError(t('评分结果学号重复: {v0}', v0=sid))
            grades[sid] = record["grading"]["total_score"]
    seen, matched = set(), set()
    for row in rows:
        sid = str(row.get(id_column, "")).strip()
        if sid in seen and sid:
            raise ValueError(t('Blackboard 模板学号重复: {v0}', v0=sid))
        seen.add(sid)
        if sid in grades:
            row[grade_column] = f"{grades[sid]:g}"
            matched.add(sid)
    # Preserve unrelated cells, column identifiers, delimiters, and ungraded students.
    return csv_bytes(rows, headers, delimiter, protect_formulas=False), len(matched), sorted(set(grades) - matched)
