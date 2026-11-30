"""Tests for the translation domain: the model catalogue, the service and the routes."""

import asyncio

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend import config
from backend.backends import translation_models
from backend.backends.marian_translation_backend import MarianTranslationBackend
from backend.database.models import Base
from backend.routes import translation as translation_routes
from backend.services import documents, narration, profiles, snippets, translation
from backend.utils.text_segmentation import split_sentences

MARKDOWN = """# Design notes

The reader opens a document and speaks it aloud. Every sentence keeps its own
translation, so the highlight still follows the voice.
"""


@pytest.fixture
def data_dir(tmp_path):
    """Point the data directory at a temporary folder for one test."""
    previous = config.get_data_dir()
    config.set_data_dir(tmp_path)
    yield tmp_path
    config.set_data_dir(previous)


@pytest.fixture
def db(data_dir):
    """An in-memory database with the reader's tables."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(autouse=True)
def clear_translation_cache():
    """Start every test with an empty translation cache."""
    translation.clear_cache()
    yield
    translation.clear_cache()


class FakeLLM:
    """A local LLM that echoes the numbered lines back, translated."""

    def __init__(self, reply=None):
        self.model_size = "0.6B"
        self.calls: list[str] = []
        self.reply = reply

    async def generate(self, prompt, system=None, max_tokens=None, temperature=None, model_size=None, examples=None):
        self.calls.append(prompt)
        if self.reply is not None:
            return self.reply
        lines = []
        for line in prompt.splitlines():
            if not line.strip():
                continue
            number, _, text = line.partition(". ")
            lines.append(f"{number}. 【译】{text}")
        return "\n".join(lines)


class TestModelCatalogue:
    def test_english_and_chinese_exist_in_both_directions(self):
        assert translation_models.find_pair("en", "zh") is not None
        assert translation_models.find_pair("zh", "en") is not None

    def test_every_pair_names_a_real_repository(self):
        for pair in translation_models.MARIAN_PAIRS:
            assert pair.repo_id.startswith("Helsinki-NLP/opus-mt-")
            assert pair.source != pair.target

    def test_the_pair_list_has_no_duplicates(self):
        seen = [(pair.source, pair.target) for pair in translation_models.MARIAN_PAIRS]
        assert len(seen) == len(set(seen))

    def test_the_translation_list_carries_the_shared_llm(self):
        models = translation.list_translation_models()
        shared = [model for model in models if model.shared_with == "llm"]
        assert {model.model_name for model in shared} == {"qwen3-0.6b", "qwen3-1.7b", "qwen3-4b"}

    def test_a_pair_narrows_the_list_to_the_models_that_fit_it(self):
        names = {model.model_name for model in translation.list_translation_models("en", "zh")}
        assert "marian-en-zh" in names
        assert "marian-zh-en" not in names
        assert "qwen3-0.6b" in names

    def test_an_unknown_source_leaves_only_the_multilingual_models(self):
        names = {model.model_name for model in translation.list_translation_models("auto", "zh")}
        assert names == {"qwen3-0.6b", "qwen3-1.7b", "qwen3-4b"}

    def test_an_unknown_model_is_refused(self):
        with pytest.raises(translation.TranslationError):
            translation.resolve_model("marian-zz-zz")


class TestNumberedReply:
    def test_numbered_lines_are_read_in_order(self):
        reply = "1. 你好。\n2. 世界。"
        assert translation.parse_numbered_reply(reply, 2) == ["你好。", "世界。"]

    def test_a_preamble_is_ignored(self):
        reply = "Here you go:\n1. 你好。\n2. 世界。"
        assert translation.parse_numbered_reply(reply, 2) == ["你好。", "世界。"]

    def test_a_missing_line_cannot_be_lined_up(self):
        assert translation.parse_numbered_reply("1. 你好。", 2) is None

    def test_text_without_numbers_cannot_be_lined_up(self):
        assert translation.parse_numbered_reply("你好。\n世界。", 2) is None


class TestTranslationService:
    def test_the_llm_path_answers_one_line_per_sentence(self, monkeypatch):
        fake = FakeLLM()
        monkeypatch.setattr("backend.services.llm.get_llm_model", lambda: fake)
        monkeypatch.setattr("backend.backends.load_llm_model", lambda backend, size: asyncio.sleep(0))
        monkeypatch.setattr(translation, "ensure_downloaded", lambda spec: None)

        result = asyncio.run(
            translation.translate_sentences(
                ["One.", "Two."],
                model_name="qwen3-0.6b",
                source_language="en",
                target_language="zh",
            )
        )
        assert result == ["【译】One.", "【译】Two."]

    def test_a_model_that_forgets_the_numbering_falls_back_to_one_by_one(self, monkeypatch):
        fake = FakeLLM(reply="I could not do that.")
        monkeypatch.setattr("backend.services.llm.get_llm_model", lambda: fake)
        monkeypatch.setattr("backend.backends.load_llm_model", lambda backend, size: asyncio.sleep(0))
        monkeypatch.setattr(translation, "ensure_downloaded", lambda spec: None)

        result = asyncio.run(
            translation.translate_sentences(
                ["One."],
                model_name="qwen3-0.6b",
                source_language="en",
                target_language="zh",
            )
        )
        assert result == ["I could not do that."]

    def test_the_same_sentence_is_only_translated_once(self, monkeypatch):
        fake = FakeLLM()
        monkeypatch.setattr("backend.services.llm.get_llm_model", lambda: fake)
        monkeypatch.setattr("backend.backends.load_llm_model", lambda backend, size: asyncio.sleep(0))
        monkeypatch.setattr(translation, "ensure_downloaded", lambda spec: None)

        for _ in range(2):
            asyncio.run(
                translation.translate_sentences(
                    ["Repeat me."],
                    model_name="qwen3-0.6b",
                    source_language="en",
                    target_language="zh",
                )
            )
        assert len(fake.calls) == 1

    def test_a_model_that_is_not_on_disk_is_refused(self, monkeypatch):
        monkeypatch.setattr(
            "backend.backends.base.is_model_cached",
            lambda repo, **kwargs: False,
        )
        with pytest.raises(translation.TranslationError, match="not downloaded"):
            asyncio.run(
                translation.translate_sentences(
                    ["One."],
                    model_name="marian-en-zh",
                    source_language="en",
                    target_language="zh",
                )
            )

    def test_a_model_that_cannot_do_the_pair_is_refused(self, monkeypatch):
        monkeypatch.setattr(translation, "ensure_downloaded", lambda spec: None)
        with pytest.raises(translation.TranslationError, match="cannot translate"):
            asyncio.run(
                translation.translate_sentences(
                    ["One."],
                    model_name="marian-en-zh",
                    source_language="zh",
                    target_language="zh",
                )
            )


class TestSentenceAtATime:
    """Marian checkpoints are trained on one sentence.

    Handed a whole paragraph they lose the beginning of it, so the text is cut
    into sentences before it reaches a model.
    """

    def test_a_paragraph_is_cut_into_sentences_before_it_is_translated(self, monkeypatch):
        seen: list[list[str]] = []

        async def fake(sentences, **kwargs):
            seen.append(list(sentences))
            return [f"【译】{sentence}" for sentence in sentences]

        monkeypatch.setattr(translation, "translate_sentences", fake)

        result = asyncio.run(
            translation.translate_text(
                "The reader opens a document. Every sentence keeps its own translation. "
                "The whole thing runs on your own machine.",
                model_name="marian-en-zh",
                source_language="en",
                target_language="zh",
            )
        )

        assert len(seen[0]) == 3
        assert result == (
            "【译】The reader opens a document. "
            "【译】Every sentence keeps its own translation. "
            "【译】The whole thing runs on your own machine."
        )

    def test_the_first_sentence_survives_a_model_that_loses_it(self, monkeypatch):
        """The cut is what keeps a checkpoint from losing the first sentence."""

        async def fake_marian(lines, **kwargs):
            # What a Marian checkpoint does with a paragraph: the first
            # sentence of it does not come back.
            results = []
            for line in lines:
                parts = split_sentences(line)
                if len(parts) > 1:
                    results.extend(f"【译】{part}" for part in parts[1:])
                else:
                    results.append(f"【译】{line}")
            return results

        monkeypatch.setattr(translation, "_translate_with_marian", fake_marian)
        monkeypatch.setattr(translation, "ensure_downloaded", lambda spec: None)

        result = asyncio.run(
            translation.translate_text(
                "The reader opens a document and reads it aloud. "
                "Every sentence keeps its own translation.",
                model_name="marian-en-zh",
                source_language="en",
                target_language="zh",
            )
        )

        assert "The reader opens a document and reads it aloud." in result
        assert "Every sentence keeps its own translation." in result

    def test_the_backend_cuts_at_the_sentence_endings(self):
        backend = MarianTranslationBackend()
        pieces = backend._split("One sentence here. Another one follows. And a third one.")
        assert len(pieces) == 3
        assert pieces[0] == "One sentence here."

    def test_a_sentence_that_is_too_long_is_cut_at_a_word(self):
        backend = MarianTranslationBackend()
        long_text = "word " * 200
        pieces = backend._split(long_text)
        assert len(pieces) > 1
        assert all(len(piece) <= 400 for piece in pieces)
        assert "".join(pieces).replace(" ", "") == long_text.replace(" ", "")


class TestSessionTranslation:
    def test_the_translation_reaches_every_sentence_and_chunk(self):
        session = documents.build_session("/tmp/notes.md", MARKDOWN, doc_id="doc-1")
        translations = [f"译{i}" for i in range(len(session.sentences))]

        documents.apply_translation(
            session,
            translations,
            source_language="en",
            target_language="zh",
            model_name="marian-en-zh",
            model_display_name="Marian en→zh",
        )

        assert session.translation is not None
        assert session.translation.target_language == "zh"
        assert [sentence.translation for sentence in session.sentences] == translations
        assert session.chunks[0].translation
        assert session.chunks[0].speech_text == session.chunks[0].translation

    def test_clearing_puts_the_original_back(self):
        session = documents.build_session("/tmp/notes.md", MARKDOWN, doc_id="doc-1")
        documents.apply_translation(
            session,
            ["译"] * len(session.sentences),
            source_language="en",
            target_language="zh",
            model_name="marian-en-zh",
        )
        documents.clear_translation(session)

        assert session.translation is None
        assert all(sentence.translation is None for sentence in session.sentences)
        assert all(chunk.translation is None for chunk in session.chunks)

    def test_a_translated_document_is_read_in_its_target_language(self):
        session = documents.build_session("/tmp/notes.md", MARKDOWN, doc_id="doc-1")
        documents.apply_translation(
            session,
            ["译"] * len(session.sentences),
            source_language="en",
            target_language="zh",
            model_name="marian-en-zh",
        )
        chunk = session.chunks[0]
        assert narration.resolve_speech_language("en", chunk, session, "kokoro") == "zh"

    def test_an_untranslated_document_keeps_its_own_language(self):
        session = documents.build_session("/tmp/notes.md", MARKDOWN, doc_id="doc-1")
        chunk = session.chunks[0]
        assert narration.resolve_speech_language(None, chunk, session, "kokoro") in ("en", "mixed")


class TestBilingualSnippet:
    def test_the_translation_comes_first_and_the_original_below(self):
        body = snippets.build_bilingual_body("这是译文。", "This is the original.")
        assert body.startswith("> 这是译文。")
        assert "This is the original." in body
        assert body.index("这是译文。") < body.index("This is the original.")

    def test_the_front_matter_records_the_translation(self, data_dir):
        path = snippets.write_snippet_file(
            source_path="/tmp/notes.md",
            source_title="notes",
            text="This is the original.",
            start_ms=0,
            end_ms=1000,
            start_sentence=0,
            end_sentence=1,
            translation="这是译文。",
            translation_language="zh",
            translation_model="marian-en-zh",
            source_language="en",
        )
        content = path.read_text(encoding="utf-8")
        metadata, body = snippets.parse_front_matter(content)
        assert metadata["translation_language"] == "zh"
        assert metadata["translation_model"] == "marian-en-zh"
        assert metadata["source_language"] == "en"
        assert "> 这是译文。" in body
        assert body.index("> 这是译文。") < body.index("This is the original.")


class TestProfileLanguages:
    def test_a_chinese_kokoro_preset_only_speaks_chinese(self):
        class Profile:
            voice_type = "preset"
            preset_engine = "kokoro"
            preset_voice_id = "zf_xiaoxiao"
            default_engine = None

        assert profiles.speak_languages_for_profile(Profile()) == ["zh"]

    def test_a_cloned_profile_speaks_every_language_of_its_engine(self):
        class Profile:
            voice_type = "cloned"
            preset_engine = None
            preset_voice_id = None
            default_engine = "kokoro"

        assert "en" in profiles.speak_languages_for_profile(Profile())
        assert "zh" in profiles.speak_languages_for_profile(Profile())

    def test_an_english_only_engine_cannot_read_chinese(self):
        class Profile:
            voice_type = "cloned"
            preset_engine = None
            preset_voice_id = None
            default_engine = "luxtts"

        assert profiles.speak_languages_for_profile(Profile()) == ["en"]


class TestRoutes:
    def _app(self, db):
        app = FastAPI()
        app.include_router(translation_routes.router)
        app.dependency_overrides[translation_routes.get_db] = lambda: db
        return app

    async def test_the_model_list_carries_the_pairs(self, db):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self._app(db)),
            base_url="http://test",
        ) as client:
            response = await client.get("/translation/models")
        payload = response.json()
        assert any(model["model_name"] == "marian-en-zh" for model in payload["models"])
        assert any(pair["source_language"] == "en" for pair in payload["pairs"])

    async def test_the_model_list_can_be_narrowed_to_one_pair(self, db):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self._app(db)),
            base_url="http://test",
        ) as client:
            response = await client.get("/translation/models?source_language=en&target_language=zh")
        names = {model["model_name"] for model in response.json()["models"]}
        assert "marian-en-zh" in names
        assert "marian-zh-en" not in names

    async def test_text_is_translated(self, db, monkeypatch):
        monkeypatch.setattr(translation, "ensure_downloaded", lambda spec: None)

        async def fake_translate(text, **kwargs):
            return f"【译】{text}"

        monkeypatch.setattr(translation, "translate_text", fake_translate)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self._app(db)),
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/translation/text",
                json={
                    "text": "Hello.",
                    "model_name": "marian-en-zh",
                    "source_language": "en",
                    "target_language": "zh",
                },
            )
        assert response.status_code == 200
        assert response.json()["translation"] == "【译】Hello."

    async def test_a_document_translation_reaches_the_session(self, db, monkeypatch):
        monkeypatch.setattr(translation, "ensure_downloaded", lambda spec: None)

        async def fake_sentences(sentences, **kwargs):
            return [f"【译】{sentence}" for sentence in sentences]

        monkeypatch.setattr(translation, "translate_sentences", fake_sentences)
        session = documents.build_session("/tmp/notes.md", MARKDOWN, doc_id="doc-1")
        documents._cache_session(session)

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self._app(db)),
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/translation/document",
                json={
                    "doc_id": "doc-1",
                    "model_name": "marian-en-zh",
                    "source_language": "en",
                    "target_language": "zh",
                },
            )
        assert response.status_code == 200
        payload = response.json()
        assert payload["translation"]["target_language"] == "zh"
        assert all(sentence["translation"] for sentence in payload["sentences"])

    async def test_a_document_that_is_not_open_is_refused(self, db):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self._app(db)),
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/translation/document",
                json={
                    "doc_id": "missing",
                    "model_name": "marian-en-zh",
                    "source_language": "en",
                    "target_language": "zh",
                },
            )
        assert response.status_code == 404


