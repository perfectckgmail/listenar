"""
HuggingFace Hub download progress tracking.
"""

import logging
import sys
import threading
from collections.abc import Callable
from contextlib import contextmanager

logger = logging.getLogger(__name__)

# tqdm lives in a process-global module: huggingface_hub imports the class once
# and every download in the process shares it. Two trackers patching it at the
# same time hand each other their bytes, because the second tracker subclasses
# the class the first one installed, so its ``super().update()`` walks into
# the first tracker's reporting code. The patch therefore has a single owner:
# a download takes it exclusively -- downloads run one after another -- while
# a cached load only takes it when it is free.
_PATCH_LOCK = threading.RLock()
_PATCH_OWNER: int | None = None
_PATCH_DEPTH = 0

# The tqdm class as it was before anybody patched it. Every tracked class
# derives from this one, so a tracker can never inherit another tracker's
# wrapper regardless of the order in which the trackers run.
_PRISTINE_LOCK = threading.Lock()
_PRISTINE_TQDM = None
_PRISTINE_AUTO_TQDM = None

# Progress below this size is not reported: huggingface_hub counts config
# files and fetched files before the real weights, which would show
# "100% at 0 MB".
MIN_REPORTED_BYTES = 1_000_000


def _pristine_tqdm_classes() -> tuple[type, type | None]:
    """Return the unpatched tqdm classes, capturing them on first use.

    Returns:
        A ``(tqdm_class, auto_tqdm_class)`` tuple. The second entry is None
        when tqdm has no ``auto`` submodule.
    """
    global _PRISTINE_TQDM, _PRISTINE_AUTO_TQDM

    with _PRISTINE_LOCK:
        if _PRISTINE_TQDM is None:
            import tqdm as tqdm_module

            _PRISTINE_TQDM = tqdm_module.tqdm
            if hasattr(tqdm_module, "auto") and hasattr(tqdm_module.auto, "tqdm"):
                _PRISTINE_AUTO_TQDM = tqdm_module.auto.tqdm
        return _PRISTINE_TQDM, _PRISTINE_AUTO_TQDM


def _is_tqdm_class(attr: object) -> bool:
    """Whether *attr* is a tqdm class a tracked class may replace.

    Args:
        attr: The attribute to inspect.

    Returns:
        True when the attribute is a tqdm class the tracker may replace.
    """
    if getattr(attr, "_voicebox_tracked", False):
        return False

    base_class, auto_class = _pristine_tqdm_classes()
    if attr is base_class or (auto_class is not None and attr is auto_class):
        return True
    return getattr(attr, "__name__", "") == "tqdm" and hasattr(attr, "update")


def _acquire_patch_ownership(
    *,
    exclusive: bool,
    on_wait: Callable[[], None] | None = None,
) -> bool | None:
    """Take ownership of the global tqdm patch.

    Args:
        exclusive: When True the caller waits until no other tracker owns the
            patch. When False the caller only takes ownership when the patch
            is already free.
        on_wait: Called when an exclusive caller has to wait for the patch.

    Returns:
        None when the ownership was refused because another tracker holds the
        patch, True for the outermost owner (which may install the patch) and
        False for a re-entrant owner (an outer tracker already patched tqdm).
    """
    global _PATCH_OWNER, _PATCH_DEPTH

    if exclusive:
        if not _PATCH_LOCK.acquire(blocking=False):
            if on_wait is not None:
                on_wait()
            _PATCH_LOCK.acquire()
    elif not _PATCH_LOCK.acquire(blocking=False):
        logger.debug("Another tracker owns the tqdm patch, skipping progress tracking")
        return None

    if threading.get_ident() == _PATCH_OWNER:
        _PATCH_DEPTH += 1
        return False

    _PATCH_OWNER = threading.get_ident()
    _PATCH_DEPTH = 1
    return True


def _release_patch_ownership() -> None:
    """Release the global tqdm patch ownership."""
    global _PATCH_OWNER, _PATCH_DEPTH

    _PATCH_DEPTH = max(0, _PATCH_DEPTH - 1)
    if _PATCH_DEPTH == 0:
        _PATCH_OWNER = None
    _PATCH_LOCK.release()


