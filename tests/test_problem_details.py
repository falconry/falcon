import pytest

import falcon
from falcon import testing

MEDIA_PROBLEM = 'application/problem+json'


class Raiser:
    def __init__(self, error):
        self.error = error

    def on_get(self, req, resp):
        raise self.error


class AsyncRaiser(Raiser):
    async def on_get(self, req, resp):
        raise self.error


@pytest.fixture
def make_client(asgi, util):
    def make(error, enabled=True):
        app = util.create_app(asgi)
        app.resp_options.problem_error_serialization = enabled
        resource = AsyncRaiser(error) if asgi else Raiser(error)
        app.add_route('/', resource)
        return testing.TestClient(app)

    return make


def test_disabled_by_default():
    assert falcon.App().resp_options.problem_error_serialization is False


def test_disabled_keeps_current_format(make_client):
    client = make_client(falcon.HTTPNotFound(description='Nope'), enabled=False)

    result = client.simulate_get(headers={'Accept': MEDIA_PROBLEM})

    assert result.headers['Content-Type'] == falcon.MEDIA_JSON
    assert result.json == {'title': '404 Not Found', 'description': 'Nope'}


def test_problem_details(make_client):
    client = make_client(falcon.HTTPNotFound(description='Nope'))

    result = client.simulate_get(headers={'Accept': MEDIA_PROBLEM})

    assert result.status_code == 404
    assert result.headers['Content-Type'] == MEDIA_PROBLEM
    assert result.headers['Vary'] == 'Accept'
    assert result.json == {
        'type': 'about:blank',
        'title': 'Not Found',
        'status': 404,
        'detail': 'Nope',
    }


def test_custom_title_and_extension_members(make_client):
    error = falcon.HTTPBadRequest(
        title='Out of credit', code=42, href='http://example.com/help'
    )
    client = make_client(error)

    result = client.simulate_get(headers={'Accept': MEDIA_PROBLEM})

    assert result.json == {
        'type': 'about:blank',
        'title': 'Out of credit',
        'status': 400,
        'code': 42,
        'link': {
            'text': 'Documentation related to this error',
            'href': 'http://example.com/help',
            'rel': 'help',
        },
    }


def test_subclass_may_add_members(make_client):
    class OutOfCredit(falcon.HTTPForbidden):
        def to_problem_dict(self, obj_type=dict):
            result = super().to_problem_dict(obj_type)
            result['type'] = 'https://example.com/probs/out-of-credit'
            result['balance'] = 30
            return result

    client = make_client(OutOfCredit())

    result = client.simulate_get(headers={'Accept': MEDIA_PROBLEM})

    assert result.json['type'] == 'https://example.com/probs/out-of-credit'
    assert result.json['balance'] == 30


@pytest.mark.parametrize(
    'accept', [None, '*/*', 'application/json', 'application/vnd.foo+json']
)
def test_other_accept_keeps_current_format(make_client, accept):
    client = make_client(falcon.HTTPNotFound())
    headers = {'Accept': accept} if accept else {}

    result = client.simulate_get(headers=headers)

    assert result.headers['Content-Type'] == falcon.MEDIA_JSON
    assert result.json == {'title': '404 Not Found'}


def test_client_quality_is_honored(make_client):
    client = make_client(falcon.HTTPNotFound())

    result = client.simulate_get(
        headers={'Accept': f'application/json;q=0.5, {MEDIA_PROBLEM}'}
    )

    assert result.headers['Content-Type'] == MEDIA_PROBLEM


def test_without_json_handler(make_client):
    client = make_client(falcon.HTTPNotFound())
    del client.app.resp_options.media_handlers[falcon.MEDIA_JSON]

    result = client.simulate_get(headers={'Accept': MEDIA_PROBLEM})

    assert result.headers['Content-Type'] == MEDIA_PROBLEM
    assert result.json['status'] == 404
