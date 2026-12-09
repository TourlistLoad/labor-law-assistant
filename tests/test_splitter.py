import ast
import unicodedata
from pathlib import Path

from labor_law_assistant import splitter
from labor_law_assistant.blocks import ImageBlock, TableBlock, TextBlock
from labor_law_assistant.splitter import split

NAME = "Văn bản X"


def run(*paragraphs, blocks=()):
    items = [*blocks, *(TextBlock(p) for p in paragraphs)]
    return split(items, document="doc", name=NAME)


def units(*paragraphs):
    """Body that starts with Chương I and Điều 1; returns (article, clause, text)."""
    result = run("Chương I", "Điều 1. Tên", *paragraphs)
    return [(u.article, u.clause, u.text) for u in result.units]


def test_article_word_mid_sentence_is_content():
    assert units("1. Áp dụng theo Điều 35 của Bộ luật này.") == [
        (1, 1, "1. Áp dụng theo Điều 35 của Bộ luật này.")
    ]


def test_article_number_without_dot_is_content():
    assert units("1. Trường hợp tại:", "Điều 31 của Bộ luật này;") == [
        (1, 1, "1. Trường hợp tại:\nĐiều 31 của Bộ luật này;")
    ]


def test_chuong_trinh_inside_article_is_content():
    assert units("1. Gồm:", "Chương trình an toàn, vệ sinh lao động;") == [
        (1, 1, "1. Gồm:\nChương trình an toàn, vệ sinh lao động;")
    ]


def test_chapter_name_not_all_caps_is_content_section_in_caps_is_heading():
    assert units(
        "Chương II của Bộ luật này quy định về việc làm.",
        "Mục 2 - NGƯỜI LAO ĐỘNG CAO TUỔI",
        "Điều 2. Tên",
        "Nội dung.",
    ) == [
        (1, None, "Chương II của Bộ luật này quy định về việc làm."),
        (2, None, "Nội dung."),
    ]


def test_bare_heading_followed_by_heading_has_no_name():
    result = run(
        "Chương I",
        "Điều 1. Tên",
        "Một.",
        "Mục 1",
        "Mục 2 THỰC HIỆN",
        "Điều 2. Tên",
        "Hai.",
        "Mục 1",
        "Chương II",
        "Điều 3. Tên",
        "Ba.",
    )
    assert [(u.chapter, u.article, u.text) for u in result.units] == [
        ("I", 1, "Một."),
        ("I", 2, "Hai."),
        ("II", 3, "Ba."),
    ]
    assert result.chapters == 2


def test_quote_over_many_paragraphs_stays_in_its_clause():
    quote = [
        "1. Sửa đổi như sau:",
        "\u201cĐiều 54. Điều kiện hưởng",
        "1. Người lao động;",
        "2. Người lao động khác;",
        "1a. Bổ sung.",
        "Hết trích dẫn.\u201d.",
    ]
    result = run("Chương I", "Điều 1. Tên", *quote, "2. Khoản hai.")
    assert [(u.article, u.clause, u.text) for u in result.units] == [
        (1, 1, "\n".join(quote)),
        (1, 2, "2. Khoản hai."),
    ]
    assert result.errors == []


def test_open_quote_mid_paragraph_does_not_open_quote():
    assert units("1. Rác TT\u201c TT do OCR.", "2. Khoản hai.") == [
        (1, 1, "1. Rác TT\u201c TT do OCR."),
        (1, 2, "2. Khoản hai."),
    ]


def test_nfd_input_is_recognized_and_title_is_nfc():
    heading = unicodedata.normalize("NFD", "Điều 1. Phạm vi điều chỉnh")
    [unit] = run("Chương I", heading, "Nội dung.").units
    assert (unit.article, unit.article_title) == (1, "Phạm vi điều chỉnh")
    assert unicodedata.is_normalized("NFC", unit.article_title)


