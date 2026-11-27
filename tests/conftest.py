import textwrap
from pathlib import Path

import pytest

from formsender.config import Settings


SAMPLE_FORMS_YAML = textwrap.dedent(
    """
    - slug: demo_contact
      mode: async
      smtp_relay: main
      label: Demande de démo
      send_to_label: DOMAIN.TLD Sales team
      send_to:
        - contact@domain.tld
      bcc_to:
        - bcc@domain.tld
      send_to_field_slug: email
      domains:
        - https://www.domain.tld
      honeypot: website
      fields:
        - slug: name
          label: Nom
          required: true
          type: text
        - slug: email
          label: Email professionnel
          required: true
          type: text
        - slug: website
          label: Site web
          type: text
        - slug: message
          label: Votre message
          type: text
      email_template:
        subject: "Merci {{ name }}"
        text_body: |
          Bonjour {{ name }} !

          Votre demande a bien été reçue.
          {{ FIELDS }}
        html_body: |
          <div class="card">
            <h1>Bonjour {{ name }} !</h1>
            {{ FIELDS }}
          </div>
    """
)


SAMPLE_SMTP_YAML = textwrap.dedent(
    """
    - name: main
      host: smtp.test
      port: 587
      starttls: false
      username: noreply@domain.tld
      password_env: SMTP_PASSWORD_MAIN
      from_address: noreply@domain.tld
    """
)


@pytest.fixture
def forms_file(tmp_path: Path) -> Path:
    path = tmp_path / "forms.yml"
    path.write_text(SAMPLE_FORMS_YAML, encoding="utf-8")
    return path


@pytest.fixture
def smtp_file(tmp_path: Path) -> Path:
    path = tmp_path / "smtp.yml"
    path.write_text(SAMPLE_SMTP_YAML, encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def smtp_password(monkeypatch) -> str:
    """The 'main' relay reads its password from this variable."""
    monkeypatch.setenv("SMTP_PASSWORD_MAIN", "secret")
    return "secret"


@pytest.fixture
def settings(tmp_path: Path, forms_file: Path, smtp_file: Path) -> Settings:
    return Settings(
        debug=False,
        redis_url="redis://localhost:6379/0",
        forms_file_path=forms_file,
        smtp_config_path=smtp_file,
        static_folder_path=None,
        public_base_url="https://forms.domain.tld",
        sendings_log_path=tmp_path / "logs" / "sendings.log",
        test_it_token="test-token",
    )


def export_settings_to_environment(settings: Settings, monkeypatch) -> None:
    """Make the worker (which reads its settings from the environment) match the test settings."""
    monkeypatch.setenv("REDIS_URL", settings.redis_url)
    monkeypatch.setenv("FORMS_FILE_PATH", str(settings.forms_file_path))
    monkeypatch.setenv("SMTP_CONFIG_PATH", str(settings.smtp_config_path))
    monkeypatch.setenv("PUBLIC_BASE_URL", settings.public_base_url)
    monkeypatch.setenv("SENDINGS_LOG_PATH", str(settings.sendings_log_path))
