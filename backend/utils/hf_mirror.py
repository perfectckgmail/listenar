"""Compatibility shim for Hugging Face mirrors that redirect metadata requests.

Some mirrors answer the ``HEAD`` that ``huggingface_hub`` uses to read a
file's size with an *absolute* redirect to the upstream host.  The library
follows relative redirects only, so the metadata comes back without a size
and the download dies with ``LocalEntryNotFoundError`` even though plain
``GET`` requests against the same URL work fine.

The shim re-issues the metadata request with redirects enabled and falls
back to it whenever the library could not read a size.  It is enabled
automatically when ``HF_ENDPOINT`` points at a mirror (any host other than
``huggingface.co``) and can be forced with ``VOICEBOX_HF_FOLLOW_REDIRECTS=1``.
"""

import inspect
import logging
import os

logger = logging.getLogger(__name__)

_PATCHED = False


def _should_enable() -> bool:
    """Whether the shim applies to this environment."""
    forced = os.environ.get("VOICEBOX_HF_FOLLOW_REDIRECTS")
    if forced is not None:
        return forced.strip().lower() in ("1", "true", "yes", "on")

    endpoint = os.environ.get("HF_ENDPOINT", "").strip().lower()
    if not endpoint:
        return False
    return "huggingface.co" not in endpoint


def _metadata_with_redirects(url: str, *args, **kwargs):
    """Read a file's metadata with redirects enabled."""
    import requests
    from huggingface_hub import file_download
    from huggingface_hub.utils import build_hf_headers

    bound = inspect.signature(file_download.get_hf_file_metadata).bind(url, *args, **kwargs)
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

    response = requests.head(
        url,
        allow_redirects=True,
        headers=hf_headers,
        timeout=options.get("timeout"),
        proxies=options.get("proxies"),
    )
    response.raise_for_status()

    return _metadata_from_chain(response)


def _metadata_from_chain(response):
    """Build file metadata from a response and the redirects that led to it.

    The hub answers with the repository commit, the file's own etag and the
    file's size on the first hop; the final hop is the CDN, which only knows
    the xet hash.  The values therefore have to be collected across the whole
    chain, while the download itself uses the final URL.
    """
    from huggingface_hub import file_download

    chain = [*response.history, response]
    commit_hash = None
    linked_etag = None
    linked_size = None
    for hop in chain:
        commit_hash = commit_hash or hop.headers.get("X-Repo-Commit")
        linked_etag = linked_etag or hop.headers.get("X-Linked-ETag")
        linked_size = linked_size or hop.headers.get("X-Linked-Size")

    final = chain[-1]
    etag = linked_etag or final.headers.get("ETag")
    size = file_download._int_or_none(linked_size) or file_download._int_or_none(final.headers.get("Content-Length"))

    return file_download.HfFileMetadata(
        commit_hash=commit_hash,
        etag=file_download._normalize_etag(etag),
        location=final.request.url,
        size=size,
        xet_file_data=None,
    )


def enable_redirect_following() -> bool:
    """Let ``huggingface_hub`` follow absolute redirects when reading metadata.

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

    if getattr(file_download, "_voicebox_redirect_patched", False):
        _PATCHED = True
        return True

    original = file_download.get_hf_file_metadata

    def get_hf_file_metadata(url, *args, **kwargs):
        try:
            metadata = original(url, *args, **kwargs)
            if metadata.size is not None:
                return metadata
        except Exception as exc:
            logger.debug("Standard metadata read failed for %s: %s", url, exc)

        return _metadata_with_redirects(url, *args, **kwargs)

    file_download.get_hf_file_metadata = get_hf_file_metadata
    file_download._voicebox_redirect_patched = True
    _PATCHED = True
    logger.info("Enabled Hugging Face mirror redirect handling")
    return True


if _should_enable():
    enable_redirect_following()