def test_clause_after_dot_must_not_be_digit():
    assert units("1. Một.", "2.\tHợp đồng", "2.Hợp đồng", "1.000.000 đồng") == [
        (1, 1, "1. Một."),
        (1, 2, "2. Hợp đồng"),
        (1, 2, "2.Hợp đồng\n1.000.000 đồng"),
    ]


def test_section_heading_and_next_paragraph_name_not_in_text():
    assert units("Một.", "Mục 1", "GIAO KẾT HỢP ĐỒNG", "Điều 2. Tên", "Hai.") == [
        (1, None, "Một."),
        (2, None, "Hai."),
    ]


def test_lead_part_unit_and_citations():
    result = run("Chương I", "Điều 3. Tên", "Dẫn đầu:", "1. Khoản một.")
    assert [(u.clause, u.text, u.citation) for u in result.units] == [
        (None, "Dẫn đầu:", f"Điều 3 {NAME}"),
        (1, "1. Khoản một.", f"Điều 3 khoản 1 {NAME}"),
    ]


def test_unit_fields_in_spec_key_order():
    [unit] = run("Chương IV", "Điều 7. Tiêu đề", "Nội dung.").units
    assert list(vars(unit)) == [
        "document",
        "chapter",
        "article",
        "article_title",
        "clause",
        "text",
        "citation",
    ]
    assert (unit.document, unit.chapter, unit.article_title) == (
        "doc",
        "IV",
        "Tiêu đề",
    )


def test_preamble_and_appendix_are_not_split():
    result = run(
        "Căn cứ Điều 1. Luật;",
        "Chương XI",
        "Điều 1. Tên",
        "Một.",
        "Chương XI",
        "Điều 2. Tên",
        "Hai.",
        "Phụ lục I",
        "Điều 1. Mẫu",
        "Chương XII",
        blocks=[TableBlock()],
    )
    assert [(u.chapter, u.article, u.text) for u in result.units] == [
        ("XI", 1, "Một."),
        ("XI", 2, "Hai."),
    ]
    assert result.chapters == 2


def test_last_article_closed_without_appendix():
    assert units("Một.", "Điều 2. Tên", "Hai.") == [
        (1, None, "Một."),
        (2, None, "Hai."),
    ]


def test_tables_and_images_not_in_text():
    items = [
        TextBlock("Chương I"),
        TextBlock("Điều 1. Tên"),
        TextBlock("1. Công thức:"),
        TableBlock(),
        ImageBlock(),
        TextBlock("tiếp."),
    ]
    [unit] = split(items, document="doc", name=NAME).units
    assert unit.text == "1. Công thức:\ntiếp."


def test_only_first_paragraph_after_bare_heading_is_name():
    """The second caps paragraph is content before any Điều, so it is in no unit."""
    assert units(
        "Một.", "Chương II", "TÊN CHƯƠNG", "DÒNG HOA THỨ HAI", "Điều 2. Tên", "Hai."
    ) == [(1, None, "Một."), (2, None, "Hai.")]


def errors(*paragraphs):
    """Errors of a body that starts with Chương I and Điều 1."""
    return run("Chương I", "Điều 1. Tên", *paragraphs).errors


def test_article_gap_reported_once():
    assert errors(
        "Một.", "Điều 2. Tên", "Hai.", "Điều 4. Tên", "Bốn.", "Điều 5. Tên", "Năm."
    ) == ["Lỗi: doc: sau Điều 2 là Điều 4"]


def test_clause_gap_reported_once():
    assert errors("1. Một.", "2. Hai.", "4. Bốn.", "5. Năm.") == [
        "Lỗi: doc: Điều 1: sau khoản 2 là khoản 4"
    ]


def test_first_article_not_one():
    assert run("Chương I", "Điều 2. Tên", "Hai.").errors == [
        "Lỗi: doc: Điều đầu tiên là Điều 2"
    ]


def test_first_clause_after_lead_not_one():
    assert errors("Dẫn đầu:", "2. Hai.") == [
        "Lỗi: doc: Điều 1: khoản đầu tiên là khoản 2"
    ]


