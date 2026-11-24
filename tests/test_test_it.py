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
    assert "Test</button>" in html
    # form parameters below the buttons
    assert "<h3>Parameters</h3>" in html
    assert "<td>send_to</td>" in html and "contact@algoo.fr" in html
    assert "<td>bcc_to</td>" in html and "archive@algoo.fr" in html
    assert "<td>from_address</td>" in html and "<b>noreply@algoo.fr</b>" in html
    assert "<td>mode</td>" in html and "<b>async</b>" in html
    assert "<td>domains</td>" in html and "<b>https://www.algoo.fr</b>" in html
    assert "<td>fields</td>" not in html  # shown in its own panel
    # raw templates, shown unrendered
    assert "Merci {{ name }}" in html
    assert "{{ FIELDS }}" in html
    # copyable placeholders for every visible field
    assert 'data-copy="{{ name }}"' in html
    assert 'data-copy="{{ email }}"' in html
    assert 'data-copy="{{ message }}"' in html
    assert 'data-copy="{{ website }}"' not in html  # honeypot is not offered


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
    assert sent_messages[0]["To"] == "contact@algoo.fr"
    assert sent_messages[0]["Bcc"] == "archive@algoo.fr"
    results = response.get_json()["results"]
    assert results == [{
        "kind": "test team copy", "status": "sent",
        "recipients": ["contact@algoo.fr", "archive@algoo.fr"], "error": "",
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


def test_submitter_is_skipped_without_a_recipient_address(settings, sent_messages):
    response = build_client(settings).post(
        SEND, data={"name": "Ada", "email": "", "message": "Hi", "also_send_to_recipient": "on"}
    )

    submitter = response.get_json()["results"][1]
    assert submitter["status"] == "skipped"
    assert len(sent_messages) == 1


def test_send_reports_failures_without_crashing(settings, monkeypatch):
    def broken_send(configuration, message):
        raise ConnectionError("smtp down")

    monkeypatch.setattr(tasks, "send_message", broken_send)

    response = build_client(settings).post(SEND, data=PREVIEW_VALUES)

    assert response.status_code == 200
    result = response.get_json()["results"][0]
    assert result["status"] == "failed"
    assert result["error"] == "smtp down"
