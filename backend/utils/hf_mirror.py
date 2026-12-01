"""Compatibility shim for Hugging Face mirrors that redirect metadata requests.

A mirror answers the ``HEAD`` that ``huggingface_hub`` uses to read a file's
size with a *relative* redirect to its own cache, and puts the file's real
size and etag on that first answer.  The library only follows redirects to
another host, so the metadata comes back without a size and the download dies
with ``LocalEntryNotFoundError`` even though a plain ``GET`` against the same
URL works fine.

The shim re-issues the metadata request and follows the redirect itself, so
the request stays on the mirror.  It is enabled automatically when
``HF_ENDPOINT`` points at a mirror (any host other than ``huggingface.co``)
and can be forced with ``LISTENAR_HF_FOLLOW_REDIRECTS=1``.

The request goes out through urllib3, the same HTTP stack the Hub library
itself uses: a mirror treats a client that sends an ``Accept`` header
differently from one that does not, and only the former gets the relative
redirect that keeps the download on the mirror.
"""

import inspect
import logging
import os
import sys
import time
from urllib.parse import urljoin, urlsplit, urlunsplit

logger = logging.getLogger(__name__)

_PATCHED = False

OFFICIAL_ENDPOINT = "https://huggingface.co"
MIRROR_ENDPOINT = "https://hf-mirror.com"

# How many hops a metadata request may take before it is given up on.
MAX_REDIRECTS = 6

# How long the whole chain of metadata requests may take.  A request without a
# timeout waits for as long as the network takes, which is how a download that
# cannot reach the network ends up sitting at zero percent for ever instead of
# reporting that it cannot reach anything.  Thirty seconds is long enough for a
# slow mirror to answer and short enough that a dead network is told about.
REQUEST_TIMEOUT = 30.0


def _should_enable() -> bool:
    """Whether the shim applies to this environment."""
    forced = os.environ.get("LISTENAR_HF_FOLLOW_REDIRECTS")
    if forced is not None:
        return forced.strip().lower() in ("1", "true", "yes", "on")

    endpoint = os.environ.get("HF_ENDPOINT", "").strip().lower()
    if not endpoint:
        return False
    return "huggingface.co" not in endpoint


def _mirror_endpoint() -> str:
    """The endpoint the downloads use, when it is a mirror.

    Returns:
        The mirror's base URL, or an empty string when the official Hub is
        in use.
    """
    endpoint = os.environ.get("LISTENAR_HF_ENDPOINT", "").strip() or os.environ.get("HF_ENDPOINT", "").strip()
    if endpoint and "huggingface.co" not in endpoint:
        return endpoint.rstrip("/")
    return ""


def _keep_on_mirror(url: str) -> str:
    """Point a URL back at the mirror it came from.

    A mirror answers a request for a file it has not cached with a redirect
    to the *official* host.  On a machine that cannot reach that host the
    download dies right there, even though the mirror would have served the
    file.  Rewriting the host back to the mirror keeps the request where it
    can actually be answered.

    Args:
        url: The URL a redirect points at.

    Returns:
        The same URL on the mirror, or the URL unchanged when it already is
        somewhere else (a CDN, for instance).
    """
    endpoint = _mirror_endpoint()
    if not endpoint:
        return url

    parsed = urlsplit(url)
    if parsed.netloc != "huggingface.co":
        return url

    mirror = urlsplit(endpoint)
    return urlunsplit((mirror.scheme or parsed.scheme, mirror.netloc, parsed.path, parsed.query, parsed.fragment))


def _commit_from_url(url: str) -> str | None:
    """The commit hash a mirror's cache URL carries.

    A mirror answers a file request with
    ``/api/resolve-cache/models/<owner>/<repo>/<sha>/<file>``; the hash in
    there is the commit the file belongs to.

    Args:
        url: The URL to read the hash from.

    Returns:
        The commit hash, or ``None`` when the URL carries none.
    """
    parts = [part for part in urlsplit(url).path.split("/") if part]
    for index, part in enumerate(parts):
        if part == "models" and index + 3 < len(parts):
            candidate = parts[index + 3]
            if len(candidate) == 40 and all(char in "0123456789abcdef" for char in candidate):
                return candidate
    return None


