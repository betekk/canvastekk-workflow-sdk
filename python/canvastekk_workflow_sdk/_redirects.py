"""Redirect policy for SDK requests that carry a credential (#424).

``urllib`` follows a 3xx by rebuilding the request from the original headers,
``Authorization`` included, and sending it to whatever scheme and host the
``Location`` names. The engine answers an unslashed collection URL with a
``307`` to an ``http://`` address, so a registry call that followed it sent
its ``ctk_`` key over one unencrypted hop.

Every SDK request that carries a credential refuses redirects. The urllib
call sites go through :func:`urlopen_refusing_redirects`; the httpx call
sites state ``follow_redirects=False`` and let ``raise_for_status()`` raise
for a 3xx. Either way a redirect is refused and raised as an error that
names the ``Location``. Nothing here requires HTTPS — which scheme to call
is the deployer's choice (``docs/decisions.md``); the rule is only that a
credential is never resent across a redirect.

Stdlib only: the deploy runner invokes the registry-convergence command
without a poetry environment.
"""

from __future__ import annotations

import contextlib
import http.client
import io
import urllib.error
import urllib.request
from email.message import Message
from typing import IO, NoReturn


def redirect_refused_message(url: str, code: int, location: str | None) -> str:
    """The one refusal text, shared by the urllib and the httpx call sites.

    Args:
        url: The URL that was answered with a redirect.
        code: The 3xx status of that answer.
        location: The ``Location`` header of that answer, if any.

    Returns:
        A message naming ``url``, ``code`` and the redirect target. It never
        carries a credential: only the URL and the answer's own header.
    """
    target = location or "(no Location header)"
    return (
        f"redirect refused — {url} was answered HTTP {code} redirecting to {target}; "
        "a credential is never resent across a redirect, call the canonical URL instead"
    )


class RedirectRefused(urllib.error.HTTPError):
    """A credentialed request was answered with a redirect; the SDK did not follow it.

    An :class:`urllib.error.HTTPError`, so a caller that already handles the
    engine's error statuses sees ``code`` (the 3xx) and ``url`` as if the
    redirect answer itself had been surfaced as an error — which is what
    refusing to follow it means. ``read()`` returns the refusal text.

    Attributes:
        location: The ``Location`` header of the refused answer, or ``None``.
    """

    def __init__(self, url: str, code: int, location: str | None, headers: Message | None = None) -> None:
        message = redirect_refused_message(url, code, location)
        super().__init__(url, code, message, headers, io.BytesIO(message.encode("utf-8")))
        self.location = location


class _RefuseRedirects(urllib.request.HTTPRedirectHandler):
    """Answer every redirect urllib would follow with :class:`RedirectRefused`.

    urllib follows 301, 302, 303, 307 and 308 for a GET, and 301, 302 and 303
    for a POST. Each of them is refused here, whatever the method.
    """

    def http_error_302(
        self,
        req: urllib.request.Request,
        fp: IO[bytes] | None,
        code: int,
        msg: str,
        headers: Message,
    ) -> NoReturn:
        # The redirect answer's own body is never read: release its connection.
        if fp is not None:
            with contextlib.suppress(Exception):
                fp.close()
        raise RedirectRefused(req.full_url, code, headers.get("Location"), headers)

    # The base class binds these to its own http_error_302; rebind them here.
    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


_OPENER = urllib.request.build_opener(_RefuseRedirects())


def urlopen_refusing_redirects(request: urllib.request.Request, timeout: float = 30.0) -> http.client.HTTPResponse:
    """Open ``request`` like ``urllib.request.urlopen``, never following a redirect.

    For every non-redirect answer this is ``urllib.request.urlopen`` with the
    same default handlers, proxies included. Only a redirect differs: it is
    raised instead of followed, so an ``Authorization`` header can never
    travel to another scheme or host. Intended for requests that carry a
    credential; a request without one gains nothing from it.

    Args:
        request: The request to send.
        timeout: Seconds to wait for the answer.

    Returns:
        The response, usable as a context manager.

    Raises:
        RedirectRefused: The server answered 301, 302, 303, 307 or 308.
        urllib.error.HTTPError: Any other error status, as ``urlopen`` raises it.
        urllib.error.URLError: The request could not be sent.
    """
    return _OPENER.open(request, timeout=timeout)
