# NOTE: This module intentionally verifies that Falcon's core functionality works
# using only the Python standard library and Falcon itself, with no third-party
# packages installed in the environment. See issue #1790.
#
# The tests below avoid importing optional dependencies (e.g. msgpack, cbor2,
# rapidjson, ujson) and rely solely on the default JSON handler and the stdlib.

import asyncio
import json

import pytest

import falcon
import falcon.asgi
from falcon import testing


class HelloResource:
    def on_get(self, req, resp):
        resp.media = {'message': 'hello'}


class EchoResource:
    def on_post(self, req, resp):
        resp.media = req.media


def test_wsgi_basic_and_media():
    app = falcon.App()
    app.add_route('/hello', HelloResource())
    app.add_route('/echo', EchoResource())

    client = testing.TestClient(app)

    # WSGI: simple GET with default JSON media handler.
    result = client.simulate_get('/hello')
    assert result.status_code == 200
    assert result.json == {'message': 'hello'}

    # WSGI: round-trip a JSON body through the default handler.
    payload = {'value': 42, 'items': [1, 2, 3]}
    result = client.simulate_post('/echo', json=payload)
    assert result.status_code == 200
    assert result.json == payload


def test_wsgi_media_roundtrip_is_stdlib_json():
    app = falcon.App()
    app.add_route('/echo', EchoResource())
    client = testing.TestClient(app)

    body = json.dumps({'a': 1}).encode()
    result = client.simulate_post(
        '/echo', body=body, headers={'Content-Type': 'application/json'}
    )
    assert result.status_code == 200
    assert result.json == {'a': 1}


class AsgiHelloResource:
    async def on_get(self, req, resp):
        resp.media = {'message': 'asgi-hello'}


class AsgiEchoResource:
    async def on_post(self, req, resp):
        resp.media = await req.media


def test_asgi_basic_and_media():
    app = falcon.asgi.App()
    app.add_route('/hello', AsgiHelloResource())
    app.add_route('/echo', AsgiEchoResource())

    client = testing.TestClient(app)

    result = client.simulate_get('/hello')
    assert result.status_code == 200
    assert result.json == {'message': 'asgi-hello'}

    payload = {'async': True, 'n': 7}
    result = client.simulate_post('/echo', json=payload)
    assert result.status_code == 200
    assert result.json == payload


def test_asgi_concurrent_requests():
    # Smoke-test that the ASGI app can be driven concurrently using only the
    # stdlib event loop and Falcon's own ASGI test helpers.
    app = falcon.asgi.App()
    app.add_route('/hello', AsgiHelloResource())

    scope = testing.create_scope('/hello', method='GET')

    async def _drive():
        async def receive():
            return {'type': 'http.request', 'body': b'', 'more_body': False}

        responses = []

        async def send(message):
            responses.append(message)

        await asyncio.gather(
            app(scope, receive, send),
            app(scope, receive, send),
        )
        return responses

    responses = asyncio.new_event_loop().run_until_complete(_drive())
    statuses = [m['status'] for m in responses if m['type'] == 'http.response.start']
    assert statuses == [200, 200]


def test_default_json_handler_is_registered():
    app = falcon.App()
    handlers = app.resp_options.media_handlers
    assert 'application/json' in handlers
    # The default JSON handler must be usable with the stdlib alone.
    assert handlers['application/json'].serialize({'x': 1}) == b'{"x": 1}'