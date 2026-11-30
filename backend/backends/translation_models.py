"""The catalogue of models that can translate text on this machine.

Two families sit side by side:

* **Marian** -- one small checkpoint per language pair (about 300 MB).  It
  knows exactly one pair, it runs on the CPU, and it is the fastest option.
  Helsinki-NLP's coverage is uneven: English and Chinese are well served,
  while some targets only exist in one direction.
* **Qwen3** -- the local instruct LLM the app already ships for transcript
  cleanup.  It handles every pair the app knows about; the price is a bigger
  download and a slower run.  Its weights are shared with the cleanup
  feature, so one download serves both.

The catalogue is data, not logic: a new language pair is one line.
"""

from dataclasses import dataclass

# The languages the app knows about, with the names the translation prompt
# uses.  The prompt is written in English, so the model understands the
# target better when the target is named in English.
LANGUAGE_NAMES = {
    "ar": "Arabic",
    "da": "Danish",
    "de": "German",
    "el": "Greek",
    "en": "English",
    "es": "Spanish",
    "fi": "Finnish",
    "fr": "French",
    "he": "Hebrew",
    "hi": "Hindi",
    "it": "Italian",
    "ja": "Japanese",
    "ko": "Korean",
    "ms": "Malay",
    "nl": "Dutch",
    "no": "Norwegian",
    "pl": "Polish",
    "pt": "Portuguese",
    "ru": "Russian",
    "sv": "Swedish",
    "sw": "Swahili",
    "tr": "Turkish",
    "zh": "Chinese",
}


@dataclass(frozen=True)
class LanguagePair:
    """One language pair a Marian checkpoint can translate."""

    source: str
    target: str
    repo_id: str


