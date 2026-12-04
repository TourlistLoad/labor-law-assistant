"""Blocks of a document body, shared by the docx reader and the splitter.

Kept apart from docx_reader so that importing these types never loads python-docx.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class TextBlock:
    # Raw paragraph text, not normalized: tabs and leading spaces are kept.
    text: str
    # Real automatic numbering (numId != 0): the number is not in `text`.
    numbered: bool = False


@dataclass(frozen=True)
class TableBlock:
    pass


@dataclass(frozen=True)
class ImageBlock:
    pass


type Block = TextBlock | TableBlock | ImageBlock
