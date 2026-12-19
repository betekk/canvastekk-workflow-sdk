"""Tests for the registry-convergence CLI command (DA-3086).

Ported 1:1 from the absorbed in-repo test suites (DA-3070/DA-3071/DA-3084)
minus the per-repo slug-file drift guards, which are repo-specific and stay
in the consuming repos. Covers the four-clause drain predicate and the
presence-only staged assert against the POST-drain snapshot.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import urllib.error
from pathlib import Path

import pytest

from canvastekk_workflow_sdk import workflow_node_registry_convergence as convergence
from canvastekk_workflow_sdk.workflow_node_registry_convergence import (
    DRAIN_ROUNDS,
    PAGE_SIZE,
    _delete,
    assert_staged,
    canonical_from_invoke_url,
    compute_drain,
    converge,
    drain,
    fetch_actives,
    history_slugs,
    load_declared,
    main,
)

INVOKE_BASE = "https://nodes.lambda-url.ap-southeast-1.on.aws"
TOKEN = "ctk_" + "t" * 43


def _node(slug: str, invoke_base: str | None = INVOKE_BASE) -> dict:
    """A registry active whose invoke_url belongs to invoke_base (or elsewhere)."""
    if invoke_base is None:
        return {"name": f"{slug}-x", "slug": slug, "invoke_url": None}
    base = invoke_base.rstrip("/")
    return {
        "name": f"{slug}-lambda",
        "slug": f"{slug}-lambda",
        "invoke_url": f"{base}/nodes/{slug}/execute",
    }


class TestCanonicalFromInvokeUrl:
    def test_matches_this_deploy(self):
        assert canonical_from_invoke_url(f"{INVOKE_BASE}/nodes/cds-file/execute", INVOKE_BASE) == "cds-file"

    def test_rejects_other_invoke_base(self):
        assert (
            canonical_from_invoke_url(
                "https://other.lambda-url.on.aws/nodes/cds-file/execute",
                INVOKE_BASE,
            )
            is None
        )

    def test_rejects_non_execute_path(self):
        assert canonical_from_invoke_url(f"{INVOKE_BASE}/nodes/cds-file/manifest", INVOKE_BASE) is None

    def test_rejects_none(self):
        assert canonical_from_invoke_url(None, INVOKE_BASE) is None


class TestComputeDrain:
    def test_drains_history_declared_file_removed_owned(self):
        actives = [_node("legacy-old-check")]
        drain = compute_drain(
            actives,
            history={"legacy-old-check", "cds-file"},
            declared={"cds-file"},
            invoke_base=INVOKE_BASE,
        )
        assert [n["name"] for n in drain] == ["legacy-old-check-lambda"]

    def test_never_drains_slug_still_in_file(self):
        actives = [_node("cds-file")]
        drain = compute_drain(
            actives,
            history={"cds-file"},
            declared={"cds-file", "cds-other"},
            invoke_base=INVOKE_BASE,
        )
        assert drain == []

    def test_never_drains_foreign_registration(self):
        actives = [
            _node("legacy-old-check", invoke_base="https://ifc.lambda-url.on.aws"),
            _node("legacy-no-invoke", invoke_base=None),
        ]
        drain = compute_drain(
            actives,
            history={"legacy-old-check", "legacy-no-invoke"},
            declared=set(),
            invoke_base=INVOKE_BASE,
        )
        assert drain == []

    def test_ignores_never_declared_actives(self):
        actives = [_node("cds-file")]
        drain = compute_drain(
            actives,
            history={"legacy-old-check"},
            declared=set(),
            invoke_base=INVOKE_BASE,
        )
        assert drain == []


class TestAssertStaged:
    def test_passes_when_all_staged_present(self):
        actives = [_node("test-a"), _node("test-b")]
        assert_staged(["test-a", "test-b"], actives, INVOKE_BASE)

    def test_fails_loudly_on_missing(self):
        actives = [_node("test-a")]
        with pytest.raises(SystemExit) as exc:
            assert_staged(["test-a", "test-missing"], actives, INVOKE_BASE)
        assert exc.value.code == 1

    def test_staged_single_on_main(self):
        actives = [_node("cds-file")]
        assert_staged(["cds-file"], actives, INVOKE_BASE)


def _init_git_repo(path: Path, versions: list[str]) -> None:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@t",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@t",
    }
    subprocess.run(["git", "init", "-q"], cwd=path, check=True, env=env)
    for i, content in enumerate(versions):
        (path / "node-slugs.txt").write_text(content)
        subprocess.run(["git", "add", "node-slugs.txt"], cwd=path, check=True, env=env)
        subprocess.run(
            ["git", "commit", "-qm", f"v{i}", "--allow-empty"],
            cwd=path,
            check=True,
            env=env,
        )


class TestHistorySlugs:
    def test_union_of_versions(self, tmp_path):
        _init_git_repo(tmp_path, ["test-a\ntest-b\n", "test-a\n"])
        assert history_slugs(tmp_path / "node-slugs.txt") == {"test-a", "test-b"}

    def test_single_version(self, tmp_path):
        _init_git_repo(tmp_path, ["# comment\ntest-a\n\n"])
        assert history_slugs(tmp_path / "node-slugs.txt") == {"test-a"}


class TestLoadDeclared:
    def test_comments_and_blanks_ignored(self, tmp_path):
        f = tmp_path / "node-slugs.txt"
        f.write_text("# header\ntest-a\n\n  \ntest-b\n")
        assert load_declared(f) == ["test-a", "test-b"]


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return json.dumps(self._payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _page(nodes, number, total_pages):
    return {
        "content": nodes,
        "page": {
            "size": 100,
            "number": number,
            "total_elements": len(nodes),
            "total_pages": total_pages,
        },
    }


class TestAuthRouting:
    """#239: convergence rides the shared ctk_ auth helper — no raw headers."""

    def test_get_json_sends_bearer_for_ctk_token(self, monkeypatch):
        captured = {}

        def fake_urlopen(req, timeout):
            captured["headers"] = dict(req.headers)
            return _FakeResponse({"content": [], "page": {}})

        monkeypatch.setattr(convergence, "urlopen_refusing_redirects", fake_urlopen)
        fetch_actives("https://cwe.example", "ctk_" + "t" * 43)
        assert captured["headers"]["Authorization"] == "Bearer " + "ctk_" + "t" * 43

    def test_legacy_token_raises_rotation_error(self):
        with pytest.raises(ValueError, match="rotate"):
            fetch_actives("https://cwe.example", "svs_legacy")


