"""Checks a submitted form against its configuration."""

from dataclasses import dataclass, field
from typing import Any, Dict, List

from .loader import is_valid_address
from .models import CHECKBOX_CHECKED, Form, normalize_checkbox_value


@dataclass
class SubmissionCheck:
    errors: List[str] = field(default_factory=list)
    is_honeypot_triggered: bool = False
    cleaned_values: Dict[str, str] = field(default_factory=dict)

def check_submission(form: Form, submitted_values: Dict[str, Any]) -> SubmissionCheck:
    """Validate submitted values. Unknown keys are dropped, missing keys become ''.

    A checkbox always gets a value: 'checked' or 'not-checked', even when the client omitted it.
    """
    check = SubmissionCheck()

    for form_field in form.fields:
        raw_value = submitted_values.get(form_field.slug)
        if raw_value is None:
            raw_value = ""
        if form_field.type == "checkbox" and isinstance(raw_value, bool):
            raw_value = CHECKBOX_CHECKED if raw_value else ""  # JSON true / false
        if not isinstance(raw_value, str):
            check.errors.append(f"'{form_field.label or form_field.slug}' must be text")
            continue
        if form_field.type == "checkbox":
            check.cleaned_values[form_field.slug] = normalize_checkbox_value(raw_value)
            continue
        check.cleaned_values[form_field.slug] = raw_value.strip()  # clean the value

    if form.honeypot_slug:
        honeypot_value = check.cleaned_values.get(form.honeypot_slug, "")
        if honeypot_value:
            # Bot detected: the caller must not learn why, so skip all other errors.
            return SubmissionCheck(
                errors=[],
                is_honeypot_triggered=True,
                cleaned_values=check.cleaned_values,
            )

    for form_field in form.visible_fields():
        value = check.cleaned_values.get(form_field.slug, "")
        label = form_field.label or form_field.slug
        if form_field.type == "checkbox":
            if form_field.required and value != form_field.required_value:
                if form_field.required_value == CHECKBOX_CHECKED:
                    check.errors.append(f"'{label}' is required")
                else:
                    check.errors.append(f"'{label}' must not be checked")
        elif form_field.required and not value:
            check.errors.append(f"'{label}' is required")

    if form.send_to_field_slug:
        email_addr_field = form.find_field(form.send_to_field_slug)
        email_addr = check.cleaned_values.get(form.send_to_field_slug, "")
        if email_addr and not is_valid_address(email_addr):
            label = email_addr_field.label or email_addr_field.slug
            check.errors.append(f"'{label}' must be a valid email address")

    return check
