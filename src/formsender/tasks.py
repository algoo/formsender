"""RQ job: send the submitter email and the team copy, then log each sending."""

import os
from typing import Dict, List, Optional

from .config import Settings, load_settings
from .loader import find_form, load_configuration
from .mailer import build_team_message, build_submitter_message, message_recipients, send_message
from .models import Form, SmtpRelay
from .sendings_log import record_sending


def send_and_log(
    settings: Settings, form: Form, relay: SmtpRelay, kind: str, message
) -> Optional[str]:
    """Send one message and log the outcome. Returns the error text, or None on success."""
    recipients = message_recipients(message)
    try:
        send_message(relay, message)
    except Exception as error:
        record_sending(
            settings.sendings_log_path, form.slug, kind, recipients,
            message["Subject"], "failed", str(error),
        )
        return str(error)
    record_sending(
        settings.sendings_log_path, form.slug, kind, recipients, message["Subject"], "sent",
    )
    return None


def deliver_form_submission(
    form_slug: str, values: Dict[str, str], settings: Optional[Settings] = None
) -> None:
    if settings is None:
        settings = load_settings(os.environ)

    forms, relays = load_configuration(settings.forms_file_path, settings.smtp_config_path, os.environ)
    form = find_form(forms, form_slug)
    if form is None:
        raise LookupError(f"unknown form '{form_slug}'")
    relay = relays[form.smtp_relay]

    planned_messages = [
        ("submitter", build_submitter_message(form, values, relay.from_address)),
        ("team copy", build_team_message(form, values, relay.from_address)),
    ]

    attempted_count = 0
    failed_count = 0
    for kind, message in planned_messages:
        if message is None:
            continue
        attempted_count += 1
        if send_and_log(settings, form, relay, kind, message) is not None:
            failed_count += 1

    if failed_count:
        raise RuntimeError(f"could not send {failed_count} of {attempted_count} emails")


def send_test_emails(
    settings: Settings, form_slug: str, values: Dict[str, str], include_submitter: bool
) -> List[Dict]:
    """Send the team copy (send_to and bcc_to), and optionally the submitter email, for a preview.

    Returns one result per email: kind, status (sent, failed or skipped), recipients and error.
    """
    forms, relays = load_configuration(settings.forms_file_path, settings.smtp_config_path, os.environ)
    form = find_form(forms, form_slug)
    if form is None:
        raise LookupError(f"unknown form '{form_slug}'")
    relay = relays[form.smtp_relay]

    planned = [
        ("test team copy", build_team_message(form, values, relay.from_address),
         "no send_to or bcc_to configured"),
    ]
    if include_submitter:
        planned.append((
            "test submitter", build_submitter_message(form, values, relay.from_address),
            "no email_template, or no recipient address filled in",
        ))

    results = []
    for kind, message, skip_reason in planned:
        if message is None:
            results.append({"kind": kind, "status": "skipped", "recipients": [], "error": skip_reason})
            continue
        error = send_and_log(settings, form, relay, kind, message)
        results.append({
            "kind": kind,
            "status": "failed" if error else "sent",
            "recipients": message_recipients(message),
            "error": error or "",
        })
    return results
