"""Tests for the mixed-language splitting in ``backend.utils.language_runs``."""

from backend.utils.language_runs import is_mixed_language, split_language_runs


def test_pure_chinese_stays_one_run():
    runs = split_language_runs("金老板，这是我做的，产品名字还没想好。")
    assert runs == [("金老板，这是我做的，产品名字还没想好。", "zh")]


def test_pure_english_stays_one_run():
    runs = split_language_runs("The project code name is Voice box.")
    assert runs == [("The project code name is Voice box.", "en")]


def test_chinese_sentence_with_english_name_is_split():
    runs = split_language_runs("金老板，这是我做的，工程代号 Voice box，产品名字还没想好。")
    assert runs == [
        ("金老板，这是我做的，工程代号 ", "zh"),
        ("Voice box", "en"),
        ("，产品名字还没想好。", "zh"),
    ]


def test_digits_stay_with_the_neighbouring_language():
    runs = split_language_runs("我们在 2024 年发布 Listenar 2.0 版本。")
    assert [language for _text, language in runs] == ["zh", "en", "zh"]
    assert "2024" in runs[0][0]


def test_punctuation_belongs_to_the_run_it_follows():
    runs = split_language_runs("中文 English")
    assert runs == [("中文 ", "zh"), ("English", "en")]


def test_leading_punctuation_follows_the_first_language():
    # Full-width brackets belong to Chinese typography, so they stay with the
    # Chinese runs on either side of the English one.
    runs = split_language_runs("（English）后面")
    assert runs == [("（", "zh"), ("English", "en"), ("）后面", "zh")]


def test_words_with_inner_punctuation_stay_together():
    runs = split_language_runs("支持 Node.js 和 e-mail")
    assert ("Node.js ", "en") in runs
    assert ("e-mail", "en") in runs


def test_empty_text_has_no_runs():
    assert split_language_runs("") == []
    assert split_language_runs("   ") == []


def test_digits_only_text_is_a_single_english_run():
    assert split_language_runs("12345") == [("12345", "en")]


def test_is_mixed_language():
    assert is_mixed_language("工程代号 Voice box") is True
    assert is_mixed_language("工程代号") is False
    assert is_mixed_language("Voice box") is False
