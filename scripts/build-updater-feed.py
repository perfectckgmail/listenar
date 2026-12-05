#!/usr/bin/env python3
"""Build the updater feed for the release.

Tauri writes one signed ``latest.json`` per platform, but the app polls a
single URL, so the per-platform entries are merged into one file here. The
``signature`` of each entry is the content of the ``.sig`` file the bundler
wrote next to the updater archive.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys

REPO = "perfectckgmail/listenar"
CONFIG = pathlib.Path(__file__).resolve().parent.parent / "tauri" / "src-tauri" / "tauri.conf.json"


def read_version() -> str:
    """Return the app version the config declares."""
    return json.loads(CONFIG.read_text(encoding="utf-8"))["version"]


def signature_of(sig_path: pathlib.Path) -> str:
    """Return the signature the updater plugin expects.

    Tauri writes the ``.sig`` file next to the updater archive, and that file
    already holds the minisign signature base64 encoded. The plugin decodes
    the ``signature`` field of the feed exactly once before it hands it to
    the minisign crate, so the field has to be the content of the signature
    file as it is.

    Encoding the file a second time would leave the plugin with base64 text
    where it expects the signature itself, and every update check would
    report a bad signature. Putting the decoded signature in the feed has
    the same effect: the decode produces something that is not base64 and
    fails the same way.
    """
    return sig_path.read_text(encoding="utf-8").strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--macos-sig", type=pathlib.Path)
    parser.add_argument("--macos-url")
    parser.add_argument("--windows-sig", type=pathlib.Path)
    parser.add_argument("--windows-url")
    parser.add_argument("--notes", type=pathlib.Path)
    parser.add_argument("--out", required=True, type=pathlib.Path)
    args = parser.parse_args()

    # A platform whose build failed simply has no entry: the app on that
    # platform then sees no update, which is the truth, instead of the whole
    # feed being withheld from the platforms that did build.
    platforms: dict[str, dict[str, str]] = {}
    if args.macos_sig and args.macos_url:
        platforms["darwin-aarch64"] = {
            "signature": signature_of(args.macos_sig),
            "url": args.macos_url,
        }
    if args.windows_sig and args.windows_url:
        platforms["windows-x86_64"] = {
            "signature": signature_of(args.windows_sig),
            "url": args.windows_url,
        }

    if not platforms:
        print("no platform signatures were given; refusing to write an empty feed", file=sys.stderr)
        return 1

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
