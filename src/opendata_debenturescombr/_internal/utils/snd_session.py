"""Cookie-keeping download for SND exports that only answer after a priming POST.

``vencimentosantecipados_e.asp`` returns 500 unless the same session first POSTed
``vencimentosantecipados_r.asp`` with the dates: the ``ASPSESSIONID`` cookie that POST sets
carries the query. The URLs are package constants, never user input, so the SSRF guard of
``http_downloader`` is not repeated here.
"""

from __future__ import annotations

from http.cookiejar import CookieJar
from pathlib import Path
from urllib import parse, request

from opendata_debenturescombr._internal.utils.typing import type_checker


STR_BROWSER_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0 Safari/537.36"
)
_TIMEOUT_SECONDS = 30
_BYTES_NO_RESULT = "Não existe resposta".encode("latin-1")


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
        On a transport failure or an HTTP error status (``HTTPError`` is an ``OSError``).
    """
    cls_opener = request.build_opener(request.HTTPCookieProcessor(CookieJar()))
    cls_opener.addheaders = [("User-Agent", STR_BROWSER_USER_AGENT)]
    cls_prime = request.Request(  # noqa: S310 -- constant https URL
        str_prime_url, data=parse.urlencode(dict_prime_form).encode(), method="POST"
    )
    with cls_opener.open(cls_prime, timeout=int_timeout_s) as cls_primed:
        bool_empty = _BYTES_NO_RESULT in cls_primed.read()
    if bool_empty:
        bytes_body = bytes_if_empty
    else:
        with cls_opener.open(str_url, timeout=int_timeout_s) as cls_response:  # noqa: S310
            bytes_body = cls_response.read()
    path_dest.parent.mkdir(parents=True, exist_ok=True)
    path_dest.write_bytes(bytes_body)
    return path_dest
