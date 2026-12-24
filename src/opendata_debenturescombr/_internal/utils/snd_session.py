"""Cookie-keeping download for SND exports that only answer after a priming POST.

``vencimentosantecipados_e.asp`` returns 500 unless the same session first POSTed
``vencimentosantecipados_r.asp`` with the dates: the ``ASPSESSIONID`` cookie that POST sets
carries the query.
"""

from __future__ import annotations

from http.client import HTTPException, HTTPResponse
from http.cookiejar import CookieJar
from pathlib import Path
from urllib import parse, request
from urllib.error import HTTPError

from opendata_debenturescombr._internal.utils.http_downloader import read_complete
from opendata_debenturescombr._internal.utils.no_redirect_handler import NoRedirectHandler
from opendata_debenturescombr._internal.utils.typing import type_checker


STR_BROWSER_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0 Safari/537.36"
)
_TIMEOUT_SECONDS = 30
_BYTES_NO_RESULT = "Não existe resposta".encode("latin-1")


@type_checker
def _open_response(
    *, cls_opener: request.OpenerDirector, cls_target: str | request.Request, int_timeout_s: int
) -> HTTPResponse:
    """Open one request, closing an error response before it escapes.

    An ``HTTPError`` holds the open response body; left unclosed it is only released by the
    garbage collector, which Python 3.14 reports as an unraisable exception.

    Raises
    ------
    HTTPError
        On an error status, after its body is closed.
    """
    try:
        return cls_opener.open(cls_target, timeout=int_timeout_s)  # noqa: S310
    except HTTPError as cls_err:
        cls_err.close()
        raise


@type_checker
def _fetch(
    *,
    cls_opener: request.OpenerDirector,
    cls_target: str | request.Request,
    int_timeout_s: int,
) -> bytes:
    """Open one request and return its whole body.

    Raises
    ------
    OSError
        On a transport failure, a cut-short body (``IncompleteRead``) or one that differs from
        its declared ``Content-Length``.
    """
    try:
        with _open_response(
            cls_opener=cls_opener, cls_target=cls_target, int_timeout_s=int_timeout_s
        ) as cls_response:
            return read_complete(cls_response, str_url=cls_response.url)
    except HTTPException as cls_err:
        raise OSError(f"Download cut short: {cls_err}") from cls_err


@type_checker
def download_primed(
    *,
    str_url: str,
    path_dest: Path,
    str_prime_url: str,
    dict_prime_form: dict[str, str],
    bytes_if_empty: bytes,
    int_timeout_s: int = _TIMEOUT_SECONDS,
) -> Path:
    """POST the priming form, then fetch ``str_url`` with the cookie it set.

    The URLs are package constants, never user input, so the host check of ``http_downloader``
    is not repeated here. Redirects are still refused, as there: the source answers 200 on the
    priming POST and the export, so a redirect means the content would come from a location
    the package never named.

    Parameters
    ----------
    str_url : str
        The export URL.
    path_dest : pathlib.Path
        Destination file; its parent is created if missing.
    str_prime_url : str
        The ``_r.asp`` page the form is POSTed to.
    dict_prime_form : dict[str, str]
        The form fields (dates as ``dd/mm/aaaa``).
    bytes_if_empty : bytes
        What to write when the priming page says the query has no results: the export itself
        answers HTTP 500 then, so it is not fetched.
    int_timeout_s : int, optional
        Socket timeout per request, by default 30.

    Returns
    -------
    pathlib.Path
        ``path_dest``, holding the export bytes.

    Raises
    ------
    OSError
        On a transport failure, a download cut short of its ``Content-Length``, or an HTTP error
        status, redirects included (``HTTPError`` is an ``OSError``). The export answers 500
        when the priming page neither lists results nor says there are none, as it does for a
        range the source rejects (a far-future one).
    """
    cls_opener = request.build_opener(NoRedirectHandler, request.HTTPCookieProcessor(CookieJar()))
    cls_opener.addheaders = [("User-Agent", STR_BROWSER_USER_AGENT)]
    cls_prime = request.Request(  # noqa: S310 -- constant https URL
        str_prime_url, data=parse.urlencode(dict_prime_form).encode(), method="POST"
    )
    bytes_primed = _fetch(cls_opener=cls_opener, cls_target=cls_prime, int_timeout_s=int_timeout_s)
    if _BYTES_NO_RESULT in bytes_primed:
        bytes_body = bytes_if_empty
    else:
        bytes_body = _fetch(cls_opener=cls_opener, cls_target=str_url, int_timeout_s=int_timeout_s)
    path_dest.parent.mkdir(parents=True, exist_ok=True)
    path_dest.write_bytes(bytes_body)
    return path_dest
