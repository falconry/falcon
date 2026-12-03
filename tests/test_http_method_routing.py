from contextlib import nullcontext
from functools import wraps
from wsgiref.validate import WSGIWarning

import pytest

import falcon
import falcon.constants
import falcon.testing as testing

# RFC 7231, 5789 methods
HTTP_METHODS = [
    'CONNECT',
    'DELETE',
    'GET',
    'HEAD',
    'OPTIONS',
    'PATCH',
    'POST',
    'PUT',
    'TRACE',
    'QUERY',
]

# RFC 2518 and 4918 methods
WEBDAV_METHODS = [
    'CHECKIN',
    'CHECKOUT',
    'COPY',
    'LOCK',
    'MKCOL',
    'MOVE',
    'PROPFIND',
    'PROPPATCH',
    'REPORT',
    'UNCHECKIN',
    'UNLOCK',
    'UPDATE',
    'VERSION-CONTROL',
]


@pytest.fixture
def stonewall():
    return Stonewall()


@pytest.fixture
def resource_things():
    return ThingsResource()


@pytest.fixture
def resource_misc():
    return MiscResource()


@pytest.fixture
def resource_get_with_faulty_put():
    return GetWithFaultyPutResource()


@pytest.fixture
def client(asgi, util):
    app = util.create_app(asgi)

    app.add_route('/stonewall', Stonewall())

    resource_things = ThingsResource()
    app.add_route('/things', resource_things)
    app.add_route('/things/{id}/stuff/{sid}', resource_things)

    resource_misc = MiscResource()
    app.add_route('/misc', resource_misc)

    resource_get_with_faulty_put = GetWithFaultyPutResource()
    app.add_route('/get_with_param/{param}', resource_get_with_faulty_put)
    return testing.TestClient(app)


class ThingsResource:
    def __init__(self):
        self.called = False

        # Test non-callable attribute
        self.on_patch = {}

    # Field names ordered differently than in uri template
    def on_get(self, req, resp, sid, id):
        self.called = True

        self.req, self.resp = req, resp
        resp.status = falcon.HTTP_204

    # Field names ordered the same as in uri template
    def on_head(self, req, resp, id, sid):
        self.called = True

        self.req, self.resp = req, resp
        resp.status = falcon.HTTP_204

    def on_put(self, req, resp, id, sid):
        self.called = True

        self.req, self.resp = req, resp
        resp.status = falcon.HTTP_201

    def on_report(self, req, resp, id, sid):
        self.called = True

        self.req, self.resp = req, resp
        resp.status = falcon.HTTP_204

    def on_websocket(self, req, resp, id, sid):
        self.called = True


class Stonewall:
    pass


def capture(func):
    @wraps(func)
    def with_capture(*args, **kwargs):
        self = args[0]
        self.called = True
        self.req, self.resp = args[1:]
        func(*args, **kwargs)

    return with_capture


def selfless_decorator(func):
    def faulty(req, resp, foo, bar):
        pass

    return faulty


class MiscResource:
    def __init__(self):
        self.called = False

    @capture
    def on_get(self, req, resp):
        resp.status = falcon.HTTP_204

    @capture
    def on_head(self, req, resp):
        resp.status = falcon.HTTP_204

    @capture
    def on_put(self, req, resp):
        resp.status = falcon.HTTP_400

    @capture
    def on_patch(self, req, resp):
        pass

    @capture
    def on_query(self, req, resp):
        resp.status = falcon.HTTP_500

    def on_options(self, req, resp):
        # NOTE(kgriffs): The default responder returns 200
        resp.status = falcon.HTTP_204

        # NOTE(kgriffs): This is incorrect, but only return GET so
        # that we can verify that the default OPTIONS responder has
        # been overridden.
        resp.set_header('allow', 'GET')


class GetWithFaultyPutResource:
    def __init__(self):
        self.called = False

    @capture
    def on_get(self, req, resp):
        resp.status = falcon.HTTP_204

    def on_put(self, req, resp, param):
        raise TypeError()


