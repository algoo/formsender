from formsender.loader import find_form, load_forms_file
from formsender.rendering import (
    render_email_part,
    render_fields_html,
    render_fields_text,
    render_form_html,
    render_post_js,
)


def demo_form(forms_file):
    return find_form(load_forms_file(forms_file), "demo_contact")


VALUES = {"name": "Ada <b>", "email": "ada@example.com", "website": "", "message": "Hello"}


def test_text_fields_list_skips_honeypot_and_uses_labels(forms_file):
    form = demo_form(forms_file)

    text = render_fields_text(form, VALUES)

    assert text == (
        "- Nom: Ada <b>\n"
        "- Email professionnel: ada@example.com\n"
        "- Votre message: Hello"
    )


def test_html_fields_list_escapes_labels_and_values(forms_file):
    form = demo_form(forms_file)

    html = render_fields_html(form, VALUES)

    assert html.startswith("<ul>")
    assert "<li>Nom: <b>Ada &lt;b&gt;</b></li>" in html
    assert "Site web" not in html


def test_text_template_replaces_fields_and_empties_unknown_slugs(forms_file):
    form = demo_form(forms_file)

    rendered = render_email_part(
        "Bonjour {{ name }} / {{ unknown }}\n{{ FIELDS }}",
        VALUES,
        render_fields_text(form, VALUES),
        is_html=False,
    )

    assert rendered.startswith("Bonjour Ada <b> / \n- Nom: Ada <b>")


def test_html_template_escapes_values_but_keeps_fields_markup(forms_file):
    form = demo_form(forms_file)

    rendered = render_email_part(
        "<h1>{{ name }}</h1>{{ FIELDS }}",
        VALUES,
        render_fields_html(form, VALUES),
        is_html=True,
    )

    assert "<h1>Ada &lt;b&gt;</h1>" in rendered
    assert "<li>Nom: <b>Ada &lt;b&gt;</b></li>" in rendered


def test_subject_is_rendered_without_escaping(forms_file):
    form = demo_form(forms_file)

    rendered = render_email_part(form.email_template.subject, VALUES, "", is_html=False)

    assert rendered == "Merci Ada <b>"


def test_form_html_contains_fields_and_hidden_honeypot(forms_file):
    form = demo_form(forms_file)

    html = render_form_html(form)

    assert 'name="name"' in html
    assert 'name="email"' in html
    assert 'required' in html
    assert 'style="display: none"' in html
    assert 'name="website"' in html
    assert "postForm(this.form)" in html


def test_post_js_uses_entry_url_and_is_safe_to_embed(forms_file):
    form = demo_form(forms_file)

    script = render_post_js(form, "https://forms.domain.tld")

    assert 'const FORM_ENDPOINT = "https://forms.domain.tld/forms/demo_contact/entry";' in script
    assert "function postForm(form)" in script
    assert "alert(" in script


def test_required_fields_get_an_asterisk_in_their_label():
    from formsender.loader import parse_forms
    from formsender.rendering import render_form_html

    form = parse_forms([{
        "slug": "f", "mode": "async", "smtp_relay": "main", "domains": ["*"],
        "fields": [
            {"slug": "name", "label": "Nom", "required": True},
            {"slug": "phone", "label": "Téléphone"},
        ],
    }])[0]

    html = render_form_html(form)

    assert '<label for="name">\n    Nom *' in html
    assert '<label for="phone">\n    Téléphone' in html


def consent_form(required, required_value):
    from formsender.loader import parse_forms

    checkbox = {"slug": "accept", "label": "Accepte", "type": "checkbox", "required": required}
    if required_value is not None:
        checkbox["required_value"] = required_value
    return parse_forms([{
        "slug": "consent", "mode": "async", "smtp_relay": "main", "domains": ["*"],
        "fields": [checkbox],
    }])[0]


def test_required_checked_checkbox_is_rendered_with_html_required():
    from formsender.rendering import render_form_html

    html = render_form_html(consent_form(required=True, required_value="checked"))

    assert '<input type="checkbox" id="accept" name="accept" value="checked" required>' in html
    assert "Accepte *" in html


def test_required_not_checked_checkbox_has_no_html_required_attribute():
    from formsender.rendering import render_form_html

    html = render_form_html(consent_form(required=True, required_value="not-checked"))

    assert '<input type="checkbox" id="accept" name="accept" value="checked">' in html
    assert "required>" not in html  # enforced server-side only


def test_optional_checkbox_is_rendered_without_required():
    from formsender.rendering import render_form_html

    html = render_form_html(consent_form(required=False, required_value=None))

    assert '<input type="checkbox" id="accept" name="accept" value="checked">' in html
    assert "required" not in html


def test_text_and_html_lists_show_checkbox_values_as_checked_or_not_checked():
    from formsender.rendering import render_fields_html, render_fields_text

    form = consent_form(required=False, required_value=None)

    assert render_fields_text(form, {"accept": "checked"}) == "- Accepte: checked"
    assert render_fields_text(form, {"accept": "not-checked"}) == "- Accepte: not-checked"
    assert "<li>Accepte: <b>not-checked</b></li>" in render_fields_html(form, {"accept": "not-checked"})


def test_checkbox_placeholder_renders_its_value_in_emails():
    from formsender.rendering import render_email_part

    form = consent_form(required=False, required_value=None)

    rendered = render_email_part("Accord : {{ accept }}", {"accept": "not-checked"}, "", is_html=False)

    assert rendered == "Accord : not-checked"


def test_post_js_always_sends_checkbox_values_explicitly():
    from formsender.rendering import render_post_js

    script = render_post_js(consent_form(required=False, required_value=None), "https://forms.domain.tld")

    assert 'form.querySelectorAll(\'input[type="checkbox"]\')' in script
    assert 'payload[box.name] = box.checked ? "checked" : "not-checked";' in script
