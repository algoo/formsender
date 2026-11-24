"""Plain data objects describing forms, fields and email templates."""

from dataclasses import dataclass, field
from typing import List, Optional


SUPPORTED_FIELD_TYPES = ("text", "multiline-text")
SUPPORTED_FORM_MODES = ("sync", "async")


@dataclass
class Field:
    slug: str
    label: str = ""
    required: bool = False
    type: str = "text"
    help: str = ""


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