def test_allowed_methods_are_per_route(asgi, util):
    class DocumentResource:
        def on_get_item(self, req, resp):
            resp.text = 'document'

        def on_post_item(self, req, resp):
            resp.status = falcon.HTTP_201

        def on_options_item(self, req, resp):
            resp.status = falcon.HTTP_204

    class Resource(DocumentResource):
        pass

    app = util.create_app(asgi)
    resource = Resource()
    app.add_route('/readonly', resource, suffix='item', allowed_methods=['GET'])
    app.add_route('/writable', resource, suffix='item')
    app.add_route('/options', resource, suffix='item', allowed_methods=['OPTIONS'])
    client = testing.TestClient(app)

    assert client.simulate_get('/readonly').text == 'document'
    denied = client.simulate_post('/readonly')
    assert denied.status_code == 405
    assert denied.headers['allow'] == 'GET, OPTIONS'
    assert client.simulate_head('/readonly').status_code == 405
    options = client.simulate_options('/readonly')
    assert options.status_code == 200
    assert options.headers['allow'] == 'GET'
    assert client.simulate_post('/writable').status_code == 201
    assert client.simulate_options('/options').status_code == 204


@pytest.mark.parametrize('enable_fallback', [False, True])
def test_allowed_methods_with_fallback(asgi, util, enable_fallback):
    class Resource:
        def on_get(self, req, resp):
            resp.text = 'GET responder'

        def on_request(self, req, resp):
            resp.text = 'fallback'

    app = util.create_app(asgi)
    app.router_options.default_to_on_request = enable_fallback
    app.add_route('/limited', Resource(), allowed_methods=('GET', 'PUT', 'OPTIONS'))
    app.add_route('/empty', Resource(), allowed_methods=[])
    client = testing.TestClient(app)

    assert client.simulate_get('/limited').text == 'GET responder'
    put = client.simulate_put('/limited')
    if enable_fallback:
        assert put.text == 'fallback'
    else:
        assert put.status_code == 405

    denied = client.simulate_post('/limited')
    assert denied.status_code == 405
    assert denied.headers['allow'] == (
        'GET, PUT, OPTIONS' if enable_fallback else 'GET, OPTIONS'
    )
    assert client.simulate_options('/limited').headers['allow'] == (
        'GET, PUT' if enable_fallback else 'GET'
    )
    denied = client.simulate_get('/empty')
    assert denied.status_code == 405
    assert denied.headers['allow'] == 'OPTIONS'


@pytest.mark.parametrize(
    'methods, error',
    [
        ('GET', TypeError),
        (42, TypeError),
        ([1], TypeError),
        (['get'], ValueError),
        (['WEBSOCKET'], ValueError),
    ],
)
def test_invalid_allowed_methods(asgi, util, methods, error):
    app = util.create_app(asgi)
    with pytest.raises(error, match='allowed_methods'):
        app.add_route('/test', MiscResource(), allowed_methods=methods)


async def test_allowed_methods_preserve_websocket():
    class Resource:
        async def on_websocket(self, req, ws):
            await ws.accept()
            await ws.send_text('connected')
            await ws.receive_text()

    app = falcon.asgi.App()
    app.add_route('/ws', Resource(), allowed_methods=[])
    async with testing.ASGIConductor(app) as conductor:
        async with conductor.simulate_ws('/ws') as ws:
            assert await ws.receive_text() == 'connected'
            await ws.send_text('received')


class FaultyDecoratedResource:
    @selfless_decorator
    def on_get(self, req, resp):
        pass


@pytest.fixture
def catch_wsgiref_query_warning(asgi):
    if asgi:
        ctx = nullcontext()
    else:
        ctx = pytest.warns(WSGIWarning, match="Unknown REQUEST_METHOD: 'QUERY'")
    with ctx:
        yield