class HFProgressTracker:
    """Tracks HuggingFace Hub download progress by intercepting tqdm."""

    def __init__(self, progress_callback: Callable | None = None, filter_non_downloads: bool = False):
        self.progress_callback = progress_callback
        self.filter_non_downloads = filter_non_downloads  # Only filter if True
        self._lock = threading.Lock()
        self._total_downloaded = 0
        self._total_size = 0
        self._file_sizes: dict[str, int] = {}  # Track sizes of individual files
        self._file_downloaded: dict[str, int] = {}  # Track downloaded bytes per file
        self._current_filename = ""
        self._active_tqdms: dict[int, dict] = {}  # Track active tqdm instances

    def _create_tracked_tqdm_class(self, base_class: type) -> type:
        """Create a tqdm subclass that tracks progress.

        Args:
            base_class: The tqdm class to derive from. It must be the
                unpatched class: deriving from another tracker's class would
                report this tracker's bytes into that tracker's channel.

        Returns:
            The tracked tqdm class.
        """
        tracker = self
        original_tqdm = base_class

        class TrackedTqdm(original_tqdm):
            """A tqdm subclass that reports progress to our tracker."""

            _voicebox_tracked = True

            def __init__(self, *args, **kwargs):
                # Extract filename from desc before passing to parent
                desc = kwargs.get("desc", "")
                if not desc and args:
                    first_arg = args[0]
                    if isinstance(first_arg, str):
                        desc = first_arg

                filename = ""
                if desc:
                    # Try to extract filename from description
                    # HuggingFace Hub uses format like "model.safetensors: 0%|..."
                    if ":" in desc:
                        filename = desc.split(":")[0].strip()
                    else:
                        filename = desc.strip()

                # Filter out non-standard kwargs that huggingface_hub might pass
                # These are custom kwargs that tqdm doesn't understand
                filtered_kwargs = {}
                # Known tqdm kwargs - pass these through
                tqdm_kwargs = {
                    "iterable",
                    "desc",
                    "total",
                    "leave",
                    "file",
                    "ncols",
                    "mininterval",
                    "maxinterval",
                    "miniters",
                    "ascii",
                    "disable",
                    "unit",
                    "unit_scale",
                    "dynamic_ncols",
                    "smoothing",
                    "bar_format",
                    "initial",
                    "position",
                    "postfix",
                    "unit_divisor",
                    "write_bytes",
                    "lock_args",
                    "nrows",
                    "colour",
                    "color",
                    "delay",
                    "gui",
                    "disable_default",
                    "pos",
                }
                for key, value in kwargs.items():
                    if key in tqdm_kwargs:
                        filtered_kwargs[key] = value

                # Force-enable the progress bar — we're tracking progress ourselves,
                # we don't need tqdm to render to a terminal, but we DO need
                # self.n to be updated when update() is called.
                filtered_kwargs["disable"] = False

                # Try to initialize with filtered kwargs, fall back to all kwargs if that fails
                try:
                    super().__init__(*args, **filtered_kwargs)
                except TypeError:
                    # If filtering failed, try with all kwargs (maybe tqdm version accepts them)
                    kwargs["disable"] = False
                    super().__init__(*args, **kwargs)

                self._tracker_filename = filename or "unknown"

                with tracker._lock:
                    if filename:
                        tracker._current_filename = filename
                    tracker._active_tqdms[id(self)] = {
                        "filename": self._tracker_filename,
                    }

            def update(self, n=1):
                result = super().update(n)

                # Report progress
                with tracker._lock:
                    if id(self) in tracker._active_tqdms:
                        filename = tracker._active_tqdms[id(self)]["filename"]
                        current = getattr(self, "n", 0)
                        total = getattr(self, "total", 0)

                        if total and total > 0:
                            # Always filter out non-byte progress bars (e.g., "Fetching 12 files")
                            # These cause crazy percentages because they're counting files, not bytes
                            if self._is_non_byte_progress(filename):
                                return result

                            # When model is cached, also filter out generation-related progress
                            if tracker.filter_non_downloads and not self._is_download_progress(filename):
                                return result

                            # Update per-file tracking
                            tracker._file_sizes[filename] = total
                            tracker._file_downloaded[filename] = current

                            # Calculate totals across all files
                            tracker._total_size = sum(tracker._file_sizes.values())
                            tracker._total_downloaded = sum(tracker._file_downloaded.values())

                            # Only report progress once we have a meaningful total (at least 1MB)
                            # This avoids the "100% at 0MB" issue when small config
                            # files are counted before the real model files
                            if tracker._total_size < MIN_REPORTED_BYTES:
                                return result

                            # Call progress callback
                            if tracker.progress_callback:
                                tracker.progress_callback(tracker._total_downloaded, tracker._total_size, filename)

                return result

            def _is_non_byte_progress(self, filename: str) -> bool:
                """Check if this progress bar should be SKIPPED (returns True to skip).

                We want to track byte-based progress bars. This method identifies
                progress bars that count files/items instead of bytes, which would
                cause crazy percentages if mixed with our byte counting.

                Returns:
                    True = SKIP this bar (it's not byte-based)
                    False = TRACK this bar (it counts bytes)
                """
                if not filename:
                    return False

                filename_lower = filename.lower()

                # Skip "Fetching X files" - it counts files (total=12), not bytes
                # Don't skip "Downloading (incomplete total...)" - that IS byte-based
                skip_patterns = [
                    "fetching",  # "Fetching 12 files" has total=12 files, not bytes
                ]
                return any(pattern in filename_lower for pattern in skip_patterns)

            def _is_download_progress(self, filename: str) -> bool:
                """Check if this is a real file download progress bar vs internal processing."""
                if not filename or filename == "unknown":
                    return False

                # Real downloads have file extensions
                download_extensions = [
                    ".safetensors",
                    ".bin",
                    ".pt",
                    ".pth",  # Model weights
                    ".json",
                    ".txt",
                    ".py",  # Config files
                    ".msgpack",
                    ".h5",  # Other formats
                ]

                filename_lower = filename.lower()
                has_extension = any(filename_lower.endswith(ext) for ext in download_extensions)

                # Skip generation-related progress indicators
                skip_patterns = ["segment", "processing", "generating", "loading"]
                has_skip_pattern = any(pattern in filename_lower for pattern in skip_patterns)

                return has_extension and not has_skip_pattern

            def close(self):
                with tracker._lock:
                    if id(self) in tracker._active_tqdms:
                        del tracker._active_tqdms[id(self)]
                return super().close()

        return TrackedTqdm

    def _install_patch(self, tqdm_module) -> dict:
        """Replace the global tqdm class with a tracking subclass.

        Args:
            tqdm_module: The imported ``tqdm`` module.

        Returns:
            The module attributes to restore when the patch is removed.
        """
        base_class, _ = _pristine_tqdm_classes()

        with self._lock:
            self._total_downloaded = 0
            self._total_size = 0
            self._file_sizes = {}
            self._file_downloaded = {}
            self._current_filename = ""
            self._active_tqdms = {}

        tracked_tqdm = self._create_tracked_tqdm_class(base_class)

        tqdm_module.tqdm = tracked_tqdm

        # Also patch tqdm.auto.tqdm if it exists (used by huggingface_hub)
        if hasattr(tqdm_module, "auto") and hasattr(tqdm_module.auto, "tqdm"):
            tqdm_module.auto.tqdm = tracked_tqdm

        # Patch in sys.modules to catch already-imported references.
        # huggingface_hub uses: from tqdm.auto import tqdm as base_tqdm
        # So we need to patch both 'tqdm' and 'base_tqdm' attributes
        patched_modules = {}
        tqdm_attr_names = ["tqdm", "base_tqdm", "old_tqdm"]  # Various names used

        patched_count = 0
        for module_name in list(sys.modules.keys()):
            if "huggingface" in module_name or module_name.startswith("tqdm"):
                try:
                    module = sys.modules[module_name]
                    for attr_name in tqdm_attr_names:
                        if not hasattr(module, attr_name):
                            continue
                        attr = getattr(module, attr_name)
                        if not _is_tqdm_class(attr):
                            continue
                        key = f"{module_name}.{attr_name}"
                        patched_modules[key] = (module, attr_name, attr)
                        setattr(module, attr_name, tracked_tqdm)
                        patched_count += 1
                except (AttributeError, TypeError):
                    pass

        logger.debug("Patched %d tqdm references", patched_count)
        return patched_modules

    def _restore_patch(self, tqdm_module, patched_modules: dict) -> None:
        """Put the unpatched tqdm classes back.

        Args:
            tqdm_module: The imported ``tqdm`` module.
            patched_modules: The attributes collected while installing.
        """
        base_class, auto_class = _pristine_tqdm_classes()

        tqdm_module.tqdm = base_class
        if auto_class is not None and hasattr(tqdm_module, "auto"):
            tqdm_module.auto.tqdm = auto_class

        for module, attr_name, original in patched_modules.values():
            try:
                if module is not None and original is not None:
                    setattr(module, attr_name, original)
            except (AttributeError, TypeError):
                pass

    @contextmanager
    def patch_download(
        self,
        *,
        exclusive: bool = True,
        on_wait: Callable[[], None] | None = None,
    ):
        """Context manager to patch tqdm for progress tracking.

        The tqdm class is process-global, so only one tracker may patch it at a
        time. An exclusive caller (a real download) waits until the patch is
        free; a non-exclusive caller (a cached load) skips tracking when
        another tracker already holds the patch.

        Args:
            exclusive: Whether the caller needs the patch for itself.
            on_wait: Called when an exclusive caller has to wait for the patch.

        Yields:
            This tracker.
        """
        try:
            import tqdm as tqdm_module
        except ImportError:
            logger.warning("tqdm is not installed, download progress tracking is disabled")
            yield self
            return

        ownership = _acquire_patch_ownership(exclusive=exclusive, on_wait=on_wait)
        if ownership is None:
            # Another tracker owns the patch. Patching anyway would report our
            # bytes into its channel, so we stay out of the way.
            yield self
            return

        patched_modules = {}
        try:
            if ownership:
                patched_modules = self._install_patch(tqdm_module)
            yield self
        finally:
            if ownership:
                self._restore_patch(tqdm_module, patched_modules)
            _release_patch_ownership()


def create_hf_progress_callback(model_name: str, progress_manager):
    """Create a progress callback for HuggingFace downloads."""

    def callback(downloaded: int, total: int, filename: str = ""):
        """Progress callback.

        Note: We send updates even when total=0 (unknown) to provide feedback
        during the "incomplete total" phase of huggingface_hub downloads.
        The frontend handles total=0 gracefully.
        """
        progress_manager.update_progress(
            model_name=model_name,
            current=downloaded,
            total=total,
            filename=filename or "",
            status="downloading",
        )

    return callback