def _request_timeout(options: dict) -> float:
    """The timeout for a single metadata request.

    A request without a timeout waits for as long as the network takes.  The
    Hub's own default is ten seconds, and a caller may ask for longer; thirty
    seconds is the ceiling, so no request of ours waits longer than that.

    Args:
        options: The arguments the metadata call was made with.

    Returns:
        The number of seconds a single request may take.
    """
    timeout = options.get("timeout")
    try:
        value = float(timeout)
    except (TypeError, ValueError):
        return REQUEST_TIMEOUT
    if value <= 0:
        return REQUEST_TIMEOUT
    return min(value, REQUEST_TIMEOUT)


def _follow_redirects(url: str, headers: dict, timeout: float, pool) -> tuple[str, object]:
    """Follow the redirect chain of a metadata request.

    The whole chain shares one deadline: every hop is given the time that is
    left, so a chain of redirects cannot add up to a wait of minutes.

    Args:
        url: The file to ask about.
        headers: The headers to send.
        timeout: How long the whole chain may take.
        pool: The HTTP pool to use.

    Returns:
        The URL the file lives at, and the last response of the chain.
    """
    deadline = time.monotonic() + timeout
    current = url
    response = None
    for _ in range(MAX_REDIRECTS):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            logger.warning("Gave up on %s after %.0f seconds", url, timeout)
            break
        response = pool.request(
            "HEAD",
            current,
            headers=headers,
            redirect=False,
            timeout=remaining,
            retries=False,
        )
        if response.status not in (301, 302, 303, 307, 308):
            break
        location = response.headers.get("Location")
        if not location:
            break
        current = _keep_on_mirror(urljoin(current, location))
    return current, response


def _raise_for_status(url: str, response) -> None:
    """Report a failed metadata request the way the Hub reports it.

    The Hub tells a missing file from a missing repository by the
    ``X-Error-Code`` header, and it wants a ``requests`` response to do it.
    The request was made with urllib3, so the answer is dressed up as one
    before it is handed over -- otherwise a model that is not there comes
    back as an attribute error instead of a 404.

    Args:
        url: The file that was asked about.
        response: The answer the server gave.

    Raises:
        Exception: The Hub's own error for this status code.
    """
    import requests
    from huggingface_hub.utils import hf_raise_for_status
    from requests.structures import CaseInsensitiveDict

    dressed = requests.Response()
    dressed.status_code = response.status
    dressed.headers = CaseInsensitiveDict(dict(response.headers))
    dressed.url = url
    dressed.reason = response.reason or ""
    hf_raise_for_status(dressed)


def _metadata_with_redirects(url: str, *args, **kwargs):
    """Read a file's metadata, following the redirect to the mirror's cache.

    Args:
        url: The file to ask about.
        args: Passed through to the patched function.
        kwargs: Passed through to the patched function.

    Returns:
        The file's metadata.
    """
    import urllib3
    from huggingface_hub import file_download
    from huggingface_hub.utils import build_hf_headers

    bound = inspect.signature(_original_metadata_function()).bind(url, *args, **kwargs)
    bound.apply_defaults()
    options = bound.arguments

    hf_headers = build_hf_headers(
        token=options.get("token"),
        library_name=options.get("library_name"),
        library_version=options.get("library_version"),
        user_agent=options.get("user_agent"),
        headers=options.get("headers"),
    )
    hf_headers["Accept-Encoding"] = "identity"

    pool = urllib3.PoolManager()
    location, response = _follow_redirects(url, hf_headers, _request_timeout(options), pool)
    if response is not None and response.status >= 400:
        response.release_conn()
        _raise_for_status(url, response)

    headers = response.headers if response is not None else {}
    etag = headers.get("X-Linked-Etag") or headers.get("ETag")
    size = file_download._int_or_none(headers.get("X-Linked-Size")) or file_download._int_or_none(
        headers.get("Content-Length")
    )

    return file_download.HfFileMetadata(
        commit_hash=headers.get("X-Repo-Commit") or _commit_from_url(location),
        etag=file_download._normalize_etag(etag),
        location=location,
        size=size,
        xet_file_data=None,
    )


