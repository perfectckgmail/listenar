"""Document extraction and the sentence/chunk queue that drives reading.

A document is converted to Markdown, split into blocks, then into sentences.
Sentences are grouped into chunks -- the unit the engine actually synthesizes.
Keeping the grouping at paragraph level means prosody never runs across two
unrelated paragraphs, while the sentence level is what the highlight follows.

Timings are not known until a chunk has been spoken.  Once its real duration
is known, the chunk's duration is distributed across its sentences in
proportion to their estimated weight, so the highlight lands on a sentence
boundary instead of drifting through the middle of one.
"""

import hashlib
import logging
import threading
from pathlib import Path

from ..models import (
    DocumentChunk,
    DocumentOutlineEntry,
    DocumentSentence,
    DocumentSentenceTiming,
    DocumentSession,
    DocumentTranslation,
)
from ..utils.language_runs import split_language_runs
from ..utils.markdown_blocks import Block, parse_markdown_blocks
from ..utils.text_segmentation import (
    detect_language,
    is_pause_only,
    normalize_for_speech,
    sentence_weight,
    split_sentences,
    strip_markdown,
)

logger = logging.getLogger(__name__)

MAX_CHUNK_CHARS = 600
MIN_CHUNK_CHARS = 60

# The file types the reader advertises in its picker and accepts on drop.
# Kept in step with DOCUMENT_EXTENSIONS in app/src/lib/constants/documents.ts.
READABLE_EXTENSIONS = frozenset(
    {
        "md",
        "markdown",
        "txt",
        "text",
        "pdf",
        "docx",
        "doc",
        "pptx",
        "epub",
        "html",
        "htm",
        "rtf",
    }
)

# Sessions are cached so the speak endpoint does not re-parse the file for
# every chunk.  The cache is bounded; a document reader rarely keeps more
# than a handful open at a time.
MAX_CACHED_SESSIONS = 8

# One converter per process, and one conversion at a time. Building it loads
# the file-type detector's model, which costs over a second in a frozen build.
_CONVERTER = None
_CONVERTER_LOCK = threading.Lock()


def _converter():
    """The process-wide document converter, built on first use."""
    global _CONVERTER
    if _CONVERTER is None:
        # lazy: markitdown pulls in a converter stack that is slow to import.
        from markitdown import MarkItDown

        _CONVERTER = MarkItDown(enable_plugins=False)
    return _CONVERTER
_sessions: dict[str, DocumentSession] = {}
_session_order: list[str] = []


def document_identity(path: Path) -> str:
    """Build the stable identity of a document.

    The identity combines the path, the file size and the modification time.
    A document that was edited gets a new identity, so a stale reading
    position is never applied to changed content.

    Args:
        path: The absolute path of the document.

    Returns:
        A 16-character hex identifier.
    """
    stat = path.stat()
    digest = hashlib.sha1(f"{path}|{stat.st_size}|{int(stat.st_mtime)}".encode())
    return digest.hexdigest()[:16]


def _chunk_language(languages: list[str]) -> str:
    """Pick the language of a chunk from the languages of its sentences."""
    counts: dict[str, int] = {}
    for language in languages:
        if language == "mixed":
            continue
        counts[language] = counts.get(language, 0) + 1
    if not counts:
        return "mixed"
    return max(counts, key=counts.get)


def _sentences_for_block(block: Block) -> list[tuple[str, str, str]]:
    """Split a block into speakable sentences.

    Inline Markdown is removed from the whole block *before* it is split.
    Emphasis markers routinely span several sentences -- "**First principle:
    quality first.** The rest..." -- so stripping them per sentence would
    leave the opening marker dangling on the first sentence only.

    Args:
        block: The block to split.

    Returns:
        A list of ``(spoken_text, display_text, language)`` tuples.
    """
    language = detect_language(block.text)
    plain = strip_markdown(block.text)
    sentences: list[tuple[str, str, str]] = []
    for raw in split_sentences(plain, language):
        spoken = normalize_for_speech(raw, language)
        if not spoken or is_pause_only(spoken):
            continue
        sentences.append((spoken, raw.strip(), language))
    return sentences


def _build_chunks(
    blocks: list[Block],
    sentences: list[DocumentSentence],
) -> list[DocumentChunk]:
    """Group sentences into synthesis chunks.

    Chunks never span two blocks, so a heading or a paragraph break always
    coincides with a chunk break.
    """
    chunks: list[DocumentChunk] = []
    current: list[DocumentSentence] = []
    current_length = 0
    current_block = -1

    def flush() -> None:
        nonlocal current, current_length
        if not current:
            return
        first = current[0]
        last = current[-1]
        chunks.append(
            DocumentChunk(
                index=len(chunks),
                first_sentence=first.index,
                last_sentence=last.index,
                text="".join(sentence.text for sentence in current),
                language=_chunk_language([sentence.language for sentence in current]),
                weight=sum(sentence.weight for sentence in current),
            )
        )
        current = []
        current_length = 0

    for sentence in sentences:
        if sentence.paragraph_index != current_block:
            flush()
            current_block = sentence.paragraph_index
        length = len(sentence.text)
        if current and current_length + length > MAX_CHUNK_CHARS:
            flush()
        sentence.chunk_index = len(chunks)
        current.append(sentence)
        current_length += length
    flush()
    return chunks