class TestFetchActives:
    def test_paginates_all_pages(self, monkeypatch):
        pages = [
            _page([{"name": "a-lambda", "invoke_url": None}], 0, 2),
            _page([{"name": "b-lambda", "invoke_url": None}], 1, 2),
        ]
        seen = []

        def fake_urlopen(req, timeout):
            seen.append(req.full_url)
            return _FakeResponse(pages[len(seen) - 1])

        monkeypatch.setattr(convergence, "urlopen_refusing_redirects", fake_urlopen)
        actives = fetch_actives("https://cwe.example", "ctk_" + "t" * 43)
        assert [n["name"] for n in actives] == ["a-lambda", "b-lambda"]
        assert "page=0" in seen[0] and "page=1" in seen[1]

    def test_missing_page_fields_default_to_one_page(self, monkeypatch):
        monkeypatch.setattr(
            convergence,
            "urlopen_refusing_redirects",
            lambda req, timeout: _FakeResponse({"content": [{"name": "x"}], "page": {}}),
        )
        assert [n["name"] for n in fetch_actives("https://cwe.example", "ctk_" + "t" * 43)] == ["x"]


class TestDeleteIdempotency:
    def test_404_swallowed(self, monkeypatch):
        def fake_urlopen(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 404, "not found", None, io.BytesIO(b""))

        monkeypatch.setattr(convergence, "urlopen_refusing_redirects", fake_urlopen)
        _delete("https://cwe.example/api/workflows/nodes/by-name/gone", "ctk_" + "t" * 43)

    def test_500_raises(self, monkeypatch):
        def fake_urlopen(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 500, "boom", None, io.BytesIO(b""))

        monkeypatch.setattr(convergence, "urlopen_refusing_redirects", fake_urlopen)
        with pytest.raises(urllib.error.HTTPError):
            _delete("https://cwe.example/api/workflows/nodes/by-name/x", "ctk_" + "t" * 43)


