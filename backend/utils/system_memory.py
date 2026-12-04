"""System memory pressure, read without extra dependencies.

The reader asks the engine for speech while the machine may already be
close to its memory limit.  On a small machine that shows up as synthesis
that is several times slower than real time, so the backend measures the
pressure and tells the reader -- it never quietly picks a different engine
or a smaller model.
"""

import logging
import platform
import re
import subprocess
import time

logger = logging.getLogger(__name__)

PRESSURE_CRITICAL = 10
PRESSURE_WARNING = 20


def _mac_pressure() -> tuple[int | None, int | None]:
    """Return (free percent, swap used MB) on macOS."""
    free_percent = None
    try:
        output = subprocess.run(
            ["memory_pressure"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        ).stdout
        for line in output.splitlines():
            if "free percentage" in line:
                free_percent = int(line.rsplit(":", 1)[1].strip().rstrip("%"))
                break
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        logger.debug("Could not read macOS memory pressure: %s", exc)

    swap_used = None
    try:
        output = subprocess.run(
            ["sysctl", "-n", "vm.swapusage"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        ).stdout
        match = re.search(r"used\s*=\s*([\d.]+)M", output)
        if match:
            swap_used = int(float(match.group(1)))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        logger.debug("Could not read macOS swap usage: %s", exc)

    return free_percent, swap_used


def _linux_pressure() -> tuple[int | None, int | None]:
    """Return (free percent, swap used MB) on Linux."""
    free_percent = None
    swap_used = None
    try:
        values = {}
        with open("/proc/meminfo", encoding="utf-8") as handle:
            for line in handle:
                key, _, rest = line.partition(":")
                parts = rest.split()
                if parts and parts[0].isdigit():
                    values[key] = int(parts[0]) * 1024
        total = values.get("MemTotal", 0)
        available = values.get("MemAvailable", values.get("MemFree", 0))
        if total:
            free_percent = int(available * 100 / total)
        swap_total = values.get("SwapTotal", 0)
        swap_free = values.get("SwapFree", 0)
        swap_used = max(0, swap_total - swap_free) // (1024 * 1024)
    except (OSError, ValueError) as exc:
        logger.debug("Could not read Linux memory info: %s", exc)
    return free_percent, swap_used


def _windows_pressure() -> tuple[int | None, int | None]:
    """Return (free percent, swap used MB) on Windows."""
    try:
        import ctypes

        class MemoryStatusEx(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MemoryStatusEx()
        status.dwLength = ctypes.sizeof(MemoryStatusEx)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        free_percent = 100 - int(status.dwMemoryLoad)
        swap_used = max(0, status.ullTotalPageFile - status.ullAvailPageFile) // (1024 * 1024)
        return free_percent, swap_used
    except Exception as exc:
        logger.debug("Could not read Windows memory status: %s", exc)
        return None, None


# How long a memory reading stays fresh. Short enough that the warning the
# reader shows still tracks the machine, long enough that a document with
# hundreds of chunks does not pay for hundreds of readings.
PRESSURE_TTL_SECONDS = 2.0
_PRESSURE_CACHE: dict[str, object] = {"value": None, "at": 0.0}


def memory_pressure() -> dict[str, object]:
    """Describe the machine's memory pressure.

    The reading path asks for this once per chunk, and a long document has
    hundreds of chunks, so the answer is reused for a couple of seconds: it is
    a warning indicator, not a measurement that has to be exact.

    Returns:
        A mapping with the free memory percentage, the swap usage and a
        short verdict the UI can show the reader.
    """
    now = time.monotonic()
    cached = _PRESSURE_CACHE.get("value")
    if cached is not None and now - _PRESSURE_CACHE["at"] < PRESSURE_TTL_SECONDS:
        return dict(cached)

    system = platform.system()
    if system == "Darwin":
        free_percent, swap_used = _mac_pressure()
    elif system == "Linux":
        free_percent, swap_used = _linux_pressure()
    elif system == "Windows":
        free_percent, swap_used = _windows_pressure()
    else:
        free_percent, swap_used = None, None

    if free_percent is None:
        verdict = "unknown"
    elif free_percent <= PRESSURE_CRITICAL:
        verdict = "critical"
    elif free_percent <= PRESSURE_WARNING:
        verdict = "warning"
    else:
        verdict = "ok"

    result = {
        "free_percent": free_percent,
        "swap_used_mb": swap_used,
        "verdict": verdict,
        "system": system,
    }
    _PRESSURE_CACHE["value"] = result
    _PRESSURE_CACHE["at"] = now
    return dict(result)
