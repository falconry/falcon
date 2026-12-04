import io

import pytest

from falcon.stream import BoundedStream
from falcon.util.deprecation import DeprecatedWarning


@pytest.fixture
def bounded_stream():
    return BoundedStream(io.BytesIO(), 1024)


def test_not_writable(bounded_stream):
    assert not bounded_stream.writable()

    with pytest.raises(OSError):
        bounded_stream.write(b'something something')


def test_exhausted():
    bs = BoundedStream(io.BytesIO(b'foobar'), 6)
    assert not bs.eof
    with pytest.warns(DeprecatedWarning, match='Use `eof` instead'):
        assert not bs.is_exhausted
    assert bs.read() == b'foobar'
    assert bs.eof
    with pytest.warns(DeprecatedWarning, match='Use `eof` instead'):
        assert bs.is_exhausted


def test_read_size_below_minus_one():
    stream = BoundedStream(io.BytesIO(b'bodyNEXT_REQUEST'), 4)

    for size in (-2, -100):
        with pytest.raises(ValueError):
            stream.read(size)

    assert stream.read() == b'body'
    assert stream.eof


def test_readline_size_below_minus_one():
    stream = BoundedStream(io.BytesIO(b'body\nNEXT'), 4)

    with pytest.raises(ValueError):
        stream.readline(-2)

    assert stream.readline() == b'body'


def test_readlines_size_below_minus_one():
    stream = BoundedStream(io.BytesIO(b'body\nNEXT'), 4)

    with pytest.raises(ValueError):
        stream.readlines(-2)

    assert stream.readlines() == [b'body\n']
