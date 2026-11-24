"""Flask CLI commands: check-forms-config and get-js-post-form."""

import os
import sys

import click
from flask import current_app
from flask.cli import with_appcontext

from .loader import FormsConfigError, find_form, load_configuration, load_forms_file
from .rendering import render_post_js
from .mailer import test_smtp_relay_connection

@click.command("check-forms-config")
@with_appcontext
def check_forms_config_command():
    """Validate forms.yml and report every problem found."""
    settings = current_app.config["FORMSENDER_SETTINGS"]
    try:
        forms, relays = load_configuration(
            settings.forms_file_path, settings.smtp_config_path, os.environ
        )
    except FormsConfigError as error:
        for problem in error.errors:
            click.echo(f"ERROR: {problem}")
        sys.exit(1)
    click.echo(
        f"{len(forms)} form(s) OK in {settings.forms_file_path}\n"
        f"{len(relays)} SMTP relay(s) OK in {settings.smtp_config_path}"
    )


@click.command("list-forms")
@with_appcontext
def list_forms_command():
    settings = current_app.config["FORMSENDER_SETTINGS"]
    try:
        forms, relays = load_configuration(
            settings.forms_file_path, settings.smtp_config_path, os.environ
        )
    except FormsConfigError as error:
        for problem in error.errors:
            click.echo(f"ERROR: {problem}")
        sys.exit(1)

    click.echo("List of forms:\n")
    for form in forms:
        click.echo(f"- {form.slug} → {settings.public_base_url}/forms/{form.slug}/test-it?token={settings.test_it_token}")
    click.echo("")


@click.command("list-smtp-relays")
@with_appcontext
def list_smtp_relays_command():
    settings = current_app.config["FORMSENDER_SETTINGS"]
    try:
        forms, relays = load_configuration(
            settings.forms_file_path, settings.smtp_config_path, os.environ
        )
    except FormsConfigError as error:
        for problem in error.errors:
            click.echo(f"ERROR: {problem}")
        sys.exit(1)

    click.echo("List of SMTP relays:\n")
    for name, relay in relays.items():
        click.echo(f"- {relay.name}\t\t Params: HOST={relay.host}, PORT={relay.port}, StartTLS={relay.starttls}, USERNAME={relay.username}, FROM={relay.from_address}")
    click.echo("")


@click.command("check-smtp-connections")
@with_appcontext
def check_smtp_connections_command():
    """Validate forms.yml and report every problem found."""
    settings = current_app.config["FORMSENDER_SETTINGS"]
    forms, relays = load_configuration(
        settings.forms_file_path, settings.smtp_config_path, os.environ
    )

    click.echo("SMTP relays connexion test:\n")
    for key, relay in relays.items():
        res = test_smtp_relay_connection(relay, 15)
        click.echo(f"- RELAY {relay.name} →\t{res}\t\t Params: HOST={relay.host}, PORT={relay.port}, StartTLS={relay.starttls}")
    click.echo("")



@click.command("get-js-post-form")
@click.argument("form_slug")
@with_appcontext
def get_js_post_form_command(form_slug: str):
    """Print the JavaScript postForm() function for one form."""
    settings = current_app.config["FORMSENDER_SETTINGS"]
    try:
        forms = load_forms_file(settings.forms_file_path)
    except FormsConfigError as error:
        raise click.ClickException(str(error)) from error
    form = find_form(forms, form_slug)
    if form is None:
        raise click.ClickException(f"unknown form '{form_slug}'")
    click.echo(render_post_js(form, settings.public_base_url))


def register_cli(application):
    application.cli.add_command(check_forms_config_command)
    application.cli.add_command(check_smtp_connections_command)
    application.cli.add_command(list_forms_command)
    application.cli.add_command(list_smtp_relays_command)
    application.cli.add_command(get_js_post_form_command)
