"""Tests for the document reading domain: sessions, timings and snippets."""

import itertools

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend import config
from backend.database.models import Base
from backend.services import documents, snippets

MARKDOWN = """# 设计说明

Listenar 是一种本地语音合成工具。它完全离线运行。

## 合成管线

- 第一步：切分文档
- 第二步：合成段落

The second paragraph is in English, so it is spoken with an English voice.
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


class TestSnippetNaming:
    def test_sanitize_keeps_chinese_and_drops_separators(self):
        assert snippets.sanitize_name("设计/说明: v2") == "设计-说明-v2"

    def test_sanitize_falls_back_for_empty_names(self):
        assert snippets.sanitize_name("///") == "untitled"

    def test_sanitize_neutralizes_windows_reserved_names(self):
        assert snippets.sanitize_name("CON") == "CON-"

    def test_timecode_format(self):
        assert snippets.format_timecode(0) == "00-00-00"
        assert snippets.format_timecode(3_661_000) == "01-01-01"

    def test_display_format_switches_to_hours(self):
        assert snippets.format_display(65_000) == "01:05"
        assert snippets.format_display(3_661_000) == "01:01:01"

    def test_file_name_carries_the_range(self):
        name = snippets.build_snippet_file_name("设计说明", 1_000, 4_000)
        assert name == "设计说明__00-00-01-00-00-04.md"


class TestFrontMatter:
    def test_round_trip(self):
        metadata = {"source": "/tmp/a.md", "start_ms": 1200, "rate": 1.25, "voice_profile": None}
        rendered = snippets.render_front_matter(metadata)
        parsed, body = snippets.parse_front_matter(f"{rendered}\n\n正文\n")
        assert parsed["source"] == "/tmp/a.md"
        assert parsed["start_ms"] == "1200"
        assert parsed["rate"] == "1.25"
        assert parsed["voice_profile"] == ""
        assert body.strip() == "正文"

    def test_file_without_front_matter(self):
        parsed, body = snippets.parse_front_matter("# 只是正文\n")
        assert parsed == {}
        assert body == "# 只是正文\n"


class TestSnippetFiles:
    def test_writes_into_a_folder_named_after_the_document(self, data_dir):
        path = snippets.write_snippet_file(
            source_path="/docs/spec.md",
            source_title="规格说明",
            text="这一段值得保留。",
            start_ms=1_000,
            end_ms=4_000,
            start_sentence=3,
            end_sentence=5,
            voice_profile="我的声音",
            rate=1.1,
        )
        assert path.parent.name == "规格说明"
        assert path.name == "规格说明__00-00-01-00-00-04.md"
        content = path.read_text(encoding="utf-8")
        assert content.startswith("---")
        assert "这一段值得保留。" in content
        assert 'source: "/docs/spec.md"' in content

    def test_same_range_twice_does_not_overwrite(self, data_dir):
        kwargs = {
            "source_path": "/docs/spec.md",
            "source_title": "规格说明",
            "text": "重复的内容。",
            "start_ms": 0,
            "end_ms": 1_000,
            "start_sentence": 0,
            "end_sentence": 1,
        }
        first = snippets.write_snippet_file(**kwargs)
        second = snippets.write_snippet_file(**kwargs)
        assert first != second
        assert first.exists()
        assert second.exists()


class TestSnippetStore:
    def test_create_list_and_delete(self, db):
        snippet = snippets.create_snippet(
            db,
            doc_id="doc-1",
            source_path="/docs/spec.md",
            source_title="规格说明",
            text="保留这一段。",
            start_ms=0,
            end_ms=2_000,
            start_sentence=1,
            end_sentence=2,
            voice_profile="我的声音",
            rate=1.0,
        )
        assert snippet.preview == "保留这一段。"

        rows = snippets.list_snippets(db)
        assert len(rows) == 1
        assert rows[0].doc_id == "doc-1"

        body = snippets.read_snippet_body(rows[0])
        assert "保留这一段。" in body
        assert "source: /docs/spec.md" not in body

        assert snippets.delete_snippet(db, snippet.id) is True
        assert snippets.list_snippets(db) == []
        assert snippets.delete_snippet(db, snippet.id) is False

    def test_filter_by_document(self, db):
        for doc_id in ("doc-1", "doc-2"):
            snippets.create_snippet(
                db,
                doc_id=doc_id,
                source_path="/docs/spec.md",
                source_title="规格说明",
                text=f"来自 {doc_id} 的内容。",
                start_ms=0,
                end_ms=1_000,
                start_sentence=0,
                end_sentence=0,
            )
        assert len(snippets.list_snippets(db, doc_id="doc-1")) == 1
        assert len(snippets.list_snippets(db)) == 2


class TestDocumentSession:
    def test_builds_sentences_chunks_and_outline(self):
        session = documents.build_session("/docs/spec.md", MARKDOWN, doc_id="doc-1")

        assert session.title == "spec"
        # The fixture carries Chinese and English, so the document is reported
        # as mixed instead of pretending it is one language.
        assert session.language == "mixed"
        assert len(session.outline) == 2
        assert session.outline[0].title == "设计说明"
        assert session.outline[1].level == 2
        assert len(session.sentences) > 5
        assert len(session.chunks) > 0

    def test_pure_chinese_document_reports_chinese(self):
        session = documents.build_session("/docs/zh.md", "这是一段纯中文内容。\n\n还有一段。\n", doc_id="doc-zh")
        assert session.language == "zh"

    def test_pure_english_document_reports_english(self):
        session = documents.build_session("/docs/en.md", "This is an English paragraph.\n\nAnd another one.\n", doc_id="doc-en")
        assert session.language == "en"

    def test_chunks_never_span_two_paragraphs(self):
        session = documents.build_session("/docs/spec.md", MARKDOWN, doc_id="doc-1")
        for chunk in session.chunks:
            paragraphs = {
                session.sentences[index].paragraph_index
                for index in range(chunk.first_sentence, chunk.last_sentence + 1)
            }
            assert len(paragraphs) == 1

    def test_every_sentence_belongs_to_a_chunk(self):
        session = documents.build_session("/docs/spec.md", MARKDOWN, doc_id="doc-1")
        for sentence in session.sentences:
            chunk = session.chunks[sentence.chunk_index]
            assert chunk.first_sentence <= sentence.index <= chunk.last_sentence

    def test_english_paragraph_is_detected(self):
        session = documents.build_session("/docs/spec.md", MARKDOWN, doc_id="doc-1")
        assert any(sentence.language == "en" for sentence in session.sentences)

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            documents.extract_document(str(tmp_path / "nope.md"))

    def test_a_file_the_reader_does_not_open_is_refused(self, tmp_path):
        """The endpoint is reachable from anywhere, so it must not read anything."""
        secret = tmp_path / "credentials.env"
        secret.write_text("TOKEN=hunter2\n", encoding="utf-8")

        with pytest.raises(ValueError, match="not a document the reader can open"):
            documents.extract_document(str(secret))

    def test_a_key_file_without_an_extension_is_refused(self, tmp_path):
        key = tmp_path / "id_rsa"
        key.write_text("-----BEGIN OPENSSH PRIVATE KEY-----\n", encoding="utf-8")

        with pytest.raises(ValueError, match="not a document the reader can open"):
            documents.extract_document(str(key))

    def test_a_document_extension_is_accepted(self, tmp_path):
        note = tmp_path / "note.md"
        note.write_text("# 标题\n\n正文。\n", encoding="utf-8")

        session = documents.extract_document(str(note))

        assert session.title == "note"


class TestDistributeTimings:
    def test_timings_are_monotonic_and_end_exactly_on_the_duration(self):
        session = documents.build_session("/docs/spec.md", MARKDOWN, doc_id="doc-1")
        chunk = session.chunks[0]
        sentences = session.sentences[chunk.first_sentence : chunk.last_sentence + 1]
        timings = documents.distribute_timings(chunk, sentences, 5_000)

        assert timings[0].start_ms == 0
        assert timings[-1].end_ms == 5_000
        for previous, following in itertools.pairwise(timings):
            assert previous.end_ms == following.start_ms

    def test_longer_sentences_receive_more_time(self):
        session = documents.build_session("/docs/spec.md", MARKDOWN, doc_id="doc-1")
        chunk = session.chunks[0]
        sentences = session.sentences[chunk.first_sentence : chunk.last_sentence + 1]
        if len(sentences) < 2:
            pytest.skip("the first chunk holds a single sentence")
        timings = documents.distribute_timings(chunk, sentences, 4_000)
        spans = [timing.end_ms - timing.start_ms for timing in timings]
        assert spans == sorted(spans, reverse=True) or len(set(spans)) == 1

    def test_empty_sentences_produce_no_timings(self):
        session = documents.build_session("/docs/spec.md", MARKDOWN, doc_id="doc-1")
        assert documents.distribute_timings(session.chunks[0], [], 1_000) == []