MARIAN_PAIRS: tuple[LanguagePair, ...] = (
    LanguagePair("ar", "de", "Helsinki-NLP/opus-mt-ar-de"),
    LanguagePair("ar", "el", "Helsinki-NLP/opus-mt-ar-el"),
    LanguagePair("ar", "en", "Helsinki-NLP/opus-mt-ar-en"),
    LanguagePair("ar", "es", "Helsinki-NLP/opus-mt-ar-es"),
    LanguagePair("ar", "fr", "Helsinki-NLP/opus-mt-ar-fr"),
    LanguagePair("ar", "he", "Helsinki-NLP/opus-mt-ar-he"),
    LanguagePair("ar", "it", "Helsinki-NLP/opus-mt-ar-it"),
    LanguagePair("ar", "pl", "Helsinki-NLP/opus-mt-ar-pl"),
    LanguagePair("ar", "ru", "Helsinki-NLP/opus-mt-ar-ru"),
    LanguagePair("ar", "tr", "Helsinki-NLP/opus-mt-ar-tr"),
    LanguagePair("da", "de", "Helsinki-NLP/opus-mt-da-de"),
    LanguagePair("da", "en", "Helsinki-NLP/opus-mt-da-en"),
    LanguagePair("da", "es", "Helsinki-NLP/opus-mt-da-es"),
    LanguagePair("da", "fi", "Helsinki-NLP/opus-mt-da-fi"),
    LanguagePair("da", "fr", "Helsinki-NLP/opus-mt-da-fr"),
    LanguagePair("da", "no", "Helsinki-NLP/opus-mt-da-no"),
    LanguagePair("da", "ru", "Helsinki-NLP/opus-mt-da-ru"),
    LanguagePair("de", "ar", "Helsinki-NLP/opus-mt-de-ar"),
    LanguagePair("de", "da", "Helsinki-NLP/opus-mt-de-da"),
    LanguagePair("de", "el", "Helsinki-NLP/opus-mt-de-el"),
    LanguagePair("de", "en", "Helsinki-NLP/opus-mt-de-en"),
    LanguagePair("de", "es", "Helsinki-NLP/opus-mt-de-es"),
    LanguagePair("de", "fi", "Helsinki-NLP/opus-mt-de-fi"),
    LanguagePair("de", "fr", "Helsinki-NLP/opus-mt-de-fr"),
    LanguagePair("de", "he", "Helsinki-NLP/opus-mt-de-he"),
    LanguagePair("de", "it", "Helsinki-NLP/opus-mt-de-it"),
    LanguagePair("de", "ms", "Helsinki-NLP/opus-mt-de-ms"),
    LanguagePair("de", "nl", "Helsinki-NLP/opus-mt-de-nl"),
    LanguagePair("de", "no", "Helsinki-NLP/opus-mt-de-no"),
    LanguagePair("de", "pl", "Helsinki-NLP/opus-mt-de-pl"),
    LanguagePair("de", "zh", "Helsinki-NLP/opus-mt-de-ZH"),
    LanguagePair("el", "ar", "Helsinki-NLP/opus-mt-el-ar"),
    LanguagePair("el", "fi", "Helsinki-NLP/opus-mt-el-fi"),
    LanguagePair("el", "fr", "Helsinki-NLP/opus-mt-el-fr"),
    LanguagePair("el", "sv", "Helsinki-NLP/opus-mt-el-sv"),
    LanguagePair("en", "ar", "Helsinki-NLP/opus-mt-en-ar"),
    LanguagePair("en", "da", "Helsinki-NLP/opus-mt-en-da"),
    LanguagePair("en", "de", "Helsinki-NLP/opus-mt-en-de"),
    LanguagePair("en", "el", "Helsinki-NLP/opus-mt-en-el"),
    LanguagePair("en", "es", "Helsinki-NLP/opus-mt-en-es"),
    LanguagePair("en", "fi", "Helsinki-NLP/opus-mt-en-fi"),
    LanguagePair("en", "fr", "Helsinki-NLP/opus-mt-en-fr"),
    LanguagePair("en", "he", "Helsinki-NLP/opus-mt-en-he"),
    LanguagePair("en", "hi", "Helsinki-NLP/opus-mt-en-hi"),
    LanguagePair("en", "it", "Helsinki-NLP/opus-mt-en-it"),
    LanguagePair("en", "ko", "Helsinki-NLP/opus-mt-tc-big-en-ko"),
    LanguagePair("en", "nl", "Helsinki-NLP/opus-mt-en-nl"),
    LanguagePair("en", "pt", "Helsinki-NLP/opus-mt-tc-big-en-pt"),
    LanguagePair("en", "ru", "Helsinki-NLP/opus-mt-en-ru"),
    LanguagePair("en", "sv", "Helsinki-NLP/opus-mt-en-sv"),
    LanguagePair("en", "sw", "Helsinki-NLP/opus-mt-en-sw"),
    LanguagePair("en", "tr", "Helsinki-NLP/opus-mt-tc-big-en-tr"),
    LanguagePair("en", "zh", "Helsinki-NLP/opus-mt-en-zh"),
    LanguagePair("es", "ar", "Helsinki-NLP/opus-mt-es-ar"),
    LanguagePair("es", "da", "Helsinki-NLP/opus-mt-es-da"),
    LanguagePair("es", "de", "Helsinki-NLP/opus-mt-es-de"),
    LanguagePair("es", "el", "Helsinki-NLP/opus-mt-es-el"),
    LanguagePair("es", "en", "Helsinki-NLP/opus-mt-es-en"),
    LanguagePair("es", "fi", "Helsinki-NLP/opus-mt-es-fi"),
    LanguagePair("es", "fr", "Helsinki-NLP/opus-mt-es-fr"),
    LanguagePair("es", "he", "Helsinki-NLP/opus-mt-es-he"),
    LanguagePair("es", "it", "Helsinki-NLP/opus-mt-es-it"),
    LanguagePair("es", "nl", "Helsinki-NLP/opus-mt-es-nl"),
    LanguagePair("es", "no", "Helsinki-NLP/opus-mt-es-no"),
    LanguagePair("es", "pl", "Helsinki-NLP/opus-mt-es-pl"),
    LanguagePair("es", "ru", "Helsinki-NLP/opus-mt-es-ru"),
    LanguagePair("fi", "de", "Helsinki-NLP/opus-mt-fi-de"),
    LanguagePair("fi", "el", "Helsinki-NLP/opus-mt-fi-el"),
    LanguagePair("fi", "en", "Helsinki-NLP/opus-mt-fi-en"),
    LanguagePair("fi", "es", "Helsinki-NLP/opus-mt-fi-es"),
    LanguagePair("fi", "fr", "Helsinki-NLP/opus-mt-fi-fr"),
    LanguagePair("fi", "he", "Helsinki-NLP/opus-mt-fi-he"),
    LanguagePair("fi", "it", "Helsinki-NLP/opus-mt-fi-it"),
    LanguagePair("fi", "nl", "Helsinki-NLP/opus-mt-fi-nl"),
    LanguagePair("fi", "no", "Helsinki-NLP/opus-mt-fi-no"),
    LanguagePair("fi", "ru", "Helsinki-NLP/opus-mt-fi-ru"),
    LanguagePair("fi", "sv", "Helsinki-NLP/opus-mt-fi-sv"),
    LanguagePair("fi", "sw", "Helsinki-NLP/opus-mt-fi-sw"),
    LanguagePair("fi", "tr", "Helsinki-NLP/opus-mt-fi-tr"),
    LanguagePair("fi", "zh", "Helsinki-NLP/opus-mt-fi-ZH"),
    LanguagePair("fr", "ar", "Helsinki-NLP/opus-mt-fr-ar"),
    LanguagePair("fr", "de", "Helsinki-NLP/opus-mt-fr-de"),
    LanguagePair("fr", "el", "Helsinki-NLP/opus-mt-fr-el"),
    LanguagePair("fr", "en", "Helsinki-NLP/opus-mt-fr-en"),
    LanguagePair("fr", "es", "Helsinki-NLP/opus-mt-fr-es"),
    LanguagePair("fr", "he", "Helsinki-NLP/opus-mt-fr-he"),
    LanguagePair("fr", "ms", "Helsinki-NLP/opus-mt-fr-ms"),
    LanguagePair("fr", "no", "Helsinki-NLP/opus-mt-fr-no"),
    LanguagePair("fr", "pl", "Helsinki-NLP/opus-mt-fr-pl"),
    LanguagePair("fr", "ru", "Helsinki-NLP/opus-mt-fr-ru"),
    LanguagePair("fr", "sv", "Helsinki-NLP/opus-mt-fr-sv"),
    LanguagePair("he", "ar", "Helsinki-NLP/opus-mt-he-ar"),
    LanguagePair("he", "de", "Helsinki-NLP/opus-mt-he-de"),
    LanguagePair("he", "es", "Helsinki-NLP/opus-mt-he-es"),
    LanguagePair("he", "fi", "Helsinki-NLP/opus-mt-he-fi"),
    LanguagePair("he", "fr", "Helsinki-NLP/opus-mt-he-fr"),
    LanguagePair("he", "it", "Helsinki-NLP/opus-mt-he-it"),
    LanguagePair("he", "ru", "Helsinki-NLP/opus-mt-he-ru"),
    LanguagePair("he", "sv", "Helsinki-NLP/opus-mt-he-sv"),
    LanguagePair("hi", "en", "Helsinki-NLP/opus-mt-hi-en"),
    LanguagePair("it", "ar", "Helsinki-NLP/opus-mt-it-ar"),
    LanguagePair("it", "de", "Helsinki-NLP/opus-mt-it-de"),
    LanguagePair("it", "en", "Helsinki-NLP/opus-mt-it-en"),
    LanguagePair("it", "es", "Helsinki-NLP/opus-mt-it-es"),
    LanguagePair("it", "fr", "Helsinki-NLP/opus-mt-it-fr"),
    LanguagePair("it", "ms", "Helsinki-NLP/opus-mt-it-ms"),
    LanguagePair("it", "sv", "Helsinki-NLP/opus-mt-it-sv"),
    LanguagePair("ja", "ar", "Helsinki-NLP/opus-mt-ja-ar"),
    LanguagePair("ja", "da", "Helsinki-NLP/opus-mt-ja-da"),
    LanguagePair("ja", "de", "Helsinki-NLP/opus-mt-ja-de"),
    LanguagePair("ja", "en", "Helsinki-NLP/opus-mt-ja-en"),
    LanguagePair("ja", "es", "Helsinki-NLP/opus-mt-ja-es"),
    LanguagePair("ja", "fi", "Helsinki-NLP/opus-mt-ja-fi"),
    LanguagePair("ja", "fr", "Helsinki-NLP/opus-mt-ja-fr"),
    LanguagePair("ja", "he", "Helsinki-NLP/opus-mt-ja-he"),
    LanguagePair("ja", "it", "Helsinki-NLP/opus-mt-ja-it"),
    LanguagePair("ja", "ms", "Helsinki-NLP/opus-mt-ja-ms"),
    LanguagePair("ja", "nl", "Helsinki-NLP/opus-mt-ja-nl"),
    LanguagePair("ja", "pl", "Helsinki-NLP/opus-mt-ja-pl"),
    LanguagePair("ja", "pt", "Helsinki-NLP/opus-mt-ja-pt"),
    LanguagePair("ja", "ru", "Helsinki-NLP/opus-mt-ja-ru"),
    LanguagePair("ja", "sv", "Helsinki-NLP/opus-mt-ja-sv"),
    LanguagePair("ja", "tr", "Helsinki-NLP/opus-mt-ja-tr"),
    LanguagePair("ko", "de", "Helsinki-NLP/opus-mt-ko-de"),
    LanguagePair("ko", "en", "Helsinki-NLP/opus-mt-ko-en"),
    LanguagePair("ko", "es", "Helsinki-NLP/opus-mt-ko-es"),
    LanguagePair("ko", "fi", "Helsinki-NLP/opus-mt-ko-fi"),
    LanguagePair("ko", "fr", "Helsinki-NLP/opus-mt-ko-fr"),
    LanguagePair("ko", "ru", "Helsinki-NLP/opus-mt-ko-ru"),
    LanguagePair("ko", "sv", "Helsinki-NLP/opus-mt-ko-sv"),
    LanguagePair("ms", "de", "Helsinki-NLP/opus-mt-ms-de"),
    LanguagePair("ms", "fr", "Helsinki-NLP/opus-mt-ms-fr"),
    LanguagePair("ms", "it", "Helsinki-NLP/opus-mt-ms-it"),
    LanguagePair("nl", "en", "Helsinki-NLP/opus-mt-nl-en"),
    LanguagePair("nl", "es", "Helsinki-NLP/opus-mt-nl-es"),
    LanguagePair("nl", "fi", "Helsinki-NLP/opus-mt-nl-fi"),
    LanguagePair("nl", "fr", "Helsinki-NLP/opus-mt-nl-fr"),
    LanguagePair("nl", "no", "Helsinki-NLP/opus-mt-nl-no"),
    LanguagePair("nl", "sv", "Helsinki-NLP/opus-mt-nl-sv"),
    LanguagePair("no", "da", "Helsinki-NLP/opus-mt-no-da"),
    LanguagePair("no", "de", "Helsinki-NLP/opus-mt-no-de"),
    LanguagePair("no", "es", "Helsinki-NLP/opus-mt-no-es"),
    LanguagePair("no", "fi", "Helsinki-NLP/opus-mt-no-fi"),
    LanguagePair("no", "fr", "Helsinki-NLP/opus-mt-no-fr"),
    LanguagePair("no", "nl", "Helsinki-NLP/opus-mt-no-nl"),
    LanguagePair("no", "pl", "Helsinki-NLP/opus-mt-no-pl"),
    LanguagePair("no", "ru", "Helsinki-NLP/opus-mt-no-ru"),
    LanguagePair("no", "sv", "Helsinki-NLP/opus-mt-no-sv"),
    LanguagePair("pl", "ar", "Helsinki-NLP/opus-mt-pl-ar"),
    LanguagePair("pl", "de", "Helsinki-NLP/opus-mt-pl-de"),
    LanguagePair("pl", "en", "Helsinki-NLP/opus-mt-pl-en"),
    LanguagePair("pl", "es", "Helsinki-NLP/opus-mt-pl-es"),
    LanguagePair("pl", "fr", "Helsinki-NLP/opus-mt-pl-fr"),
    LanguagePair("pl", "no", "Helsinki-NLP/opus-mt-pl-no"),
    LanguagePair("pl", "sv", "Helsinki-NLP/opus-mt-pl-sv"),
    LanguagePair("ru", "ar", "Helsinki-NLP/opus-mt-ru-ar"),
    LanguagePair("ru", "da", "Helsinki-NLP/opus-mt-ru-da"),
    LanguagePair("ru", "en", "Helsinki-NLP/opus-mt-ru-en"),
    LanguagePair("ru", "es", "Helsinki-NLP/opus-mt-ru-es"),
    LanguagePair("ru", "fi", "Helsinki-NLP/opus-mt-ru-fi"),
    LanguagePair("ru", "fr", "Helsinki-NLP/opus-mt-ru-fr"),
    LanguagePair("ru", "he", "Helsinki-NLP/opus-mt-ru-he"),
    LanguagePair("ru", "no", "Helsinki-NLP/opus-mt-ru-no"),
    LanguagePair("ru", "sv", "Helsinki-NLP/opus-mt-ru-sv"),
    LanguagePair("sv", "el", "Helsinki-NLP/opus-mt-sv-el"),
    LanguagePair("sv", "en", "Helsinki-NLP/opus-mt-sv-en"),
    LanguagePair("sv", "es", "Helsinki-NLP/opus-mt-sv-es"),
    LanguagePair("sv", "fi", "Helsinki-NLP/opus-mt-sv-fi"),
    LanguagePair("sv", "fr", "Helsinki-NLP/opus-mt-sv-fr"),
    LanguagePair("sv", "he", "Helsinki-NLP/opus-mt-sv-he"),
    LanguagePair("sv", "nl", "Helsinki-NLP/opus-mt-sv-nl"),
    LanguagePair("sv", "no", "Helsinki-NLP/opus-mt-sv-no"),
    LanguagePair("sv", "ru", "Helsinki-NLP/opus-mt-sv-ru"),
    LanguagePair("sv", "zh", "Helsinki-NLP/opus-mt-sv-ZH"),
    LanguagePair("tr", "ar", "Helsinki-NLP/opus-mt-tr-ar"),
    LanguagePair("tr", "en", "Helsinki-NLP/opus-mt-tr-en"),
    LanguagePair("tr", "es", "Helsinki-NLP/opus-mt-tr-es"),
    LanguagePair("tr", "fr", "Helsinki-NLP/opus-mt-tr-fr"),
    LanguagePair("tr", "sv", "Helsinki-NLP/opus-mt-tr-sv"),
    LanguagePair("zh", "de", "Helsinki-NLP/opus-mt-zh-de"),
    LanguagePair("zh", "en", "Helsinki-NLP/opus-mt-zh-en"),
    LanguagePair("zh", "fi", "Helsinki-NLP/opus-mt-zh-fi"),
    LanguagePair("zh", "he", "Helsinki-NLP/opus-mt-zh-he"),
    LanguagePair("zh", "it", "Helsinki-NLP/opus-mt-zh-it"),
    LanguagePair("zh", "ja", "Helsinki-NLP/opus-mt-tc-big-zh-ja"),
    LanguagePair("zh", "ms", "Helsinki-NLP/opus-mt-zh-ms"),
    LanguagePair("zh", "nl", "Helsinki-NLP/opus-mt-zh-nl"),
    LanguagePair("zh", "sv", "Helsinki-NLP/opus-mt-zh-sv"),
)


def find_pair(source: str, target: str) -> LanguagePair | None:
    """The checkpoint that translates *source* into *target*, if there is one.

    Args:
        source: The source language code.
        target: The target language code.

    Returns:
        The matching pair, or None when Helsinki-NLP has no such model.
    """
    for pair in MARIAN_PAIRS:
        if pair.source == source and pair.target == target:
            return pair
    return None


def pair_targets(source: str) -> list[str]:
    """Every language the given source can be translated into."""
    return [pair.target for pair in MARIAN_PAIRS if pair.source == source]


def pair_sources(target: str) -> list[str]:
    """Every language the given target can be translated from."""
    return [pair.source for pair in MARIAN_PAIRS if pair.target == target]
