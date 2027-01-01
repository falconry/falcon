import pytest

import falcon
from falcon import testing
from falcon.routing import DefaultRouter


class Thing:
    def __init__(self, thing_id):
        self.thing_id = thing_id

    def on_get(self, req, resp, **kwargs):
        resp.media = {'id': self.thing_id}


class AsyncThing:
    def __init__(self, thing_id):
        self.thing_id = thing_id

    async def on_get(self, req, resp, **kwargs):
        resp.media = {'id': self.thing_id}


def _found(router, path):
    route = router.find(path)
    return None if route is None else route[0].thing_id


# Router level
# =====================================================================


def test_remove_leaf_route():
    router = DefaultRouter()
    router.add_route('/things', Thing(1))
    router.add_route('/other', Thing(2))

    router.remove_route('/things')

    assert _found(router, '/things') is None
    assert _found(router, '/other') == 2


def test_remove_prunes_empty_branches():
    router = DefaultRouter()
    router.add_route('/a/b/c', Thing(1))

    router.remove_route('/a/b/c')

    assert router._roots == []
    assert router.find('/a/b/c') is None


def test_remove_leaf_keeps_parent_with_resource():
    router = DefaultRouter()
    router.add_route('/things', Thing(1))
    router.add_route('/things/{id}', Thing(2))

    router.remove_route('/things/{id}')

    assert _found(router, '/things') == 1
    assert _found(router, '/things/42') is None


def test_remove_middle_route_keeps_children():
    router = DefaultRouter()
    router.add_route('/things', Thing(1))
    router.add_route('/things/{id}', Thing(2))

    router.remove_route('/things')

    assert _found(router, '/things') is None

    resource, __, params, __ = router.find('/things/42')
    assert resource.thing_id == 2
    assert params == {'id': '42'}


def test_remove_after_router_was_compiled():
    router = DefaultRouter()
    router.add_route('/things', Thing(1))
    assert _found(router, '/things') == 1

    router.remove_route('/things')

    assert _found(router, '/things') is None


def test_remove_then_add_again():
    router = DefaultRouter()
    router.add_route('/things', Thing(1))
    router.remove_route('/things')
    router.add_route('/things', Thing(2))

    assert _found(router, '/things') == 2


def test_remove_root_route():
    router = DefaultRouter()
    router.add_route('/', Thing(1))

    router.remove_route('/')

    assert _found(router, '/') is None


def test_remove_route_with_complex_segment():
    router = DefaultRouter()
    router.add_route('/images/{id}.gif', Thing(1))
    router.add_route('/images/{id}.png', Thing(2))

    router.remove_route('/images/{id}.gif')

    assert _found(router, '/images/7.gif') is None
    assert _found(router, '/images/7.png') == 2


def test_remove_route_with_converter():
    router = DefaultRouter()
    router.add_route('/things/{id:int}', Thing(1))

    router.remove_route('/things/{id:int}')

    assert _found(router, '/things/7') is None


@pytest.mark.parametrize(
    'uri_template',
    [
        '/missing',
        '/things/missing',
        '/things/{id}/extra',
        '/things/{thing_id}',
        '/',
    ],
)
def test_remove_unknown_route(uri_template):
    router = DefaultRouter()
    router.add_route('/things', Thing(1))
    router.add_route('/things/{id}', Thing(2))

    with pytest.raises(ValueError, match='No route'):
        router.remove_route(uri_template)

    assert _found(router, '/things') == 1
    assert _found(router, '/things/42') == 2


def test_remove_stub_route_raises():
    # NOTE(DrEricastor): '/things' only exists as a stub that leads to '/things/{id}'.
    router = DefaultRouter()
    router.add_route('/things/{id}', Thing(1))

    with pytest.raises(ValueError, match='No route'):
        router.remove_route('/things')

    assert _found(router, '/things/42') == 1


def test_remove_same_route_twice():
    router = DefaultRouter()
    router.add_route('/things', Thing(1))
    router.remove_route('/things')

    with pytest.raises(ValueError, match='No route'):
        router.remove_route('/things')


# App level
# =====================================================================


def test_app_remove_route(asgi, util):
    app = util.create_app(asgi)
    cls = AsyncThing if asgi else Thing
    app.add_route('/things', cls(1))
    app.add_route('/things/{id}', cls(2))

    client = testing.TestClient(app)
    assert client.simulate_get('/things').status_code == 200
    assert client.simulate_get('/things/7').json == {'id': 2}

    app.remove_route('/things')

    assert client.simulate_get('/things').status_code == 404
    assert client.simulate_get('/things/7').json == {'id': 2}

    app.remove_route('/things/{id}')

    assert client.simulate_get('/things/7').status_code == 404


def test_app_remove_unknown_route(asgi, util):
    app = util.create_app(asgi)

    with pytest.raises(ValueError, match='No route'):
        app.remove_route('/things')


@pytest.mark.parametrize('uri_template', [{}, set(), object()])
def test_app_remove_route_not_str(asgi, util, uri_template):
    app = util.create_app(asgi)

    with pytest.raises(TypeError):
        app.remove_route(uri_template)


@pytest.mark.parametrize('uri_template', ['things', '/things//more'])
def test_app_remove_route_invalid_template(asgi, util, uri_template):
    app = util.create_app(asgi)

    with pytest.raises(ValueError):
        app.remove_route(uri_template)


def test_app_remove_route_unsupported_router():
    class MinimalRouter:
        def add_route(self, uri_template, resource, **kwargs):
            pass

        def find(self, uri, req=None):
            return None

    app = falcon.App(router=MinimalRouter())

    with pytest.raises(NotImplementedError, match='remove_route'):
        app.remove_route('/things')
