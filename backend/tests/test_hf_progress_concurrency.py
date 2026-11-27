"""
Regression tests for two model downloads sharing one global tqdm channel.

The tqdm class lives in a process-global module: huggingface_hub imports it
once and every download in the process uses that very class. Two trackers
patching it at the same time used to hand each other their bytes -- the second
tracker subclassed the class the first one had installed, so its
``super().update()`` walked straight into the first tracker's reporting code
and the running download showed the other model's byte counts.

These tests assert that a download owns the patch exclusively, that every
tracked class derives from the unpatched tqdm, and that the patch is restored
afterwards. Everything runs offline: the progress bars are created directly,
no model is ever downloaded.
"""

import io
import sys
import threading
import time
from pathlib import Path

import tqdm as tqdm_module

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import huggingface_hub.file_download

from backend.utils.hf_progress import HFProgressTracker

PRISTINE_TQDM = tqdm_module.std.tqdm
PRISTINE_AUTO_TQDM = tqdm_module.auto.tqdm
PRISTINE_HF_TQDM = huggingface_hub.file_download.tqdm

BAR_TOTAL = 2_000_000
BAR_STEP = 1_000_000
BAR_NAME = "model.safetensors"


class _Recorder:
    """Collects the progress reports a tracker emits."""

    def __init__(self):
        self.reports: list[tuple[int, int, str]] = []
        self._lock = threading.Lock()

    def __call__(self, downloaded: int, total: int, filename: str = "") -> None:
        with self._lock:
            self.reports.append((downloaded, total, filename))


def _make_bar():
    """Create a progress bar that renders nowhere."""
    return tqdm_module.tqdm(total=BAR_TOTAL, desc=BAR_NAME, file=io.StringIO())


class TestConcurrentDownloads:
    """The global tqdm patch must never serve two downloads at once."""

    def test_tracked_class_derives_from_the_unpatched_tqdm(self):
        tracker = HFProgressTracker(_Recorder())

        with tracker.patch_download(exclusive=True):
            tracked = tqdm_module.tqdm

            assert tracked is not PRISTINE_TQDM
            assert tracked.__mro__[1] is PRISTINE_TQDM
            assert not any(cls.__name__ == "TrackedTqdm" for cls in tracked.__mro__[2:])

    def test_second_download_waits_and_keeps_its_own_progress(self):
        first = _Recorder()
        second = _Recorder()
        first_tracker = HFProgressTracker(first)
        second_tracker = HFProgressTracker(second)

        second_entered = threading.Event()

        def run_second():
            with second_tracker.patch_download(exclusive=True):
                second_entered.set()
                bar = _make_bar()
                bar.update(BAR_STEP)
                bar.close()

        with first_tracker.patch_download(exclusive=True):
            thread = threading.Thread(target=run_second)
            thread.start()
            assert not second_entered.wait(timeout=0.5)

            bar = _make_bar()
            bar.update(BAR_STEP)
            bar.close()

        thread.join(timeout=5)

        assert second_entered.is_set()
        assert first.reports == [(BAR_STEP, BAR_TOTAL, BAR_NAME)]
        assert second.reports == [(BAR_STEP, BAR_TOTAL, BAR_NAME)]

    def test_cached_load_does_not_take_over_a_running_download(self):
        download = _Recorder()
        cached = _Recorder()
        download_tracker = HFProgressTracker(download)
        cached_tracker = HFProgressTracker(cached)

        with download_tracker.patch_download(exclusive=True):
            tracked = tqdm_module.tqdm

            with cached_tracker.patch_download(exclusive=False):
                assert tqdm_module.tqdm is tracked
                bar = _make_bar()
                bar.update(BAR_STEP)
                bar.close()

        assert cached.reports == []
        assert download.reports == [(BAR_STEP, BAR_TOTAL, BAR_NAME)]

    def test_patch_is_restored_after_the_download(self):
        tracker = HFProgressTracker(_Recorder())

        with tracker.patch_download(exclusive=True):
            assert tqdm_module.tqdm is not PRISTINE_TQDM

        assert tqdm_module.tqdm is PRISTINE_TQDM
        assert tqdm_module.auto.tqdm is PRISTINE_AUTO_TQDM
        assert huggingface_hub.file_download.tqdm is PRISTINE_HF_TQDM


class TestQueuedDownload:
    """A download that has to wait tells the user that it is queued."""

    def test_waiting_download_reports_that_it_waits(self):
        from backend.backends.base import model_load_progress
        from backend.utils.progress import get_progress_manager
        from backend.utils.tasks import get_task_manager

        progress_manager = get_progress_manager()
        task_manager = get_task_manager()

        saved_progress = dict(progress_manager._progress)
        saved_notify_time = dict(progress_manager._last_notify_time)
        saved_notify_progress = dict(progress_manager._last_notify_progress)
        saved_tasks = dict(task_manager._active_downloads)

        holder = HFProgressTracker()
        holding = threading.Event()
        release = threading.Event()

        def hold_the_patch():
            with holder.patch_download(exclusive=True):
                holding.set()
                release.wait(timeout=10)

        def release_soon():
            time.sleep(0.3)
            release.set()

        thread = threading.Thread(target=hold_the_patch)
        thread.start()
        assert holding.wait(timeout=5)
        threading.Thread(target=release_soon, daemon=True).start()

        try:
            with model_load_progress("test-queued-model", is_cached=False):
                pass
            entry = progress_manager.get_progress("test-queued-model")
        finally:
            release.set()
            thread.join(timeout=10)
            progress_manager._progress = saved_progress
            progress_manager._last_notify_time = saved_notify_time
            progress_manager._last_notify_progress = saved_notify_progress
            task_manager._active_downloads = saved_tasks

        assert entry is not None
        assert entry["filename"] == "Waiting for the current download to finish..."
