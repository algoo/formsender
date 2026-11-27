from formsender.loader import find_form, load_forms_file
from formsender.mailer import (
    COPY_HEADER_HTML,
    COPY_HEADER_TEXT,
    build_submitter_message,
    build_team_message,
)


def demo_form(forms_file):
    return find_form(load_forms_file(forms_file), "demo_contact")


VALUES = {"name": "Ada", "email": "ada@example.com", "website": "", "message": "Hi"}


def test_submitter_message_is_sent_to_the_field_value(forms_file):
    form = demo_form(forms_file)

    message = build_submitter_message(form, VALUES, "noreply@domain.tld")

    assert message["To"] == "ada@example.com"
    assert message["Subject"] == "Merci Ada"
    assert message.get_body(("plain",)).get_content().startswith("Bonjour Ada !")
    assert message.get_body(("html",)) is not None


def test_submitter_message_is_skipped_without_send_to_field_value(forms_file):
    form = demo_form(forms_file)

    assert build_submitter_message(form, dict(VALUES, email=""), "noreply@domain.tld") is None


def test_submitter_message_is_skipped_without_template(forms_file):
    form = demo_form(forms_file)
    form.email_template = None

    assert build_submitter_message(form, VALUES, "noreply@domain.tld") is None


def test_team_copy_has_prefixed_subject_header_and_bcc(forms_file):
    form = demo_form(forms_file)

    message = build_team_message(form, VALUES, "noreply@domain.tld")

    assert message["To"] == "contact@domain.tld"
    assert message["Bcc"] == "bcc@domain.tld"
    assert message["Subject"] == "[COPY] Merci Ada"
    plain = message.get_body(("plain",)).get_content()
    assert plain.startswith(COPY_HEADER_TEXT + "\n")
    assert "- Nom: Ada" in plain
    html = message.get_body(("html",)).get_content()
    assert COPY_HEADER_HTML in html
    assert "background-color: orange" in html


def test_team_copy_uses_default_template_without_email_template(forms_file):
    form = demo_form(forms_file)
    form.email_template = None

    message = build_team_message(form, VALUES, "noreply@domain.tld")

    assert message["Subject"] == "[COPY] Demande de démo"
    assert "- Email professionnel: ada@example.com" in message.get_body(("plain",)).get_content()


def test_team_copy_is_skipped_without_recipients(forms_file):
    form = demo_form(forms_file)
    form.send_to = []
    form.bcc_to = []

    assert build_team_message(form, VALUES, "noreply@domain.tld") is None


def test_team_copy_without_text_body_only_has_html(forms_file):
    form = demo_form(forms_file)
    form.email_template.text_body = None

    message = build_team_message(form, VALUES, "noreply@domain.tld")

    assert message.get_body(("plain",)) is None
    assert COPY_HEADER_HTML in message.get_body(("html",)).get_content()
