from formsender.sendings_log import record_sending


def test_record_sending_creates_folder_and_appends_readable_lines(tmp_path):
    log_path = tmp_path / "nested" / "sendings.log"

    record_sending(log_path, "demo_contact", "submitter", ["ada@example.com"], "Merci", "sent")
    record_sending(log_path, "demo_contact", "team copy", ["a@x.fr"], "[COPY] Merci", "failed", "timeout")

    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert "form=demo_contact" in lines[0]
    assert "kind=submitter" in lines[0]
    assert "status=sent" in lines[0]
    assert "to=ada@example.com" in lines[0]
    assert "status=failed" in lines[1]
    assert "error=timeout" in lines[1]
