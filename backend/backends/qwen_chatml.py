"""Restore the ChatML chat template Qwen3-TTS was trained with.

Both upstream runtimes -- the MLX port in ``mlx_audio`` and the PyTorch SDK
in ``qwen_tts`` -- build the Qwen3-TTS chat template as plain text
(``assistant\\n<text>\\nassistant\\n``) and then slice the tokenized template
with constants that assume the ChatML markers are present
(``<|im_start|>assistant\\n<text><|im_end|>\\n...``). With the markers
missing, every slice lands one token early and one token late: the reference
transcript loses its first and last character, and the text the user asked
for loses its first and last character as well.

A request for a Chinese greeting therefore reaches the model without its
first and last character, and the model answers the fragment it was given --
usually by continuing the reference recording, so the tail of the reference
ends up in front of every render.

The model config carries ``im_start_token_id``, ``im_end_token_id`` and
``assistant_token_id``, which confirms the markers belong to the trained
format. This module re-encodes the templates with them so the upstream
slices cover the whole text.
"""

import logging
import types

logger = logging.getLogger(__name__)

CHATML_START = "<|im_start|>"
CHATML_END = "<|im_end|>"

_ASSISTANT_PREFIX = "assistant\n"
_ASSISTANT_SUFFIX = "\nassistant\n"

_PROBE_TEXT = "试听样例"


def chatml_template(text: str) -> str | None:
    """Return the ChatML form of a Qwen3-TTS chat template.

    Args:
        text: A chat template as the upstream runtimes build it.

    Returns:
        The template wrapped in the ChatML markers, or None when the text is
        not a Qwen3-TTS assistant template.
    """
    if not text.startswith(_ASSISTANT_PREFIX):
        return None
    if text.endswith(_ASSISTANT_SUFFIX):
        body = text[len(_ASSISTANT_PREFIX) : -len(_ASSISTANT_SUFFIX)]
        return f"{CHATML_START}assistant\n{body}{CHATML_END}\n{CHATML_START}assistant\n"
    if text.endswith("\n"):
        body = text[len(_ASSISTANT_PREFIX) : -1]
        return f"{CHATML_START}assistant\n{body}{CHATML_END}\n"
    return None


def patch_tokenizer(tokenizer) -> bool:
    """Make a Qwen3-TTS tokenizer encode the chat templates with ChatML markers.

    The patch is reversible and idempotent, and it is skipped when the
    tokenizer does not know the markers or when the upstream slices still do
    not cover the whole text afterwards.

    Args:
        tokenizer: The tokenizer of a loaded Qwen3-TTS model.

    Returns:
        True when the tokenizer now renders the templates correctly.
    """
    if getattr(tokenizer, "_listenar_chatml_patched", False):
        return True

    original_encode = tokenizer.encode
    known = tokenizer.convert_tokens_to_ids(CHATML_START)
    if not isinstance(known, int) or known < 0:
        logger.warning("Qwen3-TTS tokenizer has no ChatML markers; clone prompts keep the upstream template")
        return False

    def encode(text, *args, **kwargs):
        template = chatml_template(text) if isinstance(text, str) else None
        if template is None:
            return original_encode(text, *args, **kwargs)
        return original_encode(template, *args, **kwargs)

    tokenizer.encode = encode
    tokenizer._listenar_chatml_patched = True

    if not slices_cover_whole_text(tokenizer):
        tokenizer.encode = original_encode
        del tokenizer._listenar_chatml_patched
        logger.warning("Qwen3-TTS chat template patch had no effect; clone prompts keep the upstream template")
        return False

    logger.info("Qwen3-TTS chat template patched with the ChatML markers")
    return True


def slices_cover_whole_text(tokenizer) -> bool:
    """Check that the upstream token slices keep the complete template body.

    Args:
        tokenizer: A tokenizer, patched or not.

    Returns:
        True when both the reference slice and the target slice cover the
        whole text.
    """
    try:
        body = tokenizer.encode(_PROBE_TEXT)
        reference = tokenizer.encode(f"assistant\n{_PROBE_TEXT}\n")[3:-2]
        target = tokenizer.encode(f"assistant\n{_PROBE_TEXT}\nassistant\n")[3:-5]
    except Exception:
        logger.exception("Qwen3-TTS chat template check failed")
        return False
    return reference == body and target == body


def patch_torch_model(model) -> bool:
    """Patch a PyTorch Qwen3-TTS model to build ChatML chat templates.

    Args:
        model: A loaded ``qwen_tts.Qwen3TTSModel``.

    Returns:
        True when the model now builds the templates correctly.
    """
    if getattr(model, "_listenar_chatml_patched", False):
        return True
    if not hasattr(model, "_build_assistant_text") or not hasattr(model, "_build_ref_text"):
        logger.warning("Qwen3-TTS model has no chat template builders; clone prompts keep the upstream template")
        return False

    def build_assistant_text(self, text: str) -> str:
        return f"{CHATML_START}assistant\n{text}{CHATML_END}\n{CHATML_START}assistant\n"

    def build_ref_text(self, text: str) -> str:
        return f"{CHATML_START}assistant\n{text}{CHATML_END}\n"

    model._build_assistant_text = types.MethodType(build_assistant_text, model)
    model._build_ref_text = types.MethodType(build_ref_text, model)
    model._listenar_chatml_patched = True
    logger.info("Qwen3-TTS chat template patched with the ChatML markers")
    return True
