"""Human-readable log of every email the worker tries to send."""

from datetime import datetime, timezone
from pathlib import Path
from typing import List


def clean_for_log(text: str) -> str:
    return " ".join(str(text).split())


def record_sending(
    log_path: Path,
    form_slug: str,
    kind: str,
    recipients: List[str],
    subject: str,
    status: str,
    error_text: str = "",
) -> None:
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    parts = [
        timestamp,
        f"form={form_slug}",
        f"kind={kind}",
        f"status={status}",
        f"to={', '.join(recipients)}",
        f"subject={clean_for_log(subject)}",
    ]
    if error_text:
        parts.append(f"error={clean_for_log(error_text)}")
    with log_path.open("a", encoding="utf-8") as log_file:
        log_file.write(" | ".join(parts) + "\n")