def build_session(path: str, markdown: str, doc_id: str | None = None) -> DocumentSession:
    """Build a reading session from a document's Markdown.

    Args:
        path: The document's absolute path.
        markdown: The document as Markdown.
        doc_id: The document identity; derived from the file when omitted.

    Returns:
        The session, ready for the reader.
    """
    file_path = Path(path)
    blocks = parse_markdown_blocks(markdown)

    sentences: list[DocumentSentence] = []
    outline: list[DocumentOutlineEntry] = []
    document_language = "mixed"
    document_languages: set[str] = set()

    for block_index, block in enumerate(blocks):
        if block.kind == "heading":
            outline.append(
                DocumentOutlineEntry(
                    level=block.level,
                    title=block.text.strip(),
                    sentence_index=len(sentences),
                )
            )
        # The block-level language drives the speech normalization, but the
        # document as a whole is only Chinese or only English when no block
        # mixes the two.
        document_languages.update(run_language for _run_text, run_language in split_language_runs(block.text))
        for spoken, display, language in _sentences_for_block(block):
            sentences.append(
                DocumentSentence(
                    index=len(sentences),
                    paragraph_index=block_index,
                    chunk_index=0,
                    text=spoken,
                    display_text=display,
                    language=language,
                    weight=sentence_weight(spoken, language),
                    kind=block.kind,
                    level=block.level,
                )
            )
    # A document that carries both Chinese and English is reported as mixed,
    # so the reader can show that instead of pretending it is all one thing.
    if len(document_languages) > 1:
        document_language = "mixed"
    elif document_languages:
        document_language = next(iter(document_languages))

    chunks = _build_chunks(blocks, sentences)
    for chunk in chunks:
        for sentence in sentences[chunk.first_sentence : chunk.last_sentence + 1]:
            sentence.chunk_index = chunk.index

    return DocumentSession(
        doc_id=doc_id or document_identity(file_path),
        path=str(file_path),
        title=file_path.stem,
        language=document_language,
        sentences=sentences,
        chunks=chunks,
        outline=outline,
        total_weight=sum(sentence.weight for sentence in sentences),
        char_count=sum(len(sentence.text) for sentence in sentences),
    )


def apply_translation(
    session: DocumentSession,
    translations: list[str],
    *,
    source_language: str | None,
    target_language: str,
    model_name: str,
    model_display_name: str = "",
) -> None:
    """Attach a translation to every sentence and chunk of a session.

    The original wording stays where it is: ``display_text`` keeps the
    source sentence and ``translation`` carries the new one, so the reader can
    show both and a captured excerpt can quote them side by side.

    Args:
        session: The session to translate into.
        translations: One translation per sentence, in order.
        source_language: The language the document was written in.
        target_language: The language it is now translated into.
        model_name: The model that produced the translation.
        model_display_name: The model's name, for the reader to show.
    """
    for sentence, translation in zip(session.sentences, translations, strict=False):
        sentence.translation = translation

    for chunk in session.chunks:
        chunk.translation = "".join(
            normalize_for_speech(session.sentences[index].translation or "", target_language)
            for index in range(chunk.first_sentence, chunk.last_sentence + 1)
        )

    session.translation = DocumentTranslation(
        source_language=source_language,
        target_language=target_language,
        model_name=model_name,
        model_display_name=model_display_name,
    )


def clear_translation(session: DocumentSession) -> None:
    """Take the translation off a session, back to the original wording."""
    for sentence in session.sentences:
        sentence.translation = None
    for chunk in session.chunks:
        chunk.translation = None
    session.translation = None


async def translate_session(
    session: DocumentSession,
    *,
    model_name: str,
    source_language: str | None = None,
    target_language: str,
) -> DocumentSession:
    """Translate a whole document and return a session that speaks it.

    A copy is returned: the open session in the cache keeps its original
    wording, so the reader can still switch the translation off.

    Args:
        session: The document to translate.
        model_name: The model to translate with.
        source_language: The language the document is written in.
        target_language: The language to translate it into.

    Returns:
        A translated copy of the session.
    """
    from . import translation as translation_service

    spec = translation_service.resolve_model(model_name)
    sources = [sentence.display_text for sentence in session.sentences]
    translations = await translation_service.translate_sentences(
        sources,
        model_name=model_name,
        source_language=source_language,
        target_language=target_language,
    )

    translated = session.model_copy(deep=True)
    apply_translation(
        translated,
        translations,
        source_language=source_language,
        target_language=target_language,
        model_name=model_name,
        model_display_name=spec.display_name,
    )
    return translated


