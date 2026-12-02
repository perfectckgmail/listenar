"""Regression coverage for the voice cloning fixes.

Two defects made a cloned voice read out the reference recording before
every new render:

1. The Qwen3-TTS chat template is built as plain text, but the token slices
   that pick the text out of it assume the ChatML markers are present. Without
   the markers the slices land one token early and one token late, so the
   text that was asked for loses its first and its last character.
2. With the reference transcript in the prompt the model clones in context and
   says whatever part of the transcript the recording does not cover. The
   speaker embedding alone clones the voice without that.

The tests below pin both down.
"""

import hashlib
from pathlib import Path

import numpy as np
import pytest

from backend.backends.qwen_chatml import (
    CHATML_END,
    CHATML_START,
    chatml_template,
    patch_tokenizer,
    patch_torch_model,
    slices_cover_whole_text,
)

BODY = "你好，我是豆芽儿"

# The token ids the real Qwen3-TTS tokenizer hands out.
IM_START_ID = 151644
IM_END_ID = 151645
ASSISTANT_ID = 77091
NEWLINE_ID = 198


class FakeTokenizer:
    """A tokenizer that counts like the Qwen3-TTS one.

    The markers, the role and the newline each take one token and every other
    character takes one token, which is what makes the upstream slice
    constants land on the wrong characters.
    """

    def __init__(self, knows_markers: bool = True) -> None:
        self._knows_markers = knows_markers

    def convert_tokens_to_ids(self, token: str) -> int:
        if not self._knows_markers:
            return -1
        return {CHATML_START: IM_START_ID, CHATML_END: IM_END_ID}.get(token, -1)

    def encode(self, text: str) -> list[int]:
        ids: list[int] = []
        index = 0
        while index < len(text):
            if text.startswith(CHATML_START, index):
                ids.append(IM_START_ID)
                index += len(CHATML_START)
                continue
            if text.startswith(CHATML_END, index):
                ids.append(IM_END_ID)
                index += len(CHATML_END)
                continue
            if text.startswith("assistant", index):
                ids.append(ASSISTANT_ID)
                index += len("assistant")
                continue
            ids.append(NEWLINE_ID if text[index] == "\n" else ord(text[index]))
            index += 1
        return ids


def body_tokens(text: str) -> list[int]:
    return [ord(character) for character in text]


def test_the_upstream_slices_drop_the_first_and_the_last_character():
    tokenizer = FakeTokenizer()

    reference = tokenizer.encode(f"assistant\n{BODY}\n")[3:-2]
    target = tokenizer.encode(f"assistant\n{BODY}\nassistant\n")[3:-5]

    assert reference != body_tokens(BODY)
    assert target != body_tokens(BODY)
    # The reference slice loses one character at each end, the target slice
    # loses two at the front and one at the end.
    assert reference == body_tokens(BODY[1:-1])
    assert target == body_tokens(BODY[1:-2])


def test_the_patched_slices_cover_the_whole_text():
    tokenizer = FakeTokenizer()

    assert slices_cover_whole_text(tokenizer) is False
    assert patch_tokenizer(tokenizer) is True
    assert slices_cover_whole_text(tokenizer) is True


def test_the_patched_tokenizer_encodes_the_chatml_template():
    tokenizer = FakeTokenizer()
    patch_tokenizer(tokenizer)

    template = f"assistant\n{BODY}\n"
    expected = FakeTokenizer().encode(f"{CHATML_START}assistant\n{BODY}{CHATML_END}\n")

    assert tokenizer.encode(template) == expected


def test_text_that_is_not_a_template_is_left_alone():
    tokenizer = FakeTokenizer()
    patch_tokenizer(tokenizer)

    assert tokenizer.encode(BODY) == body_tokens(BODY)


def test_a_tokenizer_without_the_markers_is_left_alone():
    tokenizer = FakeTokenizer(knows_markers=False)

    assert patch_tokenizer(tokenizer) is False
    assert tokenizer.encode(f"assistant\n{BODY}\n") == FakeTokenizer().encode(f"assistant\n{BODY}\n")


