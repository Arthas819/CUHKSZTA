"""Explicit SMTP delivery of reviewed feedback with persistent delivery receipts."""
from __future__ import annotations

from .i18n import t

from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.message import EmailMessage
import hashlib
import json
from pathlib import Path
import re
import smtplib
import ssl

from .gradebook import feedback, valid_score
from .mineru_client import write_json


@dataclass
class MailSettings:
    host: str
    port: int
    sender: str
    username: str = ""
    password: str = field(default="", repr=False)
    security: str = "starttls"


def valid_email(address: str) -> bool:
    return bool(re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", address))


def prepare_messages(records: list[dict], emails: dict[str, str], sender: str) -> list[dict]:
    if not valid_email(sender):
        raise ValueError(t('发件人邮箱无效'))
    messages, identities = [], set()
    for record in records:
        if not record.get("approved") or not valid_score(record):
            continue
        sid = str(record.get("user_id") or "").strip()
        if not sid or sid in identities:
            raise ValueError(t('已审核结果缺少学号或存在重复学号'))
        identities.add(sid)
        recipient = emails.get(sid, "")
        if not valid_email(recipient):
            raise ValueError(t('学号 {v0} 缺少有效邮箱，请检查花名册映射', v0=sid))
        course = record.get("course_name") or record.get("course_id", "")
        english = record.get("feedback_language", "English") != "中文"
        assignment = record.get("assignment_name") or (
            f"Assignment {record.get('assignment_id', '')}" if english else f"作业 {record.get('assignment_id', '')}")
        if english:
            subject = f"{course} {assignment} — Grading feedback"
            body = (f"Dear {record['student_name']},\n\n"
                    f"Grade: {record['grading']['total_score']:g}\n"
                    f"Feedback: {feedback(record)}\n")
        else:
            subject = f"{course} {assignment} 批改反馈"
            body = (f"{record['student_name']} 同学：\n\n"
                    f"本次作业成绩：{record['grading']['total_score']:g}\n"
                    f"评语：{feedback(record)}\n")
        identity = json.dumps([sid, recipient, sender, subject, body], ensure_ascii=False)
        key = hashlib.sha256(identity.encode()).hexdigest()
        messages.append({"student_id": sid, "to": recipient, "subject": subject, "body": body, "key": key})
    return messages


def send_messages(messages: list[dict], config: MailSettings, ledger_path: Path) -> dict:
    if config.security not in {"starttls", "ssl"}:
        raise ValueError(t('SMTP 必须选择 STARTTLS 或 SSL'))
    if not config.host.strip() or not valid_email(config.sender):
        raise ValueError(t('请填写 SMTP 主机和有效发件人'))
    ledger = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.is_file() else {}
    pending = [m for m in messages if m["key"] not in ledger]
    stats = {"sent": 0, "skipped": len(messages) - len(pending), "failed": 0}
    if not pending:
        return stats
    context = ssl.create_default_context()
    factory = smtplib.SMTP_SSL if config.security == "ssl" else smtplib.SMTP
    kwargs = {"timeout": 30}
    if config.security == "ssl":
        kwargs["context"] = context
    with factory(config.host, config.port, **kwargs) as smtp:
        if config.security == "starttls":
            smtp.starttls(context=context)
        if config.username:
            smtp.login(config.username, config.password)
        for item in pending:
            message = EmailMessage()
            message["From"] = config.sender
            message["To"] = item["to"]
            message["Subject"] = item["subject"]
            message.set_content(item["body"])
            try:
                refused = smtp.send_message(message)
                if refused:
                    stats["failed"] += 1
                    continue
            except (smtplib.SMTPException, OSError):
                stats["failed"] += 1
                continue
            ledger[item["key"]] = {"student_id": item["student_id"], "to": item["to"],
                                   "sent_at": datetime.now(timezone.utc).isoformat()}
            # Record each acceptance immediately so a later failure does not resend the batch.
            write_json(ledger_path, ledger)
            stats["sent"] += 1
    return stats
