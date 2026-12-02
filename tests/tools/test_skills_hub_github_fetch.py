"""GitHubSource file downloads: which host serves a skill's files."""

from unittest.mock import MagicMock

import httpx
import pytest

from tools.skills_hub_github import GitHubAuth, GitHubSource


@pytest.mark.parametrize("truncated", [False, True])
def test_private_bundle_contents_are_pinned_to_the_enumerated_commit(monkeypatch, truncated):
    import tools.skills_hub as hub

    commit, tree = "c" * 40, "a" * 40
    files = {"demo/SKILL.md": b"See references/note.md", "demo/references/note.md": b"note"}
    auth = MagicMock(spec=GitHubAuth)
    auth.get_headers.return_value = {"Authorization": "Bearer example"}
    source = GitHubSource(auth)
    api = "https://api.github.com/repos/o/r"
    raw_misses = []

    def get(url, **kwargs):
        if url == api + "/commits/HEAD":
            return httpx.Response(200, json={"sha": commit, "commit": {"tree": {"sha": tree}}})
        if url == api + "/git/trees/" + tree:
            return httpx.Response(200, json={"sha": tree, "truncated": truncated,
                                  "tree": [{"path": p, "type": "blob"} for p in files]})
        if url.startswith("https://raw.githubusercontent.com/"):
            raw_misses.append(url)
            return httpx.Response(404)
        if url.startswith(api + "/contents/") and kwargs.get("params") == {"ref": commit}:
            assert kwargs["headers"]["Authorization"] == "Bearer example"
            return httpx.Response(200, content=files[url.removeprefix(api + "/contents/")])
        return httpx.Response(404)

    monkeypatch.setattr(hub, "_skills_hub_http_get", get)
    bundle = source.fetch("o/r/demo")
    assert bundle is not None
    assert set(raw_misses) == {f"https://raw.githubusercontent.com/o/r/{commit}/{path}" for path in files}
    assert bundle.files["references/note.md"] == b"note"
    assert bundle.metadata["source_revision"] == ("" if truncated else tree)
    assert source.current_revision("o/r/demo") == bundle.metadata["source_revision"]


def test_fetch_without_a_commit_does_not_read_floating_contents(monkeypatch):
    import tools.skills_hub as hub

    requests = []

    def missing(url, **kwargs):
        requests.append(url)
        return httpx.Response(404)

    monkeypatch.setattr(hub, "_skills_hub_http_get", missing)
    assert GitHubSource(MagicMock(spec=GitHubAuth)).fetch("o/r/demo") is None
    assert requests == ["https://api.github.com/repos/o/r/commits/HEAD"]


@pytest.mark.parametrize("raw_status", [200, 404])
def test_pinned_file_comes_from_raw_and_spends_no_api_call(monkeypatch, raw_status):
    """Every file of a skill folder was one Contents API call: an anonymous user (60/h) could
    never install a skill with ~58+ files (remotion-best-practices: 143 calls, rate_limited).
    A pinned file now comes from raw.githubusercontent.com; a raw miss (private repo) still
    falls back to the API."""
    import tools.skills_hub as hub
    hosts = []

    def fake_get(url, **_kw):
        hosts.append(url.split("/")[2])
        ok = "raw.githubusercontent.com" not in url or raw_status == 200
        return httpx.Response(200 if ok else raw_status, content=b"body" if ok else b"")

    monkeypatch.setattr(hub, "_skills_hub_http_get", fake_get)
    auth = MagicMock(spec=GitHubAuth)
    auth.get_headers.return_value = {}
    assert GitHubSource(auth)._fetch_file_bytes("o/r", "s/a b.md", ref="c" * 40) == b"body"
    assert hosts == (["raw.githubusercontent.com"] if raw_status == 200
                     else ["raw.githubusercontent.com", "api.github.com"])


def test_unreachable_raw_host_falls_back_to_the_api_and_is_tried_once(monkeypatch):
    """A DNS-poisoned or NXDOMAIN raw.githubusercontent.com (api.github.com fine) raises
    SSRFConnectionBlocked, a ValueError the raw attempt did not catch: every install failed before
    the API fallback. A dropped-packet firewall costs a 15 s timeout per file, so stop after one."""
    import tools.skills_hub as hub
    from utils.url_safety import SSRFConnectionBlocked
    hosts = []

    def fake_get(url, **_kw):
        hosts.append(url.split("/")[2])
        if "raw.githubusercontent.com" in url:
            raise SSRFConnectionBlocked("DNS resolution failed for: raw.githubusercontent.com")
        return httpx.Response(200, content=b"body")

    monkeypatch.setattr(hub, "is_safe_url", lambda _url: True)
    monkeypatch.setattr(hub, "check_website_access", lambda _url: None)
    monkeypatch.setattr(hub, "_ssrf_safe_http_get", fake_get)
    auth = MagicMock(spec=GitHubAuth)
    auth.get_headers.return_value = {}
    source = GitHubSource(auth)
    assert [source._fetch_file_bytes("o/r", f"s/{i}.md", ref="c" * 40) for i in range(3)] == [b"body"] * 3
    assert hosts == ["raw.githubusercontent.com"] + ["api.github.com"] * 3
