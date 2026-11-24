import pytest

from formsender import tasks


def test_delivery_sends_submitter_and_team_messages_and_logs_each(settings, monkeypatch):
    sent_messages = []
    monkeypatch.setattr(tasks, "send_message", lambda configuration, message: sent_messages.append(message))

    values = {"name": "Ada", "email": "ada@example.com", "website": "", "message": "Hi"}
    tasks.deliver_form_submission("demo_contact", values, settings=settings)

    assert [message["Subject"] for message in sent_messages] == ["Merci Ada", "[COPY] Merci Ada"]
    log_lines = settings.sendings_log_path.read_text(encoding="utf-8").splitlines()
    assert len(log_lines) == 2
    assert "kind=submitter" in log_lines[0] and "status=sent" in log_lines[0]
    assert "kind=team copy" in log_lines[1] and "status=sent" in log_lines[1]


def test_failed_sending_is_logged_with_error(settings, monkeypatch):
    def broken_send(configuration, message):
        raise ConnectionError("smtp down")

    monkeypatch.setattr(tasks, "send_message", broken_send)

    values = {"name": "Ada", "email": "ada@example.com"}
    with pytest.raises(RuntimeError, match="could not send 2 of 2"):
        tasks.deliver_form_submission("demo_contact", values, settings=settings)

    log_text = settings.sendings_log_path.read_text(encoding="utf-8")
    assert "status=failed" in log_text
    assert "error=smtp down" in log_text


def test_unknown_form_slug_raises(settings):
    with pytest.raises(LookupError, match="unknown form"):
        tasks.deliver_form_submission("missing", {}, settings=settings)
