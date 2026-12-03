#!/usr/bin/env python3
"""Build the updater feed for the release.

Tauri writes one signed ``latest.json`` per platform, but the app polls a
single URL, so the per-platform entries are merged into one file here. The
``signature`` of each entry is the base64 payload of the ``.sig`` file the
bundler wrote next to the updater archive.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import pathlib
import sys

REPO = "perfectckgmail/listenar"
TAG = "v0.6.1"
CONFIG = pathlib.Path(__file__).resolve().parent.parent / "tauri" / "src-tauri" / "tauri.conf.json"


def read_version() -> str:
    """Return the app version the config declares."""
    return json.loads(CONFIG.read_text(encoding="utf-8"))["version"]


def signature_of(sig_path: pathlib.Path) -> str:
    """Return the base64 signature the updater plugin expects.

    The plugin base64-decodes the field before it hands it to the minisign
    crate, and the signature file holds the minisign signature as plain text.
    The file therefore has to be encoded here. Putting its text in as it is
    leaves the updater unable to verify anything it downloads: the decode
    fails and every update check reports a bad signature.
    """
    return base64.b64encode(sig_path.read_bytes()).decode("ascii")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--macos-sig", required=True, type=pathlib.Path)
    parser.add_argument("--macos-url", required=True)
    parser.add_argument("--windows-sig", type=pathlib.Path)
    parser.add_argument("--windows-url")
    parser.add_argument("--notes", type=pathlib.Path)
    parser.add_argument("--out", required=True, type=pathlib.Path)
    args = parser.parse_args()

    platforms: dict[str, dict[str, str]] = {
        "darwin-aarch64": {
            "signature": signature_of(args.macos_sig),
            "url": args.macos_url,
        }
    }
    if args.windows_sig and args.windows_url:
        platforms["windows-x86_64"] = {
            "signature": signature_of(args.windows_sig),
            "url": args.windows_url,
        }

    notes = "见下方更新日志。"
    if args.notes and args.notes.exists():
        notes = args.notes.read_text(encoding="utf-8").strip()

    feed = {
        "version": read_version(),
        "notes": notes,
        "pub_date": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "platforms": platforms,
    }

    args.out.write_text(json.dumps(feed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.out} with {len(platforms)} platform(s)")
    for name, entry in platforms.items():
        print(f"  {name}: {entry['url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
