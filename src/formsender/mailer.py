"""Builds the submitter email and the team copy, and sends them over SMTP."""

import html as html_module
import re
import smtplib
import ssl
from email.message import EmailMessage
from html.parser import HTMLParser
from typing import Dict, List, Optional, Tuple
from .models import EmailTemplate, Form, SmtpRelay
from .rendering import render_email_part, render_fields_html, render_fields_text


COPY_SUBJECT_PREFIX = "[COPY] "
COPY_HEADER_TEXT = "THIS EMAIL IS A COPY OF THE MESSAGE SENT TO THE USER."
COPY_HEADER_HTML = (
    '<div style="background-color: orange; color: #000000; padding: 8px; font-weight: bold;">'
    "THIS EMAIL IS A COPY OF THE MESSAGE SENT TO THE USER."
    "</div>"
)


def default_team_template(form: Form) -> EmailTemplate:
    """Used for the team copy when the form has no email_template."""
    return EmailTemplate(subject=form.label, text_body="{{ FIELDS }}", html_body="{{ FIELDS }}")


def one_line(text: str) -> str:
    return " ".join(text.split())


BLOCK_TAGS = {"p", "div", "li", "tr", "table", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote"}
SKIPPED_TAGS = {"style", "script", "head", "title"}


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: List[str] = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIPPED_TAGS:
            self.skip_depth += 1
        elif tag == "br":
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIPPED_TAGS:
            self.skip_depth = max(0, self.skip_depth - 1)
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip_depth:
            self.parts.append(re.sub(r"\s+", " ", data))


def html_to_text(fragment: str) -> str:
    """Plain-text version of an HTML fragment: tags removed, block tags become line breaks."""
    extractor = _TextExtractor()
    extractor.feed(fragment)
    extractor.close()
    lines = [" ".join(line.split()) for line in "".join(extractor.parts).splitlines()]
    text_lines: List[str] = []
    for line in lines:
        if line or (text_lines and text_lines[-1]):
            text_lines.append(line)
    return "\n".join(text_lines).strip()


def signature_for_text(template: EmailTemplate) -> Optional[str]:
    """Text signature for the text part. Falls back to the HTML signature converted to text."""
    if template.text_signature is not None:
        return template.text_signature
    if template.html_signature is not None:
        return html_to_text(template.html_signature)
    return None


def signature_for_html(template: EmailTemplate) -> Optional[str]:
    """HTML signature, appended to the HTML part.

    Uses html_signature as is. With only a text_signature, the text is escaped and put in a
    <pre class="moz-signature" cols="72"> node, the same node Thunderbird uses for signatures.
    """
    if template.html_signature is not None:
        return template.html_signature
    if template.text_signature is not None:
        return (
            '<pre class="moz-signature" cols="72">'
            + html_module.escape(template.text_signature)
            + "</pre>"
        )
    return None


def build_body_parts(
    template: EmailTemplate, form: Form, values: Dict[str, str], with_copy_header: bool
) -> Tuple[Optional[str], Optional[str]]:
    """Return (text_part, html_part), with the signatures appended."""
    text_part = None
    html_part = None
    if template.text_body is not None:
        text_part = render_email_part(
            template.text_body, values, render_fields_text(form, values), is_html=False
        )
        signature = signature_for_text(template)
        if signature:
            text_part = text_part.rstrip("\n") + "\n\n" + signature + "\n"
        if with_copy_header:
            text_part = COPY_HEADER_TEXT + "\n\n" + text_part
    if template.html_body is not None:
        html_part = render_email_part(
            template.html_body, values, render_fields_html(form, values), is_html=True
        )
        signature = signature_for_html(template)
        if signature:
            html_part = html_part + "\n" + signature
        if with_copy_header:
            html_part = COPY_HEADER_HTML + html_part
    return text_part, html_part


def assemble_message(
    subject: str,
    from_address: str,
    to_addresses: List[str],
    bcc_addresses: List[str],
    text_part: Optional[str],
    html_part: Optional[str],
) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = from_address
    if to_addresses:
        message["To"] = ", ".join(to_addresses)
    if bcc_addresses:
        message["Bcc"] = ", ".join(bcc_addresses)

    if text_part is not None and html_part is not None:
        message.set_content(text_part)
        message.add_alternative(html_part, subtype="html")
    elif text_part is not None:
        message.set_content(text_part)
    else:
        message.set_content(html_part, subtype="html")

    return message


def build_submitter_message(form: Form, values: Dict[str, str], from_address: str) -> Optional[EmailMessage]:
    template = form.email_template
    if template is None or not form.send_to_field_slug:
        return None
    recipient = values.get(form.send_to_field_slug, "").strip()
    if not recipient:
        return None

    text_part, html_part = build_body_parts(template, form, values, with_copy_header=False)
    subject = one_line(render_email_part(template.subject, values, "", is_html=False))
    return assemble_message(subject, from_address, [recipient], [], text_part, html_part)


def build_team_message(form: Form, values: Dict[str, str], from_address: str) -> Optional[EmailMessage]:
    if not form.send_to and not form.bcc_to:
        return None

    template = form.email_template or default_team_template(form)
    text_part, html_part = build_body_parts(template, form, values, with_copy_header=True)
    rendered_subject = one_line(render_email_part(template.subject, values, "", is_html=False))
    return assemble_message(
        COPY_SUBJECT_PREFIX + rendered_subject,
        from_address,
        form.send_to,
        form.bcc_to,
        text_part,
        html_part,
    )


def message_recipients(message: EmailMessage) -> List[str]:
    recipients = []
    for header_name in ("To", "Bcc"):
        header_value = message[header_name]
        if header_value:
            recipients.extend(address.strip() for address in header_value.split(","))
    return recipients


def send_message(relay: SmtpRelay, message: EmailMessage) -> None:
    with smtplib.SMTP(relay.host, relay.port, timeout=30) as connection:
        if relay.starttls:
            connection.starttls(context=ssl.create_default_context())
        if relay.username:
            connection.login(relay.username, relay.password)
        connection.send_message(message)

def test_smtp_relay_connection(relay: SmtpRelay, timeout: int=100):
    with smtplib.SMTP(relay.host, relay.port, timeout=30) as connection:
        if relay.starttls:
            connection.starttls(context=ssl.create_default_context())
        if relay.username:
            return connection.login(relay.username, relay.password)
