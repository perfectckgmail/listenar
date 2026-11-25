"""Markdown block parsing for the document reader.

A document arrives as Markdown.  Reading it aloud needs a flatter view: one
entry per heading, paragraph, list item or quotation, with the block kind
preserved so the reader can treat a heading differently from a paragraph.

Code blocks and tables are dropped: reading a stack trace or a data table
aloud is noise, not information.
"""

import re
from dataclasses import dataclass

HEADING_PATTERN = re.compile(r"^(#{1,6})\s+(.*)$")
LIST_ITEM_PATTERN = re.compile(r"^(?:[-*+]|\d+[.)])\s+(.*)$")
QUOTE_PATTERN = re.compile(r"^>\s?(.*)$")
TABLE_ROW_PATTERN = re.compile(r"^\s*\|.*\|\s*$")
FENCE_PATTERN = re.compile(r"^\s*(```|~~~)")
CJK_PATTERN = re.compile(r"[㐀-䶿一-鿿]")


@dataclass
class Block:
    """One readable unit of a document.

    Attributes:
        kind: ``"heading"``, ``"paragraph"``, ``"list_item"`` or ``"quote"``.
        text: The block's text, with Markdown block markers removed.
        level: Heading depth (1-6); zero for other kinds.
    """

    kind: str
    text: str
    level: int = 0


def _is_cjk(char: str) -> bool:
    """Whether a character belongs to a CJK script block."""
    return bool(CJK_PATTERN.match(char))


def _join_lines(lines: list[str]) -> str:
    """Join soft-wrapped lines into one paragraph.

    Markdown wraps a paragraph across lines for readability.  English lines
    need a space between them; Chinese lines must not have one, or the engine
    pauses where the writer never intended a break.
    """
    joined = ""
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if not joined:
            joined = line
        elif _is_cjk(joined[-1]) and _is_cjk(line[0]):
            joined += line
        else:
            joined += " " + line
    return joined


def parse_markdown_blocks(markdown: str) -> list[Block]:
    """Split Markdown into the blocks a reader would speak.

    Args:
        markdown: The document as Markdown.

    Returns:
        The blocks in document order.  Code blocks and tables are omitted.
    """
    blocks: list[Block] = []
    buffer: list[str] = []

    def flush() -> None:
        if not buffer:
            return
        text = _join_lines(buffer)
        buffer.clear()
        if text.strip():
            blocks.append(Block(kind="paragraph", text=text))

    in_fence = False
    for line in markdown.splitlines():
        if FENCE_PATTERN.match(line):
            flush()
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if not line.strip():
            flush()
            continue
        if TABLE_ROW_PATTERN.match(line):
            flush()
            continue
        heading = HEADING_PATTERN.match(line)
        if heading:
            flush()
            blocks.append(Block(kind="heading", text=heading.group(2).strip(), level=len(heading.group(1))))
            continue
        quote = QUOTE_PATTERN.match(line)
        if quote:
            flush()
            blocks.append(Block(kind="quote", text=quote.group(1).strip()))
            continue
        list_item = LIST_ITEM_PATTERN.match(line)
        if list_item:
            flush()
            blocks.append(Block(kind="list_item", text=list_item.group(1).strip()))
            continue
        buffer.append(line)
    flush()
    return blocks
