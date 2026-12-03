"""
Tests for the model download error classification.

The transformers weight lookup swallows the real cause of a failed download
and reports a misdiagnosis instead: when the network drops mid-transfer,
``cached_file`` returns ``None`` instead of raising, and ``from_pretrained``
ends up asking the hub whether the repository ships TensorFlow weights. The
user is then told to pass ``from_tf=True`` for a model that has no
TensorFlow weights at all, and the real cause — a dropped connection or a
full disk — is nowhere to be seen.

These tests pin the classification that turns that back into something the
user can act on.
"""

import errno
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from backend.utils.model_errors import (
    CONNECTION,
    DISK_FULL,
    UNKNOWN,
    WEIGHTS_INCOMPLETE,
    classify_model_error,
)
from backend.utils.tasks import TaskManager

# The exact failure transformers reports for Qwen3-TTS once the weights lookup
# has walked through safetensors, the sharded index, pytorch_model.bin and
# its index without finding anything.
TRANSFORMERS_MISDIAGNOSIS = (
    "Qwen/Qwen3-TTS-12Hz-1.7B-Base does not appear to have a file named pytorch_model.bin "
    "but there is a file for TensorFlow weights. Use from_tf=True or use a PyTorch "
    "variant of the model instead."
)


def test_missing_weights_are_reported_as_an_incomplete_download():
    failure = classify_model_error(OSError(TRANSFORMERS_MISDIAGNOSIS))

    assert failure.code == WEIGHTS_INCOMPLETE
    # The misleading advice must not be repeated: this repository ships no
    # TensorFlow weights, so `from_tf=True` can never work.
    assert "from_tf" not in failure.message


def test_disk_full_is_reported_as_a_disk_problem():
    failure = classify_model_error(OSError(errno.ENOSPC, "No space left on device"))

    assert failure.code == DISK_FULL


def test_disk_full_wording_is_caught_without_the_errno():
    failure = classify_model_error(RuntimeError("OSError: No space left on device"))

    assert failure.code == DISK_FULL


def test_connection_failures_are_reported_as_a_network_problem():
    failure = classify_model_error(OSError("We couldn't connect to 'https://huggingface.co'"))

    assert failure.code == CONNECTION


def test_unreachable_hub_is_reported_as_a_network_problem():
    """The shape a download that never started takes.

    The hub lookup raises before the weight lookup is ever reached, so
    transformers reports that it could not locate the files on the Hub and
    has no snapshot on disk.
    """
    failure = classify_model_error(
        OSError(
            "An error happened while trying to locate the files on the Hub and we cannot "
            "find the appropriate snapshot folder for the specified revision on the local "
            "disk. Please check your internet connection and try again."
        )
    )

    assert failure.code == CONNECTION


def test_unclassified_failures_keep_the_original_text():
    failure = classify_model_error(RuntimeError("CUDA out of memory"))

    assert failure.code == UNKNOWN
    assert failure.message == "CUDA out of memory"


def test_task_manager_records_the_error_code():
    manager = TaskManager()
    manager.start_download("qwen3-1.7B")
    manager.error_download("qwen3-1.7B", "something went wrong", DISK_FULL)

    task = manager.get_active_downloads()[0]
    assert task.status == "error"
    assert task.error == "something went wrong"
    assert task.error_code == DISK_FULL


def test_task_manager_error_code_is_optional():
    manager = TaskManager()
    manager.start_download("qwen3-1.7B")
    manager.error_download("qwen3-1.7B", "something went wrong")

    task = manager.get_active_downloads()[0]
    assert task.error_code is None
