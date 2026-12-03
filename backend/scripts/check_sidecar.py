"""Check that a PyInstaller sidecar really carries a given piece of code.

The Python modules in a PyInstaller bundle live in a compressed PYZ archive,
so their string constants are not visible in the executable itself: grepping
the .exe for a message the backend prints finds nothing, whether the code is
there or not. This reads the archive instead and looks for the module and its
text.

Usage:
    check_sidecar.py <sidecar exe> <module suffix> <text> [<text> ...]
"""

import contextlib
import sys
import tempfile
from pathlib import Path

from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader


def iter_strings(code) -> list[str]:
    """Every string constant in a code object and the ones it nests.

    Constants are not only plain strings: a tuple of markers is one constant
    holding several strings, and a nested code object holds its own. Both
    have to be walked, or a message that only ever appears inside a tuple of
    markers is reported as missing.
    """
    out: list[str] = []
    stack = [code]
    while stack:
        current = stack.pop()
        for const in current.co_consts:
            if isinstance(const, str):
                out.append(const)
            elif isinstance(const, (tuple, frozenset, list, set)):
                out.extend(item for item in const if isinstance(item, str))
            elif hasattr(const, "co_consts"):
                stack.append(const)
    return out


def main() -> int:
    # The Windows runner's console is not UTF-8, and a non-ASCII message
    # would fail the step with an encoding error after the check itself
    # passed. Keep the output ASCII.
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, ValueError):
            stream.reconfigure(encoding="utf-8", errors="replace")

    if len(sys.argv) < 4:
        print("usage: check_sidecar.py <sidecar> <module suffix> <text> [<text> ...]", file=sys.stderr)
        return 2

    exe = sys.argv[1]
    module_suffix = sys.argv[2]
    needles = sys.argv[3:]

    reader = CArchiveReader(exe)
    pyz_name = next((name for name in reader.toc if name.startswith("PYZ")), None)
    if pyz_name is None:
        print(f"no PYZ in the archive: {exe}", file=sys.stderr)
        return 1

    with tempfile.TemporaryDirectory() as tmp:
        pyz_path = Path(tmp) / "PYZ.pyz"
        pyz_path.write_bytes(reader.extract(pyz_name))
        pyz = ZlibArchiveReader(str(pyz_path))

        candidates = [name for name in pyz.toc if name.endswith(module_suffix)]
        if not candidates:
            print(f"the archive has no module ending in {module_suffix}", file=sys.stderr)
            return 1

        blob = []
        for name in candidates:
            code = pyz.extract(name)
            if hasattr(code, "co_consts"):
                blob.extend(iter_strings(code))
        text = "\n".join(blob)

    missing = [needle for needle in needles if needle not in text]
    if missing:
        for needle in missing:
            print(f"the module does not carry this text: {needle}", file=sys.stderr)
        return 1

    print(f"OK  {module_suffix} carries {len(needles)} text(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
