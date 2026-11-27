"""The four public routes, plus CORS and honeypot handling."""

import dataclasses
import hmac
import html
import os
from typing import Dict, List, Optional, Tuple

from flask import Blueprint, Response, abort, current_app, jsonify, render_template, request, url_for

from .loader import FormsConfigError, find_form, load_configuration, load_forms_file
from .mailer import build_body_parts, default_team_template, one_line
from .models import Form, normalize_checkbox_value
from .rendering import render_email_part, render_form_html, render_post_js, render_form_json
from .tasks import deliver_form_submission, send_test_emails
from .validation import check_submission


forms_blueprint = Blueprint("forms", __name__, template_folder="templates")


def current_settings():
    return current_app.config["FORMSENDER_SETTINGS"]


def load_form_or_404(form_slug: str) -> Form:
    try:
        forms = load_forms_file(current_settings().forms_file_path)
    except FormsConfigError as error:
        current_app.logger.error("forms file is invalid: %s", error)
        abort(500, description="Forms configuration is invalid.")
    form = find_form(forms, form_slug)
    if form is None:
        abort(404, description=f"Unknown form '{form_slug}'.")
    return form


def require_test_token() -> None:
    """Abort with 403 unless ?token= matches TEST_IT_TOKEN. Disabled when that is empty."""
    expected_token = current_settings().test_it_token
    provided_token = request.args.get("token", "")
    if not expected_token or not hmac.compare_digest(
        provided_token.encode("utf-8"), expected_token.encode("utf-8")
    ):
        abort(403, description="Invalid or missing token.")


def allowed_origin_for(form: Form, origin: str) -> Optional[str]:
    """Return the value for Access-Control-Allow-Origin, or None if the origin is refused."""
    if "*" in form.domains:
        return "*"
    cleaned_origin = origin.rstrip("/")
    for allowed_domain in form.domains:
        if cleaned_origin and cleaned_origin == allowed_domain.rstrip("/"):
            return origin
    return None


def add_cors_headers(response: Response, allowed_origin: str) -> Response:
    response.headers["Access-Control-Allow-Origin"] = allowed_origin
    if allowed_origin != "*":
        response.headers["Vary"] = "Origin"
    return response


def json_error(status_code: int, messages: list) -> Response:
    response = jsonify({"errors": messages})
    response.status_code = status_code
    return response


@forms_blueprint.get("/forms/<form_slug>")
def get_form_structure(form_slug: str):
    form = load_form_or_404(form_slug)
    return jsonify({
        "slug": form.slug,
        "label": form.label,
        "fields": [
            {
                "slug": form_field.slug,
                "label": form_field.label,
                "required": form_field.required,
                "required_value": form_field.required_value,
                "type": form_field.type,
                "help": form_field.help,
            }
            for form_field in form.fields
        ],
    })


@forms_blueprint.get("/forms/<form_slug>/html")
def get_form_html(form_slug: str):
    form = load_form_or_404(form_slug)
    return Response(render_form_html(form), mimetype="text/html")


@forms_blueprint.get("/forms/<form_slug>/js")
def get_form_js(form_slug: str):
    form = load_form_or_404(form_slug)
    script = render_post_js(form, current_settings().public_base_url)
    return Response(script, mimetype="text/javascript")


@forms_blueprint.route("/forms/<form_slug>/entry", methods=["OPTIONS"])
def preflight_form_entry(form_slug: str):
    form = load_form_or_404(form_slug)
    allowed_origin = allowed_origin_for(form, request.headers.get("Origin", ""))
    if allowed_origin is None:
        abort(403, description="Origin not allowed for this form.")
    response = Response(status=204)
    response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Max-Age"] = "600"
    return add_cors_headers(response, allowed_origin)


@forms_blueprint.post("/forms/<form_slug>/entry")
def post_form_entry(form_slug: str):
    form = load_form_or_404(form_slug)
    allowed_origin = allowed_origin_for(form, request.headers.get("Origin", ""))
    if allowed_origin is None:
        return json_error(403, ["Origin not allowed for this form."])

    submitted_body = request.get_json(silent=True)
    if not isinstance(submitted_body, dict):
        response = json_error(400, ["Request body must be a JSON object."])
        return add_cors_headers(response, allowed_origin)

    check = check_submission(form, submitted_body)
    if check.is_honeypot_triggered:
        response = jsonify({"status": "accepted"})
        return add_cors_headers(response, allowed_origin)
    if check.errors:
        return add_cors_headers(json_error(400, check.errors), allowed_origin)

    if form.mode == "sync":
        # Run the delivery in the request itself: errors surface directly in the response.
        deliver_form_submission(form.slug, check.cleaned_values, settings=current_settings())
    else:
        current_app.config["FORMSENDER_QUEUE"].enqueue(
            deliver_form_submission, form.slug, check.cleaned_values
        )
    response = jsonify({"status": "accepted"})
    return add_cors_headers(response, allowed_origin)


def posted_values(form: Form) -> Dict[str, str]:
    """Values posted by the test page. Unticked checkboxes are not posted, so they become 'not-checked'."""
    values = {}
    for form_field in form.fields:
        raw_value = request.form.get(form_field.slug, "")
        if form_field.type == "checkbox":
            values[form_field.slug] = normalize_checkbox_value(raw_value)
        else:
            values[form_field.slug] = raw_value.strip()
    return values


