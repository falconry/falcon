"""Tests for the form/files parameters in simulate_request."""

import pytest

import falcon
from falcon import media
from falcon import testing


class MultipartReceiver:
    """WSGI resource that parses multipart form data and echoes parts."""

    def on_post(self, req, resp):
        parts = []
        for part in req.get_media():
            parts.append(
                {
                    'content_type': part.content_type,
                    'data': part.data.decode(),
                    'filename': part.filename,
                    'name': part.name,
                }
            )
        resp.media = parts


class AsyncMultipartReceiver:
    """ASGI resource that parses multipart form data and echoes parts."""

    async def on_post(self, req, resp):
        parts = []
        form = await req.get_media()
        async for part in form:
            parts.append(
                {
                    'content_type': part.content_type,
                    'data': (await part.data).decode(),
                    'filename': part.filename,
                    'name': part.name,
                }
            )
        resp.media = parts


@pytest.fixture(params=[False, True], ids=['wsgi', 'asgi'])
def client(request):
    asgi = request.param
    if asgi:
        app = falcon.asgi.App()
        resource = AsyncMultipartReceiver()
    else:
        app = falcon.App()
        resource = MultipartReceiver()

    multipart_handler = media.MultipartFormHandler()
    app.req_options.media_handlers = media.Handlers(
        {
            falcon.MEDIA_JSON: media.JSONHandler(),
            falcon.MEDIA_MULTIPART: multipart_handler,
        }
    )
    app.add_route('/upload', resource)
    return testing.TestClient(app)


class TestFormOnly:
    """Sending form fields without file uploads."""

    def test_single_field(self, client):
        resp = client.simulate_post('/upload', form={'greeting': 'hello'})

        assert resp.status_code == 200
        parts = resp.json
        assert len(parts) == 1
        assert parts[0]['name'] == 'greeting'
        assert parts[0]['data'] == 'hello'
        assert parts[0]['filename'] is None

    def test_multiple_fields(self, client):
        resp = client.simulate_post(
            '/upload',
            form={'first': 'Alice', 'last': 'Smith'},
        )

        assert resp.status_code == 200
        parts = resp.json
        assert len(parts) == 2
        names = {p['name']: p['data'] for p in parts}
        assert names['first'] == 'Alice'
        assert names['last'] == 'Smith'

    def test_unicode_value(self, client):
        resp = client.simulate_post(
            '/upload',
            form={'message': 'café ☃'},
        )

        assert resp.status_code == 200
        assert resp.json[0]['data'] == 'café ☃'


class TestFilesOnly:
    """Sending file uploads without additional form fields."""

    def test_file_as_bytes(self, client):
        resp = client.simulate_post(
            '/upload',
            files={'doc': b'file content here'},
        )

        assert resp.status_code == 200
        parts = resp.json
        assert len(parts) == 1
        assert parts[0]['name'] == 'doc'
        assert parts[0]['data'] == 'file content here'
        assert parts[0]['content_type'] == 'application/octet-stream'
        assert parts[0]['filename'] is None

    def test_file_with_filename(self, client):
        resp = client.simulate_post(
            '/upload',
            files={'doc': ('report.txt', b'The report')},
        )

        assert resp.status_code == 200
        part = resp.json[0]
        assert part['name'] == 'doc'
        assert part['filename'] == 'report.txt'
        assert part['data'] == 'The report'

    def test_file_with_content_type(self, client):
        resp = client.simulate_post(
            '/upload',
            files={'doc': ('notes.html', b'<h1>Hi</h1>', 'text/html')},
        )

        assert resp.status_code == 200
        part = resp.json[0]
        assert part['filename'] == 'notes.html'
        assert part['content_type'] == 'text/html'
        assert part['data'] == '<h1>Hi</h1>'

    def test_multiple_files(self, client):
        resp = client.simulate_post(
            '/upload',
            files={
                'file1': ('a.txt', b'aaa', 'text/plain'),
                'file2': ('b.txt', b'bbb', 'text/plain'),
            },
        )

        assert resp.status_code == 200
        parts = resp.json
        assert len(parts) == 2


class TestFormAndFiles:
    """Sending both form fields and file uploads."""

    def test_combined(self, client):
        resp = client.simulate_post(
            '/upload',
            form={'description': 'My upload'},
            files={'attachment': ('data.csv', b'a,b,c\n1,2,3', 'text/csv')},
        )

        assert resp.status_code == 200
        parts = resp.json
        assert len(parts) == 2

        by_name = {p['name']: p for p in parts}
        assert by_name['description']['data'] == 'My upload'
        assert by_name['description']['filename'] is None
        assert by_name['attachment']['filename'] == 'data.csv'
        assert by_name['attachment']['data'] == 'a,b,c\n1,2,3'
        assert by_name['attachment']['content_type'] == 'text/csv'


