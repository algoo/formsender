import pytest

from formsender.loader import FormsConfigError, find_form, load_forms_file, parse_forms


def test_loads_sample_form_with_all_properties(forms_file):
    forms = load_forms_file(forms_file)

    form = find_form(forms, "demo_contact")
    assert form.label == "Demande de démo"
    assert form.send_to == ["contact@domain.tld"]
    assert form.bcc_to == ["bcc@domain.tld"]
    assert form.send_to_field_slug == "email"
    assert form.domains == ["https://www.domain.tld"]
    assert form.honeypot_slug == "website"
    assert [field.slug for field in form.fields] == ["name", "email", "website", "message"]
    assert form.email_template.subject == "Merci {{ name }}"
    assert "{{ FIELDS }}" in form.email_template.text_body


def test_field_defaults_are_applied():
    forms = parse_forms([
        {
            "slug": "minimal",
            "mode": "async", "smtp_relay": "main", "domains": ["*"],
            "fields": [{"slug": "name"}],
        }
    ])

    field = forms[0].fields[0]
    assert field.label == ""
    assert field.required is False
    assert field.type == "text"
    assert field.help == ""
    assert forms[0].send_to == []
    assert forms[0].bcc_to == []
    assert forms[0].send_to_label == ""
    assert forms[0].send_to_field_slug == ""
    assert forms[0].email_template is None


def test_email_template_text_body_is_dedented():
    forms = parse_forms([
        {
            "slug": "indented",
            "mode": "async", "smtp_relay": "main", "domains": ["*"],
            "fields": [{"slug": "name"}],
            "email_template": {
                "subject": "Hi",
                "text_body": "    Line one\n      indented\n    Line two\n",
            },
        }
    ])

    assert forms[0].email_template.text_body == "Line one\n  indented\nLine two\n"


def test_missing_email_template_parts_are_none_or_empty():
    forms = parse_forms([
        {
            "slug": "html_only",
            "mode": "async", "smtp_relay": "main", "domains": ["*"],
            "fields": [{"slug": "name"}],
            "email_template": {"html_body": "<p>Hi</p>"},
        }
    ])

    template = forms[0].email_template
    assert template.text_body is None
    assert template.html_body == "<p>Hi</p>"
    assert template.subject == ""


def test_duplicate_form_slugs_are_reported():
    with pytest.raises(FormsConfigError) as error:
        parse_forms([
            {"slug": "same", "mode": "async", "smtp_relay": "main", "domains": ["*"], "fields": [{"slug": "a"}]},
            {"slug": "same", "mode": "async", "smtp_relay": "main", "domains": ["*"], "fields": [{"slug": "b"}]},
        ])

    assert any("duplicate form slug 'same'" in message for message in error.value.errors)


def test_duplicate_field_slugs_are_reported():
    with pytest.raises(FormsConfigError) as error:
        parse_forms([
            {"slug": "dup", "mode": "async", "smtp_relay": "main", "domains": ["*"], "fields": [{"slug": "a"}, {"slug": "a"}]},
        ])

    assert any("duplicate field slug 'a'" in message for message in error.value.errors)


def test_missing_slugs_are_reported():
    with pytest.raises(FormsConfigError) as error:
        parse_forms([{"mode": "async", "smtp_relay": "main", "domains": ["*"], "fields": [{"label": "No slug"}]}])

    messages = " ".join(error.value.errors)
    assert "form is missing 'slug'" in messages
    assert "field is missing 'slug'" in messages


def test_unsupported_field_type_is_reported():
    with pytest.raises(FormsConfigError, match="unsupported type 'number'"):
        parse_forms([
            {"slug": "f", "mode": "async", "smtp_relay": "main", "domains": ["*"], "fields": [{"slug": "age", "type": "number"}]},
        ])


def test_send_to_field_slug_must_reference_a_field():
    with pytest.raises(FormsConfigError, match="send_to_field_slug 'email' does not match"):
        parse_forms([
            {
                "slug": "f",
                "mode": "async", "smtp_relay": "main", "domains": ["*"],
                "send_to_field_slug": "email",
                "fields": [{"slug": "name"}],
            }
        ])


