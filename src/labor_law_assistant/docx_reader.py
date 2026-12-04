"""docx adapter: the only module that imports python-docx (ADR 002)."""

from pathlib import Path

import docx
from docx.drawing import Drawing
from docx.table import Table
from docx.text.hyperlink import Hyperlink
from docx.text.paragraph import Paragraph

from labor_law_assistant.blocks import Block, ImageBlock, TableBlock, TextBlock


def read_docx(path: Path) -> list[Block]:
    """Paragraphs, tables and images that are direct children of the body, in order."""
    blocks: list[Block] = []
    # doc.paragraphs and doc.tables are two separate lists and would lose the order.
    for item in docx.Document(str(path)).iter_inner_content():
        if isinstance(item, Table):
            blocks.append(TableBlock())
            continue
        # Same as "empty after normalization": NFC never turns whitespace into text.
        if item.text.strip():
            blocks.append(TextBlock(item.text, numbered=_numbered(item)))
        blocks.extend(ImageBlock() for _ in range(_drawings(item)))
    return blocks


def _drawings(paragraph: Paragraph) -> int:
    # The same w:r and w:hyperlink elements that paragraph.text reads.
    runs = []
    for item in paragraph.iter_inner_content():
        runs.extend(item.runs if isinstance(item, Hyperlink) else [item])
    return sum(
        isinstance(content, Drawing)
        for run in runs
        for content in run.iter_inner_content()
    )


def _numbered(paragraph: Paragraph) -> bool:
    # No public API for numbering (ADR 002). numId 0 turns numbering off.
    pPr = paragraph._p.pPr
    numPr = pPr.numPr if pPr is not None else None
    numId = numPr.numId if numPr is not None else None
    return numId is not None and numId.val != 0
