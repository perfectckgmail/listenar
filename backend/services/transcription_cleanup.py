"""
Clean-up helpers for raw speech-to-text transcripts.

Whisper keeps decoding after the recorded speech has ended and starts to
hallucinate.  On a short Chinese clip that typically shows up as one of:

* a control token leaking into the text (``<|zh|>``, ``<|en|>``, ``【``, ``】``),
* the same phrase repeated over and over,
* the model flipping to another language and emitting foreign words.

The helpers here turn that raw output into something a person can paste into a
document.  They are deliberately free of ML and Torch imports so they can be
unit tested without loading a model.
"""

import re

# Whisper control tokens: <|zh|>, <|en|>, <|notimestamps|>, ...
_CONTROL_TOKEN_RE = re.compile(r"<\|[^|]*\|>")

# Whisper keeps two vocabulary slots to delimit control tokens.  They never
# occur in spoken text, so they can be dropped unconditionally.
CONTROL_TOKEN_DELIMITERS = "【】"

# Whisper marks time with dedicated tokens; each one advances the timeline by
# 20 milliseconds.
TIMESTAMP_STEP_SECONDS = 0.02


def filter_tokens_by_time(
    token_ids,
    timestamp_begin: int,
    cutoff_seconds: float,
) -> list[int]:
    """
    Keep only the tokens that belong to the part of the audio before a cutoff.

    Whisper marks the passing of time with dedicated tokens.  When the model
    starts hallucinating, the timestamps keep marching forward into the zero
    padding the audio was padded with, so the first timestamp past the end of
    the actual speech is exactly where the transcript stops being real.

    Args:
        token_ids: Token ids in the order the model produced them
        timestamp_begin: Id of the ``<|0.00|>`` timestamp token
        cutoff_seconds: End of the real speech, in seconds

    Returns:
        The token ids that fall before the cutoff
    """
    kept = []
    for token_id in token_ids:
        token_id = int(token_id)
        if token_id >= timestamp_begin:
            if (token_id - timestamp_begin) * TIMESTAMP_STEP_SECONDS >= cutoff_seconds:
                break
            continue
        kept.append(token_id)
    return kept


def strip_control_tokens(text: str) -> str:
    """
    Remove Whisper control tokens such as ``<|zh|>`` from a transcript.

    Args:
        text: Raw transcript text

    Returns:
        Text without control tokens
    """
    text = _CONTROL_TOKEN_RE.sub("", text)
    # The delimiters Whisper wraps control tokens in are ordinary vocabulary
    # entries, so a decoder that keeps them leaves the brackets behind.
    for delimiter in CONTROL_TOKEN_DELIMITERS:
        text = text.replace(delimiter, "")
    return text


def collapse_repetitions(
    text: str,
    min_unit: int = 2,
    min_reps: int = 3,
    max_unit: int = 40,
) -> str:
    """
    Collapse degenerate repetition loops into a single copy.

    Whisper often gets stuck repeating a short phrase (``打开打开打开打开``).
    Only contiguous runs of the *same* unit are collapsed, and a run has to be
    at least ``min_unit * min_reps`` characters long, so ordinary words that
    happen to repeat (``好的`` spoken twice) survive.

    Args:
        text: Transcript text
        min_unit: Shortest repeating unit to consider, in characters
        min_reps: How many consecutive copies count as a loop
        max_unit: Longest repeating unit to consider, in characters

    Returns:
        Text with repetition loops collapsed
    """
    if not text:
        return text

    changed = True
    while changed:
        changed = False
        # Longest unit first: a 12-character phrase repeated five times also
        # matches its 2-character prefix, and collapsing the longer unit
        # removes more of the noise in one pass.
        for unit_len in range(min(max_unit, len(text) // min_reps), min_unit - 1, -1):
            index = 0
            length = len(text)
            while index + unit_len * min_reps <= length:
                unit = text[index : index + unit_len]
                if not unit.strip():
                    index += 1
                    continue
                copies = 1
                while text[index + copies * unit_len : index + (copies + 1) * unit_len] == unit:
                    copies += 1
                if copies >= min_reps:
                    text = text[: index + unit_len] + text[index + copies * unit_len :]
                    changed = True
                    length = len(text)
                    continue
                index += 1

    return text


def clean_transcript(text: str) -> str:
    """
    Apply every clean-up step to a raw transcript.

    Args:
        text: Raw transcript text

    Returns:
        Cleaned transcript text
    """
    if not text:
        return text

    cleaned = strip_control_tokens(text)
    cleaned = collapse_repetitions(cleaned)
    # Collapsing can expose a second loop that was previously hidden inside a
    # longer unit, so run it once more.
    cleaned = collapse_repetitions(cleaned)
    return cleaned.strip()


def control_token_ids(tokenizer) -> set[int]:
    """
    Collect the token ids that never belong to spoken text.

    That is every Whisper control token (language, task), the timestamp
    markers, and the two vocabulary slots used to delimit control tokens.

    Args:
        tokenizer: A Hugging Face Whisper tokenizer

    Returns:
        Set of token ids to drop before decoding
    """
    ids = set(getattr(tokenizer, "all_special_ids", None) or [])

    # Timestamp markers (<|0.00|> …) sit above the control tokens and are not
    # part of all_special_ids.
    try:
        timestamp_begin = tokenizer.convert_tokens_to_ids("<|0.00|>")
        vocab_size = tokenizer.vocab_size
        if isinstance(timestamp_begin, int) and timestamp_begin > 0:
            ids.update(range(timestamp_begin, vocab_size))
    except Exception:
        pass

    for delimiter in CONTROL_TOKEN_DELIMITERS:
        try:
            ids.update(tokenizer.encode(delimiter, add_special_tokens=False))
        except Exception:
            continue
    return ids


def decode_tokens(tokenizer, token_ids, skip_ids: set[int]) -> str:
    """
    Decode token ids, dropping control tokens and their delimiters.

    Args:
        tokenizer: A Hugging Face Whisper tokenizer
        token_ids: Token ids to decode
        skip_ids: Token ids that must not reach the output

    Returns:
        Decoded text
    """
    kept = [int(token_id) for token_id in token_ids if int(token_id) not in skip_ids]
    if not kept:
        return ""
    return tokenizer.decode(kept, skip_special_tokens=False)