def test_honeypot_must_reference_a_field_and_not_be_required():
    with pytest.raises(FormsConfigError, match="honeypot 'website' does not match"):
        parse_forms([
            {"slug": "f", "mode": "async", "smtp_relay": "main", "domains": ["*"], "honeypot": "website", "fields": [{"slug": "name"}]}
        ])

    with pytest.raises(FormsConfigError, match="honeypot field 'website' cannot be required"):
        parse_forms([
            {
                "slug": "f",
                "mode": "async", "smtp_relay": "main", "domains": ["*"],
                "honeypot": "website",
                "fields": [{"slug": "website", "required": True}],
            }
        ])


def test_domains_are_required():
    with pytest.raises(FormsConfigError, match="domains"):
        parse_forms([{"slug": "f", "fields": [{"slug": "name"}]}])


def test_invalid_email_address_is_reported():
    with pytest.raises(FormsConfigError, match="not-an-address"):
        parse_forms([
            {
                "slug": "f",
                "mode": "async", "smtp_relay": "main", "domains": ["*"],
                "send_to": ["not-an-address"],
                "fields": [{"slug": "name"}],
            }
        ])


def test_top_level_must_be_a_list():
    with pytest.raises(FormsConfigError, match="list of forms"):
        parse_forms({"slug": "single"})


def test_required_must_be_a_boolean():
    with pytest.raises(FormsConfigError, match="'required' must be true or false"):
        parse_forms([
            {"slug": "f", "mode": "async", "smtp_relay": "main", "domains": ["*"], "fields": [{"slug": "name", "required": "yes please"}]}
        ])


def test_mode_is_required():
    with pytest.raises(FormsConfigError, match="'mode' is required"):
        parse_forms([{"slug": "f", "domains": ["*"], "fields": [{"slug": "name"}]}])


def test_mode_must_be_sync_or_async():
    with pytest.raises(FormsConfigError, match="unsupported mode 'later'"):
        parse_forms([
            {"slug": "f", "mode": "later", "domains": ["*"], "fields": [{"slug": "name"}]}
        ])


def test_mode_is_loaded():
    sync_form, async_form = parse_forms([
        {"slug": "s", "mode": "sync", "smtp_relay": "main", "domains": ["*"], "fields": [{"slug": "name"}]},
        {"slug": "a", "mode": "async", "smtp_relay": "main", "domains": ["*"], "fields": [{"slug": "name"}]},
    ])

    assert sync_form.mode == "sync"
    assert async_form.mode == "async"


def checkbox_field(**overrides):
    field = {"slug": "accept", "label": "Accepte", "type": "checkbox"}
    field.update(overrides)
    return field


def parse_one_field(field):
    return parse_forms([{
        "slug": "f", "mode": "async", "smtp_relay": "main", "domains": ["*"],
        "fields": [field],
    }])[0].fields[0]


def test_required_checkbox_keeps_its_required_value():
    field = parse_one_field(checkbox_field(required=True, required_value="checked"))

    assert field.type == "checkbox"
    assert field.required_value == "checked"


def test_not_checked_is_accepted_as_required_value():
    field = parse_one_field(checkbox_field(required=True, required_value="not-checked"))

    assert field.required_value == "not-checked"


def test_required_checkbox_without_required_value_is_rejected():
    with pytest.raises(FormsConfigError) as error:
        parse_one_field(checkbox_field(required=True))

    assert "'required_value' is required for a required checkbox" in error.value.errors[0]


def test_unsupported_required_value_is_rejected():
    with pytest.raises(FormsConfigError) as error:
        parse_one_field(checkbox_field(required=True, required_value="yes"))

    assert "unsupported required_value 'yes'" in error.value.errors[0]


def test_unquoted_yaml_boolean_is_rejected_as_required_value():
    # YAML reads an unquoted 'true' as a boolean, which is not a valid required_value.
    with pytest.raises(FormsConfigError) as error:
        parse_one_field(checkbox_field(required=True, required_value=True))

    assert "'required_value' must be text" in error.value.errors[0]


def test_required_value_without_required_is_rejected():
    with pytest.raises(FormsConfigError) as error:
        parse_one_field(checkbox_field(required=False, required_value="checked"))

    assert "only applies when 'required' is true" in error.value.errors[0]


def test_required_value_on_a_non_checkbox_field_is_rejected():
    with pytest.raises(FormsConfigError) as error:
        parse_one_field({"slug": "name", "required": True, "required_value": "checked"})

    assert "only supported for checkbox fields" in error.value.errors[0]


def test_optional_checkbox_has_no_required_value():
    field = parse_one_field(checkbox_field())

    assert field.required_value is None
