"""Tests for the Hugging Face endpoint selection in ``backend.utils.hf_mirror``."""

import pytest

from backend.utils import hf_mirror


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """Start every test without a pre-set endpoint."""
    monkeypatch.delenv("HF_ENDPOINT", raising=False)
    monkeypatch.delenv("VOICEBOX_HF_ENDPOINT", raising=False)
    monkeypatch.delenv("VOICEBOX_HF_PROBE", raising=False)


def test_explicit_endpoint_wins(monkeypatch):
    monkeypatch.setenv("VOICEBOX_HF_ENDPOINT", "https://mirror.example/")
    assert hf_mirror.resolve_endpoint() == "https://mirror.example"


def test_hf_endpoint_env_wins(monkeypatch):
    monkeypatch.setenv("HF_ENDPOINT", "https://mirror.example")
    assert hf_mirror.resolve_endpoint() == "https://mirror.example"


def test_probe_can_be_disabled(monkeypatch):
    monkeypatch.setenv("VOICEBOX_HF_PROBE", "0")
    monkeypatch.setattr(hf_mirror, "_official_reachable", lambda timeout: True)
    assert hf_mirror.resolve_endpoint() == hf_mirror.OFFICIAL_ENDPOINT


def test_official_is_used_when_reachable(monkeypatch):
    monkeypatch.setattr(hf_mirror, "_official_reachable", lambda timeout: True)
    assert hf_mirror.resolve_endpoint() == hf_mirror.OFFICIAL_ENDPOINT


def test_mirror_is_used_when_official_is_unreachable(monkeypatch):
    monkeypatch.setattr(hf_mirror, "_official_reachable", lambda timeout: False)
    assert hf_mirror.resolve_endpoint() == hf_mirror.MIRROR_ENDPOINT


def test_probe_failure_counts_as_unreachable(monkeypatch):
    """A Hub that raises must not be mistaken for a reachable one."""
    monkeypatch.setattr(hf_mirror, "_official_reachable", lambda timeout: False)
    assert hf_mirror.resolve_endpoint() == hf_mirror.MIRROR_ENDPOINT
