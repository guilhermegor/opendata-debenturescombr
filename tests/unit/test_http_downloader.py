"""Unit tests for the Content-Length check in ``download_file`` (network mocked)."""

from http.client import (
    BadStatusLine,
    CannotSendRequest,
    HTTPMessage,
    HTTPResponse,
    IncompleteRead,
    LineTooLong,
)
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib import error, request

import pytest

from opendata_debenturescombr._internal.utils import http_downloader as mod
from opendata_debenturescombr._internal.utils.no_redirect_handler import NoRedirectHandler


def _response(*, bytes_body: bytes, str_length: str | None) -> MagicMock:
    """Build a fake urllib response context manager.

    Parameters
    ----------
    bytes_body : bytes
        The body ``read`` returns.
    str_length : str or None
        The ``Content-Length`` header value, ``None`` when absent.

    Returns
    -------
    unittest.mock.MagicMock
        The fake response.
    """
    cls_response = MagicMock(spec=HTTPResponse)
    cls_response.status = 200
    cls_response.headers = {} if str_length is None else {"Content-Length": str_length}
    cls_response.read.return_value = bytes_body
    cls_response.__enter__.return_value = cls_response
    return cls_response


def _download(*, path_dest: Path, cls_response: MagicMock) -> Path:
    """Run ``download_file`` against a fake response.

    Parameters
    ----------
    path_dest : pathlib.Path
        Where to write.
    cls_response : unittest.mock.MagicMock
        The fake response.

    Returns
    -------
    pathlib.Path
        The written path.
    """
    with (
        patch.object(mod, "_assert_url_allowed"),
        patch.object(mod._OPENER, "open", return_value=cls_response),
        patch("time.sleep"),
    ):
        return mod.download_file("https://x.test/a", path_dest=path_dest)


def test_download_file_complete_body_is_written(tmp_path: Path) -> None:
    """A body matching ``Content-Length`` is written.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest temp dir.
    """
    path_dest = tmp_path / "out.xls"
    _download(path_dest=path_dest, cls_response=_response(bytes_body=b"abcd", str_length="4"))
    assert path_dest.read_bytes() == b"abcd"


def test_download_file_short_body_raises(tmp_path: Path) -> None:
    """A body shorter than ``Content-Length`` raises ``OSError``.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest temp dir.
    """
    with pytest.raises(OSError, match="cut short"):
        _download(
            path_dest=tmp_path / "out.xls",
            cls_response=_response(bytes_body=b"ab", str_length="4"),
        )


def test_download_file_short_body_leaves_no_file(tmp_path: Path) -> None:
    """A refused download leaves nothing at ``path_dest``.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest temp dir.
    """
    path_dest = tmp_path / "out.xls"
    cls_response = _response(bytes_body=b"", str_length="4")
    cls_response.read.side_effect = IncompleteRead(b"ab", 2)
    with pytest.raises(OSError, match="cut short"):
        _download(path_dest=path_dest, cls_response=cls_response)
    assert not path_dest.exists()


def test_download_file_missing_header_is_not_checked(tmp_path: Path) -> None:
    """Without ``Content-Length`` nothing is checked and the body is written.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest temp dir.
    """
    path_dest = tmp_path / "out.xls"
    _download(path_dest=path_dest, cls_response=_response(bytes_body=b"ab", str_length=None))
    assert path_dest.read_bytes() == b"ab"


def test_download_file_incomplete_read_raises_oserror(tmp_path: Path) -> None:
    """An ``IncompleteRead`` from ``http.client`` is mapped to ``OSError``.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest temp dir.
    """
    cls_response = _response(bytes_body=b"", str_length="4")
    cls_response.read.side_effect = IncompleteRead(b"ab", 2)
    with pytest.raises(OSError, match="cut short"):
        _download(path_dest=tmp_path / "out.xls", cls_response=cls_response)


def test_download_file_short_then_complete_is_retried(tmp_path: Path) -> None:
    """A short body is retried and the complete one is written.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest temp dir.
    """
    path_dest = tmp_path / "out.xls"
    cls_short = _response(bytes_body=b"", str_length="4")
    cls_short.read.side_effect = IncompleteRead(b"ab", 2)
    cls_full = _response(bytes_body=b"abcd", str_length="4")
    with (
        patch.object(mod, "_assert_url_allowed"),
        patch.object(mod._OPENER, "open", side_effect=[cls_short, cls_full]),
        patch("time.sleep"),
    ):
        mod.download_file("https://x.test/a", path_dest=path_dest)
    assert path_dest.read_bytes() == b"abcd"


