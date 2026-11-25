"""Tests for language-aware sentence segmentation and speech normalization."""

import pytest

from backend.utils.text_segmentation import (
    detect_language,
    is_pause_only,
    normalize_for_speech,
    sentence_weight,
    split_sentences,
    strip_markdown,
)


class TestDetectLanguage:
    def test_chinese_dominates(self):
        assert detect_language("今天天气很好，我们去公园散步吧。") == "zh"

    def test_english_dominates(self):
        assert detect_language("The weather is nice today and we should go outside.") == "en"

    def test_chinese_with_english_product_name_stays_chinese(self):
        assert detect_language("我们使用 TypeScript 和 Python 来构建这个项目。") == "zh"

    def test_empty_text_is_mixed(self):
        assert detect_language("") == "mixed"

    def test_punctuation_only_is_mixed(self):
        assert detect_language("--- ... ***") == "mixed"


class TestSplitSentencesChinese:
    def test_splits_on_full_width_terminators(self):
        sentences = split_sentences("今天天气很好。我们去公园吧！怎么样？")
        assert sentences == ["今天天气很好。", "我们去公园吧！", "怎么样？"]

    def test_keeps_closing_quote_with_sentence(self):
        sentences = split_sentences("他说“今天真不错。”然后就走了。")
        assert sentences[0] == "他说“今天真不错。”"
        assert len(sentences) == 2

    def test_does_not_split_ellipsis_pair(self):
        sentences = split_sentences("他想了想……然后摇了摇头。")
        assert len(sentences) == 2
        assert sentences[0].endswith("……")

    def test_semicolon_is_a_soft_break(self):
        sentences = split_sentences("第一步准备；第二步执行；第三步检查。")
        assert len(sentences) == 3

    def test_trailing_fragment_without_terminator(self):
        sentences = split_sentences("第一句完整结束。还有半句")
        assert len(sentences) == 2
        assert sentences[1] == "还有半句"


class TestSplitSentencesEnglish:
    def test_splits_on_terminators(self):
        sentences = split_sentences("This is fine. That is better! Is it ready?")
        assert len(sentences) == 3

    def test_does_not_split_decimals(self):
        sentences = split_sentences("The weight is 3.2 kilograms. That is fine.")
        assert len(sentences) == 2
        assert "3.2" in sentences[0]

    def test_does_not_split_abbreviations(self):
        sentences = split_sentences("Use e.g. this format. It works well.")
        assert len(sentences) == 2
        assert "e.g." in sentences[0]

    def test_does_not_split_version_numbers(self):
        sentences = split_sentences("Upgrade to v1.2.3 now. Then restart.")
        assert len(sentences) == 2
        assert "v1.2.3" in sentences[0]

    def test_does_not_split_urls(self):
        sentences = split_sentences("See https://example.com/a.b for details. Read it.")
        assert len(sentences) == 2
        assert "https://example.com/a.b" in sentences[0]

    def test_does_not_split_email(self):
        sentences = split_sentences("Write to a.b@example.com today. They will reply.")
        assert len(sentences) == 2
        assert "a.b@example.com" in sentences[0]


class TestStripMarkdown:
    def test_removes_bold_and_italic_markers(self):
        assert strip_markdown("**bold** and _italic_") == "bold and italic"

    def test_keeps_link_label_drops_target(self):
        assert strip_markdown("See [the docs](https://example.com).") == "See the docs."

    def test_drops_images_entirely(self):
        assert strip_markdown("Before ![alt text](img.png) after") == "Before  after"

    def test_keeps_inline_code_content(self):
        assert strip_markdown("Run `npm install` first.") == "Run npm install first."

    def test_removes_strikethrough_markers(self):
        assert strip_markdown("~~old~~ new") == "old new"


class TestNormalizeForSpeech:
    def test_removes_list_markers(self):
        assert normalize_for_speech("- 第一项\n- 第二项", "zh") == "第一项\n第二项"

    def test_removes_heading_markers(self):
        assert normalize_for_speech("## 标题", "zh") == "标题"

    def test_rewrites_symbols_for_chinese(self):
        assert normalize_for_speech("A & B", "zh") == "A 和 B"

    def test_rewrites_symbols_for_english(self):
        assert normalize_for_speech("A & B", "en") == "A and B"

    def test_percent_unit_precedes_number_in_chinese(self):
        assert normalize_for_speech("30%", "zh") == "百分之30"

    def test_percent_unit_follows_number_in_english(self):
        assert normalize_for_speech("30%", "en") == "30 percent"

    def test_currency_is_read_after_the_amount(self):
        assert normalize_for_speech("$100", "zh") == "100美元"
        assert normalize_for_speech("$100", "en") == "100 dollars"

    def test_strips_parentheses_but_keeps_content(self):
        assert normalize_for_speech("说明（重要）", "zh") == "说明重要"

    def test_collapses_whitespace(self):
        assert normalize_for_speech("a    b\t\tc", "en") == "a b c"

    def test_english_letters_survive_normalization(self):
        """Regression: a zero-width strip written as a character range once
        swallowed every ASCII letter, digits and punctuation."""
        assert normalize_for_speech("Hello, world 123!", "en") == "Hello, world 123!"

    def test_chinese_characters_survive_normalization(self):
        assert normalize_for_speech("你好，世界！", "zh") == "你好，世界！"

    def test_strips_zero_width_characters(self):
        assert normalize_for_speech("你‌好", "zh") == "你好"


class TestSentenceWeight:
    def test_longer_text_weighs_more(self):
        short = sentence_weight("好的。", "zh")
        long = sentence_weight("这是一句明显更长的句子，需要更多的时间来朗读。", "zh")
        assert long > short

    def test_trailing_pause_adds_weight(self):
        plain = sentence_weight("一句话", "zh")
        paused = sentence_weight("一句话。", "zh")
        assert paused > plain

    def test_never_zero(self):
        assert sentence_weight("", "zh") > 0

    def test_is_pause_only(self):
        assert is_pause_only("---")
        assert is_pause_only("...")
        assert not is_pause_only("有内容")


@pytest.mark.parametrize(
    ("text", "expected_count"),
    [
        ("第一句。第二句。", 2),
        ("One. Two. Three.", 3),
        ("中文English混合。Another one.", 2),
    ],
)
def test_sentence_counts(text: str, expected_count: int):
    assert len(split_sentences(text)) == expected_count
