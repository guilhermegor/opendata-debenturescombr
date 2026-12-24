"""Redirect handler that refuses to follow redirects (SSRF guard)."""

from __future__ import annotations

from http.client import HTTPMessage, HTTPResponse
from typing import IO
from urllib import error, request

from opendata_debenturescombr._internal.utils.typing import TypeChecker


class NoRedirectHandler(request.HTTPRedirectHandler, metaclass=TypeChecker):
    """Redirect handler that refuses to follow any redirect (SSRF guard).

    ``urllib`` follows 3xx automatically through the default opener and fetches the
    redirect target **without** re-validating its host — a classic SSRF bypass. Raising
    here turns any redirect into an error the caller treats as a failed (broken) download.
    """

    def redirect_request(  # noqa: PLR0917, PLR6301 -- overrides the urllib handler signature
        self,
        req: request.Request,
        fp: IO[bytes] | HTTPResponse,
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> None:
        """Reject the redirect instead of following it.

        Parameters
        ----------
        req : urllib.request.Request
            The original request.
        fp : IO[bytes] or http.client.HTTPResponse
            The response file object.
        code : int
            The 3xx status code.
        msg : str
            The status message.
        headers : HTTPMessage
            The response headers.
        newurl : str
            The redirect target.

        Raises
        ------
        urllib.error.HTTPError
            Always — redirects are not followed.
        """
        raise error.HTTPError(req.full_url, code, f"redirect blocked to {newurl!r}", headers, fp)
