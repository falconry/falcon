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


@pytest.mark.parametrize('size', [-2, -100])
def test_read_with_unsupported_negative_size(size):
    bs = BoundedStream(io.BytesIO(b'bodyNEXT_REQUEST'), 4)

    with pytest.raises(ValueError, match='must be None, -1, or a non-negative'):
        bs.read(size)

    # NOTE: The failed read must not consume the underlying stream or alter
    #   the remaining-byte count, so a subsequent read still respects the
    #   declared content length.
    assert bs.read() == b'body'
    assert bs.eof


@pytest.mark.parametrize('method', ['readline', 'readlines'])
def test_read_lines_with_unsupported_negative_size(method):
    bs = BoundedStream(io.BytesIO(b'body\nNEXT_REQUEST'), 5)

    with pytest.raises(ValueError, match='must be None, -1, or a non-negative'):
        getattr(bs, method)(-2)

    assert bs.readline() == b'body\n'
    assert bs.eof


def test_exhausted():
    bs = BoundedStream(io.BytesIO(b'foobar'), 6)
    assert not bs.eof
    with pytest.warns(DeprecatedWarning, match='Use `eof` instead'):
        assert not bs.is_exhausted
    assert bs.read() == b'foobar'
    assert bs.eof
    with pytest.warns(DeprecatedWarning, match='Use `eof` instead'):
        assert bs.is_exhausted
