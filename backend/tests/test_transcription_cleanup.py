"""
Unit tests for the speech-to-text transcript clean-up helpers.

Covers :mod:`backend.services.transcription_cleanup`.
"""

import sys
from pathlib import Path
from typing import ClassVar

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from services.transcription_cleanup import (
    clean_transcript,
    collapse_repetitions,
    control_token_ids,
    decode_tokens,
    filter_tokens_by_time,
    strip_control_tokens,
)


class _FakeTokenizer:
    """Minimal stand-in for the Hugging Face Whisper tokenizer."""

    all_special_ids: ClassVar[list[int]] = [50257, 50258, 50260, 50359, 50363]
    vocab_size = 51865

    def __init__(self):
        self._ids = {"【": [15588], "】": [15623]}

    def encode(self, text, add_special_tokens=False):
        return self._ids.get(text, [])

    def convert_tokens_to_ids(self, token):
        return {"<|0.00|>": 50364}.get(token, -1)

    def decode(self, ids, skip_special_tokens=False):
        return "".join(f"<{i}>" for i in ids)


def test_strip_control_tokens_removes_language_markers():
    text = "说明书上写着先装App<|zh|>然后连上WiFi<|en|>"
    assert strip_control_tokens(text) == "说明书上写着先装App然后连上WiFi"


def test_strip_control_tokens_leaves_normal_text_alone():
    text = "the app | is open < 5"
    assert strip_control_tokens(text) == text


def test_collapse_repetitions_collapses_a_loop():
    assert collapse_repetitions("说明就行打开打开打开打开打开") == "说明就行打开"


def test_collapse_repetitions_keeps_two_copies():
    assert collapse_repetitions("好的好的") == "好的好的"


def test_collapse_repetitions_keeps_unrelated_repeats():
    text = "第一第二第三"
    assert collapse_repetitions(text) == text


def test_collapse_repetitions_handles_empty_text():
    assert collapse_repetitions("") == ""


def test_clean_transcript_removes_tokens_and_loops():
    raw = "说明就行【【<|zh|>】】【打开打开打开打开"
    assert clean_transcript(raw) == "说明就行打开"


def test_filter_tokens_by_time_drops_everything_past_the_cutoff():
    # 50364 is <|0.00|>, 50364 + 50 is <|1.00|>, 50364 + 400 is <|8.00|>.
    token_ids = [50364, 100, 101, 50364 + 50, 200, 50364 + 400, 300, 301]
    kept = filter_tokens_by_time(token_ids, 50364, 2.0)
    assert kept == [100, 101, 200]


def test_filter_tokens_by_time_keeps_everything_before_the_cutoff():
    token_ids = [50364, 100, 50364 + 50, 200]
    kept = filter_tokens_by_time(token_ids, 50364, 30.0)
    assert kept == [100, 200]


def test_control_token_ids_cover_specials_timestamps_and_delimiters():
    tokenizer = _FakeTokenizer()
    ids = control_token_ids(tokenizer)
    assert 50260 in ids
    assert 50364 in ids
    assert 15588 in ids
    assert 15623 in ids


def test_decode_tokens_drops_skipped_ids():
    tokenizer = _FakeTokenizer()
    assert decode_tokens(tokenizer, [1, 50260, 2], {50260}) == "<1><2>"


@pytest.mark.parametrize("raw", ["", "   ", "正常的一句话。"])
def test_clean_transcript_keeps_plain_text(raw):
    assert clean_transcript(raw) == raw.strip()