def test_article_with_title_only_has_no_content():
    result = run("Chương I", "Điều 1. Tên", "Điều 2. Tên", "Hai.")
    assert result.errors == ["Lỗi: doc: Điều 1 không có nội dung"]
    assert [u.article for u in result.units] == [2]


def test_article_with_only_a_table_has_no_content():
    items = [
        TextBlock("Chương I"),
        TextBlock("Điều 1. Tên"),
        TableBlock(),
        TextBlock("Điều 2. Tên"),
        TextBlock("Hai."),
    ]
    result = split(items, document="doc", name=NAME)
    assert result.errors == ["Lỗi: doc: Điều 1 không có nội dung"]
    assert result.warnings == ["Cảnh báo: doc: Điều 1: bỏ qua 1 bảng (chưa hỗ trợ)"]


def test_empty_article_reported_before_the_gap_after_it():
    assert errors("Một.", "Điều 2. Tên", "Điều 4. Tên", "Bốn.") == [
        "Lỗi: doc: Điều 2 không có nội dung",
        "Lỗi: doc: sau Điều 2 là Điều 4",
    ]


def test_content_after_named_section_is_error_not_joined():
    result = run(
        "Chương II",
        "Điều 1. Tên",
        "Một.",
        "Mục 1 - GIAO KẾT",
        "Lạc chỗ.",
        "Điều 2. Tên",
    )
    assert result.errors == [
        'Lỗi: doc: Chương II Mục 1: đoạn nội dung trước Điều đầu tiên: "Lạc chỗ."',
        "Lỗi: doc: Điều 2 không có nội dung",
    ]
    assert [u.text for u in result.units] == ["Một."]


def test_content_after_bare_chapter_is_error_not_name():
    assert errors(
        "Một.",
        "Chương III",
        "Người lao động có quyền đơn phương chấm dứt hợp đồng lao động.",
        "Điều 2. Tên",
        "Hai.",
    ) == [
        "Lỗi: doc: Chương III: đoạn nội dung trước Điều đầu tiên: "
        '"Người lao động có quyền đơn phương chấm "'
    ]


def test_unclosed_quote_reports_where_it_opened():
    assert errors("1. Sửa:", "“Điều 54. Trích", "2. Chưa đóng.") == [
        "Lỗi: doc: Điều 1 khoản 1: trích dẫn mở ở đây chưa đóng"
    ]


def test_errors_in_two_articles_all_reported():
    assert errors("1. Một.", "3. Ba.", "Điều 2. Tên", "Điều 3. Tên", "Ba.") == [
        "Lỗi: doc: Điều 1: sau khoản 1 là khoản 3",
        "Lỗi: doc: Điều 2 không có nội dung",
    ]


def test_open_quote_outside_article_is_only_content_error():
    result = run(
        "Chương I",
        "Điều 1. Tên",
        "Một.",
        "Chương II",
        "“Lạc chỗ",
        "Điều 2. Tên",
        "Hai.",
    )
    assert result.errors == [
        'Lỗi: doc: Chương II: đoạn nội dung trước Điều đầu tiên: "“Lạc chỗ"'
    ]
    assert [u.article for u in result.units] == [1, 2]


def body(*items):
    """Split of TextBlock/str items after Chương I; returns the result."""
    blocks = [TextBlock(i) if isinstance(i, str) else i for i in ("Chương I", *items)]
    return split(blocks, document="doc", name=NAME)


def test_table_warning_in_lead_and_clause_not_in_text():
    result = body("Điều 1. Tên", "Dẫn đầu:", TableBlock(), "1. Một:", TableBlock())
    assert result.warnings == [
        "Cảnh báo: doc: Điều 1: bỏ qua 1 bảng (chưa hỗ trợ)",
        "Cảnh báo: doc: Điều 1 khoản 1: bỏ qua 1 bảng (chưa hỗ trợ)",
    ]
    assert [u.text for u in result.units] == ["Dẫn đầu:", "1. Một:"]