class TestHttpMethodRouting:
    def test_get(self, client, resource_things):
        client.app.add_route('/things', resource_things)
        client.app.add_route('/things/{id}/stuff/{sid}', resource_things)
        response = client.simulate_request(path='/things/42/stuff/57')
        assert response.status == falcon.HTTP_204
        assert resource_things.called

    def test_put(self, client, resource_things):
        client.app.add_route('/things', resource_things)
        client.app.add_route('/things/{id}/stuff/{sid}', resource_things)
        response = client.simulate_request(path='/things/42/stuff/1337', method='PUT')
        assert response.status == falcon.HTTP_201
        assert resource_things.called

    def test_post_not_allowed(self, client, resource_things):
        client.app.add_route('/things', resource_things)
        client.app.add_route('/things/{id}/stuff/{sid}', resource_things)
        response = client.simulate_request(path='/things/42/stuff/1337', method='POST')
        assert response.status == falcon.HTTP_405
        assert not resource_things.called

    def test_report(self, client, resource_things):
        client.app.add_route('/things', resource_things)
        client.app.add_route('/things/{id}/stuff/{sid}', resource_things)
        response = client.simulate_request(
            path='/things/42/stuff/1337', method='REPORT'
        )
        assert response.status == falcon.HTTP_204
        assert resource_things.called

    def test_hyphenated_method(self, client):
        class Resource:
            def handle_version_control(self, req, resp):
                resp.status = falcon.HTTP_204

        setattr(Resource, 'on_version-control', Resource.handle_version_control)

        client.app.add_route('/version-control', Resource())
        response = client.simulate_request(
            path='/version-control', method='VERSION-CONTROL'
        )

        assert response.status == falcon.HTTP_204

    def test_misc(self, client, resource_misc, catch_wsgiref_query_warning):
        client.app.add_route('/misc', resource_misc)
        for method in ['GET', 'HEAD', 'PUT', 'PATCH', 'QUERY']:
            resource_misc.called = False
            client.simulate_request(path='/misc', method=method)
            assert resource_misc.called
            assert resource_misc.req.method == method

    def test_methods_not_allowed_simple(self, client, stonewall):
        client.app.add_route('/stonewall', stonewall)
        for method in ['GET', 'HEAD', 'PUT', 'PATCH']:
            response = client.simulate_request(path='/stonewall', method=method)
            assert response.status == falcon.HTTP_405

    def test_methods_not_allowed_complex(
        self, client, resource_things, catch_wsgiref_query_warning
    ):
        client.app.add_route('/things', resource_things)
        client.app.add_route('/things/{id}/stuff/{sid}', resource_things)
        for method in HTTP_METHODS + WEBDAV_METHODS:
            if method in ('GET', 'PUT', 'HEAD', 'OPTIONS', 'REPORT'):
                continue

            resource_things.called = False
            response = client.simulate_request(
                path='/things/84/stuff/65', method=method
            )

            assert not resource_things.called
            assert response.status == falcon.HTTP_405

            headers = response.headers
            assert headers['allow'] == 'GET, HEAD, PUT, REPORT, OPTIONS'

    def test_method_not_allowed_with_param(
        self, client, resource_get_with_faulty_put, catch_wsgiref_query_warning
    ):
        client.app.add_route('/get_with_param/{param}', resource_get_with_faulty_put)
        for method in HTTP_METHODS + WEBDAV_METHODS:
            if method in ('GET', 'PUT', 'OPTIONS'):
                continue

            resource_get_with_faulty_put.called = False
            response = client.simulate_request(
                method=method,
                path='/get_with_param/bogus_param',
            )

            assert not resource_get_with_faulty_put.called
            assert response.status == falcon.HTTP_405

            headers = response.headers
            assert headers['allow'] == 'GET, PUT, OPTIONS'

    def test_default_on_options(self, client, resource_things):
        client.app.add_route('/things', resource_things)
        client.app.add_route('/things/{id}/stuff/{sid}', resource_things)
        response = client.simulate_request(path='/things/84/stuff/65', method='OPTIONS')
        assert response.status == falcon.HTTP_200

        headers = response.headers
        assert headers['allow'] == 'GET, HEAD, PUT, REPORT'

    def test_default_on_options_with_on_request(self, asgi, util):
        class CatchAllResource:
            def on_request(self, req, resp):
                pass

        app = util.create_app(asgi)
        app.router_options.default_to_on_request = True
        app.add_route('/catch-all', CatchAllResource())

        result = testing.simulate_get(app, '/catch-all')
        assert result.status_code == 200

        result = testing.simulate_options(app, '/catch-all')
        assert result.status_code == 200
        assert 'allow' not in result.headers

    def test_on_options(self, client):
        response = client.simulate_request(path='/misc', method='OPTIONS')
        assert response.status == falcon.HTTP_204

        headers = response.headers
        assert headers['allow'] == 'GET'

    @pytest.mark.parametrize(
        'method', falcon.constants._META_METHODS + ['SETECASTRONOMY']
    )
    @pytest.mark.filterwarnings('ignore:Unknown REQUEST_METHOD')
    def test_meta_and_others_disallowed(self, client, resource_things, method):
        client.app.add_route('/things/{id}/stuff/{sid}', resource_things)
        response = client.simulate_request(
            path='/things/42/stuff/1337', method='WEBSOCKET'
        )
        assert response.status == falcon.HTTP_400
        assert not resource_things.called
