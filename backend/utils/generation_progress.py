"""Live progress for speech generations that are still running.

The generation worker runs on a background thread, while the SSE endpoint
that serves ``/generate/{id}/status`` polls the database once a second.
The database only knows whether a generation sits in ``loading_model`` or
``generating`` -- it cannot say which chunk of a long text has already been
spoken.  This module keeps that finer-grained state in memory so the client
can show a percentage instead of an endless spinner.

The worker removes its own entry once the generation reaches a terminal
state.  The sweep in :meth:`GenerationProgressTracker.get` only catches
generations whose worker died before it could clean up after itself.
"""

import threading
import time
from dataclasses import dataclass

# A generation that stopped reporting for this long is treated as abandoned.
STALE_AFTER_SECONDS = 3600


@dataclass
class GenerationProgress:
    """How far a single in-flight generation has come."""

    percent: int
    stage: str
    chunk_index: int = 0
    chunk_total: int = 0
    updated_at: float = 0.0


class GenerationProgressTracker:
    """Thread-safe store of per-generation progress."""

    def __init__(self) -> None:
        self._entries: dict[str, GenerationProgress] = {}
        self._lock = threading.Lock()

    def update(
        self,
        generation_id: str,
        *,
        percent: int,
        stage: str,
        chunk_index: int = 0,
        chunk_total: int = 0,
    ) -> None:
        """Record the latest progress of a generation.

        Args:
            generation_id: The generation the progress belongs to.
            percent: Overall completion, clamped to 0-100.
            stage: Coarse stage name, e.g. ``"loading_model"`` or ``"generating"``.
            chunk_index: Chunks of the text already synthesized.
            chunk_total: Number of chunks the text was split into.
        """
        entry = GenerationProgress(
            percent=max(0, min(100, int(percent))),
            stage=stage,
            chunk_index=max(0, int(chunk_index)),
            chunk_total=max(0, int(chunk_total)),
            updated_at=time.time(),
        )
        with self._lock:
            self._entries[generation_id] = entry

    def get(self, generation_id: str) -> GenerationProgress | None:
        """Return the latest progress of a generation, or ``None`` when unknown.

        Args:
            generation_id: The generation to look up.

        Returns:
            The stored progress, or ``None`` when the generation never
            reported any or has already finished.
        """
        self.sweep()
        with self._lock:
            return self._entries.get(generation_id)

    def clear(self, generation_id: str) -> None:
        """Forget a generation that reached a terminal state.

        Args:
            generation_id: The generation to forget.
        """
        with self._lock:
            self._entries.pop(generation_id, None)

    def sweep(self, max_age_seconds: float = STALE_AFTER_SECONDS) -> int:
        """Drop entries whose worker stopped reporting.

        Args:
            max_age_seconds: Age past which an entry counts as abandoned.

        Returns:
            The number of stale entries that were removed.
        """
        cutoff = time.time() - max_age_seconds
        with self._lock:
            stale = [gid for gid, entry in self._entries.items() if entry.updated_at < cutoff]
            for gid in stale:
                del self._entries[gid]
        return len(stale)


_progress_tracker: GenerationProgressTracker | None = None


def get_generation_progress_tracker() -> GenerationProgressTracker:
    """Return the process-wide progress tracker."""
    global _progress_tracker
    if _progress_tracker is None:
        _progress_tracker = GenerationProgressTracker()
    return _progress_tracker
