"""Reads and validates forms.yml into Form objects."""

import re
import textwrap
from email.utils import parseaddr
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

import yaml

from .models import (
    CHECKBOX_VALUES,
    SUPPORTED_FIELD_TYPES,
    SUPPORTED_FORM_MODES,
    EmailTemplate,
    Field,
    Form,
    SmtpRelay,
)


class FormsConfigError(Exception):
    """Raised with the complete list of problems found in forms.yml."""

    def __init__(self, errors: List[str]):
        super().__init__("\n".join(errors))
        self.errors = errors


SIMPLE_ADDRESS_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def is_valid_address(address: str) -> bool:
    _, parsed_address = parseaddr(address)
    return bool(SIMPLE_ADDRESS_PATTERN.match(parsed_address))


def read_optional_text(raw_mapping: dict, key: str, context: str, errors: List[str]) -> str:
    value = raw_mapping.get(key, "")
    if value is None:
        return ""
    if not isinstance(value, str):
        errors.append(f"{context}: '{key}' must be text")
        return ""
    return value


def read_string_list(raw_mapping: dict, key: str, context: str, errors: List[str]) -> List[str]:
    value = raw_mapping.get(key)
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        errors.append(f"{context}: '{key}' must be a list of text values")
        return []
    return list(value)


def read_addresses(raw_mapping: dict, key: str, context: str, errors: List[str]) -> List[str]:
    addresses = read_string_list(raw_mapping, key, context, errors)
    for address in addresses:
        if not is_valid_address(address):
            errors.append(f"{context}: '{address}' in '{key}' is not a valid email address")
    return addresses


def parse_field(raw_field: Any, form_context: str, errors: List[str]) -> Optional[Field]:
    if not isinstance(raw_field, dict):
        errors.append(f"{form_context}: each field must be a mapping")
        return None

    slug = raw_field.get("slug")
    if not slug:
        errors.append(f"{form_context}: field is missing 'slug'")
        return None
    field_context = f"{form_context}, field '{slug}'"

    required = raw_field.get("required", False)
    if not isinstance(required, bool):
        errors.append(f"{field_context}: 'required' must be true or false")
        required = False

    field_type = raw_field.get("type", "text")
    if field_type not in SUPPORTED_FIELD_TYPES:
        errors.append(
            f"{field_context}: unsupported type '{field_type}' "
            f"(supported: {', '.join(SUPPORTED_FIELD_TYPES)})"
        )

    required_value = read_optional_text(raw_field, "required_value", field_context, errors) or None
    if field_type == "checkbox":
        if required and required_value is None:
            errors.append(
                f"{field_context}: 'required_value' is required for a required checkbox "
                f"(one of: {', '.join(CHECKBOX_VALUES)})"
            )
        elif required_value is not None and required_value not in CHECKBOX_VALUES:
            errors.append(
                f"{field_context}: unsupported required_value '{required_value}' "
                f"(supported: {', '.join(CHECKBOX_VALUES)})"
            )
        elif required_value is not None and not required:
            errors.append(f"{field_context}: 'required_value' only applies when 'required' is true")
    elif required_value is not None:
        errors.append(f"{field_context}: 'required_value' is only supported for checkbox fields")

    return Field(
        slug=str(slug),
        label=read_optional_text(raw_field, "label", field_context, errors),
        required=required,
        type=str(field_type),
        help=read_optional_text(raw_field, "help", field_context, errors),
        required_value=required_value,
    )


def clean_signature(raw_signature: str) -> Optional[str]:
    """Dedent a signature from YAML; an empty signature counts as not defined."""
    cleaned = textwrap.dedent(raw_signature).strip()
    return cleaned or None

def parse_email_template(raw_template: Any, form_context: str, errors: List[str]) -> Optional[EmailTemplate]:
    if raw_template is None:
        return None
    if not isinstance(raw_template, dict):
        errors.append(f"{form_context}: 'email_template' must be a mapping")
        return None

    text_body = read_optional_text(raw_template, "text_body", form_context, errors)
    html_body = read_optional_text(raw_template, "html_body", form_context, errors)
    text_signature = read_optional_text(raw_template, "text_signature", form_context, errors)
    html_signature = read_optional_text(raw_template, "html_signature", form_context, errors)
    return EmailTemplate(
        subject=read_optional_text(raw_template, "subject", form_context, errors),
        text_body=textwrap.dedent(text_body) if text_body else None,
        html_body=textwrap.dedent(html_body) if html_body else None,
        text_signature=clean_signature(text_signature),
        html_signature=clean_signature(html_signature),
    )


