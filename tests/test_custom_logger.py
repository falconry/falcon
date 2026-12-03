import io
import logging

import pytest

import falcon
import falcon.asgi
import falcon.testing as testing

MESSAGE = 'Something went wrong'


class LoggingResource:
    def on_get(self, req, resp):
        req.log_error(MESSAGE)

    def on_post(self, req, resp):
        raise ValueError('Boink')


class LoggingResourceAsync:
    async def on_get(self, req, resp):
        req.log_error(MESSAGE)

    async def on_post(self, req, resp):
        raise ValueError('Boink')


@pytest.fixture
def logger():
    return logging.getLogger('tests.custom_logger')


@pytest.fixture
def client(asgi, util, logger):
    app = util.create_app(asgi, logger=logger)
    app.add_route('/things', LoggingResourceAsync() if asgi else LoggingResource())
    return testing.TestClient(app)


def test_logger_is_stored_in_req_options(asgi, util, logger):
    assert util.create_app(asgi).req_options.logger is None
    assert util.create_app(asgi, logger=logger).req_options.logger is logger


def test_log_error_uses_logger(client, logger, caplog):
    with caplog.at_level(logging.ERROR, logger=logger.name):
        result = client.simulate_get('/things', query_string='amount=10')

    assert result.status_code == 200
    record = next(rec for rec in caplog.records if rec.name == logger.name)
    assert record.levelno == logging.ERROR
    assert record.getMessage() == f'[FALCON] GET /things?amount=10 => {MESSAGE}'


def test_unhandled_exception_uses_logger(client, logger, caplog):
    with caplog.at_level(logging.DEBUG):
        result = client.simulate_post('/things')

    assert result.status_code == 500
    records = [rec for rec in caplog.records if rec.levelno == logging.ERROR]
    assert [rec.name for rec in records] == [logger.name]
    assert records[0].exc_info[0] is ValueError


@pytest.mark.parametrize('method', ['GET', 'POST'])
def test_wsgi_errors_is_bypassed(logger, method):
    app = falcon.App(logger=logger)
    app.add_route('/things', LoggingResource())
    wsgierrors = io.StringIO()

    testing.TestClient(app).simulate_request(method, '/things', wsgierrors=wsgierrors)

    assert wsgierrors.getvalue() == ''


@pytest.mark.parametrize(
    'method, expected',
    [('GET', MESSAGE), ('POST', 'ValueError: Boink')],
)
def test_wsgi_errors_in_tandem(logger, caplog, method, expected):
    app = falcon.App(logger=logger)
    app.req_options.log_to_wsgi_errors = True
    app.add_route('/things', LoggingResource())
    wsgierrors = io.StringIO()

    with caplog.at_level(logging.ERROR, logger=logger.name):
        testing.TestClient(app).simulate_request(
            method, '/things', wsgierrors=wsgierrors
        )

    assert expected in wsgierrors.getvalue()
    assert [rec.name for rec in caplog.records] == [logger.name]


def test_default_wsgi_behavior_is_unchanged(caplog):
    app = falcon.App()
    app.add_route('/things', LoggingResource())
    wsgierrors = io.StringIO()

    with caplog.at_level(logging.DEBUG):
        testing.TestClient(app).simulate_get('/things', wsgierrors=wsgierrors)

    assert MESSAGE in wsgierrors.getvalue()
    assert caplog.records == []


def test_default_asgi_behavior_is_unchanged(caplog):
    app = falcon.asgi.App()
    app.add_route('/things', LoggingResourceAsync())
    client = testing.TestClient(app)

    with caplog.at_level(logging.ERROR, logger='falcon'):
        assert client.simulate_post('/things').status_code == 500
        assert client.simulate_get('/things').status_code == 500

    assert [rec.name for rec in caplog.records] == ['falcon', 'falcon']
    assert caplog.records[-1].exc_info[0] is NotImplementedError
