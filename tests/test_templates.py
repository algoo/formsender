from pathlib import Path

from formsender.loader import load_configuration, load_forms_file


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_shipped_forms_template_is_valid():
    forms = load_forms_file(PROJECT_ROOT / "forms.yml.tmpl")

    assert [form.slug for form in forms] == ["demo_contact"]
    assert forms[0].honeypot_slug == "website"


def test_shipped_smtp_template_matches_shipped_forms_template():
    forms, relays = load_configuration(
        PROJECT_ROOT / "forms.yml.tmpl",
        PROJECT_ROOT / "smtp.yml.tmpl",
        {"SMTP_PASSWORD_DEFAULT": "placeholder"},
    )

    assert forms[0].smtp_relay in relays
