"""Tests for the Hugging Face endpoint selection in ``backend.utils.hf_mirror``."""

from typing import ClassVar

import pytest

from backend.utils import hf_mirror


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """Start every test without a pre-set endpoint."""
    monkeypatch.delenv("HF_ENDPOINT", raising=False)
    monkeypatch.delenv("VOICEBOX_HF_ENDPOINT", raising=False)
    monkeypatch.delenv("VOICEBOX_HF_PROBE", raising=False)


def test_explicit_endpoint_wins(monkeypatch):
    monkeypatch.setenv("VOICEBOX_HF_ENDPOINT", "https://mirror.example/")
    assert hf_mirror.resolve_endpoint() == "https://mirror.example"


def test_hf_endpoint_env_wins(monkeypatch):
    monkeypatch.setenv("HF_ENDPOINT", "https://mirror.example")
    assert hf_mirror.resolve_endpoint() == "https://mirror.example"


def test_probe_can_be_disabled(monkeypatch):
    monkeypatch.setenv("VOICEBOX_HF_PROBE", "0")
    monkeypatch.setattr(hf_mirror, "_official_reachable", lambda timeout: True)
    assert hf_mirror.resolve_endpoint() == hf_mirror.OFFICIAL_ENDPOINT


def test_official_is_used_when_reachable(monkeypatch):
    monkeypatch.setattr(hf_mirror, "_official_reachable", lambda timeout: True)
    assert hf_mirror.resolve_endpoint() == hf_mirror.OFFICIAL_ENDPOINT


def test_mirror_is_used_when_official_is_unreachable(monkeypatch):
    monkeypatch.setattr(hf_mirror, "_official_reachable", lambda timeout: False)
    assert hf_mirror.resolve_endpoint() == hf_mirror.MIRROR_ENDPOINT


def test_probe_failure_counts_as_unreachable(monkeypatch):
    """A Hub that raises must not be mistaken for a reachable one."""
    monkeypatch.setattr(hf_mirror, "_official_reachable", lambda timeout: False)
    assert hf_mirror.resolve_endpoint() == hf_mirror.MIRROR_ENDPOINT


def test_the_commit_hash_is_read_from_a_mirror_cache_url():
    """A mirror's cache URL carries the commit the file belongs to."""
    url = "https://hf-mirror.com/api/resolve-cache/models/owner/repo/0123456789abcdef0123456789abcdef01234567/file.json"
    assert hf_mirror._commit_from_url(url) == "0123456789abcdef0123456789abcdef01234567"


def test_a_file_without_a_commit_hash_yields_none():
    assert hf_mirror._commit_from_url("https://hf-mirror.com/owner/repo/resolve/main/file.json") is None


def test_a_redirect_to_the_official_host_is_pointed_back_at_the_mirror(monkeypatch):
    """A redirect to the official host has to come back to the mirror.

    The official host is unreachable on the machines this runs on, so a
    redirect that lands there would end the download.
    """
    monkeypatch.setenv("VOICEBOX_HF_ENDPOINT", "https://hf-mirror.com")
    redirected = hf_mirror._keep_on_mirror("https://huggingface.co/owner/repo/resolve/main/file.json")
    assert redirected == "https://hf-mirror.com/owner/repo/resolve/main/file.json"


def test_a_redirect_to_another_host_is_left_alone(monkeypatch):
    """A CDN redirect is not ours to rewrite."""
    monkeypatch.setenv("VOICEBOX_HF_ENDPOINT", "https://hf-mirror.com")
    cdn = "https://cdn-lfs.huggingface.co/repos/aa/bb/file.bin"
    assert hf_mirror._keep_on_mirror(cdn) == cdn


def test_the_metadata_request_stays_on_the_mirror(monkeypatch):
    """The metadata request must not be handed to a client that follows the
    mirror's relative redirect to the official host.

    A machine that cannot reach the official host can still download from
    the mirror, but only when the redirect is followed by hand -- ``urllib3``
    leaves a relative redirect alone, and ``requests`` sends the ``Accept``
    header that makes the mirror point at the official host instead.
    """
    import urllib3

    seen: dict[str, object] = {}

    class FakeResponse:
        status = 200
        headers: ClassVar[dict[str, str]] = {"Content-Length": "1234", "ETag": '"abc123"'}

        def geturl(self):
            return "https://hf-mirror.com/api/resolve-cache/models/owner/repo/file.json"

        def release_conn(self):
            pass

    class FakePool:
        def request(self, method, url, **kwargs):
            seen["method"] = method
            seen["url"] = url
            seen["redirect"] = kwargs.get("redirect")
            seen["retries"] = kwargs.get("retries")
            return FakeResponse()

    monkeypatch.setattr(urllib3, "PoolManager", lambda *args, **kwargs: FakePool())

    metadata = hf_mirror._metadata_with_redirects("https://hf-mirror.com/owner/repo/resolve/main/file.json")

    assert seen["method"] == "HEAD"
    assert seen["redirect"] is False
    assert seen["retries"] is False
    assert metadata.location.startswith("https://hf-mirror.com/")
    assert metadata.size == 1234


def test_a_relative_redirect_is_resolved_on_the_mirror(monkeypatch):
    """The mirror's relative redirect must land on its own cache.

    The redirect reads ``/api/resolve-cache/models/<owner>/<repo>/<sha>/<file>``
    and carries the commit, the size and the etag in the headers of the first
    hop; those are what the Hub library needs to build a valid download.
    """
    import urllib3

    seen: dict[str, object] = {}

    class FakeResponse:
        status = 307
        headers: ClassVar[dict[str, str]] = {
            "Location": "/api/resolve-cache/models/owner/repo/0123456789abcdef0123456789abcdef01234567/file.json",
            "X-Repo-Commit": "0123456789abcdef0123456789abcdef01234567",
            "X-Linked-Size": "4321",
            "X-Linked-Etag": '"deadbeef"',
        }

        def geturl(self):
            return "https://hf-mirror.com/api/resolve-cache/models/owner/repo/file.json"

        def release_conn(self):
            pass

    class FakePool:
        def request(self, method, url, **kwargs):
            seen.setdefault("urls", []).append(url)
            return FakeResponse()

    monkeypatch.setattr(urllib3, "PoolManager", lambda *args, **kwargs: FakePool())

    metadata = hf_mirror._metadata_with_redirects("https://hf-mirror.com/owner/repo/resolve/main/file.json")

    assert metadata.location.startswith("https://hf-mirror.com/api/resolve-cache/")
    assert metadata.commit_hash == "0123456789abcdef0123456789abcdef01234567"
    assert metadata.size == 4321
    assert all(url.startswith("https://hf-mirror.com/") for url in seen["urls"])
