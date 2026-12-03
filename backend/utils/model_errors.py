"""Classify raw HuggingFace failures so the user sees an actionable message.

The transformers weight lookup fails quietly. When the network drops in the
middle of a download, ``cached_file`` returns ``None`` instead of raising
(the library is called with ``_raise_exceptions_for_missing_entries=False``),
and ``from_pretrained`` then walks a chain of alternatives — safetensors, the
sharded index, ``pytorch_model.bin``, its index — before it asks the hub
whether the repository has TensorFlow weights. Repositories such as
``Qwen/Qwen3-TTS-12Hz-1.7B-Base`` ship only ``model.safetensors``, so that
last question is answered wrongly whenever the network misbehaves and the
user is told to pass ``from_tf=True`` for a model that has no TensorFlow
weights at all.

By the time the failure reaches us the real cause — a dropped connection, a
full disk — is gone, and only the misdiagnosis is left. This module turns the
failures we recognise into a stable code plus an English fallback message. The
code is what the app localises; the message is what an API client or a log
reader gets.

A download that never got going fails differently: the hub lookup itself
raises, and transformers reports that it could not locate the files on the
Hub and has no snapshot on disk. That is a network problem too, and the
message says so.
"""

from __future__ import annotations

import errno
import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Stable codes the app translates. Keep these in sync with the
# ``models.errors`` block of the frontend translation bundles.
DISK_FULL = "disk_full"
WEIGHTS_INCOMPLETE = "weights_incomplete"
CONNECTION = "connection"
UNKNOWN = "unknown"

# The weights lookup ends here after every alternative file was missing.
_WEIGHTS_MISSING_MARKERS = (
    "does not appear to have a file named",
    "does not appear to have files named",
)

# The download itself never made it through.
_CONNECTION_MARKERS = (
    "We couldn't connect to",
    "An error happened while trying to locate the files on the Hub",
    "LocalEntryNotFoundError",
    "Connection error",
    "Connection reset",
    "Connection refused",
    "Read timed out",
    "ReadTimeout",
    "RemoteDisconnected",
    "IncompleteRead",
    "Max retries exceeded",
    "Failed to establish a new connection",
    "Temporary failure in name resolution",
    "Name or service not known",
)

# The disk gave out while the weights were being written.
_DISK_FULL_MARKERS = (
    "No space left on device",
    "not enough space on the disk",
)


@dataclass(frozen=True)
class ModelError:
    """A classified model failure.

    Attributes:
        code: Stable identifier the app maps to a localized message.
        message: English fallback for logs and API clients.
    """

    code: str
    message: str


def _is_disk_full(exc: BaseException) -> bool:
    """Whether the exception is the kernel refusing to write to a full disk."""
    return isinstance(exc, OSError) and exc.errno == errno.ENOSPC


def classify_model_error(exc: BaseException) -> ModelError:
    """Name the cause of a model download or load failure.

    Args:
        exc: The exception raised while downloading or loading a model.

    Returns:
        A ModelError with a stable code and an English message. Failures we
        cannot explain keep the original exception text.
    """
    text = str(exc)

    if _is_disk_full(exc) or any(marker in text for marker in _DISK_FULL_MARKERS):
        return ModelError(
            DISK_FULL,
            "There is not enough free disk space to write the model files. "
            "Free some space and download the model again.",
        )

    if any(marker in text for marker in _WEIGHTS_MISSING_MARKERS):
        # This is what a download that died halfway looks like by the time it
        # reaches us: every weight file was missing because the transfer never
        # finished. The repository is fine; the local copy is not.
        return ModelError(
            WEIGHTS_INCOMPLETE,
            "The model files were not downloaded completely, which a dropped "
            "connection or a full disk both cause. Check the network and try "
            "again; if it keeps failing, delete the model under Settings > "
            "Storage and download it once more.",
        )

    if any(marker in text for marker in _CONNECTION_MARKERS):
        return ModelError(
            CONNECTION,
            "The model server could not be reached. Check the network and try again.",
        )

    logger.debug("No friendly classification for model error: %s", text)
    return ModelError(UNKNOWN, text)
