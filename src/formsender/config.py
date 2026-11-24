"""Global settings, read only from environment variables."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional


class SettingsError(Exception):
    """Raised when the environment does not provide a valid configuration."""


REQUIRED_VARIABLE_NAMES = ["PUBLIC_BASE_URL"]
TRUE_WORDS = {"true", "1", "yes", "on"}
FALSE_WORDS = {"false", "0", "no", "off", ""}


@dataclass(frozen=True)
class Settings:
    debug: bool
    redis_url: str
    forms_file_path: Path
    smtp_config_path: Path
    static_folder_path: Optional[Path]
    public_base_url: str
    sendings_log_path: Path
    test_it_token: str


def parse_boolean(variable_name: str, raw_value: str, default_value: bool) -> bool:
    if raw_value is None:
        return default_value
    cleaned_value = raw_value.strip().lower()
    if cleaned_value in TRUE_WORDS:
        return True
    if cleaned_value in FALSE_WORDS:
        return False
    raise SettingsError(f"{variable_name} must be True or False, got '{raw_value}'")


def load_settings(environment: Mapping[str, str] = os.environ) -> Settings:
    missing_names = [name for name in REQUIRED_VARIABLE_NAMES if not environment.get(name)]
    if missing_names:
        raise SettingsError("Missing required environment variables: " + ", ".join(missing_names))

    static_folder_raw = environment.get("STATIC_FOLDER_PATH", "")
    return Settings(
        debug=parse_boolean("DEBUG", environment.get("DEBUG"), default_value=False),
        redis_url=environment.get("REDIS_URL", "redis://redis:6379/0"),
        forms_file_path=Path(environment.get("FORMS_FILE_PATH", "/config/forms.yml")),
        smtp_config_path=Path(environment.get("SMTP_CONFIG_PATH", "/config/smtp.yml")),
        static_folder_path=Path(static_folder_raw) if static_folder_raw else None,
        public_base_url=environment["PUBLIC_BASE_URL"].rstrip("/"),
        sendings_log_path=Path(
            environment.get("SENDINGS_LOG_PATH", "/var/log/formsender/sendings.log")
        ),
        test_it_token=environment.get("TEST_IT_TOKEN", ""),
    )
