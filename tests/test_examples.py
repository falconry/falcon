import pathlib
import textwrap

import pytest

import falcon.testing as testing

_ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture(scope='session')
def httpx():
    return pytest.importorskip('httpx')


@pytest.fixture(scope='session')
def requests():
    return pytest.importorskip('requests')


def test_quote(util):
    quote = util.load_module('examples/quote.py')

    resp = testing.simulate_get(quote.app, '/quote')

    assert resp.status_code == 200
    assert resp.json == {
        'author': 'Grace Hopper',
        'quote': "I've always been more interested in the future than in the past.",
    }


def test_things(asgi, util):
    suffix = '_asgi' if asgi else ''
    things = util.load_module(f'examples/things{suffix}.py')

    resp = testing.simulate_get(things.app, '/things')

    assert resp.status_code == 200
    assert resp.text == (
        '\nTwo things awe me most, the starry sky above me and the moral law within me.'
        '\n\n    ~ Immanuel Kant\n\n'
    )


def test_things_advanced(asgi, util, httpx, requests):
    suffix = '_asgi' if asgi else ''
    advanced = util.load_module(f'examples/things_advanced{suffix}.py')

    resp1 = testing.simulate_get(advanced.app, '/1337/things')
    assert resp1.status_code == 401

    resp2 = testing.simulate_get(
        advanced.app,
        '/1337/things',
        headers={'Authorization': 'custom-token'},
    )
    assert resp2.status_code == 200
    assert len(resp2.json) == 1
    assert resp2.json[0]['color'] == 'green'

    resp3 = testing.simulate_post(
        advanced.app,
        '/1337/things',
        headers={'Authorization': 'custom-token', 'Content-Type': 'application/json'},
        body='{"key": "value"}',
    )
    assert resp3.status_code == 201

    resp4 = testing.simulate_post(
        advanced.app,
        '/1337/things',
        headers={
            'Authorization': 'custom-token',
            'Content-Type': 'application/json',
            'Content-Length': '1',
        },
        body='',
    )
    assert resp4.status_code == 400


def _readme_code_block(first_line):
    lines = (_ROOT / 'README.rst').read_text(encoding='utf-8').splitlines()
    start = lines.index(f'    {first_line}')

    block = []
    for line in lines[start:]:
        if line and not line.startswith('    '):
            break
        block.append(line)

    return textwrap.dedent('\n'.join(block)).strip()


@pytest.mark.parametrize(
    'name', ['things', 'things_asgi', 'things_advanced', 'things_advanced_asgi']
)
def test_readme_matches_example(name):
    example = (_ROOT / 'examples' / f'{name}.py').read_text(encoding='utf-8')

    assert _readme_code_block(f'# examples/{name}.py') == example.strip()
