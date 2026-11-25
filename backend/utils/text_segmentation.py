"""Language-aware sentence segmentation and speech normalization.

Documents reach the reader as Markdown (see ``services/documents.py``).  Before
anything can be spoken, the text has to be cut into sentences that map cleanly
onto audio boundaries, and every symbol that a TTS engine would read aloud
literally has to be rewritten into words.

Three concerns live here:

* **Language detection** -- per paragraph, so a Chinese document with English
  product names still routes to the Chinese pronunciation rules.
* **Sentence segmentation** -- with protection rules so that decimals,
  abbreviations, version numbers, URLs and email addresses are never cut in
  half.
* **Speech normalization** -- Markdown syntax removed, symbols replaced with
  the word a speaker would actually use, and a duration weight per sentence so
  the timeline can be laid out proportionally.

The weights are estimates, not measurements: they let a chunk's known real
duration be distributed across its sentences so the reader's highlight lands on
a sentence boundary instead of drifting through the middle of one.
"""

import re

CJK_PATTERN = re.compile(r"[㐀-䶿一-鿿豈-﫿]")
ENGLISH_WORD_PATTERN = re.compile(r"[A-Za-z]+")
ENGLISH_CONTRACTION_PATTERN = re.compile(r"\b[A-Za-z]+(?:'[A-Za-z]+)+\b")

# Chinese sentence terminators.  The full-width ellipsis "……" is two U+2026
# code points and must be consumed as a pair, never split in half.
ZH_SENTENCE_END = "。！？"
ZH_SOFT_END = "；"
ZH_ELLIPSIS = "…"

EN_SENTENCE_END = ".!?;"

BASE_CHAR_SECONDS_ZH = 0.19
BASE_CHAR_SECONDS_EN = 0.065

# Extra seconds implied by a trailing punctuation mark, keyed by the mark.
PAUSE_SECONDS = {
    "，": 0.15,
    "、": 0.12,
    "；": 0.2,
    "：": 0.2,
    "。": 0.32,
    "！": 0.3,
    "？": 0.32,
    "…": 0.28,
    ",": 0.12,
    ";": 0.16,
    ":": 0.16,
    ".": 0.2,
    "!": 0.26,
    "?": 0.28,
    "—": 0.2,
}

# Symbols that must not be read literally.  The mapping is per language
# because the same glyph means different words in Chinese and English.
SYMBOL_REPLACEMENTS = {
    "zh": {
        "&": "和",
        "+": "加",
        "=": "等于",
        "@": "艾特",
        "~": "到",
        "#": "号",
        "|": "竖线",
        "^": "的",
        "\\": "斜杠",
        "/": "斜杠",
        "×": "乘以",
        "÷": "除以",
        "±": "正负",
        "°": "度",
    },
    "en": {
        "&": " and ",
        "+": " plus ",
        "=": " equals ",
        "@": " at ",
        "~": " to ",
        "#": " number ",
        "|": " pipe ",
        "^": " caret ",
        "\\": " slash ",
        "/": " slash ",
        "×": " times ",
        "÷": " divided by ",
        "±": " plus or minus ",
        "°": " degrees ",
    },
}

PROTECTED_PATTERNS = (
    re.compile(r"https?://\S+"),
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    re.compile(r"\bv?\d+(?:\.\d+)+(?:[-+][\w.]+)?\b"),
    re.compile(r"\d+(?:\.\d+)+"),
    re.compile(r"\b(?:[A-Za-z]\.){2,}"),
    re.compile(r"\b(?:e\.g|i\.e|etc|vs|approx|cf|al|Fig|No|Vol|Ch|pp|Dr|Mr|Mrs|Ms|St)\.", re.IGNORECASE),
)

