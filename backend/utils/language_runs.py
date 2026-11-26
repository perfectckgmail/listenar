"""Split mixed-language text into runs of a single language.

Chinese paragraphs routinely embed English product names, code identifiers and
acronyms -- "工程代号 Voice box，产品名字还没想好".  A single grapheme-to-phoneme
pass cannot pronounce both: misaki's Chinese G2P leaves Latin text untouched
(the letters end up being read as letters) and the English G2P cannot read
Chinese at all.  Cutting the text into runs lets the caller apply the right
rules to each part instead of guessing one language for the whole chunk.
"""

import re

# Han ideographs plus the CJK punctuation block.  Fullwidth forms count as
# Chinese because they only appear in Chinese text in practice.
_CJK_PATTERN = r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]+"

# A Latin word, allowing the apostrophes, dots and dashes that occur inside
# real words ("don't", "e-mail", "Node.js").
_LATIN_PATTERN = r"[A-Za-z]+(?:[.'\-][A-Za-z]+)*"

_TOKEN_RE = re.compile(f"(?P<cjk>{_CJK_PATTERN})|(?P<latin>{_LATIN_PATTERN})")

# Languages this module can tell apart.  Everything else is treated as
# neutral and inherits from its neighbour.
ZH = "zh"
EN = "en"


def _tokenize(text: str) -> list[tuple[str, str]]:
    """Cut *text* into ``(kind, token)`` pairs.

    ``kind`` is ``"zh"``, ``"en"`` or ``"neutral"``.
    """
    tokens: list[tuple[str, str]] = []
    position = 0
    for match in _TOKEN_RE.finditer(text):
        if match.start() > position:
            tokens.append(("neutral", text[position : match.start()]))
        if match.group("cjk"):
            tokens.append(("zh", match.group("cjk")))
        else:
            tokens.append(("en", match.group("latin")))
        position = match.end()
    if position < len(text):
        tokens.append(("neutral", text[position:]))
    return tokens


def split_language_runs(text: str) -> list[tuple[str, str]]:
    """Split *text* into alternating Chinese and English runs.

    Args:
        text: The text to split.

    Returns:
        A list of ``(run_text, language)`` pairs, where language is
        ``"zh"`` or ``"en"``.  Punctuation and digits belong to the run they
        follow, so "工程代号 Voice box，" yields the Chinese run "工程代号 "
        followed by the English run "Voice box，".  Text without any Latin
        letters comes back as a single Chinese run.
    """
    if not text or not text.strip():
        return []

    tokens = _tokenize(text)

    # Neutral tokens (spaces, digits, punctuation) inherit the language of the
    # run before them.
    languages: list[str | None] = []
    current: str | None = None
    for kind, _token in tokens:
        if kind == "neutral":
            languages.append(current)
        else:
            current = kind
            languages.append(kind)

    # Text before the first real word has no predecessor to inherit from, so
    # it follows the first language that shows up.
    first = next((language for language in languages if language), None)
    if first is None:
        # No Chinese and no Latin -- digits or punctuation only.
        return [(text, EN)]

    runs: list[tuple[str, str]] = []
    for (_kind, token), language in zip(tokens, languages, strict=True):
        language = language or first
        if runs and runs[-1][1] == language:
            runs[-1] = (runs[-1][0] + token, language)
        else:
            runs.append((token, language))
    return runs


def is_mixed_language(text: str) -> bool:
    """Whether *text* contains both Chinese and English."""
    languages = {language for _run, language in split_language_runs(text)}
    return len(languages) > 1
