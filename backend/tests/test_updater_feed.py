"""Tests for the updater feed builder.

Tauri writes the ``.sig`` file next to the updater archive with the minisign
signature base64 encoded inside it. The plugin decodes the ``signature``
field of a platform entry exactly once before it hands the result to the
minisign crate, so the field has to carry the content of that file as it is.

The feed that shipped with v0.6.1 got this wrong for Windows: it carried the
decoded signature, so the decode produced text that was not base64 and every
update check reported a bad signature. These tests pin the rule that keeps
that from happening again.
"""

import base64
import importlib.util
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))

# What Tauri puts in a signature file: the minisign signature, base64
# encoded, on a single line.
MINISIGN_TEXT = "untrusted comment: signature from tauri secret key\nRUR3PHThsKFHSqvT2\n"
ENCODED_SIGNATURE = base64.b64encode(MINISIGN_TEXT.encode("utf-8")).decode("ascii")


def _load_builder():
    """Import the script by path; it lives outside the backend package."""
    path = REPO_ROOT / "scripts" / "build-updater-feed.py"
    spec = importlib.util.spec_from_file_location("build_updater_feed", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_signature_is_the_content_of_the_signature_file(tmp_path):
    builder = _load_builder()
    sig = tmp_path / "artifact.sig"
    sig.write_text(ENCODED_SIGNATURE + "\n", encoding="utf-8")

    value = builder.signature_of(sig)

    # The plugin decodes the field once and parses the result as a minisign
    # signature, so the field has to be the file as it is -- not the file
    # encoded a second time, and not the decoded signature.
    assert value == ENCODED_SIGNATURE
    assert base64.b64decode(value, validate=True).decode("utf-8") == MINISIGN_TEXT


def test_written_feed_carries_signatures_the_plugin_can_decode(tmp_path, monkeypatch):
    builder = _load_builder()
    mac_sig = tmp_path / "macos.sig"
    win_sig = tmp_path / "windows.sig"
    mac_sig.write_text(ENCODED_SIGNATURE, encoding="utf-8")
    win_sig.write_text(
        base64.b64encode((MINISIGN_TEXT + "windows\n").encode("utf-8")).decode("ascii"), encoding="utf-8"
    )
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
    for name, expected_text in (
        ("darwin-aarch64", MINISIGN_TEXT),
        ("windows-x86_64", MINISIGN_TEXT + "windows\n"),
    ):
        signature = feed["platforms"][name]["signature"]
        # One decode has to be enough to get the signature back.
        decoded = base64.b64decode(signature, validate=True).decode("utf-8")
        assert decoded == expected_text
