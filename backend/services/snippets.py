"""Snippet capture: excerpts of a document saved as Markdown files.

A snippet is the text the reader decided to keep.  The Markdown file on disk
is the source of truth -- it holds the excerpt, the source document and the
moment it was captured -- while the ``snippets`` table is only an index so
the UI can list, group and delete snippets without walking the filesystem.

Snippets are filed under the document they came from, which gives the tree
the reader sees in the UI for free:

    <data dir>/snippets/<document title>/<document title>__<from>-<to>.md
"""

import logging
import re
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import get_data_dir, resolve_storage_path, to_storage_path
from ..database import Snippet as DBSnippet

logger = logging.getLogger(__name__)

SNIPPETS_DIRNAME = "snippets"
PREVIEW_CHARS = 240
PREVIEW_LINES = 3

# Characters that are safe in a file name on both macOS and Windows.  ``\w``
# is Unicode-aware, so Chinese titles survive untouched; everything else --
# separators, punctuation and spaces -- becomes a dash.  The Windows reserved
# set (CON, PRN, AUX, NUL, COM1-9, LPT1-9) is neutralized below.
_UNSAFE_NAME_CHARS = re.compile(r"[^\w-]+")
_DASH_RUN = re.compile(r"-{2,}")
_WINDOWS_RESERVED = {
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}


def get_snippets_root() -> Path:
    """Return the directory that holds every snippet, creating it if needed."""
    root = get_data_dir() / SNIPPETS_DIRNAME
    root.mkdir(parents=True, exist_ok=True)
    return root


def sanitize_name(name: str) -> str:
    """Turn a title into a name that is safe on macOS and Windows.

    Args:
        name: The raw title.

    Returns:
        A name without path separators, reserved words or trailing dots.
    """
    cleaned = _UNSAFE_NAME_CHARS.sub("-", name)
    cleaned = _DASH_RUN.sub("-", cleaned).strip("-. ")
    if not cleaned:
        return "untitled"
    if cleaned.lower() in _WINDOWS_RESERVED:
        cleaned = f"{cleaned}-"
    return cleaned[:120]


def format_timecode(milliseconds: int) -> str:
    """Format milliseconds as HH-MM-SS for use in a file name."""
    total_seconds = max(0, int(milliseconds)) // 1000
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}-{minutes:02d}-{seconds:02d}"


def format_display(milliseconds: int) -> str:
    """Format milliseconds as a clock reading (MM:SS, or HH:MM:SS past an hour)."""
    total_seconds = max(0, int(milliseconds)) // 1000
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def _yaml_scalar(value: object) -> str:
    """Render one front-matter value as a YAML scalar."""
    if value is None:
        return '""'
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value).replace("\\", "\\\\").replace('"', '\\"')
    text = text.replace("\r", " ").replace("\n", " ")
    return f'"{text}"'


def render_front_matter(metadata: dict[str, object]) -> str:
    """Render a snippet's metadata as YAML front matter."""
    lines = ["---"]
    for key, value in metadata.items():
        lines.append(f"{key}: {_yaml_scalar(value)}")
    lines.append("---")
    return "\n".join(lines)


def parse_front_matter(text: str) -> tuple[dict[str, str], str]:
    """Split a Markdown file into its front matter and its body.

    Only the flat ``key: value`` subset the writer produces is understood.

    Args:
        text: The file contents.

    Returns:
        The metadata and the body text.
    """
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    metadata: dict[str, str] = {}
    for line in parts[1].strip().splitlines():
        key, separator, value = line.partition(":")
        if not separator:
            continue
        metadata[key.strip()] = value.strip().strip('"')
    return metadata, parts[2].lstrip("\n")


def build_preview(text: str) -> str:
    """Build the short excerpt shown in the snippet list."""
    collapsed = " ".join(text.split())
    if len(collapsed) <= PREVIEW_CHARS:
        return collapsed
    return collapsed[: PREVIEW_CHARS - 1].rstrip() + "…"


def build_snippet_file_name(title: str, start_ms: int, end_ms: int) -> str:
    """Build the file name of a snippet inside its document's folder."""
    stem = sanitize_name(title)
    return f"{stem}__{format_timecode(start_ms)}-{format_timecode(end_ms)}.md"


def build_bilingual_body(translation: str, original: str) -> str:
    """Lay out an excerpt in two languages.

    The translation comes first, in a quote block, because that is what the
    reader was listening to; the original follows underneath, in plain text.

    Args:
        translation: The excerpt in the target language.
        original: The excerpt in the language it was written in.

    Returns:
        The Markdown body of the snippet.
    """
    quoted = "\n".join(f"> {line}" for line in translation.strip().splitlines() if line.strip())
    return f"{quoted}\n\n{original.strip()}\n"