# Form properties shown elsewhere on the test page (fields and email_template have their own panels).
PARAMETERS_SHOWN_ELSEWHERE = {"fields", "email_template"}


def format_parameter_value(value) -> str:
    if isinstance(value, list):
        return ", ".join(str(item) for item in value) if value else "(none)"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value) if value not in (None, "") else "(none)"


def form_parameters(form: Form) -> List[Tuple[str, str]]:
    """Every non-field property of the form, read from the Form dataclass, as (name, text) pairs.

    The SMTP relay's from address is added right after smtp_relay.
    """
    from_address = "(unavailable)"
    try:
        _, relays = load_configuration(
            current_settings().forms_file_path, current_settings().smtp_config_path, os.environ
        )
        from_address = relays[form.smtp_relay].from_address
    except (FormsConfigError, KeyError):
        pass

    parameters = []
    for form_field in dataclasses.fields(form):
        if form_field.name in PARAMETERS_SHOWN_ELSEWHERE:
            continue
        value = getattr(form, form_field.name)
        parameters.append((form_field.name, format_parameter_value(value)))
        if form_field.name == "smtp_relay":
            parameters.append(("from_address", from_address))
    return parameters


@forms_blueprint.get("/forms/<form_slug>/test-it")
def get_test_it_page(form_slug: str):
    settings = current_settings()
    require_test_token()
    form = load_form_or_404(form_slug)
    print("==============================")
    print(f"FORM {form_slug} IS THE FOLLOWING => {form}")
    print("______________________________")

    token = request.args.get("token", "")
    template = form.email_template or default_team_template(form)

    forms, relays = load_configuration(
        settings.forms_file_path, current_settings().smtp_config_path, os.environ
    )
    select_forms = []
    for selectable_form in forms:
        label = selectable_form.label
        url = f"{settings.public_base_url}/forms/{selectable_form.slug}/test-it?token={settings.test_it_token}"
        select_forms.append({"label": label, "url": url})

    return render_template(
        "test_it.html",
        form=form,
        parameters=form_parameters(form),
        raw_subject=template.subject,
        raw_text=template.text_body,
        raw_html=template.html_body,
        raw_text_signature=template.text_signature,
        raw_html_signature=template.html_signature,
        preview_url=url_for("forms.post_test_it", form_slug=form.slug, token=token),
        send_url=url_for("forms.post_test_it_send", form_slug=form.slug, token=token),
        js_content_for_form_include=render_post_js(form, settings.public_base_url),
        html_content_for_form_include=render_form_html(form),
        json_content_for_form_include=render_form_json(form),
        select_forms=select_forms
    )


@forms_blueprint.post("/forms/<form_slug>/test-it")
def post_test_it(form_slug: str):
    """Render the email template with the posted values. Nothing is sent or queued."""
    require_test_token()
    form = load_form_or_404(form_slug)

    # print("==============================")
    # print(f"FORM {form_slug} IS THE FOLLOWING => {form}")
    # print("______________________________")
    values = posted_values(form)

    _, relays = load_configuration(
        current_settings().forms_file_path, current_settings().smtp_config_path, os.environ
    )
    from_address = relays[form.smtp_relay].from_address

    template = form.email_template or default_team_template(form)
    text_part, html_part = build_body_parts(template, form, values, with_copy_header=False)
    subject = one_line(render_email_part(template.subject, values, "", is_html=False))
    if html_part is None:
        html_part = "<pre>" + html.escape(text_part or "") + "</pre>"

    # send_to: List[str] = field(default_factory=list)
    # bcc_to: List[str] = field(default_factory=list)
    # send_to_field_slug:

    print(form.fields)
    print(values)
    recipient_email = values[form.send_to_field_slug]
    subject_banner = (
        '<div style="font-family: sans-serif; padding: 0 0 10px 0; border-bottom: 1px solid #ccc;">'
        f"From: {from_address}<br/>"
        f"To: <b>{recipient_email}</b><br/>"
        f"CC:  {','.join(to for to in form.send_to)}<br/>"
        f"BCC: {','.join(to for to in form.bcc_to)}<br/>"
        f"Objet : <b>{html.escape(subject)}</b></div>"
    )
    return Response(subject_banner + html_part, mimetype="text/html")


@forms_blueprint.post("/forms/<form_slug>/test-it/send")
def post_test_it_send(form_slug: str):
    """Really send the test emails: the team copy, and optionally the submitter email."""
    require_test_token()
    form = load_form_or_404(form_slug)
    include_submitter = request.form.get("also_send_to_recipient", "") in ("on", "true", "1")
    values = posted_values(form)
    # Same rules as the public entry point: a submission that would be refused is not sent.
    check = check_submission(form, values)
    if check.errors:
        return json_error(400, check.errors)
    try:
        results = send_test_emails(current_settings(), form.slug, check.cleaned_values, include_submitter)
    except FormsConfigError as error:
        return json_error(500, error.errors)
    return jsonify({"results": results})
