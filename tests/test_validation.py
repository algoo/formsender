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


def consent_form(required=True, required_value="checked"):
    """A form with a name and a checkbox, built inline so the shared sample stays unchanged."""
    from formsender.loader import parse_forms

    checkbox = {"slug": "accept", "label": "Accepte les conditions", "type": "checkbox"}
    if required:
        checkbox["required"] = True
    if required_value is not None:
        checkbox["required_value"] = required_value
    return parse_forms([{
        "slug": "consent", "mode": "async", "smtp_relay": "main", "domains": ["*"],
        "fields": [{"slug": "name", "label": "Nom"}, checkbox],
    }])[0]


def test_unticked_checkbox_is_always_present_as_not_checked():
    form = consent_form(required=False, required_value=None)

    result = check_submission(form, {"name": "Ada"})  # browsers omit unticked boxes

    assert result.cleaned_values["accept"] == "not-checked"


def test_ticked_checkbox_is_stored_as_checked():
    form = consent_form(required=False, required_value=None)

    for ticked in ("checked", "on", "true", "1", True):
        result = check_submission(form, {"name": "Ada", "accept": ticked})
        assert result.cleaned_values["accept"] == "checked", ticked


def test_explicit_false_or_unknown_checkbox_value_is_not_checked():
    form = consent_form(required=False, required_value=None)

    for unticked in ("not-checked", "false", "", False):
        result = check_submission(form, {"name": "Ada", "accept": unticked})
        assert result.cleaned_values["accept"] == "not-checked", unticked


def test_required_checked_checkbox_must_be_ticked():
    form = consent_form(required=True, required_value="checked")

    unticked = check_submission(form, {"name": "Ada"})
    ticked = check_submission(form, {"name": "Ada", "accept": "checked"})

    assert unticked.errors == ["'Accepte les conditions' is required"]
    assert ticked.errors == []


def test_required_not_checked_checkbox_must_be_unticked():
    form = consent_form(required=True, required_value="not-checked")

    unticked = check_submission(form, {"name": "Ada"})
    ticked = check_submission(form, {"name": "Ada", "accept": "checked"})

    assert unticked.errors == []
    assert ticked.errors == ["'Accepte les conditions' must not be checked"]


def test_optional_checkbox_never_causes_an_error():
    form = consent_form(required=False, required_value=None)

    assert check_submission(form, {"name": "Ada"}).errors == []
    assert check_submission(form, {"name": "Ada", "accept": "checked"}).errors == []


def test_checkbox_value_must_still_be_a_string_or_boolean():
    form = consent_form(required=False, required_value=None)

    result = check_submission(form, {"name": "Ada", "accept": ["checked"]})

    assert "'Accepte les conditions' must be text" in result.errors
