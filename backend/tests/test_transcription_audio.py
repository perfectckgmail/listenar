"""
Unit tests for the speech-detection helpers used before transcription.

Covers :func:`backend.utils.audio.detect_speech_span` and
:func:`backend.utils.audio.trim_speech_edges`.
"""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from utils.audio import detect_speech_span, trim_speech_edges

SR = 16000


def _tone(duration_s: float, amp: float = 0.3, freq: float = 220.0) -> np.ndarray:
    n = int(duration_s * SR)
    t = np.arange(n, dtype=np.float32) / SR
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def _silence(duration_s: float) -> np.ndarray:
    return np.zeros(int(duration_s * SR), dtype=np.float32)


def test_detect_speech_span_finds_the_loud_part():
    audio = np.concatenate([_silence(1.0), _tone(3.0), _silence(2.0)])
    start, end = detect_speech_span(audio, SR)
    assert 0.9 <= start <= 1.1
    assert 3.8 <= end <= 4.2


def test_detect_speech_span_covers_a_clip_without_silence():
    audio = _tone(2.0)
    start, end = detect_speech_span(audio, SR)
    assert start == 0.0
    assert 1.9 <= end <= 2.1


def test_detect_speech_span_returns_the_whole_clip_for_silence():
    audio = _silence(1.0)
    start, end = detect_speech_span(audio, SR)
    assert start == 0.0
    assert end == pytest.approx(1.0)


def test_trim_speech_edges_cuts_the_silence_around_the_speech():
    audio = np.concatenate([_silence(1.0), _tone(3.0), _silence(2.0)])
    trimmed, speech_end = trim_speech_edges(audio, SR)
    assert len(trimmed) < len(audio)
    # The speech itself survives, and its end is reported relative to the
    # trimmed audio so the caller can tell where the hallucination starts.
    assert 3.0 <= speech_end <= 3.6
    assert np.abs(trimmed).max() > 0.1


def test_trim_speech_edges_keeps_a_clip_without_silence():
    audio = _tone(2.0)
    trimmed, speech_end = trim_speech_edges(audio, SR)
    assert len(trimmed) == len(audio)
    assert speech_end == pytest.approx(2.0, abs=0.1)


def test_trim_speech_edges_leaves_silence_alone():
    audio = _silence(1.0)
    trimmed, speech_end = trim_speech_edges(audio, SR)
    assert len(trimmed) == len(audio)
    assert speech_end == pytest.approx(1.0)


def test_trim_speech_edges_handles_an_empty_clip():
    trimmed, speech_end = trim_speech_edges(np.zeros(0, dtype=np.float32), SR)
    assert len(trimmed) == 0
    assert speech_end == 0.0