def test_patching_twice_keeps_the_first_result():
    tokenizer = FakeTokenizer()
    patch_tokenizer(tokenizer)
    first = tokenizer.encode(f"assistant\n{BODY}\n")

    patch_tokenizer(tokenizer)

    assert tokenizer.encode(f"assistant\n{BODY}\n") == first


def test_chatml_template_wraps_both_upstream_templates():
    assert chatml_template(f"assistant\n{BODY}\n") == f"{CHATML_START}assistant\n{BODY}{CHATML_END}\n"
    assert (
        chatml_template(f"assistant\n{BODY}\nassistant\n")
        == f"{CHATML_START}assistant\n{BODY}{CHATML_END}\n{CHATML_START}assistant\n"
    )
    assert chatml_template(BODY) is None


def test_the_torch_model_builds_chatml_templates():
    class FakeModel:
        def _build_assistant_text(self, text: str) -> str:
            return f"assistant\n{text}\nassistant\n"

        def _build_ref_text(self, text: str) -> str:
            return f"assistant\n{text}\n"

    model = FakeModel()

    assert patch_torch_model(model) is True
    assert model._build_assistant_text(BODY) == (
        f"{CHATML_START}assistant\n{BODY}{CHATML_END}\n{CHATML_START}assistant\n"
    )
    assert model._build_ref_text(BODY) == f"{CHATML_START}assistant\n{BODY}{CHATML_END}\n"


def test_the_voice_prompt_cache_key_carries_the_prompt_format(tmp_path: Path):
    from backend.utils.cache import VOICE_PROMPT_CACHE_VERSION, get_cache_key

    audio = tmp_path / "reference.wav"
    audio.write_bytes(b"RIFF-not-a-real-wav")

    expected = hashlib.md5(
        VOICE_PROMPT_CACHE_VERSION.encode("utf-8") + b"RIFF-not-a-real-wav" + BODY.encode("utf-8")
    ).hexdigest()

    assert get_cache_key(str(audio), BODY) == expected


class FakeResult:
    def __init__(self) -> None:
        self.audio = np.zeros(240, dtype=np.float32)
        self.sample_rate = 24000


class FakeMLXModel:
    """Records how the backend calls the model."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def generate(self, text, ref_audio=None, lang_code=None):
        self.calls.append({"text": text, "ref_audio": ref_audio, "lang_code": lang_code})
        yield FakeResult()


@pytest.mark.asyncio
async def test_the_mlx_backend_does_not_hand_the_reference_text_to_the_model(tmp_path: Path):
    from backend.backends.mlx_backend import MLXTTSBackend

    reference = tmp_path / "reference.wav"
    reference.write_bytes(b"RIFF-not-a-real-wav")

    backend = MLXTTSBackend()
    model = FakeMLXModel()
    backend.model = model
    backend._current_model_size = backend.model_size

    await backend.generate(
        "你好，我是豆芽儿",
        {"ref_audio": str(reference), "ref_text": "推出13元我说了，我说了"},
        language="zh",
    )

    assert len(model.calls) == 1
    assert model.calls[0]["ref_audio"] == str(reference)
    assert "ref_text" not in model.calls[0]


@pytest.mark.asyncio
async def test_the_pytorch_backend_clones_the_speaker_alone(tmp_path: Path):
    from backend.backends.pytorch_backend import PyTorchTTSBackend

    reference = tmp_path / "reference.wav"
    reference.write_bytes(b"RIFF-not-a-real-wav")

    class FakeTorchModel:
        def __init__(self) -> None:
            self.calls: list[dict] = []

        def create_voice_clone_prompt(self, **kwargs):
            self.calls.append(kwargs)
            return {"speaker_embedding": None}

    backend = PyTorchTTSBackend()
    model = FakeTorchModel()
    backend.model = model
    backend._current_model_size = backend.model_size

    await backend.create_voice_prompt(str(reference), "推出13元我说了，我说了", use_cache=False)

    assert len(model.calls) == 1
    assert model.calls[0]["x_vector_only_mode"] is True
