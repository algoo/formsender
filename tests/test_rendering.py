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

    script = render_post_js(form, "https://forms.algoo.fr")

    assert 'const FORM_ENDPOINT = "https://forms.algoo.fr/forms/demo_contact/entry";' in script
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

    assert '<label for="name">Nom *</label>' in html
    assert '<label for="phone">Téléphone</label>' in html
