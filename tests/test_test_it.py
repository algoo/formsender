from html import unescape
import pytest
from fakeredis import FakeRedis
from rq import Queue

from formsender import create_app, tasks


@pytest.fixture
def sent_messages(monkeypatch):
    messages = []
    monkeypatch.setattr(tasks, "send_message", lambda configuration, message: messages.append(message))
    return messages


def build_client(settings):
    queue = Queue(connection=FakeRedis(), is_async=False)
    return create_app(settings=settings, queue=queue).test_client()


VALID = "/forms/demo_contact/test-it?token=test-token"
PREVIEW_VALUES = {"name": "Ada", "email": "ada@example.com", "message": "Hi"}


def test_get_page_requires_a_valid_token(settings):
    client = build_client(settings)

    assert client.get("/forms/demo_contact/test-it").status_code == 403
    assert client.get("/forms/demo_contact/test-it?token=wrong").status_code == 403


def test_disabled_when_no_token_is_configured(settings):
    client = build_client(type(settings)(**dict(settings.__dict__, test_it_token="")))

    assert client.get("/forms/demo_contact/test-it?token=").status_code == 403
    assert client.post("/forms/demo_contact/test-it?token=", data=PREVIEW_VALUES).status_code == 403


def test_token_is_checked_before_the_form_lookup(settings):
    client = build_client(settings)

    assert client.get("/forms/nope/test-it?token=wrong").status_code == 403


def test_get_page_shows_fields_preview_and_raw_templates(settings):
    response = build_client(settings).get(VALID)

    assert response.status_code == 200
    assert response.mimetype == "text/html"
    html = response.get_data(as_text=True)
    assert 'name="name"' in html and 'name="email"' in html and 'name="message"' in html
    assert 'name="website"' not in html  # honeypot stays hidden
    assert '<iframe id="preview"' in html
    assert 'name="also_send_to_recipient"' in html
    assert 'id="view-button"' in html
    assert "Send a test email</button>" in html
    # form parameters below the buttons
    assert "<td>send_to</td>" in html and "contact@domain.tld" in html
    assert "<td>bcc_to</td>" in html and "bcc@domain.tld" in html
    assert "<td>mode</td>" in html and "<code>async</code>" in html
    assert "<td>fields</td>" not in html  # shown in its own panel
    # raw templates, shown unrendered
    assert "Merci {{ name }}" in html
    assert "{{ FIELDS }}" in html
    # copyable placeholders for every visible field
    assert 'code onclick="copyTextContent(this)">{{ name }}</code>' in html
    assert 'code onclick="copyTextContent(this)">{{ email }}</code>' in html
    assert 'code onclick="copyTextContent(this)">{{ message }}</code>' in html
    assert 'code onclick="copyTextContent(this)">{{ website }}</code>' not in html  # honeypot is not offered


def test_post_renders_the_email_template_with_the_values(settings, sent_messages):
    response = build_client(settings).post(VALID, data=PREVIEW_VALUES)

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Merci Ada" in body
    assert "Bonjour Ada" in body
    assert "ada@example.com" in body


def test_post_never_sends_or_queues_email(settings, sent_messages):
    build_client(settings).post(VALID, data=PREVIEW_VALUES)

    assert sent_messages == []


def test_post_escapes_submitted_values(settings):
    response = build_client(settings).post(VALID, data={"name": "<script>x</script>"})

    body = response.get_data(as_text=True)
    assert "<script>x</script>" not in body
    assert "&lt;script&gt;" in body


def test_post_requires_a_valid_token(settings, sent_messages):
    client = build_client(settings)

    assert client.post("/forms/demo_contact/test-it?token=wrong", data=PREVIEW_VALUES).status_code == 403
    assert sent_messages == []


def test_unknown_form_returns_404_with_valid_token(settings):
    client = build_client(settings)

    assert client.get("/forms/nope/test-it?token=test-token").status_code == 404
    assert client.post("/forms/nope/test-it?token=test-token", data={}).status_code == 404


SEND = "/forms/demo_contact/test-it/send?token=test-token"


def test_send_requires_a_valid_token(settings, sent_messages):
    response = build_client(settings).post("/forms/demo_contact/test-it/send?token=wrong", data=PREVIEW_VALUES)

    assert response.status_code == 403
    assert sent_messages == []


