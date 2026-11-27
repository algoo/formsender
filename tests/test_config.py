import pytest

from formsender.config import SettingsError, load_settings


REQUIRED_ENVIRONMENT = {
    "PUBLIC_BASE_URL": "https://forms.domain.tld",
}


def test_load_settings_reads_required_values_and_applies_defaults():
    settings = load_settings(dict(REQUIRED_ENVIRONMENT))

    assert settings.debug is False
    assert str(settings.forms_file_path) == "/config/forms.yml"
    assert str(settings.smtp_config_path) == "/config/smtp.yml"
    assert str(settings.sendings_log_path) == "/var/log/formsender/sendings.log"
    assert settings.static_folder_path is None


def test_load_settings_parses_debug_and_custom_paths():
    environment = dict(REQUIRED_ENVIRONMENT, DEBUG="True", SENDINGS_LOG_PATH="/tmp/x.log")

    settings = load_settings(environment)

    assert settings.debug is True
    assert str(settings.sendings_log_path) == "/tmp/x.log"


def test_load_settings_reports_every_missing_required_variable():
    with pytest.raises(SettingsError) as error:
        load_settings({})

    assert "PUBLIC_BASE_URL" in str(error.value)


def test_load_settings_rejects_invalid_boolean():
    environment = dict(REQUIRED_ENVIRONMENT, DEBUG="maybe")

    with pytest.raises(SettingsError, match="DEBUG"):
        load_settings(environment)
