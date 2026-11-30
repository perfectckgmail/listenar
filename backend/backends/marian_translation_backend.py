"""Marian MT translation backend.

Marian checkpoints are small (about 300 MB) and know exactly one language
pair.  They run on the CPU, which makes them the fastest way to translate a
document on a laptop, and they need nothing beyond ``transformers`` and
``sentencepiece``.

One checkpoint is resident at a time: the reader translates a whole document
with one pair, so swapping models back and forth would only cost time.
"""

import asyncio
import logging

from ..utils.text_segmentation import split_sentences
from .base import empty_device_cache, get_torch_device, is_model_cached, model_load_progress

logger = logging.getLogger(__name__)

# Marian's context is 512 tokens, and its tokenizer cuts anything longer
# instead of failing.  A sentence that long is split here so the cut happens
# at a place a human would have chosen.
MAX_INPUT_CHARS = 400

# How many sentences go into one generate() call.  Bigger batches use more
# memory and gain nothing on the CPU.
BATCH_SIZE = 8


class MarianTranslationBackend:
    """Translates text with one Marian checkpoint at a time."""

    def __init__(self) -> None:
        self.model = None
        self.tokenizer = None
        self.repo_id: str | None = None
        self.device = self._get_device()

    def _get_device(self) -> str:
        # Marian is a small encoder-decoder.  MPS buys nothing here and its
        # numerics are shaky for translation, so it stays on the CPU or the
        # discrete GPU.
        return get_torch_device(allow_xpu=True, allow_directml=True)

    def is_loaded(self) -> bool:
        """Whether a checkpoint is resident."""
        return self.model is not None

    def _is_model_cached(self, repo_id: str) -> bool:
        """Whether the weights of *repo_id* are already on disk."""
        return is_model_cached(repo_id, weight_extensions=(".safetensors", ".bin"))

    async def load_model(self, model_name: str, repo_id: str) -> None:
        """Load a checkpoint, replacing the resident one if it differs.

        Args:
            model_name: The id the model is known by; the download progress
                is reported under it.
            repo_id: The HuggingFace repo of the checkpoint.
        """
        if self.model is not None and self.repo_id == repo_id:
            return
        if self.model is not None:
            self.unload_model()
        await asyncio.to_thread(self._load_model_sync, model_name, repo_id)

    def _load_model_sync(self, model_name: str, repo_id: str) -> None:
        """Load the tokenizer and the weights (blocking)."""
        from transformers import MarianMTModel, MarianTokenizer

        is_cached = self._is_model_cached(repo_id)
        with model_load_progress(model_name, is_cached):
            logger.info("Loading Marian model %s on %s...", repo_id, self.device)
            self.tokenizer = MarianTokenizer.from_pretrained(repo_id)
            self.model = MarianMTModel.from_pretrained(repo_id)
            self.model.to(self.device)
            self.model.eval()
        self.repo_id = repo_id
        logger.info("Marian model %s loaded", repo_id)

    def unload_model(self) -> None:
        """Free the resident checkpoint."""
        if self.model is None:
            return
        del self.model
        del self.tokenizer
        self.model = None
        self.tokenizer = None
        self.repo_id = None
        empty_device_cache(self.device)
        logger.info("Marian model unloaded")

    def _split(self, text: str) -> list[str]:
        """Cut a text into pieces a sentence-level model can carry.

        Marian is trained on one sentence at a time.  Handed several sentences
        at once it does not translate all of them -- the beginning of the text
        is the part that goes missing -- so the text is cut at sentence
        endings first and only a single oversized sentence is cut again at a
        word boundary.

        Args:
            text: The text to cut.

        Returns:
            The pieces, each one sentence or less.
        """
        pieces: list[str] = []
        for sentence in split_sentences(text) or [text]:
            if len(sentence) <= MAX_INPUT_CHARS:
                pieces.append(sentence)
                continue
            rest = sentence
            while len(rest) > MAX_INPUT_CHARS:
                cut = rest.rfind(" ", 0, MAX_INPUT_CHARS)
                if cut <= 0:
                    cut = MAX_INPUT_CHARS
                pieces.append(rest[:cut].strip())
                rest = rest[cut:].strip()
            if rest:
                pieces.append(rest)
        return [piece for piece in pieces if piece]

    def translate_sync(self, texts: list[str]) -> list[str]:
        """Translate a list of texts (blocking).

        Args:
            texts: The texts to translate.

        Returns:
            One translation per input, in the same order.
        """
        import torch

        if self.model is None or self.tokenizer is None:
            raise RuntimeError("The Marian model is not loaded.")

        results: list[str] = []
        for start in range(0, len(texts), BATCH_SIZE):
            batch = texts[start : start + BATCH_SIZE]
            pieces: list[str] = []
            owners: list[int] = []
            for position, text in enumerate(batch):
                for piece in self._split(text):
                    pieces.append(piece)
                    owners.append(position)

            encoded = self.tokenizer(pieces, return_tensors="pt", padding=True, truncation=True)
            encoded = {key: value.to(self.device) for key, value in encoded.items()}

            with torch.no_grad():
                generated = self.model.generate(**encoded, max_new_tokens=256, num_beams=4)

            decoded = self.tokenizer.batch_decode(generated, skip_special_tokens=True)

            merged = [""] * len(batch)
            for position, owner in enumerate(owners):
                cleaned = decoded[position].strip()
                merged[owner] = f"{merged[owner]} {cleaned}".strip() if merged[owner] else cleaned
            results.extend(merged)
        return results

    async def translate(self, texts: list[str]) -> list[str]:
        """Translate a list of texts.

        Args:
            texts: The texts to translate.

        Returns:
            One translation per input, in the same order.
        """
        return await asyncio.to_thread(self.translate_sync, texts)
