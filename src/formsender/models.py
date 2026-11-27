"""Plain data objects describing forms, fields and email templates."""

from dataclasses import dataclass, field
from typing import List, Optional


SUPPORTED_FIELD_TYPES = ("text", "multiline-text", "checkbox")
SUPPORTED_FORM_MODES = ("sync", "async")

# Checkbox values, as stored, sent in emails and accepted in required_value.
CHECKBOX_CHECKED = "checked"
CHECKBOX_NOT_CHECKED = "not-checked"
CHECKBOX_VALUES = (CHECKBOX_CHECKED, CHECKBOX_NOT_CHECKED)
# What a browser or client may send for a ticked box. A missing or other value means not checked.
CHECKBOX_TRUE_INPUTS = ("checked", "on", "true", "1")


def normalize_checkbox_value(raw_value: str) -> str:
    """Always return 'checked' or 'not-checked', even when the box was not sent at all."""
    if raw_value.strip().lower() in CHECKBOX_TRUE_INPUTS:
        return CHECKBOX_CHECKED
    return CHECKBOX_NOT_CHECKED


@dataclass
class Field:
    slug: str
    label: str = ""
    required: bool = False
    type: str = "text"
    help: str = ""
    # Checkbox only, and only when required: the value the box must have ('checked' or 'not-checked').
    required_value: Optional[str] = None


@dataclass
class EmailTemplate:
    subject: str = ""
    text_body: Optional[str] = None
    html_body: Optional[str] = None
    text_signature: Optional[str] = None
    html_signature: Optional[str] = None


@dataclass(frozen=True)
class SmtpRelay:
    name: str
    host: str
    port: int = 587
    starttls: bool = True
    username: str = ""
    password: str = field(default="", repr=False)
    from_address: str = ""


@dataclass
class Form:
    slug: str
    domains: List[str]
    fields: List[Field]
    mode: str
    smtp_relay: str
    label: str = ""
    send_to_label: str = ""
    send_to: List[str] = field(default_factory=list)
    bcc_to: List[str] = field(default_factory=list)
    send_to_field_slug: str = ""
    honeypot_slug: str = ""
    email_template: Optional[EmailTemplate] = None

    def find_field(self, field_slug: str) -> Optional[Field]:
        for candidate in self.fields:
            if candidate.slug == field_slug:
                return candidate
        return None

    def visible_fields(self) -> List[Field]:
        """Fields shown to the user and listed in emails (the honeypot is hidden)."""
        return [
            candidate for candidate in self.fields if candidate.slug != self.honeypot_slug
        ]