class TestRedirectsAreRefused:
    """#424: the engine answers an unslashed collection with a 307 to an ``http://``
    address, and urllib follows a redirect carrying ``Authorization``. The list call
    is canonical, and a redirect answer is refused rather than followed.
    """

    def test_lists_actives_from_the_slashed_collection_path(self, redirect_servers):
        page = _page([{"name": "a-lambda", "invoke_url": None}], 0, 1)

        def engine(request):
            # The engine's own answer: the unslashed collection redirects to the slashed one.
            if request.path.startswith("/api/workflows/nodes" + "?"):
                return 307, {"Location": request.path.replace("nodes?", "nodes/?")}, b""
            return 200, {"Content-Type": "application/json"}, json.dumps(page).encode()

        redirect_servers.respond = engine

        actives = fetch_actives(redirect_servers.origin_base, TOKEN)

        assert [n["name"] for n in actives] == ["a-lambda"]
        assert [r.path for r in redirect_servers.origin_requests] == [
            f"/api/workflows/nodes/?status=active&size={PAGE_SIZE}&page=0"
        ]

    def test_a_redirect_answer_is_refused_and_the_credential_stays_home(self, redirect_servers):
        redirect_servers.redirect(307)
        refused: urllib.error.HTTPError | None = None

        try:
            fetch_actives(redirect_servers.origin_base, TOKEN)
        except urllib.error.HTTPError as error:
            refused = error

        # The leak is asserted first, so a regression shows exactly what was forwarded.
        assert [r.authorization for r in redirect_servers.target_requests] == []
        assert len(redirect_servers.origin_requests) == 1
        assert refused is not None, "the redirect was followed instead of refused"
        assert refused.code == 307

    def test_the_refusal_names_the_location_and_not_the_credential(self, redirect_servers):
        from canvastekk_workflow_sdk._redirects import RedirectRefused

        redirect_servers.redirect(307)

        with pytest.raises(RedirectRefused) as exc:
            fetch_actives(redirect_servers.origin_base, TOKEN)

        listed = f"/api/workflows/nodes/?status=active&size={PAGE_SIZE}&page=0"
        assert exc.value.location == redirect_servers.target_url(listed)
        assert exc.value.location in str(exc.value)
        assert TOKEN not in str(exc.value)

    def test_delete_refuses_a_redirect_too(self, redirect_servers):
        from canvastekk_workflow_sdk._redirects import RedirectRefused

        redirect_servers.redirect(307)
        gone = "/api/workflows/nodes/by-name/gone"

        with pytest.raises(RedirectRefused) as exc:
            _delete(redirect_servers.origin_base + gone, TOKEN)

        assert exc.value.location == redirect_servers.target_url(gone)
        assert redirect_servers.target_requests == []


class TestDrain:
    def test_deletes_each_candidate_by_name_url_encoded(self, monkeypatch):
        deleted = []

        def fake_urlopen(req, timeout):
            deleted.append(req.full_url)
            return _FakeResponse({"message": "ok"})

        monkeypatch.setattr(convergence, "urlopen_refusing_redirects", fake_urlopen)
        records = [{"name": "legacy-old-lambda"}, {"name": "weird/slug"}]
        drain("https://cwe.example", "ctk_" + "t" * 43, records, dry_run=False)
        assert deleted == [
            "https://cwe.example/api/workflows/nodes/by-name/legacy-old-lambda",
            "https://cwe.example/api/workflows/nodes/by-name/weird%2Fslug",
        ]

    def test_dry_run_makes_no_requests(self, monkeypatch, capsys):
        def fake_urlopen(req, timeout):
            raise AssertionError("dry-run must not hit the API")

        monkeypatch.setattr(convergence, "urlopen_refusing_redirects", fake_urlopen)
        drain("https://cwe.example", "ctk_" + "t" * 43, [{"name": "legacy-old-lambda"}], dry_run=True)
        assert "would soft-retire" in capsys.readouterr().out


class _Registry:
    """The engine's node endpoints over ``{name: active versions, newest first}``.

    The list endpoint answers with each node's latest revision only; a by-name
    DELETE soft-deletes that revision and promotes the next active one.
    """

    def __init__(self, slugs: dict[str, list[str]], retire: bool = True) -> None:
        self.versions = {f"{slug}-lambda": list(v) for slug, v in slugs.items()}
        self.retire = retire
        self.deletes: list[str] = []
        self.lists = 0

    def __call__(self, req, timeout=0):
        if req.get_method() == "DELETE":
            name = req.full_url.rsplit("/", 1)[-1]
            self.deletes.append(name)
            if self.retire:
                self.versions[name].pop(0)
            return _FakeResponse({})
        self.lists += 1
        content = [
            {**_node(name.removesuffix("-lambda")), "version": versions[0]}
            for name, versions in self.versions.items()
            if versions
        ]
        return _FakeResponse(_page(content, 0, 1))