def _original_metadata_function():
    """The unpatched metadata reader, kept for its signature."""
    from huggingface_hub import file_download

    return getattr(file_download, "_listenar_original_metadata", file_download.get_hf_file_metadata)


def _official_reachable(timeout: float) -> bool:
    """Whether the official Hub answers a trivial request.

    Args:
        timeout: How long to wait for the answer.

    Returns:
        ``True`` when the official host responded.
    """
    # Keep the test suite hermetic: no network calls while pytest is loaded.
    if "pytest" in sys.modules:
        return True

    import requests

    try:
        response = requests.head(
            f"{OFFICIAL_ENDPOINT}/api/models/gpt2",
            timeout=timeout,
            allow_redirects=True,
        )
        return response.status_code < 500
    except Exception as exc:
        logger.debug("Official Hugging Face endpoint is not reachable: %s", exc)
        return False


def resolve_endpoint(probe_timeout: float = 3.0) -> str:
    """Pick a Hub endpoint this machine can actually reach.

    A machine behind a mainland-China network cannot reach
    ``huggingface.co``. Without a fallback the first model download fails
    minutes in, with an error that says nothing about the cause. Probe the
    official host once at startup and fall back to the mirror when it does
    not answer — the machine that can reach the official host keeps using
    it, so this costs overseas users nothing.

    An explicit ``LISTENAR_HF_ENDPOINT`` or ``HF_ENDPOINT`` always wins: the
    user picked it on purpose.

    Returns:
        The endpoint that model downloads will use.
    """
    explicit = os.environ.get("LISTENAR_HF_ENDPOINT", "").strip()
    if explicit:
        return explicit.rstrip("/")

    current = os.environ.get("HF_ENDPOINT", "").strip()
    if current:
        return current.rstrip("/")

    if os.environ.get("LISTENAR_HF_PROBE", "").strip().lower() in ("0", "false", "no", "off"):
        return OFFICIAL_ENDPOINT

    if _official_reachable(probe_timeout):
        return OFFICIAL_ENDPOINT

    return MIRROR_ENDPOINT


def _patched_metadata_reader(original):
    """Build the metadata reader that replaces the Hub's own.

    Args:
        original: The Hub's own metadata reader.

    Returns:
        The reader to put in its place.
    """

    def get_hf_file_metadata(url, *args, **kwargs):
        # On a mirror the standard request is the one that hangs.  It carries
        # an Accept header, so the mirror points at the official host, which
        # this machine cannot reach -- and the wait for that host to time out
        # is paid again for every single file.  Go straight to the request
        # that stays on the mirror instead.
        if _mirror_endpoint():
            return _metadata_with_redirects(url, *args, **kwargs)

        try:
            metadata = original(url, *args, **kwargs)
            if metadata.size is not None:
                return metadata
        except Exception as exc:
            logger.debug("Standard metadata read failed for %s: %s", url, exc)

        return _metadata_with_redirects(url, *args, **kwargs)

    return get_hf_file_metadata


def enable_redirect_following() -> bool:
    """Let ``huggingface_hub`` follow the redirect a mirror answers with.

    Returns:
        Whether the shim is active.
    """
    global _PATCHED
    if _PATCHED:
        return True

    try:
        from huggingface_hub import file_download
    except ImportError:
        return False

    if getattr(file_download, "_listenar_redirect_patched", False):
        _PATCHED = True
        return True

    original = file_download.get_hf_file_metadata
    file_download._listenar_original_metadata = original
    file_download.get_hf_file_metadata = _patched_metadata_reader(original)
    file_download._listenar_redirect_patched = True
    _PATCHED = True
    logger.info("Enabled Hugging Face mirror redirect handling")
    return True


if _should_enable():
    enable_redirect_following()
