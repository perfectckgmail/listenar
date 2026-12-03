"""Tests for the updater feed builder.

The plugin base64-decodes the ``signature`` field of a platform entry before
it hands it to the minisign crate, and the signature file holds the minisign
signature as plain text. A feed that carries the text as it is therefore
broken: the decode fails and every update check reports a bad signature.
"""

import base64
import importlib.util
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))


def _load_builder():
    """Import the script by path; it lives outside the backend package."""
    path = REPO_ROOT / "scripts" / "build-updater-feed.py"
    spec = importlib.util.spec_from_file_location("build_updater_feed", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_signature_is_base64_of_the_signature_file(tmp_path):
    builder = _load_builder()
    raw = b"untrusted comment: signature from tauri secret key\nRUR3PHThsKFHSqvT2\n"
    sig = tmp_path / "artifact.sig"
    sig.write_bytes(raw)

    value = builder.signature_of(sig)

    # The plugin decodes this field and parses the result as a minisign
    # signature, so it has to be base64.
    assert value != raw.decode("utf-8").strip()
    assert base64.b64decode(value, validate=True) == raw


def test_written_feed_carries_base64_signatures(tmp_path, monkeypatch):
    builder = _load_builder()
    raw = b"untrusted comment: signature from tauri secret key\nRUR3PHThsKFHSqvT2\n"
    mac_sig = tmp_path / "macos.sig"
    win_sig = tmp_path / "windows.sig"
    mac_sig.write_bytes(raw)
    win_sig.write_bytes(raw + b"windows\n")
    out = tmp_path / "latest.json"

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "build-updater-feed.py",
            "--macos-sig",
            str(mac_sig),
            "--macos-url",
            "https://example.test/macos.tar.gz",
            "--windows-sig",
            str(win_sig),
            "--windows-url",
            "https://example.test/windows.zip",
            "--out",
            str(out),
        ],
    )

    assert builder.main() == 0

    feed = json.loads(out.read_text(encoding="utf-8"))
    for name, expected in (("darwin-aarch64", raw), ("windows-x86_64", raw + b"windows\n")):
        signature = feed["platforms"][name]["signature"]
        assert base64.b64decode(signature, validate=True) == expected
