"""formsender: receive HTML form posts and send them by email."""

import os
from pathlib import Path
from typing import Optional

from flask import Flask
from redis import Redis
from rq import Queue

from .cli import register_cli
from .config import Settings, load_settings
from .views import forms_blueprint


def create_app(settings: Optional[Settings] = None, queue: Optional[Queue] = None) -> Flask:
    if settings is None:
        settings = load_settings(os.environ)

    application = Flask(__name__, static_folder=None)
    application.debug = settings.debug
    application.json.ensure_ascii = False
    application.config["FORMSENDER_SETTINGS"] = settings
    application.config["FORMSENDER_QUEUE"] = queue or Queue(
        connection=Redis.from_url(settings.redis_url)
    )
    application.register_blueprint(forms_blueprint)

    if settings.static_folder_path is not None:
        static_folder_path = Path(settings.static_folder_path)

        @application.get("/static/<path:filename>")
        def serve_static(filename: str):
            from flask import send_from_directory

            return send_from_directory(static_folder_path, filename)

    register_cli(application)
    return application