def test_image_warning_not_in_text():
    result = body("Điều 1. Tên", "1. Một.", "2. Hai:", ImageBlock(), "tiếp.")
    assert result.warnings == [
        "Cảnh báo: doc: Điều 1 khoản 2: bỏ qua 1 hình (chưa hỗ trợ)"
    ]
    assert [u.text for u in result.units] == ["1. Một.", "2. Hai:\ntiếp."]


def test_numbered_paragraph_keeps_text_and_warns():
    result = body(
        "Điều 1. Tên", "1. Một:", TextBlock("Đánh số tự động;", numbered=True)
    )
    assert result.warnings == [
        "Cảnh báo: doc: Điều 1 khoản 1: đoạn có số tự động, số không được giữ"
    ]
    assert [u.text for u in result.units] == ["1. Một:\nĐánh số tự động;"]


def test_repeated_chapter_warns_before_next_article_in_order():
    result = body(
        "Điều 1. Tên", "Một.", "Chương I", TableBlock(), "Điều 2. Tên", "Hai."
    )
    assert result.warnings == [
        "Cảnh báo: doc: Chương I xuất hiện lần 2 (trước Điều 2)",
        "Cảnh báo: doc: Chương I: bỏ qua 1 bảng (chưa hỗ trợ)",
    ]
    assert result.chapters == 2


def test_preamble_and_appendix_warnings_count_paragraphs_and_tables():
    blocks = [
        TextBlock("CHÍNH PHỦ"),
        TableBlock(),
        TextBlock("Căn cứ Luật;"),
        TextBlock("Chương I"),
        TextBlock("Điều 1. Tên"),
        TextBlock("Một."),
        TextBlock("Phụ lục I"),
        TableBlock(),
        TextBlock("Điều 1. Mẫu"),
        TableBlock(),
    ]
    assert split(blocks, document="doc", name=NAME).warnings == [
        "Cảnh báo: doc: bỏ qua phần mở đầu: 2 đoạn, 1 bảng",
        "Cảnh báo: doc: bỏ qua phụ lục: 2 đoạn, 2 bảng",
    ]


def test_table_outside_article_warns_at_chapter_and_section():
    result = body(
        "Điều 1. Tên", "Một.", "Mục 1 - GIAO KẾT", TableBlock(), "Điều 2. Tên", "Hai."
    )
    assert result.warnings == [
        "Cảnh báo: doc: Chương I Mục 1: bỏ qua 1 bảng (chưa hỗ trợ)"
    ]


def test_image_inside_quote_warns_at_clause_holding_quote():
    result = body(
        "Điều 1. Tên",
        "1. Sửa:",
        "\u201cĐiều 54. Trích",
        "2. Trong trích dẫn;",
        ImageBlock(),
        "hết.\u201d",
    )
    assert result.warnings == [
        "Cảnh báo: doc: Điều 1 khoản 1: bỏ qua 1 hình (chưa hỗ trợ)"
    ]


def test_repeated_chapter_without_article_after_has_no_suffix():
    assert body("Điều 1. Tên", "Một.", "Chương I").warnings == [
        "Cảnh báo: doc: Chương I xuất hiện lần 2"
    ]


def test_images_in_preamble_and_appendix_not_counted():
    blocks = [
        ImageBlock(),
        TextBlock("Chương I"),
        TextBlock("Điều 1. Tên"),
        TextBlock("Một."),
        TextBlock("Phụ lục I"),
        ImageBlock(),
    ]
    assert split(blocks, document="doc", name=NAME).warnings == [
        "Cảnh báo: doc: bỏ qua phụ lục: 1 đoạn, 0 bảng"
    ]


def test_splitter_does_not_import_docx_or_xml():
    tree = ast.parse(Path(splitter.__file__).read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)

    banned = {"docx", "lxml", "zipfile", "xml"}
    assert not {name.split(".")[0] for name in imported} & banned
