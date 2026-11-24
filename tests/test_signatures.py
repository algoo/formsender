from fakeredis import FakeRedis
from rq import Queue

from formsender import create_app
from formsender.loader import parse_forms
from formsender.mailer import build_body_parts, build_team_message, html_to_text


VALUES = {"name": "Ada"}


def form_with_template(**template):
    base = {"subject": "Hi {{ name }}", "text_body": "Hello {{ name }}", "html_body": "<p>Hello {{ name }}</p>"}
    base.update(template)
    return parse_forms([{
        "slug": "f", "mode": "async", "smtp_relay": "main", "domains": ["*"],
        "send_to": ["team@algoo.fr"],
        "fields": [{"slug": "name"}], "email_template": base,
    }])[0]


def parts_of(form):
    return build_body_parts(form.email_template, form, VALUES, with_copy_header=False)


def test_both_signatures_go_to_their_own_part():
    form = form_with_template(text_signature="-- \nDamien", html_signature="<b>Damien</b>")

    text_part, html_part = parts_of(form)

    assert text_part.endswith("Hello Ada\n\n-- \nDamien\n")
    assert html_part.endswith("<p>Hello Ada</p>\n<b>Damien</b>")


def test_text_only_signature_goes_in_a_moz_signature_pre_node():
    form = form_with_template(text_signature="Damien <damien@algoo.fr> & co")

    text_part, html_part = parts_of(form)

    assert text_part.endswith("Hello Ada\n\nDamien <damien@algoo.fr> & co\n")
    assert html_part.endswith(
        '<pre class="moz-signature" cols="72">Damien &lt;damien@algoo.fr&gt; &amp; co</pre>'
    )


def test_text_only_signature_message_is_a_plain_alternative():
    form = form_with_template(text_signature="Damien")

    message = build_team_message(form, VALUES, "noreply@algoo.fr")

    assert message.get_content_type() == "multipart/alternative"
    assert [part.get_content_type() for part in message.get_payload()] == ["text/plain", "text/html"]
    assert 'class="moz-signature"' in message.get_body(("html",)).get_content()


def test_html_only_signature_is_converted_to_text_for_the_text_part():
    form = form_with_template(html_signature="<p><b>Damien</b> ACCORSI<br>Email : damien@algoo.fr</p>")

    text_part, html_part = parts_of(form)

    assert text_part.endswith("Hello Ada\n\nDamien ACCORSI\nEmail : damien@algoo.fr\n")
    assert html_part.endswith("<p><b>Damien</b> ACCORSI<br>Email : damien@algoo.fr</p>")


def test_no_signature_leaves_the_bodies_unchanged():
    form = form_with_template()

    text_part, html_part = parts_of(form)

    assert text_part == "Hello Ada"
    assert html_part == "<p>Hello Ada</p>"


def test_signature_is_dedented_from_yaml_block():
    form = parse_forms([{
        "slug": "f", "mode": "async", "smtp_relay": "main", "domains": ["*"],
        "fields": [{"slug": "name"}],
        "email_template": {
            "subject": "s", "text_body": "body",
            "text_signature": "    -- \n    Damien\n    --\n",
        },
    }])[0]

    assert form.email_template.text_signature == "-- \nDamien\n--"


def test_leading_delimiter_is_kept_in_signatures():
    form = parse_forms([{
        "slug": "f", "mode": "async", "smtp_relay": "main", "domains": ["*"],
        "fields": [{"slug": "name"}],
        "email_template": {
            "subject": "s", "text_body": "body", "html_body": "<p>body</p>",
            "text_signature": "-- \nDamien\n--", "html_signature": "-- <b>Damien</b>",
        },
    }])[0]

    assert form.email_template.text_signature == "-- \nDamien\n--"
    assert form.email_template.html_signature == "-- <b>Damien</b>"


def test_html_to_text_strips_tags_and_keeps_lines():
    text = html_to_text(
        "<div><b>Damien</b></div><p>Email :  <a href='mailto:d@x.fr'>d@x.fr</a></p>"
        "<style>p {}</style><p>Tél. 09</p>"
    )

    assert text == "Damien\nEmail : d@x.fr\nTél. 09"


def test_signature_is_shown_on_the_test_page(settings):
    client = create_app(settings=settings, queue=Queue(connection=FakeRedis(), is_async=False)).test_client()
    html = client.get("/forms/demo_contact/test-it?token=test-token").get_data(as_text=True)

    assert "<h3>Text signature</h3>" in html
    assert "<h3>HTML signature</h3>" in html
