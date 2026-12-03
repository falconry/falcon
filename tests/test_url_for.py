import uuid

import pytest

import falcon
from falcon import routing
from falcon import testing


class Things:
    def on_get(self, req, resp, **kwargs):
        resp.media = {key: str(value) for key, value in kwargs.items()}

    def on_get_item(self, req, resp, **kwargs):
        resp.media = {key: str(value) for key, value in kwargs.items()}


class AsyncThings:
    async def on_get(self, req, resp, **kwargs):
        resp.media = {key: str(value) for key, value in kwargs.items()}

    async def on_get_item(self, req, resp, **kwargs):
        resp.media = {key: str(value) for key, value in kwargs.items()}


@pytest.fixture
def app(asgi, util):
    return util.create_app(asgi)


@pytest.fixture
def things(asgi):
    return AsyncThings() if asgi else Things()


def test_static_template(app, things):
    app.add_route('/things', things)

    assert app.url_for(things) == '/things'


def test_root(app, things):
    app.add_route('/', things)

    assert app.url_for(things) == '/'


def test_fields_and_suffix(app, things):
    app.add_route('/things', things)
    app.add_route('/things/{thing_id:int}', things, suffix='item')

    url = app.url_for(things, {'thing_id': 42}, suffix='item')

    assert url == '/things/42'
    assert app.url_for(things) == '/things'
    assert testing.simulate_get(app, url).json == {'thing_id': '42'}


def test_complex_segment_and_converter_args(app, things):
    app.add_route('/files/{name}.{ext}/v/{version:int(min=1)}', things)

    url = app.url_for(things, {'name': 'a', 'ext': 'txt', 'version': 3})

    assert url == '/files/a.txt/v/3'


def test_uuid(app, things):
    app.add_route('/things/{uid:uuid}', things)
    uid = uuid.uuid4()

    url = app.url_for(things, {'uid': uid})

    assert testing.simulate_get(app, url).json == {'uid': str(uid)}


def test_values_are_percent_encoded(app, things):
    app.add_route('/things/{name}', things)

    assert app.url_for(things, {'name': 'a b?#/ç'}) == '/things/a%20b%3F%23%2F%C3%A7'


def test_path_converter_keeps_slashes(app, things):
    app.add_route('/files/{filepath:path}', things)

    url = app.url_for(things, {'filepath': 'docs/a b.txt'})

    assert url == '/files/docs/a%20b.txt'
    assert testing.simulate_get(app, url).status_code == 200


@pytest.mark.parametrize(
    'root_path, expected',
    [('', '/things'), ('/api', '/api/things'), ('/api/', '/api/things')],
)
def test_root_path(app, things, root_path, expected):
    app.add_route('/things', things)

    assert app.url_for(things, root_path=root_path) == expected


@pytest.mark.parametrize(
    'params, match',
    [
        (None, 'missing'),
        ({'thing_id': 1, 'other': 2}, 'unknown'),
        ({'thing_id': ''}, 'empty'),
    ],
)
def test_invalid_params(app, things, params, match):
    app.add_route('/things/{thing_id}', things)

    with pytest.raises(ValueError, match=match):
        app.url_for(things, params)


def test_resource_not_routed(app, things):
    with pytest.raises(ValueError, match='No route'):
        app.url_for(things)


def test_suffix_not_routed(app, things):
    app.add_route('/things', things)

    with pytest.raises(ValueError, match='No route'):
        app.url_for(things, suffix='item')


def test_instances_are_told_apart(app, asgi):
    cls = AsyncThings if asgi else Things
    first, second = cls(), cls()
    app.add_route('/first', first)
    app.add_route('/second', second)

    assert app.url_for(second) == '/second'


def test_ambiguous(app, things):
    app.add_route('/things', things)
    app.add_route('/stuff', things)

    with pytest.raises(ValueError, match='more than one'):
        app.url_for(things)


def test_overridden_route(app, asgi, things):
    app.add_route('/things', things)
    app.add_route('/things', AsyncThings() if asgi else Things())

    with pytest.raises(ValueError, match='No route'):
        app.url_for(things)


def test_get_uri_template():
    router = routing.CompiledRouter()
    things = Things()
    router.add_route('/things/{thing_id}', things, suffix='item')

    assert router.get_uri_template(things, suffix='item') == '/things/{thing_id}'


def test_unsupported_router():
    class MinimalRouter:
        def add_route(self, uri_template, resource, **kwargs):
            pass

        def find(self, uri, req=None):
            return None

    app = falcon.App(router=MinimalRouter())

    with pytest.raises(NotImplementedError, match='url_for'):
        app.url_for(Things())