def write_snippet_file(
    *,
    source_path: str,
    source_title: str,
    text: str,
    start_ms: int,
    end_ms: int,
    start_sentence: int,
    end_sentence: int,
    voice_profile: str | None = None,
    rate: float | None = None,
    translation: str | None = None,
    translation_language: str | None = None,
    translation_model: str | None = None,
    source_language: str | None = None,
) -> Path:
    """Write a snippet to disk and return the path it was written to.

    Args:
        source_path: The absolute path of the document the excerpt came from.
        source_title: The title of that document.
        text: The excerpt itself.
        start_ms: Where the excerpt starts in the document's audio.
        end_ms: Where the excerpt ends in the document's audio.
        start_sentence: Index of the first sentence in the excerpt.
        end_sentence: Index of the last sentence in the excerpt.
        voice_profile: The voice that was reading, for reference.
        rate: The playback rate that was in use, for reference.
        translation: The excerpt in the target language, when the document
            was translated.
        translation_language: The language of that translation.
        translation_model: The model that produced it.
        source_language: The language the document was written in.

    Returns:
        The path of the written file.
    """
    folder = get_snippets_root() / sanitize_name(source_title)
    folder.mkdir(parents=True, exist_ok=True)

    file_name = build_snippet_file_name(source_title, start_ms, end_ms)
    target = folder / file_name
    counter = 2
    while target.exists():
        stem = Path(file_name).stem
        target = folder / f"{stem}-{counter}.md"
        counter += 1

    metadata = {
        "source": source_path,
        "source_title": source_title,
        "start_sentence": int(start_sentence),
        "end_sentence": int(end_sentence),
        "start_ms": int(start_ms),
        "end_ms": int(end_ms),
        "start_display": format_display(start_ms),
        "end_display": format_display(end_ms),
        "voice_profile": voice_profile,
        "rate": rate,
        "captured_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    if translation:
        metadata["source_language"] = source_language
        metadata["translation_language"] = translation_language
        metadata["translation_model"] = translation_model

    heading = f"# {source_title} · {format_display(start_ms)}-{format_display(end_ms)}"
    body_text = build_bilingual_body(translation, text) if translation else f"{text.strip()}\n"
    body = f"{render_front_matter(metadata)}\n\n{heading}\n\n{body_text}"
    target.write_text(body, encoding="utf-8")
    logger.info("Wrote snippet %s", target)
    return target


def create_snippet(
    db: Session,
    *,
    doc_id: str | None,
    source_path: str,
    source_title: str,
    text: str,
    start_ms: int,
    end_ms: int,
    start_sentence: int,
    end_sentence: int,
    voice_profile: str | None = None,
    rate: float | None = None,
    translation: str | None = None,
    translation_language: str | None = None,
    translation_model: str | None = None,
    source_language: str | None = None,
) -> DBSnippet:
    """Write a snippet to disk and index it in the database.

    Args:
        db: The database session.
        doc_id: The identity of the source document.
        source_path: The absolute path of the source document.
        source_title: The title of the source document.
        text: The excerpt itself.
        start_ms: Where the excerpt starts in the document's audio.
        end_ms: Where the excerpt ends in the document's audio.
        start_sentence: Index of the first sentence in the excerpt.
        end_sentence: Index of the last sentence in the excerpt.
        voice_profile: The voice that was reading, for reference.
        rate: The playback rate that was in use, for reference.
        translation: The excerpt in the target language, when the document
            was translated.
        translation_language: The language of that translation.
        translation_model: The model that produced it.
        source_language: The language the document was written in.

    Returns:
        The indexed snippet.
    """
    target = write_snippet_file(
        source_path=source_path,
        source_title=source_title,
        text=text,
        start_ms=start_ms,
        end_ms=end_ms,
        start_sentence=start_sentence,
        end_sentence=end_sentence,
        voice_profile=voice_profile,
        rate=rate,
        translation=translation,
        translation_language=translation_language,
        translation_model=translation_model,
        source_language=source_language,
    )

    snippet = DBSnippet(
        doc_id=doc_id,
        source_title=source_title,
        file_path=to_storage_path(target),
        start_sentence=int(start_sentence),
        end_sentence=int(end_sentence),
        start_ms=int(start_ms),
        end_ms=int(end_ms),
        title=source_title,
        preview=build_preview(translation or text),
        voice_profile=voice_profile,
        rate=rate,
    )
    db.add(snippet)
    db.commit()
    db.refresh(snippet)
    return snippet


def list_snippets(db: Session, doc_id: str | None = None) -> list[DBSnippet]:
    """List indexed snippets, newest first.

    Args:
        db: The database session.
        doc_id: Restrict the list to one source document.

    Returns:
        The snippets.
    """
    query = db.query(DBSnippet)
    if doc_id:
        query = query.filter(DBSnippet.doc_id == doc_id)
    return query.order_by(DBSnippet.created_at.desc()).all()


def get_snippet(db: Session, snippet_id: str) -> DBSnippet | None:
    """Look up one snippet by id."""
    return db.query(DBSnippet).filter(DBSnippet.id == snippet_id).first()


def snippet_file_path(snippet: DBSnippet) -> Path | None:
    """Resolve the file a snippet points at, if it still exists."""
    resolved = resolve_storage_path(snippet.file_path)
    if resolved is None or not resolved.exists():
        return None
    return resolved


def read_snippet(snippet: DBSnippet) -> str:
    """Read a snippet's Markdown file.

    Args:
        snippet: The snippet to read.

    Returns:
        The file contents, or an empty string when the file is gone.
    """
    path = snippet_file_path(snippet)
    if path is None:
        return ""
    return path.read_text(encoding="utf-8")


def read_snippet_body(snippet: DBSnippet) -> str:
    """Read a snippet's excerpt without its front matter."""
    path = snippet_file_path(snippet)
    if path is None:
        return snippet.preview
    _, body = parse_front_matter(path.read_text(encoding="utf-8"))
    return body


def delete_snippet(db: Session, snippet_id: str) -> bool:
    """Delete a snippet, both its file and its index row.

    Args:
        db: The database session.
        snippet_id: The snippet to delete.

    Returns:
        Whether a snippet was deleted.
    """
    snippet = get_snippet(db, snippet_id)
    if snippet is None:
        return False

    path = snippet_file_path(snippet)
    if path is not None:
        try:
            path.unlink()
        except OSError as exc:
            logger.warning("Could not delete snippet file %s: %s", path, exc)

    db.delete(snippet)
    db.commit()
    return True