def test_download_file_malformed_length_is_not_checked(tmp_path: Path) -> None:
    """A non-numeric ``Content-Length`` skips the comparison instead of raising.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest temp dir.
    """
    path_dest = tmp_path / "out.xls"
    _download(path_dest=path_dest, cls_response=_response(bytes_body=b"ab", str_length="4, 4"))
    assert path_dest.read_bytes() == b"ab"


def test_download_file_chunked_length_mismatch_is_not_checked(tmp_path: Path) -> None:
    """A chunked response ignores a mismatching ``Content-Length``.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest temp dir.
    """
    path_dest = tmp_path / "out.xls"
    cls_response = _response(bytes_body=b"ab", str_length="4")
    cls_response.headers["Transfer-Encoding"] = "chunked"
    _download(path_dest=path_dest, cls_response=cls_response)
    assert path_dest.read_bytes() == b"ab"


def test_download_file_non_ascii_digit_length_is_not_checked(tmp_path: Path) -> None:
    """A ``Content-Length`` of non-ASCII digits skips the comparison instead of raising.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest temp dir.
    """
    path_dest = tmp_path / "out.xls"
    _download(path_dest=path_dest, cls_response=_response(bytes_body=b"ab", str_length="4²"))
    assert path_dest.read_bytes() == b"ab"


@pytest.mark.parametrize("cls_error", [BadStatusLine, LineTooLong])
def test_download_file_transient_http_error_is_retried(*, tmp_path: Path, cls_error: type) -> None:
    """A transient ``http.client`` error is mapped to ``OSError`` and retried.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest temp dir.
    cls_error : type
        The ``http.client`` exception raised by the first attempt.
    """
    path_dest = tmp_path / "out.xls"
    cls_bad = _response(bytes_body=b"", str_length="4")
    cls_bad.read.side_effect = cls_error("bad")
    cls_full = _response(bytes_body=b"abcd", str_length="4")
    with (
        patch.object(mod, "_assert_url_allowed"),
        patch.object(mod._OPENER, "open", side_effect=[cls_bad, cls_full]),
        patch("time.sleep"),
    ):
        mod.download_file("https://x.test/a", path_dest=path_dest)
    assert path_dest.read_bytes() == b"abcd"


def test_download_file_over_long_length_is_not_checked(tmp_path: Path) -> None:
    """A ``Content-Length`` beyond 18 digits is treated as absent instead of raising.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest temp dir.
    """
    path_dest = tmp_path / "out.xls"
    _download(path_dest=path_dest, cls_response=_response(bytes_body=b"ab", str_length="9" * 5000))
    assert path_dest.read_bytes() == b"ab"


def test_download_file_improper_connection_state_is_not_retried(tmp_path: Path) -> None:
    """An ``ImproperConnectionState`` error propagates after a single attempt.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest temp dir.
    """
    with (
        patch.object(mod, "_assert_url_allowed"),
        patch.object(mod._OPENER, "open", side_effect=CannotSendRequest()) as mock_open,
        patch("time.sleep"),
        pytest.raises(CannotSendRequest),
    ):
        mod.download_file("https://x.test/a", path_dest=tmp_path / "out.xls")
    assert mock_open.call_count == 1


def test_no_redirect_handler_redirect_raises_http_error_with_target() -> None:
    """A redirect is refused with an HTTPError naming the blocked target."""
    cls_req = request.Request("https://example.com/a")
    with pytest.raises(error.HTTPError) as cls_exc:
        NoRedirectHandler().redirect_request(
            cls_req,
            MagicMock(spec=HTTPResponse),
            302,
            "Found",
            HTTPMessage(),
            "http://169.254.169.254/",
        )
    assert cls_exc.value.code == 302
    assert cls_exc.value.msg == "redirect blocked to 'http://169.254.169.254/'"
    assert cls_exc.value.url == "https://example.com/a"