def test_send_sends_team_copy_to_send_to_and_bcc(settings, sent_messages):
    response = build_client(settings).post(SEND, data=PREVIEW_VALUES)

    assert response.status_code == 200
    assert [message["Subject"] for message in sent_messages] == ["[COPY] Merci Ada"]
    assert sent_messages[0]["To"] == "contact@domain.tld"
    assert sent_messages[0]["Bcc"] == "bcc@domain.tld"
    results = response.get_json()["results"]
    assert results == [{
        "kind": "test team copy", "status": "sent",
        "recipients": ["contact@domain.tld", "bcc@domain.tld"], "error": "",
    }]


def test_send_also_sends_to_the_form_recipient_when_checked(settings, sent_messages):
    response = build_client(settings).post(
        SEND, data=dict(PREVIEW_VALUES, also_send_to_recipient="on")
    )

    assert [message["Subject"] for message in sent_messages] == ["[COPY] Merci Ada", "Merci Ada"]
    assert sent_messages[1]["To"] == "ada@example.com"
    assert [result["kind"] for result in response.get_json()["results"]] == [
        "test team copy", "test submitter",
    ]


def test_send_refuses_an_empty_required_recipient_address(settings, sent_messages):
    response = build_client(settings).post(
        SEND, data={"name": "Ada", "email": "", "message": "Hi", "also_send_to_recipient": "on"}
    )

    assert response.status_code == 400
    assert "'Email professionnel' is required" in response.get_json()["errors"]
    assert sent_messages == []


def test_send_reports_failures_without_crashing(settings, monkeypatch):
    def broken_send(configuration, message):
        raise ConnectionError("smtp down")

    monkeypatch.setattr(tasks, "send_message", broken_send)

    response = build_client(settings).post(SEND, data=PREVIEW_VALUES)

    assert response.status_code == 200
    result = response.get_json()["results"][0]
    assert result["status"] == "failed"
    assert result["error"] == "smtp down"


CONSENT_FORMS_YAML = """
- slug: demo_contact
  mode: async
  smtp_relay: main
  label: Demande de démo
  send_to:
    - contact@domain.tld
  send_to_field_slug: email
  domains:
    - https://www.domain.tld
  fields:
    - slug: email
      label: Email
      required: true
      type: text
    - slug: accept_conditions
      label: Accepte les conditions
      required: true
      required_value: checked
      type: checkbox
  email_template:
    subject: "Merci"
    text_body: "Accord : {{ accept_conditions }}"
"""


@pytest.fixture
def consent_settings(settings, tmp_path):
    forms_path = tmp_path / "consent-forms.yml"
    forms_path.write_text(CONSENT_FORMS_YAML, encoding="utf-8")
    return type(settings)(**dict(settings.__dict__, forms_file_path=forms_path))


def test_test_page_renders_a_checkbox_for_checkbox_fields(consent_settings):
    html = build_client(consent_settings).get(VALID).get_data(as_text=True)

    assert '<input type="checkbox" id="accept_conditions" name="accept_conditions" value="checked">' in html
    assert 'name="email"' in html


def test_test_page_json_and_integration_include_the_checkbox(consent_settings):
    html = unescape(build_client(consent_settings).get(VALID).get_data(as_text=True))

    assert '"required_value": "checked"' in html
    assert 'name="accept_conditions" value="checked" required' in html


def test_preview_shows_not_checked_when_the_box_is_not_ticked(consent_settings):
    response = build_client(consent_settings).post(
        "/forms/demo_contact/test-it?token=test-token",
        data={"email": "ada@example.com"},
    )

    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Accord : not-checked" in body


def test_preview_shows_checked_when_the_box_is_ticked(consent_settings):
    response = build_client(consent_settings).post(
        "/forms/demo_contact/test-it?token=test-token",
        data={"email": "ada@example.com", "accept_conditions": "checked"},
    )

    assert "Accord : checked" in response.get_data(as_text=True)


def test_send_refuses_when_a_required_checkbox_is_not_checked(consent_settings, sent_messages):
    response = build_client(consent_settings).post(
        "/forms/demo_contact/test-it/send?token=test-token",
        data={"email": "ada@example.com"},  # the checkbox is not ticked
    )

    assert response.status_code == 400
    assert response.get_json()["errors"] == ["'Accepte les conditions' is required"]
    assert sent_messages == []


def test_send_goes_ahead_when_the_required_checkbox_is_ticked(consent_settings, sent_messages):
    response = build_client(consent_settings).post(
        "/forms/demo_contact/test-it/send?token=test-token",
        data={"email": "ada@example.com", "accept_conditions": "checked"},
    )

    assert response.status_code == 200
    assert len(sent_messages) == 1
