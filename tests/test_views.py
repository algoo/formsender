import pytest
from fakeredis import FakeRedis
from rq import Queue

from formsender import create_app, tasks

from conftest import export_settings_to_environment


@pytest.fixture
def client(settings, monkeypatch):
    export_settings_to_environment(settings, monkeypatch)
    sent_messages = []
    monkeypatch.setattr(tasks, "send_message", lambda configuration, message: sent_messages.append(message))
    queue = Queue(connection=FakeRedis(), is_async=False)
    application = create_app(settings=settings, queue=queue)
    application.config["TESTING"] = True
    application.sent_messages = sent_messages
    return application.test_client()


ALLOWED_ORIGIN = {"Origin": "https://www.domain.tld"}
VALID_BODY = {"name": "Ada", "email": "ada@example.com", "message": "Hi"}


def test_get_form_returns_json_structure(client):
    response = client.get("/forms/demo_contact")

    assert response.status_code == 200
    data = response.get_json()
    assert data["slug"] == "demo_contact"
    assert data["label"] == "Demande de démo"
    assert [field["slug"] for field in data["fields"]] == ["name", "email", "website", "message"]


def test_get_unknown_form_returns_404(client):
    assert client.get("/forms/nope").status_code == 404


def test_get_form_html_returns_html_form(client):
    response = client.get("/forms/demo_contact/html")

    assert response.status_code == 200
    assert response.mimetype == "text/html"
    assert b'name="name"' in response.data


def test_get_form_js_returns_javascript(client):
    response = client.get("/forms/demo_contact/js")

    assert response.status_code == 200
    assert response.mimetype in ("text/javascript", "application/javascript")
    assert b"function postForm(form)" in response.data


def test_entry_accepts_allowed_origin_and_sends_emails(client):
    response = client.post(
        "/forms/demo_contact/entry", json=VALID_BODY, headers=ALLOWED_ORIGIN
    )

    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == "https://www.domain.tld"
    subjects = [message["Subject"] for message in client.application.sent_messages]
    assert subjects == ["Merci Ada", "[COPY] Merci Ada"]


def test_entry_rejects_origin_not_in_domains(client):
    response = client.post(
        "/forms/demo_contact/entry", json=VALID_BODY, headers={"Origin": "https://evil.example"}
    )

    assert response.status_code == 403
    assert client.application.sent_messages == []


def test_entry_rejects_missing_origin(client):
    response = client.post("/forms/demo_contact/entry", json=VALID_BODY)

    assert response.status_code == 403


def test_entry_returns_validation_errors(client):
    response = client.post(
        "/forms/demo_contact/entry", json={"name": ""}, headers=ALLOWED_ORIGIN
    )

    assert response.status_code == 400
    errors = response.get_json()["errors"]
    assert "'Nom' is required" in errors
    assert "'Email professionnel' is required" in errors
    assert client.application.sent_messages == []


def test_entry_rejects_non_json_body(client):
    response = client.post(
        "/forms/demo_contact/entry", data="name=Ada", headers=ALLOWED_ORIGIN
    )

    assert response.status_code == 400


def test_filled_honeypot_returns_200_and_sends_nothing(client):
    body = dict(VALID_BODY, website="http://spam.example")

    response = client.post("/forms/demo_contact/entry", json=body, headers=ALLOWED_ORIGIN)

    assert response.status_code == 200
    assert client.application.sent_messages == []


def test_entry_for_unknown_form_returns_404(client):
    response = client.post("/forms/nope/entry", json=VALID_BODY, headers=ALLOWED_ORIGIN)

    assert response.status_code == 404


def test_wildcard_domain_accepts_any_origin(settings, monkeypatch, tmp_path):
    forms_file = tmp_path / "open.yml"
    forms_file.write_text(
        "- slug: open\n  mode: async\n  smtp_relay: main\n  domains: ['*']\n  fields:\n    - slug: name\n", encoding="utf-8"
    )
    settings_open = type(settings)(**dict(settings.__dict__, forms_file_path=forms_file))
    queue = Queue(connection=FakeRedis(), is_async=False)
    application = create_app(settings=settings_open, queue=queue)

    response = application.test_client().post(
        "/forms/open/entry", json={"name": "Ada"}, headers={"Origin": "https://anywhere.example"}
    )

    assert response.status_code == 200


def test_preflight_options_returns_cors_headers(client):
    response = client.open(
        "/forms/demo_contact/entry",
        method="OPTIONS",
        headers={"Origin": "https://www.domain.tld", "Access-Control-Request-Method": "POST"},
    )

    assert response.status_code == 204
    assert response.headers["Access-Control-Allow-Origin"] == "https://www.domain.tld"
    assert "POST" in response.headers["Access-Control-Allow-Methods"]
    assert "Content-Type" in response.headers["Access-Control-Allow-Headers"]


def test_static_folder_is_served_when_configured(settings, tmp_path):
    static_folder = tmp_path / "static"
    static_folder.mkdir()
    (static_folder / "logo.txt").write_text("logo", encoding="utf-8")
    settings_static = type(settings)(**dict(settings.__dict__, static_folder_path=static_folder))
    application = create_app(
        settings=settings_static, queue=Queue(connection=FakeRedis(), is_async=False)
    )

    response = application.test_client().get("/static/logo.txt")

    assert response.status_code == 200
    assert response.data == b"logo"


class RecordingQueue:
    """Stands in for the RQ queue and records what would have been enqueued."""

    def __init__(self):
        self.enqueued = []

    def enqueue(self, function, *args):
        self.enqueued.append((function, args))


def build_client_for_forms(settings, tmp_path, forms_yaml, queue):
    forms_file = tmp_path / "modes.yml"
    forms_file.write_text(forms_yaml, encoding="utf-8")
    settings_modes = type(settings)(**dict(settings.__dict__, forms_file_path=forms_file))
    return create_app(settings=settings_modes, queue=queue).test_client()


def test_sync_form_delivers_inside_the_request(settings, monkeypatch, tmp_path):
    sent_messages = []
    monkeypatch.setattr(tasks, "send_message", lambda configuration, message: sent_messages.append(message))
    queue = RecordingQueue()
    client = build_client_for_forms(
        settings, tmp_path,
        "- slug: s\n  mode: sync\n  smtp_relay: main\n  send_to: ['recipient@domain.tld']\n  domains: ['*']\n  fields:\n    - slug: name\n",
        queue,
    )

    response = client.post("/forms/s/entry", json={"name": "Ada"})

    assert response.status_code == 200
    assert queue.enqueued == []
    assert len(sent_messages) == 1


def test_async_form_is_enqueued(settings, monkeypatch, tmp_path):
    sent_messages = []
    monkeypatch.setattr(tasks, "send_message", lambda configuration, message: sent_messages.append(message))
    queue = RecordingQueue()
    client = build_client_for_forms(
        settings, tmp_path,
        "- slug: a\n  mode: async\n  smtp_relay: main\n  domains: ['*']\n  fields:\n    - slug: name\n",
        queue,
    )

    response = client.post("/forms/a/entry", json={"name": "Ada"})

    assert response.status_code == 200
    assert [args[0] for _, args in queue.enqueued] == ["a"]
    assert sent_messages == []