MARKDOWN_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
MARKDOWN_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
MARKDOWN_BOLD = re.compile(r"\*\*([^*]+)\*\*|__([^_]+)__")
MARKDOWN_ITALIC = re.compile(r"(?<![*\w])\*([^*\n]+)\*(?!\*)|(?<![_\w])_([^_\n]+)_(?!\w)")
MARKDOWN_STRIKE = re.compile(r"~~([^~]+)~~")
MARKDOWN_INLINE_CODE = re.compile(r"`([^`]+)`")
MARKDOWN_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+", re.MULTILINE)
MARKDOWN_QUOTE = re.compile(r"^\s{0,3}>\s?", re.MULTILINE)
MARKDOWN_LIST = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+", re.MULTILINE)
MARKDOWN_RULE = re.compile(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$", re.MULTILINE)
HTML_TAG = re.compile(r"<[^>]+>")
WHITESPACE = re.compile(r"[ \t　]+")
NEWLINES = re.compile(r"\n{3,}")
# Zero-width characters carry no meaning for a reader but do break word
# boundaries.  Written with explicit escapes: a literal "-" inside a character
# class would start a range and silently swallow every character between it
# and the next escape.
ZERO_WIDTH = re.compile("[‌‍‎‏﻿]")

# Percentages and currency amounts are spoken with the unit on a different
# side depending on the language: Chinese says 百分之三十, English says thirty
# percent.  A plain symbol replacement cannot express that, so these two are
# rewritten with a dedicated pattern.
PERCENT_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*%")
CURRENCY_PREFIX_PATTERN = re.compile(r"([$￥€£])\s*(\d+(?:\.\d+)?)")
CURRENCY_SUFFIX_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*([$￥€£])")
CURRENCY_NAMES = {"$": "美元", "￥": "人民币", "€": "欧元", "£": "英镑"}
CURRENCY_NAMES_EN = {"$": "dollars", "￥": "yuan", "€": "euros", "£": "pounds"}

ISO_DATE_PATTERN = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
MONTH_NAMES_EN = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


def detect_language(text: str) -> str:
    """Guess the dominant language of a block of text.

    Args:
        text: The text to inspect.

    Returns:
        ``"zh"`` when CJK characters dominate, ``"en"`` when English words
        dominate, ``"mixed"`` when neither side is clearly ahead.  The
        comparison treats one English word as roughly two CJK characters of
        information, so a Chinese paragraph quoting a few English product
        names still routes to the Chinese rules.
    """
    cjk = len(CJK_PATTERN.findall(text))
    words = len(ENGLISH_WORD_PATTERN.findall(text))
    if cjk == 0 and words == 0:
        return "mixed"
    if cjk >= words * 2:
        return "zh"
    if words >= cjk * 2:
        return "en"
    return "mixed"


def strip_markdown(text: str) -> str:
    """Reduce Markdown to the words a reader would actually say.

    Images are dropped entirely, links keep their label, and emphasis markers
    are removed while their content survives.

    Args:
        text: A Markdown fragment.

    Returns:
        The plain-text equivalent.
    """
    text = MARKDOWN_IMAGE.sub("", text)
    text = MARKDOWN_LINK.sub(r"\1", text)
    text = MARKDOWN_BOLD.sub(lambda m: m.group(1) or m.group(2) or "", text)
    text = MARKDOWN_ITALIC.sub(lambda m: m.group(1) or m.group(2) or "", text)
    text = MARKDOWN_STRIKE.sub(r"\1", text)
    text = MARKDOWN_INLINE_CODE.sub(r"\1", text)
    text = HTML_TAG.sub("", text)
    return text


def _normalize_dates(text: str, language: str) -> str:
    """Rewrite ISO dates into the order the language speaks them in."""
    if language == "zh":
        return ISO_DATE_PATTERN.sub(lambda m: f"{m.group(1)}年{int(m.group(2))}月{int(m.group(3))}日", text)
    return ISO_DATE_PATTERN.sub(
        lambda m: f"{MONTH_NAMES_EN[int(m.group(2)) - 1]} {int(m.group(3))}, {m.group(1)}",
        text,
    )


def _normalize_numbers_and_units(text: str, language: str) -> str:
    """Rewrite percentages, currency and dates so each unit lands where it is spoken."""
    text = _normalize_dates(text, language)
    if language == "zh":
        text = PERCENT_PATTERN.sub(r"百分之\1", text)
        text = CURRENCY_PREFIX_PATTERN.sub(lambda m: f"{m.group(2)}{CURRENCY_NAMES[m.group(1)]}", text)
        text = CURRENCY_SUFFIX_PATTERN.sub(lambda m: f"{m.group(1)}{CURRENCY_NAMES[m.group(2)]}", text)
    else:
        text = PERCENT_PATTERN.sub(r"\1 percent", text)
        text = CURRENCY_PREFIX_PATTERN.sub(lambda m: f"{m.group(2)} {CURRENCY_NAMES_EN[m.group(1)]}", text)
        text = CURRENCY_SUFFIX_PATTERN.sub(lambda m: f"{m.group(1)} {CURRENCY_NAMES_EN[m.group(2)]}", text)
    return text


def _normalize_symbols(text: str, language: str) -> str:
    """Replace symbols that must not be spoken literally."""
    table = SYMBOL_REPLACEMENTS.get("zh" if language == "zh" else "en")
    for symbol, replacement in table.items():
        text = text.replace(symbol, replacement)
    return text


def normalize_for_speech(text: str, language: str) -> str:
    """Rewrite a fragment into something a TTS engine reads naturally.

    Args:
        text: The raw fragment, possibly containing Markdown.
        language: ``"zh"``, ``"en"`` or ``"mixed"``; decides the symbol table.

    Returns:
        The cleaned text to hand to the engine.
    """
    text = ZERO_WIDTH.sub("", text)
    text = strip_markdown(text)
    text = MARKDOWN_HEADING.sub("", text)
    text = MARKDOWN_QUOTE.sub("", text)
    text = MARKDOWN_LIST.sub("", text)
    text = MARKDOWN_RULE.sub("", text)
    text = _normalize_numbers_and_units(text, language)
    text = _normalize_symbols(text, language)
    text = text.replace("（", "").replace("）", "")
    text = text.replace("(", "").replace(")", "")
    text = text.replace("【", "").replace("】", "")
    text = text.replace("「", "").replace("」", "")
    text = text.replace("《", "").replace("》", "")
    text = WHITESPACE.sub(" ", text)
    text = NEWLINES.sub("\n\n", text)
    return text.strip()


def _split_zh(text: str) -> list[str]:
    """Split Chinese text on sentence terminators, keeping the terminator."""
    sentences: list[str] = []
    buffer = ""
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        buffer += char
        if char == ZH_ELLIPSIS:
            while index + 1 < length and text[index + 1] == ZH_ELLIPSIS:
                index += 1
                buffer += text[index]
            sentences.append(buffer)
            buffer = ""
        elif char in ZH_SENTENCE_END or char in ZH_SOFT_END:
            while index + 1 < length and text[index + 1] in "”’」』）】":
                index += 1
                buffer += text[index]
            sentences.append(buffer)
            buffer = ""
        index += 1
    if buffer.strip():
        sentences.append(buffer)
    return sentences


def _split_en(text: str) -> list[str]:
    """Split English text on sentence terminators, protecting abbreviations."""
    protected: list[str] = []

    def stash(match: re.Match) -> str:
        protected.append(match.group(0))
        return f"\x00{len(protected) - 1}\x00"

    working = text
    for pattern in PROTECTED_PATTERNS:
        working = pattern.sub(stash, working)

    parts = re.split(r"(?<=[.!?;])\s+", working)
    sentences = [re.sub(r"\x00(\d+)\x00", lambda m: protected[int(m.group(1))], part) for part in parts]
    return [s for s in sentences if s.strip()]


def split_sentences(text: str, language: str | None = None) -> list[str]:
    """Split a paragraph into sentences.

    Args:
        text: The paragraph.
        language: Optional explicit language.  Detected from the text when
            omitted.

    Returns:
        The sentences, in order, each keeping its trailing punctuation.
    """
    if not text.strip():
        return []
    resolved = language or detect_language(text)
    if resolved == "zh":
        return _split_zh(text)
    if resolved == "en":
        return _split_en(text)
    # Mixed paragraphs: Chinese terminators are unambiguous, English ones need
    # the abbreviation guard.  Split on the Chinese set first, then run the
    # English splitter over anything that is left.
    sentences = _split_zh(text)
    if len(sentences) <= 1:
        return _split_en(text)
    expanded: list[str] = []
    for sentence in sentences:
        expanded.extend(_split_en(sentence) if _looks_english(sentence) else [sentence])
    return expanded


def _looks_english(text: str) -> bool:
    """Whether a fragment is predominantly English."""
    return detect_language(text) == "en"


def sentence_weight(text: str, language: str) -> float:
    """Estimate how many seconds a sentence takes to speak.

    The estimate combines a per-character cost with the pause implied by
    trailing punctuation.  It is only used to distribute a chunk's real
    duration across its sentences, so a rough value is enough -- but it must
    be monotonic in text length or the highlight would move backwards.

    Args:
        text: The sentence as it will be spoken.
        language: ``"zh"`` or ``"en"``.

    Returns:
        An estimated duration in seconds.
    """
    base = BASE_CHAR_SECONDS_ZH if language == "zh" else BASE_CHAR_SECONDS_EN
    spoken = strip_markdown(text)
    weight = len(spoken) * base
    for char in spoken:
        pause = PAUSE_SECONDS.get(char)
        if pause:
            weight += pause
    return max(weight, 0.05)


def is_pause_only(text: str) -> bool:
    """Whether a fragment carries no speakable content."""
    return not strip_markdown(text).strip(" \t\n\r.,;:!?、。，；：！？…-—_")