class TestConverge:
    """#333: one run drains every active version of a removed slug."""

    def _converge(self, monkeypatch, registry, history, declared, dry_run=False):
        monkeypatch.setattr(convergence, "urlopen_refusing_redirects", registry)
        return converge("https://cwe.example", TOKEN, history, declared, INVOKE_BASE, dry_run)

    def test_a_slug_with_several_active_versions_is_drained_in_one_run(self, monkeypatch, capsys):
        registry = _Registry({"old": ["1.1.6", "1.1.5", "1.1.4"], "kept": ["2.0.0"]})

        actives, drained = self._converge(monkeypatch, registry, {"old", "kept"}, {"kept"})

        assert registry.deletes == ["old-lambda"] * 3
        assert [n["name"] for n in actives] == ["kept-lambda"]
        assert [n["version"] for n in drained] == ["1.1.6", "1.1.5", "1.1.4"]
        lines = capsys.readouterr().out.splitlines()
        assert [line for line in lines if line.startswith("drained: ")] == [
            "drained: old-lambda 1.1.6",
            "drained: old-lambda 1.1.5",
            "drained: old-lambda 1.1.4",
        ]
        assert lines[-1].endswith("drain candidates: 0")

    @pytest.mark.parametrize("rounds", [DRAIN_ROUNDS - 1, DRAIN_ROUNDS])
    def test_success_when_all_revisions_retire_within_the_bound(self, monkeypatch, rounds):
        versions = [f"1.0.{i}" for i in range(rounds, 0, -1)]
        registry = _Registry({"old": versions, "kept": ["2.0.0"]})

        actives, drained = self._converge(monkeypatch, registry, {"old", "kept"}, {"kept"})

        assert [node["name"] for node in actives] == ["kept-lambda"]
        assert [node["version"] for node in drained] == versions
        assert len(registry.deletes) == rounds
        assert registry.lists == rounds + 1

    def test_revisions_above_the_bound_report_the_remaining_slug(self, monkeypatch, capsys):
        versions = [f"1.0.{i}" for i in range(DRAIN_ROUNDS, -1, -1)]
        registry = _Registry({"old": versions})

        with pytest.raises(SystemExit) as exc:
            self._converge(monkeypatch, registry, {"old"}, set())

        assert exc.value.code == 1
        assert len(registry.deletes) == DRAIN_ROUNDS
        assert registry.lists == DRAIN_ROUNDS + 1
        assert registry.versions["old-lambda"] == ["1.0.0"]
        assert capsys.readouterr().out.splitlines()[-1].endswith("still active: old-lambda")

    def test_no_candidate_reads_the_registry_once_and_deletes_nothing(self, monkeypatch, capsys):
        registry = _Registry({"kept": ["2.0.0"]})

        actives, drained = self._converge(monkeypatch, registry, {"kept"}, {"kept"})

        assert (registry.lists, registry.deletes, drained) == (1, [], [])
        assert [n["name"] for n in actives] == ["kept-lambda"]
        assert capsys.readouterr().out.count("drain candidates:") == 1

    def test_dry_run_makes_one_pass_and_deletes_nothing(self, monkeypatch, capsys):
        registry = _Registry({"old": ["1.1.6", "1.1.5"]})

        self._converge(monkeypatch, registry, {"old"}, set(), dry_run=True)

        assert (registry.lists, registry.deletes) == (1, [])
        assert "[dry-run] would soft-retire: old-lambda 1.1.6" in capsys.readouterr().out

    def test_a_retire_that_never_takes_effect_stops_at_the_bound_and_names_the_slug(self, monkeypatch, capsys):
        registry = _Registry({"old": ["1.1.6"]}, retire=False)

        with pytest.raises(SystemExit) as exc:
            self._converge(monkeypatch, registry, {"old"}, set())

        assert exc.value.code == 1
        assert len(registry.deletes) == DRAIN_ROUNDS
        assert f"::error::drain did not converge in {DRAIN_ROUNDS} rounds; still active: old-lambda" in capsys.readouterr().out


class TestMain:
    def test_drains_every_version_then_asserts_the_staged_set(self, monkeypatch, tmp_path, capsys):
        _init_git_repo(tmp_path, ["old\nkept\n", "kept\n"])
        registry = _Registry({"old": ["1.1.6", "1.1.5"], "kept": ["2.0.0"]})
        monkeypatch.setattr(convergence, "urlopen_refusing_redirects", registry)

        code = main(
            [
                "--registry-base",
                "https://cwe.example",
                "--invoke-base",
                INVOKE_BASE,
                "--slugs-file",
                str(tmp_path / "node-slugs.txt"),
                "--token",
                TOKEN,
            ]
        )

        assert code == 0
        assert registry.deletes == ["old-lambda"] * 2
        assert capsys.readouterr().out.splitlines()[-1] == "convergence OK — staged 1/1 present in registry"
