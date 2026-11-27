import pytest

from formsender.loader import FormsConfigError, load_configuration, parse_smtp_relays


ENVIRONMENT = {"SMTP_PASSWORD_PARTNER": "partner-secret"}


def relay_dict(**overrides):
    relay = {
        "name": "partner",
        "host": "smtp.partner.example",
        "port": 465,
        "starttls": False,
        "username": "noreply@partner.example",
        "password_env": "SMTP_PASSWORD_PARTNER",
        "from_address": "noreply@partner.example",
    }
    relay.update(overrides)
    return relay


def test_relay_is_loaded_with_password_resolved_from_environment():
    relays = parse_smtp_relays([relay_dict()], ENVIRONMENT)

    relay = relays["partner"]
    assert relay.host == "smtp.partner.example"
    assert relay.port == 465
    assert relay.starttls is False
    assert relay.username == "noreply@partner.example"
    assert relay.password == "partner-secret"
    assert relay.from_address == "noreply@partner.example"
    assert "partner-secret" not in repr(relay)


def test_relay_defaults_port_starttls_and_authentication():
    relay = parse_smtp_relays(
        [{"name": "open", "host": "mx.example", "from_address": "a@example.com"}], {}
    )["open"]

    assert relay.port == 587
    assert relay.starttls is True
    assert relay.username == ""
    assert relay.password == ""


def test_missing_password_variable_is_reported():
    with pytest.raises(FormsConfigError, match="environment variable 'SMTP_PASSWORD_PARTNER' is not set"):
        parse_smtp_relays([relay_dict()], {})


def test_from_address_is_required_and_validated():
    with pytest.raises(FormsConfigError, match="'from_address' is required"):
        parse_smtp_relays([relay_dict(from_address="")], ENVIRONMENT)

    with pytest.raises(FormsConfigError, match="not a valid email address"):
        parse_smtp_relays([relay_dict(from_address="nope")], ENVIRONMENT)


def test_host_port_and_starttls_are_validated():
    with pytest.raises(FormsConfigError, match="'host' is required"):
        parse_smtp_relays([relay_dict(host="")], ENVIRONMENT)

    with pytest.raises(FormsConfigError, match="'port' must be a number"):
        parse_smtp_relays([relay_dict(port="465")], ENVIRONMENT)

    with pytest.raises(FormsConfigError, match="'starttls' must be true or false"):
        parse_smtp_relays([relay_dict(starttls="yes")], ENVIRONMENT)


def test_duplicate_relay_names_are_reported():
    with pytest.raises(FormsConfigError, match="duplicate SMTP relay name 'partner'"):
        parse_smtp_relays([relay_dict(), relay_dict()], ENVIRONMENT)


def test_empty_relay_file_is_reported():
    with pytest.raises(FormsConfigError, match="does not define any relay"):
        parse_smtp_relays([], ENVIRONMENT)


def test_form_must_name_a_relay(tmp_path):
    from formsender.loader import parse_forms

    with pytest.raises(FormsConfigError, match="'smtp_relay' is required"):
        parse_forms([{"slug": "f", "mode": "async", "domains": ["*"], "fields": [{"slug": "name"}]}])


def test_form_naming_an_unknown_relay_fails_the_configuration(tmp_path):
    forms_file = tmp_path / "forms.yml"
    forms_file.write_text(
        "- slug: f\n  mode: async\n  smtp_relay: missing\n  domains: ['*']\n  fields:\n    - slug: name\n",
        encoding="utf-8",
    )
    smtp_file = tmp_path / "smtp.yml"
    smtp_file.write_text(
        "- name: partner\n  host: smtp.partner.example\n  from_address: a@example.com\n", encoding="utf-8"
    )

    with pytest.raises(FormsConfigError, match="smtp_relay 'missing' is not defined"):
        load_configuration(forms_file, smtp_file, {})


def test_load_configuration_returns_forms_and_relays(tmp_path, forms_file, smtp_file):
    forms, relays = load_configuration(forms_file, smtp_file, {"SMTP_PASSWORD_MAIN": "secret"})

    assert forms[0].smtp_relay == "main"
    assert relays["main"].from_address == "noreply@domain.tld"