def parse_form(raw_form: Any, errors: List[str]) -> Optional[Form]:
    if not isinstance(raw_form, dict):
        errors.append("each form must be a mapping")
        return None

    slug = raw_form.get("slug")
    if not slug:
        errors.append("form is missing 'slug'")
        form_context = "form without slug"
    else:
        form_context = f"form '{slug}'"

    raw_fields = raw_form.get("fields") or []
    if not isinstance(raw_fields, list):
        errors.append(f"{form_context}: 'fields' must be a list")
        raw_fields = []
    parsed_fields = [parse_field(raw_field, form_context, errors) for raw_field in raw_fields]
    fields = [parsed_field for parsed_field in parsed_fields if parsed_field is not None]

    seen_field_slugs = set()
    for field_item in fields:
        if field_item.slug in seen_field_slugs:
            errors.append(f"{form_context}: duplicate field slug '{field_item.slug}'")
        seen_field_slugs.add(field_item.slug)

    smtp_relay = read_optional_text(raw_form, "smtp_relay", form_context, errors)
    if not smtp_relay:
        errors.append(f"{form_context}: 'smtp_relay' is required (a relay name from smtp.yml)")

    mode = raw_form.get("mode")
    if mode is None:
        errors.append(f"{form_context}: 'mode' is required (one of: {', '.join(SUPPORTED_FORM_MODES)})")
        mode = ""
    elif mode not in SUPPORTED_FORM_MODES:
        errors.append(
            f"{form_context}: unsupported mode '{mode}' "
            f"(supported: {', '.join(SUPPORTED_FORM_MODES)})"
        )

    domains = read_string_list(raw_form, "domains", form_context, errors)
    if not domains:
        errors.append(f"{form_context}: 'domains' must list at least one origin or '*'")

    send_to_field_slug = read_optional_text(raw_form, "send_to_field_slug", form_context, errors)
    if send_to_field_slug and send_to_field_slug not in seen_field_slugs:
        errors.append(
            f"{form_context}: send_to_field_slug '{send_to_field_slug}' does not match any field"
        )

    honeypot_slug = read_optional_text(raw_form, "honeypot", form_context, errors)
    if honeypot_slug:
        honeypot_field = next((item for item in fields if item.slug == honeypot_slug), None)
        if honeypot_field is None:
            errors.append(f"{form_context}: honeypot '{honeypot_slug}' does not match any field")
        elif honeypot_field.required:
            errors.append(f"{form_context}: honeypot field '{honeypot_slug}' cannot be required")

    if not slug:
        return None
    return Form(
        slug=str(slug),
        label=read_optional_text(raw_form, "label", form_context, errors),
        send_to_label=read_optional_text(raw_form, "send_to_label", form_context, errors),
        send_to=read_addresses(raw_form, "send_to", form_context, errors),
        bcc_to=read_addresses(raw_form, "bcc_to", form_context, errors),
        send_to_field_slug=send_to_field_slug,
        honeypot_slug=honeypot_slug,
        domains=domains,
        fields=fields,
        mode=str(mode),
        smtp_relay=smtp_relay,
        email_template=parse_email_template(
            raw_form.get("email_template"), form_context, errors
        ),
    )


def parse_forms(raw_data: Any) -> List[Form]:
    """Turn the parsed YAML document into validated Form objects."""
    if not isinstance(raw_data, list):
        raise FormsConfigError(["forms file must contain a list of forms"])

    errors: List[str] = []
    forms: List[Form] = []
    seen_form_slugs = set()
    for raw_form in raw_data:
        form = parse_form(raw_form, errors)
        if form is None:
            continue
        if form.slug in seen_form_slugs:
            errors.append(f"duplicate form slug '{form.slug}'")
        seen_form_slugs.add(form.slug)
        forms.append(form)

    if not forms and not errors:
        errors.append("forms file does not define any form")
    if errors:
        raise FormsConfigError(errors)

    for form in forms:
        if form.email_template is None:
            continue
        if form.email_template.text_body is None and form.email_template.html_body is None:
            form.email_template = None
    return forms


