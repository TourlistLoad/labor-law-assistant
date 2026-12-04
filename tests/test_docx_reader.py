import ast
import io
import struct
import zlib
from pathlib import Path

import docx
import pytest
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

from labor_law_assistant import blocks
from labor_law_assistant.blocks import ImageBlock, TableBlock, TextBlock
from labor_law_assistant.docx_reader import read_docx

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"


def counts(items):
    return tuple(
        sum(isinstance(b, kind) for b in items)
        for kind in (TextBlock, TableBlock, ImageBlock)
    )


def heading_index(items, prefix):
    return next(
        i
        for i, b in enumerate(items)
        if isinstance(b, TextBlock) and b.text.startswith(prefix)
    )


def png_1x1():
    def chunk(kind, data):
        crc = struct.pack(">I", zlib.crc32(kind + data))
        return struct.pack(">I", len(data)) + kind + data + crc

    header = struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b"\x00\x00"))
        + chunk(b"IEND", b"")
    )


def numbered_paragraph(document, text, num_id):
    paragraph = document.add_paragraph(text)
    paragraph._p.insert(
        0,
        parse_xml(
            f'<w:pPr {nsdecls("w")}><w:numPr><w:ilvl w:val="0"/>'
            f'<w:numId w:val="{num_id}"/></w:numPr></w:pPr>'
        ),
    )


@pytest.mark.parametrize(
    ("name", "expected"),
    [("nd-145-2020.docx", (1546, 43, 4)), ("blld-2019.docx", (1313, 0, 0))],
)
def test_counts_on_real_files(name, expected):
    """Paragraphs exclude those inside table cells: each table is one block."""
    assert counts(read_docx(RAW / name)) == expected


def test_first_table_after_dieu_55_comes_before_dieu_56():
    """ND 145 also has a table in its preamble, so search from Điều 55 on."""
    items = read_docx(RAW / "nd-145-2020.docx")
    start = heading_index(items, "Điều 55.")
    first_table = next(
        i for i in range(start, len(items)) if isinstance(items[i], TableBlock)
    )
    assert first_table < heading_index(items, "Điều 56.")


def test_numbering_marked_only_when_numid_nonzero(tmp_path):
    """Fails if python-docx renames the internal numPr API read_docx relies on."""
    document = docx.Document()
    numbered_paragraph(document, "Có số", 3)
    numbered_paragraph(document, "Tắt số", 0)
    document.add_paragraph("Thường")
    path = tmp_path / "numbering.docx"
    document.save(str(path))

    assert read_docx(path) == [
        TextBlock("Có số", numbered=True),
        TextBlock("Tắt số"),
        TextBlock("Thường"),
    ]


def test_order_of_text_tables_images(tmp_path):
    document = docx.Document()
    document.add_paragraph("Mở đầu")
    document.add_paragraph(" \t ")
    document.add_table(rows=1, cols=1).cell(0, 0).text = "Trong ô"
    mixed = document.add_paragraph("Công thức:")
    mixed.add_run().add_picture(io.BytesIO(png_1x1()))
    document.add_paragraph().add_run().add_picture(io.BytesIO(png_1x1()))
    document.add_paragraph("Kết")
    path = tmp_path / "order.docx"
    document.save(str(path))

    assert read_docx(path) == [
        TextBlock("Mở đầu"),
        TableBlock(),
        TextBlock("Công thức:"),
        ImageBlock(),
        ImageBlock(),
        TextBlock("Kết"),
    ]


def test_blocks_module_does_not_import_docx():
    """The splitter imports blocks; that must never load python-docx or lxml."""
    tree = ast.parse(Path(blocks.__file__).read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)

    assert not {name.split(".")[0] for name in imported} & {"docx", "lxml"}
