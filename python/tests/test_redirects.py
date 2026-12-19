"""Tests for the redirect policy of credentialed SDK calls (#424)."""

from __future__ import annotations

import urllib.error
import urllib.request

import pytest

from canvastekk_workflow_sdk._redirects import RedirectRefused, urlopen_refusing_redirects

TOKEN = "ctk_" + "t" * 43
PATH = "/api/workflows/nodes/"


def _get(origin_base: str) -> urllib.request.Request:
    return urllib.request.Request(origin_base + PATH, headers={"Authorization": f"Bearer {TOKEN}"})


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_every_redirect_status_is_refused_without_forwarding_the_credential(redirect_servers, status):
    redirect_servers.redirect(status)

    with pytest.raises(RedirectRefused) as exc:
        urlopen_refusing_redirects(_get(redirect_servers.origin_base), timeout=5)

    assert isinstance(exc.value, urllib.error.HTTPError)
    assert exc.value.code == status
    assert exc.value.location == redirect_servers.target_url(PATH)
    assert exc.value.location in str(exc.value)
    assert TOKEN not in str(exc.value)
    assert redirect_servers.target_requests == []
    assert len(redirect_servers.origin_requests) == 1


def test_a_redirect_without_a_location_is_refused_and_says_so(redirect_servers):
    redirect_servers.respond = lambda request: (307, {}, b"")

    with pytest.raises(RedirectRefused) as exc:
        urlopen_refusing_redirects(_get(redirect_servers.origin_base), timeout=5)

    assert exc.value.code == 307
    assert exc.value.location is None
    assert "no Location header" in str(exc.value)


def test_a_location_in_another_scheme_is_refused_like_any_other(redirect_servers):
    redirect_servers.respond = lambda request: (307, {"Location": "file:///etc/passwd"}, b"")

    with pytest.raises(RedirectRefused) as exc:
        urlopen_refusing_redirects(_get(redirect_servers.origin_base), timeout=5)

    assert exc.value.location == "file:///etc/passwd"
    assert len(redirect_servers.origin_requests) == 1


def test_a_non_redirect_answer_passes_through(redirect_servers):
    body = b'{"content": []}'
    redirect_servers.respond = lambda request: (200, {"Content-Type": "application/json"}, body)

    with urlopen_refusing_redirects(_get(redirect_servers.origin_base), timeout=5) as resp:
        assert resp.status == 200
        assert resp.read() == body

    assert [r.authorization for r in redirect_servers.origin_requests] == [f"Bearer {TOKEN}"]


def test_an_error_status_still_raises_plain_http_error(redirect_servers):
    redirect_servers.respond = lambda request: (404, {}, b"gone")

    with pytest.raises(urllib.error.HTTPError) as exc:
        urlopen_refusing_redirects(_get(redirect_servers.origin_base), timeout=5)

    assert exc.value.code == 404
    assert not isinstance(exc.value, RedirectRefused)
