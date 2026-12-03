"""
Tests for the parent process watchdog.

The watchdog is what makes the server stop by itself once the app that
started it is gone. It used to be registered as an application startup
event, and Starlette 1.x no longer runs the handlers registered through
on_event(): the application is built with a custom lifespan, and a lifespan
replaces the startup event list entirely. The handler was never called, so
the server kept running after the window was closed -- the process residue
the app is supposed to leave behind.

These tests pin the behaviour that was lost: the watchdog is armed without
an application event, it stops the server when the parent is gone, and it
leaves the server alone when the app asked it to keep running.
"""

import contextlib
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from backend import server as server_module


def _dead_pid() -> int:
    """Return a PID that is known to be gone.

    A process that already exited is the simplest stand-in for a parent that
    died before the server even started: the watchdog has to notice that the
    PID is gone.
    """
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()
    return child.pid


@contextlib.contextmanager
def _parent_process():
    """Run a process that stands in for the app that started the server.

    The watchdog checks the parent once when it starts and gives up if the
    parent is already gone, so the parent has to be alive at the beginning
    of a test and has to die while the watchdog is running.
    """
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        yield child
    finally:
        child.kill()
        child.wait()


def _wait_for(predicate, timeout: float = 15.0) -> bool:
    """Wait until the predicate holds, or the timeout runs out.

    Args:
        predicate: Callable that returns True once the expected state is reached.
        timeout: How long to wait, in seconds.

    Returns:
        True if the predicate became true in time, False otherwise.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return predicate()


class _KillRecorder:
    """Stand-in for os.kill that records the signals instead of sending them.

    The watchdog probes a PID with signal 0 to see whether it is alive and
    signals the server with SIGTERM when the parent is gone. The probe is
    passed through to the real os.kill so the liveness check keeps working;
    the signal that would end the test run is only recorded.
    """

    def __init__(self) -> None:
        self.signals: list[tuple[int, int]] = []
        self._real_kill = os.kill

    def __call__(self, pid: int, sig: int) -> None:
        if sig == 0:
            self._real_kill(pid, sig)
            return
        self.signals.append((pid, sig))

    def real_kill(self, pid: int, sig: int) -> None:
        """Send a signal for real, past the recording."""
        self._real_kill(pid, sig)


def test_watchdog_is_armed_without_an_application_event(monkeypatch, tmp_path):
    """The watchdog must be armed by the call, not by an app event.

    Registering the watchdog as a startup event is what broke it: Starlette
    dropped the startup event list, so the handler was silently never
    called and the server outlived the app.
    """
    armed: list[tuple[int, str | None]] = []
    monkeypatch.setattr(server_module, "_start_parent_watchdog", lambda pid, data_dir: armed.append((pid, data_dir)))

    assert server_module.arm_parent_watchdog(4242, str(tmp_path)) is True
    assert armed == [(4242, str(tmp_path))]

    # Without a parent there is nothing to watch.
    assert server_module.arm_parent_watchdog(None, str(tmp_path)) is False
    assert len(armed) == 1


def test_watchdog_rejects_a_parent_pid_that_is_not_a_process(monkeypatch, tmp_path):
    """A PID that cannot name a process is rejected before anything starts."""
    armed: list[tuple[int, str | None]] = []
    monkeypatch.setattr(server_module, "_start_parent_watchdog", lambda pid, data_dir: armed.append((pid, data_dir)))

    try:
        server_module.arm_parent_watchdog(0, str(tmp_path))
    except ValueError:
        pass
    else:
        raise AssertionError("a parent PID of 0 was accepted")

    assert armed == []


def test_watchdog_stops_the_server_when_the_parent_is_gone(monkeypatch, tmp_path):
    """The server has to stop by itself once the parent process is gone."""
    recorder = _KillRecorder()
    monkeypatch.setattr(os, "kill", recorder)
    monkeypatch.setattr(server_module, "_watchdog_disabled", False)

    with _parent_process() as parent:
        server_module.arm_parent_watchdog(parent.pid, str(tmp_path))
        assert _wait_for(lambda: (tmp_path / "logs" / "watchdog.log").exists()), "the watchdog wrote no log"

        recorder.real_kill(parent.pid, signal.SIGTERM)
        parent.wait()

        assert _wait_for(lambda: bool(recorder.signals)), "the watchdog did not stop the server"

    pid, sig = recorder.signals[0]
    assert pid == os.getpid()
    assert sig == signal.SIGTERM


def test_watchdog_keeps_the_server_alive_for_the_sentinel(monkeypatch, tmp_path):
    """The sentinel the app writes when "keep running" is on wins the race."""
    recorder = _KillRecorder()
    monkeypatch.setattr(os, "kill", recorder)
    monkeypatch.setattr(server_module, "_watchdog_disabled", False)
    sentinel = tmp_path / ".keep-running"

    with _parent_process() as parent:
        server_module.arm_parent_watchdog(parent.pid, str(tmp_path))

        # The watchdog wipes a sentinel left over from an earlier session when
        # it starts, so the one this test needs has to be written afterwards --
        # which is what the app does on the way out.
        log = tmp_path / "logs" / "watchdog.log"
        assert _wait_for(lambda: log.exists() and "initial check: alive=True" in log.read_text(encoding="utf-8"))
        sentinel.write_text("1", encoding="utf-8")

        recorder.real_kill(parent.pid, signal.SIGTERM)
        parent.wait()

        # The watchdog waits a moment for a disable request before it acts,
        # and the sentinel is checked in that window.
        time.sleep(4.0)
        assert recorder.signals == []


def test_watchdog_writes_a_log_next_to_the_data_directory(monkeypatch, tmp_path):
    """The watchdog leaves a log behind so a stuck server can be diagnosed."""
    monkeypatch.setattr(server_module, "_watchdog_disabled", False)

    server_module.arm_parent_watchdog(_dead_pid(), str(tmp_path))

    log = tmp_path / "logs" / "watchdog.log"
    assert _wait_for(lambda: log.exists() and "not found on first check" in log.read_text(encoding="utf-8")), (
        "the watchdog wrote no log"
    )
    text = log.read_text(encoding="utf-8")
    assert "Parent watchdog started" in text
