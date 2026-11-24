from formsender.loader import find_form, load_forms_file
from formsender.validation import check_submission


def demo_form(forms_file):
    return find_form(load_forms_file(forms_file), "demo_contact")


def test_valid_submission_returns_cleaned_values(forms_file):
    form = demo_form(forms_file)

    result = check_submission(form, {"name": " Ada ", "email": "ada@example.com", "message": "Hi"})

    assert result.errors == []
    assert result.is_honeypot_triggered is False
    assert result.cleaned_values == {
        "name": "Ada",
        "email": "ada@example.com",
        "website": "",
        "message": "Hi",
    }


def test_missing_required_fields_are_reported(forms_file):
    form = demo_form(forms_file)

    result = check_submission(form, {"name": "   "})

    assert "'Nom' is required" in result.errors
    assert "'Email professionnel' is required" in result.errors


def test_unknown_fields_are_dropped(forms_file):
    form = demo_form(forms_file)

    result = check_submission(
        form, {"name": "Ada", "email": "a@b.fr", "hacker": "<script>"}
    )

    assert "hacker" not in result.cleaned_values


def test_none_is_treated_as_empty_text(forms_file):
    form = demo_form(forms_file)

    result = check_submission(form, {"name": None, "email": "a@b.fr"})

    assert "'Nom' is required" in result.errors
    assert result.cleaned_values["name"] == ""


def test_non_text_value_is_rejected(forms_file):
    form = demo_form(forms_file)

    result = check_submission(form, {"name": ["Ada"], "email": "a@b.fr"})

    assert "'Nom' must be text" in result.errors


def test_filled_honeypot_is_detected_without_other_errors(forms_file):
    form = demo_form(forms_file)

    result = check_submission(form, {"website": "http://spam.example"})

    assert result.is_honeypot_triggered is True
    assert result.errors == []


def test_invalid_send_to_address_is_rejected(forms_file):
    form = demo_form(forms_file)

    result = check_submission(form, {"name": "Ada", "email": "not an address"})

    assert "'Email professionnel' must be a valid email address" in result.errors