def load_forms_file(path: Path) -> List[Form]:
    try:
        raw_text = Path(path).read_text(encoding="utf-8")
    except OSError as error:
        raise FormsConfigError([f"cannot read forms file {path}: {error}"]) from error
    try:
        raw_data = yaml.safe_load(raw_text)
    except yaml.YAMLError as error:
        raise FormsConfigError([f"invalid YAML in {path}: {error}"]) from error
    return parse_forms(raw_data)


def parse_smtp_relay(raw_relay: Any, environment: Mapping[str, str], errors: List[str]) -> Optional[SmtpRelay]:
    if not isinstance(raw_relay, dict):
        errors.append("each SMTP relay must be a mapping")
        return None

    name = raw_relay.get("name")
    if not name:
        errors.append("SMTP relay is missing 'name'")
        return None
    context = f"SMTP relay '{name}'"

    host = raw_relay.get("host")
    if not isinstance(host, str) or not host:
        errors.append(f"{context}: 'host' is required")
        host = ""

    port = raw_relay.get("port", 587)
    if not isinstance(port, int) or isinstance(port, bool) or not 0 < port < 65536:
        errors.append(f"{context}: 'port' must be a number between 1 and 65535")
        port = 587

    starttls = raw_relay.get("starttls", True)
    if not isinstance(starttls, bool):
        errors.append(f"{context}: 'starttls' must be true or false")
        starttls = True

    username = read_optional_text(raw_relay, "username", context, errors)

    password = ""
    password_env = read_optional_text(raw_relay, "password_env", context, errors)
    if password_env:
        password = environment.get(password_env, "")
        if not password:
            errors.append(f"{context}: environment variable '{password_env}' is not set")

    from_address = read_optional_text(raw_relay, "from_address", context, errors)
    if not from_address:
        errors.append(f"{context}: 'from_address' is required")
    elif not is_valid_address(from_address):
        errors.append(f"{context}: '{from_address}' in 'from_address' is not a valid email address")

    return SmtpRelay(
        name=str(name),
        host=host,
        port=port,
        starttls=starttls,
        username=username,
        password=password,
        from_address=from_address,
    )


def parse_smtp_relays(raw_data: Any, environment: Mapping[str, str]) -> Dict[str, SmtpRelay]:
    """Turn the parsed smtp.yml document into SmtpRelay objects, keyed by name."""
    if not isinstance(raw_data, list):
        raise FormsConfigError(["SMTP relays file must contain a list of relays"])

    errors: List[str] = []
    relays: Dict[str, SmtpRelay] = {}
    for raw_relay in raw_data:
        relay = parse_smtp_relay(raw_relay, environment, errors)
        if relay is None:
            continue
        if relay.name in relays:
            errors.append(f"duplicate SMTP relay name '{relay.name}'")
        relays[relay.name] = relay

    if not relays and not errors:
        errors.append("SMTP relays file does not define any relay")
    if errors:
        raise FormsConfigError(errors)
    return relays


def load_smtp_relays_file(path: Path, environment: Mapping[str, str]) -> Dict[str, SmtpRelay]:
    try:
        raw_text = Path(path).read_text(encoding="utf-8")
    except OSError as error:
        raise FormsConfigError([f"cannot read SMTP relays file {path}: {error}"]) from error
    try:
        raw_data = yaml.safe_load(raw_text)
    except yaml.YAMLError as error:
        raise FormsConfigError([f"invalid YAML in {path}: {error}"]) from error
    return parse_smtp_relays(raw_data, environment)


def load_configuration(
    forms_path: Path, smtp_path: Path, environment: Mapping[str, str]
) -> Tuple[List[Form], Dict[str, SmtpRelay]]:
    """Load forms.yml and smtp.yml, and check that every form names an existing relay."""
    forms = load_forms_file(forms_path)
    relays = load_smtp_relays_file(smtp_path, environment)
    errors = [
        f"form '{form.slug}': smtp_relay '{form.smtp_relay}' is not defined in {smtp_path}"
        for form in forms
        if form.smtp_relay not in relays
    ]
    if errors:
        raise FormsConfigError(errors)
    return forms, relays


def find_form(forms: List[Form], form_slug: str) -> Optional[Form]:
    for form in forms:
        if form.slug == form_slug:
            return form
    return None
