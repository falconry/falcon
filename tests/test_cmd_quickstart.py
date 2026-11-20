import importlib
import subprocess
import sys

import pytest

import falcon
import falcon.asgi
from falcon.cmd import quickstart
import falcon.testing

_EXPECTED_FILES = {
    'README.md',
    'tests/__init__.py',
    'tests/test_app.py',
    '{package}/__init__.py',
    '{package}/app.py',
    '{package}/config.py',
    '{package}/resources.py',
}


@pytest.fixture
def import_generated(monkeypatch):
    imported = []

    def _import(root, module_name):
        monkeypatch.syspath_prepend(str(root))
        imported.append(module_name.split('.')[0])
        return importlib.import_module(module_name)

    yield _import

    for name in list(sys.modules):
        if name.split('.')[0] in imported:
            del sys.modules[name]


@pytest.mark.parametrize('asgi', [False, True])
def test_create_project(tmp_path, import_generated, asgi):
    package = 'qs_asgi_app' if asgi else 'qs_wsgi_app'
    root = quickstart.create_project(package, directory=tmp_path, asgi=asgi)

    assert root == tmp_path / package
    files = {
        path.relative_to(root).as_posix() for path in root.rglob('*') if path.is_file()
    }
    assert files == {name.format(package=package) for name in _EXPECTED_FILES}

    module = import_generated(root, f'{package}.app')
    expected_type = falcon.asgi.App if asgi else falcon.App
    assert isinstance(module.app, expected_type)

    result = falcon.testing.simulate_get(module.create_app(), '/health')
    assert result.status_code == 200
    assert result.json == {'name': package, 'status': 'ok'}

    readme = (root / 'README.md').read_text(encoding='utf-8')
    server = 'uvicorn' if asgi else 'gunicorn'
    assert f'{server} {package}.app:app' in readme


def test_config_from_environment(tmp_path, import_generated, monkeypatch):
    root = quickstart.create_project('qs_env_app', directory=tmp_path)
    monkeypatch.setenv('QS_ENV_APP_APP_NAME', 'Custom name')

    module = import_generated(root, 'qs_env_app.app')
    result = falcon.testing.simulate_get(module.create_app(), '/health')
    assert result.json == {'name': 'Custom name', 'status': 'ok'}


@pytest.mark.parametrize('asgi', [False, True])
def test_generated_tests_pass(tmp_path, asgi):
    root = quickstart.create_project('qs_tested_app', directory=tmp_path, asgi=asgi)

    result = subprocess.run(
        [sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', 'tests'],
        cwd=root,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert '1 passed' in result.stdout


def test_main(tmp_path, capsys):
    quickstart.main(['qs_main_app', '--directory', str(tmp_path)])

    assert (tmp_path / 'qs_main_app' / 'qs_main_app' / 'app.py').is_file()
    output = capsys.readouterr().out
    assert str(tmp_path / 'qs_main_app') in output
    assert 'README.md' in output


@pytest.mark.parametrize('name', ['my-project', '1project', 'class', ''])
def test_invalid_name(tmp_path, capsys, name):
    with pytest.raises(SystemExit) as exc_info:
        quickstart.main([name, '--directory', str(tmp_path)])

    assert exc_info.value.code == 2
    assert 'is not a valid Python package name' in capsys.readouterr().err
    assert not any(tmp_path.iterdir())


def test_existing_directory(tmp_path, capsys):
    (tmp_path / 'qs_existing').mkdir()
    (tmp_path / 'qs_existing' / 'keep.txt').write_text('mine')

    with pytest.raises(SystemExit) as exc_info:
        quickstart.main(['qs_existing', '--directory', str(tmp_path)])

    assert exc_info.value.code == 2
    assert 'already exists' in capsys.readouterr().err
    assert [path.name for path in (tmp_path / 'qs_existing').iterdir()] == ['keep.txt']