class TestFilesList:
    """Files specified as a list of tuples for duplicate field names."""

    def test_duplicate_field_names(self, client):
        resp = client.simulate_post(
            '/upload',
            files=[
                ('doc', ('one.txt', b'first', 'text/plain')),
                ('doc', ('two.txt', b'second', 'text/plain')),
            ],
        )

        assert resp.status_code == 200
        parts = resp.json
        assert len(parts) == 2
        assert all(p['name'] == 'doc' for p in parts)
        filenames = [p['filename'] for p in parts]
        assert 'one.txt' in filenames
        assert 'two.txt' in filenames


class TestStandaloneSimulate:
    """The form/files params work with module-level simulate functions."""

    def test_simulate_post(self):
        app = falcon.App()
        app.req_options.media_handlers = media.Handlers(
            {
                falcon.MEDIA_JSON: media.JSONHandler(),
                falcon.MEDIA_MULTIPART: media.MultipartFormHandler(),
            }
        )
        app.add_route('/upload', MultipartReceiver())

        resp = testing.simulate_post(
            app,
            '/upload',
            form={'key': 'value'},
            files={'file': ('f.bin', b'\x00\x01', 'application/octet-stream')},
        )

        assert resp.status_code == 200
        assert len(resp.json) == 2


class TestConflicts:
    """The form/files params conflict with body, json, and msgpack."""

    def test_form_with_body_raises(self):
        app = falcon.App()
        client = testing.TestClient(app)

        with pytest.raises(ValueError, match='form/files.*body'):
            client.simulate_post('/x', form={'a': 'b'}, body=b'raw')

    def test_files_with_json_raises(self):
        app = falcon.App()
        client = testing.TestClient(app)

        with pytest.raises(ValueError, match='form/files.*json'):
            client.simulate_post('/x', files={'f': b'data'}, json={'k': 'v'})

    def test_form_with_msgpack_raises(self):
        app = falcon.App()
        client = testing.TestClient(app)

        with pytest.raises(ValueError, match='form/files.*msgpack'):
            client.simulate_post('/x', form={'a': 'b'}, msgpack={'k': 'v'})


class TestEdgeCases:
    """Edge cases for form/files encoding."""

    def test_empty_string_form_value(self, client):
        resp = client.simulate_post('/upload', form={'field': ''})

        assert resp.status_code == 200
        assert resp.json[0]['data'] == ''
        assert resp.json[0]['name'] == 'field'

    def test_empty_bytes_file(self, client):
        resp = client.simulate_post(
            '/upload',
            files={'doc': ('empty.bin', b'', 'application/octet-stream')},
        )

        assert resp.status_code == 200
        assert resp.json[0]['data'] == ''
        assert resp.json[0]['filename'] == 'empty.bin'

    def test_form_only_no_files(self, client):
        resp = client.simulate_post('/upload', form={'key': 'val'}, files=None)

        assert resp.status_code == 200
        assert len(resp.json) == 1
        assert resp.json[0]['name'] == 'key'

    def test_files_only_no_form(self, client):
        resp = client.simulate_post('/upload', form=None, files={'f': b'data'})

        assert resp.status_code == 200
        assert len(resp.json) == 1
        assert resp.json[0]['name'] == 'f'

    def test_large_form_value(self, client):
        big_value = 'x' * 10000
        resp = client.simulate_post('/upload', form={'big': big_value})

        assert resp.status_code == 200
        assert resp.json[0]['data'] == big_value

    def test_large_file(self, client):
        big_data = b'\x00' * 50000
        resp = client.simulate_post(
            '/upload',
            files={'big': ('big.bin', big_data, 'application/octet-stream')},
        )

        assert resp.status_code == 200
        assert len(resp.json[0]['data']) == 50000

    def test_content_type_kwarg_overridden_by_form(self, client):
        resp = client.simulate_post(
            '/upload',
            form={'a': 'b'},
            content_type='text/plain',
        )

        assert resp.status_code == 200
        assert len(resp.json) == 1


class TestContentTypeHeader:
    """The multipart Content-Type header is set automatically."""

    def test_content_type_set(self, client):
        resp = client.simulate_post('/upload', form={'x': 'y'})

        assert resp.status_code == 200
        assert len(resp.json) == 1
