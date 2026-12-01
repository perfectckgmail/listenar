"""Tests for the Hugging Face endpoint selection in ``backend.utils.hf_mirror``."""

import time
from typing import ClassVar

import pytest

from backend.utils import hf_mirror


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """Start every test without a pre-set endpoint."""
    monkeypatch.delenv("HF_ENDPOINT", raising=False)
    monkeypatch.delenv("LISTENAR_HF_ENDPOINT", raising=False)
    monkeypatch.delenv("LISTENAR_HF_PROBE", raising=False)


def test_explicit_endpoint_wins(monkeypatch):
    monkeypatch.setenv("LISTENAR_HF_ENDPOINT", "https://mirror.example/")
    assert hf_mirror.resolve_endpoint() == "https://mirror.example"


def test_hf_endpoint_env_wins(monkeypatch):
    monkeypatch.setenv("HF_ENDPOINT", "https://mirror.example")
    assert hf_mirror.resolve_endpoint() == "https://mirror.example"


def test_probe_can_be_disabled(monkeypatch):
    monkeypatch.setenv("LISTENAR_HF_PROBE", "0")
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
    monkeypatch.setenv("LISTENAR_HF_ENDPOINT", "https://hf-mirror.com")
    redirected = hf_mirror._keep_on_mirror("https://huggingface.co/owner/repo/resolve/main/file.json")
    assert redirected == "https://hf-mirror.com/owner/repo/resolve/main/file.json"


def test_a_redirect_to_another_host_is_left_alone(monkeypatch):
    """A CDN redirect is not ours to rewrite."""
    monkeypatch.setenv("LISTENAR_HF_ENDPOINT", "https://hf-mirror.com")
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


class TestRequestTimeout:
    """A request that waits for ever is how a download hangs at zero percent."""

    def test_a_request_without_a_timeout_is_given_one(self):
        assert hf_mirror._request_timeout({}) == hf_mirror.REQUEST_TIMEOUT

    def test_no_request_waits_longer_than_the_ceiling(self):
        assert hf_mirror._request_timeout({"timeout": 600}) == hf_mirror.REQUEST_TIMEOUT

    def test_a_shorter_timeout_is_kept(self):
        assert hf_mirror._request_timeout({"timeout": 10}) == 10.0

    def test_a_timeout_of_zero_is_not_a_timeout(self):
        assert hf_mirror._request_timeout({"timeout": 0}) == hf_mirror.REQUEST_TIMEOUT

    def test_the_ceiling_is_thirty_seconds(self):
        assert hf_mirror.REQUEST_TIMEOUT == 30.0

    def test_a_chain_of_redirects_shares_one_deadline(self):
        """Every hop gets the time that is left, not a fresh allowance."""

        class FakeResponse:
            status = 307
            headers: ClassVar[dict[str, str]] = {"Location": "/next"}

            def release_conn(self):
                pass

        class SlowPool:
            def __init__(self):
                self.calls = 0

            def request(self, method, url, **kwargs):
                self.calls += 1
                time.sleep(0.05)
                return FakeResponse()

        pool = SlowPool()
        started = time.monotonic()
        hf_mirror._follow_redirects("https://hf-mirror.com/file.json", {}, 0.2, pool)
        elapsed = time.monotonic() - started

        assert elapsed < 1.0
        assert pool.calls < hf_mirror.MAX_REDIRECTS


class TestTheMirrorPath:
    """On a mirror the standard request is the one that hangs."""

    def test_the_standard_request_is_skipped_on_a_mirror(self, monkeypatch):
        monkeypatch.setenv("LISTENAR_HF_ENDPOINT", "https://hf-mirror.com")
        standard = []

        def fake_standard(url, *args, **kwargs):
            standard.append(url)
            raise AssertionError("the standard request must not be made on a mirror")

        def fake_mirror(url, *args, **kwargs):
            return "metadata"

        monkeypatch.setattr(hf_mirror, "_metadata_with_redirects", fake_mirror)

        reader = hf_mirror._patched_metadata_reader(fake_standard)
        assert reader("https://hf-mirror.com/owner/repo/resolve/main/file.json") == "metadata"
        assert standard == []

    def test_the_standard_request_is_still_tried_on_the_official_hub(self, monkeypatch):
        monkeypatch.delenv("LISTENAR_HF_ENDPOINT", raising=False)
        monkeypatch.delenv("HF_ENDPOINT", raising=False)
        standard = []

        class FakeMetadata:
            size = 1234

        def fake_standard(url, *args, **kwargs):
            standard.append(url)
            return FakeMetadata()

        monkeypatch.setattr(hf_mirror, "_metadata_with_redirects", lambda *a, **k: "fallback")

        reader = hf_mirror._patched_metadata_reader(fake_standard)
        result = reader("https://huggingface.co/owner/repo/resolve/main/file.json")

        assert result.size == 1234
        assert standard == ["https://huggingface.co/owner/repo/resolve/main/file.json"]


class TestFailedRequests:
    """A model that is not there must be reported, not crash."""

    @staticmethod
    def _pool_returning(status, headers):
        """A pool whose every answer is the same failure."""

        class FakeResponse:
            reason = "Not Found"

            def __init__(self):
                self.status = status
                self.headers = headers

            def release_conn(self):
                pass

        class FakePool:
            def request(self, method, url, **kwargs):
                return FakeResponse()

        return FakePool

    def test_a_missing_file_is_reported_as_an_entry_not_found(self, monkeypatch):
        import urllib3
        from huggingface_hub.errors import EntryNotFoundError

        pool = self._pool_returning(404, {"X-Error-Code": "EntryNotFound"})
        monkeypatch.setattr(urllib3, "PoolManager", lambda *args, **kwargs: pool())

        with pytest.raises(EntryNotFoundError):
            hf_mirror._metadata_with_redirects("https://hf-mirror.com/owner/repo/resolve/main/file.json")

    def test_a_missing_repository_is_reported_as_a_repository_not_found(self, monkeypatch):
        import urllib3
        from huggingface_hub.errors import RepositoryNotFoundError

        pool = self._pool_returning(404, {"X-Error-Code": "RepoNotFound"})
        monkeypatch.setattr(urllib3, "PoolManager", lambda *args, **kwargs: pool())

        with pytest.raises(RepositoryNotFoundError):
            hf_mirror._metadata_with_redirects("https://hf-mirror.com/owner/repo/resolve/main/file.json")