def warm_converter() -> None:
    """Import the document converter and run it once on a throwaway file.

    The first conversion of a session pays for importing a large dependency
    tree and loading the converter's models, and in a frozen build the .docx
    path pays for more than the plain-text one. Paying that when the reader
    opens a document makes the first open look like a freeze, so the app does
    it in the background during startup instead -- with a .docx, because that
    is what the reader actually opens.
    """
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "warm-up.docx"
        try:
            from docx import Document

            document = Document()
            document.add_paragraph("预热")
            document.save(path)
        except Exception:
            # No python-docx to build a sample with: a Markdown file still
            # warms the converter itself, just not the .docx branch.
            path = Path(tmp) / "warm-up.md"
            path.write_text("# 预热\n\n正文。\n", encoding="utf-8")
        _convert_to_markdown(path)


def _convert_to_markdown(file_path: Path) -> str:
    """Convert a document to Markdown.

    The converter is built once per process: constructing it loads the file
    type detector's model, which in a frozen build costs over a second every
    time. One conversion at a time keeps that instance safe to share.

    Args:
        file_path: The document to convert.

    Returns:
        The document as Markdown.

    Raises:
        ValueError: If the file type cannot be converted.
    """
    try:
        with _CONVERTER_LOCK:
            result = _converter().convert(str(file_path))
    except Exception as exc:
        raise ValueError(f"Cannot read {file_path.name}: {exc}") from exc
    return result.text_content or ""


def extract_document(path: str) -> DocumentSession:
    """Open a document and prepare it for reading.

    Only the file types the reader advertises are accepted. The endpoint is
    reachable by anything that can reach the port, and the path it is handed
    is not one the user necessarily picked, so a file type it has no business
    reading is refused before anything is opened.

    Args:
        path: The path of the document.

    Returns:
        The reading session.

    Raises:
        FileNotFoundError: If the document does not exist.
        ValueError: If the document cannot be converted, or is not a file type
            the reader opens.
    """
    file_path = Path(path).expanduser().resolve()
    if not file_path.exists():
        raise FileNotFoundError(f"Document not found: {path}")
    if not file_path.is_file():
        raise ValueError(f"Not a file: {path}")
    if file_path.suffix.lower().lstrip(".") not in READABLE_EXTENSIONS:
        raise ValueError(f"{file_path.name} is not a document the reader can open")

    doc_id = document_identity(file_path)
    markdown = _convert_to_markdown(file_path)
    session = build_session(str(file_path), markdown, doc_id=doc_id)
    _cache_session(session)
    logger.info(
        "Opened %s: %d sentences, %d chunks, %d chars",
        file_path.name,
        len(session.sentences),
        len(session.chunks),
        session.char_count,
    )
    return session


def _cache_session(session: DocumentSession) -> None:
    """Store a session in the in-memory cache, evicting the oldest."""
    if session.doc_id in _sessions:
        _session_order.remove(session.doc_id)
    _sessions[session.doc_id] = session
    _session_order.append(session.doc_id)
    while len(_session_order) > MAX_CACHED_SESSIONS:
        oldest = _session_order.pop(0)
        _sessions.pop(oldest, None)


def get_session(doc_id: str) -> DocumentSession | None:
    """Look up a cached session."""
    return _sessions.get(doc_id)


def open_session(db, doc_id: str) -> DocumentSession | None:
    """Return the session for a document, reopening the file if needed.

    A session lives in memory while the document is being read, but the
    reader may come back to it after a restart -- the file is still on
    disk, so the document is simply parsed again.

    Args:
        db: The database session, used to find the file of the document.
        doc_id: The identity of the document.

    Returns:
        The reading session, or None when the document is unknown or its
        file can no longer be read.
    """
    session = get_session(doc_id)
    if session is not None:
        return session

    from ..database import Document as DBDocument

    record = db.query(DBDocument).filter_by(doc_id=doc_id).first()
    if record is None:
        return None
    try:
        return extract_document(record.path)
    except (FileNotFoundError, ValueError) as exc:
        logger.warning("Could not reopen %s: %s", record.path, exc)
        return None


def distribute_timings(
    chunk: DocumentChunk,
    sentences: list[DocumentSentence],
    duration_ms: int,
) -> list[DocumentSentenceTiming]:
    """Spread a chunk's real duration across its sentences.

    Each sentence receives a share of the chunk proportional to its estimated
    weight, so the highlight crosses sentence boundaries at the moment the
    voice does.

    Args:
        chunk: The chunk that was spoken.
        sentences: The chunk's sentences, in order.
        duration_ms: The chunk's real duration in milliseconds.

    Returns:
        One timing per sentence, ending exactly at ``duration_ms``.
    """
    if not sentences:
        return []
    total_weight = sum(sentence.weight for sentence in sentences) or float(len(sentences))
    timings: list[DocumentSentenceTiming] = []
    cursor = 0
    for position, sentence in enumerate(sentences):
        if position == len(sentences) - 1:
            end = duration_ms
        else:
            end = int(cursor + duration_ms * (sentence.weight / total_weight))
        timings.append(DocumentSentenceTiming(index=sentence.index, start_ms=int(cursor), end_ms=end))
        cursor = end
    return timings
