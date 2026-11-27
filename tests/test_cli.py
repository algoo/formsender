from fakeredis import FakeRedis
from rq import Queue

from formsender import create_app
from formsender.cli import register_cli


def build_runner(settings, forms_file):
    queue = Queue(connection=FakeRedis(), is_async=False)
    application = create_app(settings=settings, queue=queue)
    register_cli(application)
    return application.test_cli_runner()


def test_check_forms_config_reports_ok(settings, forms_file):
    runner = build_runner(settings, forms_file)

    result = runner.invoke(args=["check-forms-config"])

    assert result.exit_code == 0
    assert "1 form(s) OK" in result.output


def test_check_forms_config_reports_errors_and_fails(settings, tmp_path):
    broken = tmp_path / "broken.yml"
    broken.write_text("- slug: a\n  mode: async\n  smtp_relay: main\n  domains: ['*']\n  fields:\n    - slug: x\n    - slug: x\n", encoding="utf-8")
    settings_broken = type(settings)(**dict(settings.__dict__, forms_file_path=broken))
    runner = build_runner(settings_broken, broken)

    result = runner.invoke(args=["check-forms-config"])

    assert result.exit_code == 1
    assert "duplicate field slug 'x'" in result.output


def test_get_js_post_form_prints_script(settings, forms_file):
    runner = build_runner(settings, forms_file)

    result = runner.invoke(args=["get-js-post-form", "demo_contact"])

    assert result.exit_code == 0
    assert "function postForm(form)" in result.output
    assert "https://forms.domain.tld/forms/demo_contact/entry" in result.output


def test_get_js_post_form_unknown_slug_fails(settings, forms_file):
    runner = build_runner(settings, forms_file)

    result = runner.invoke(args=["get-js-post-form", "missing"])

    assert result.exit_code != 0
