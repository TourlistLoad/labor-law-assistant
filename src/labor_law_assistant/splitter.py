"""Split a law document's blocks into clause-level units (spec 002).

Works on list[Block] only: never imports a docx or XML library.
"""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

from labor_law_assistant.blocks import Block, TableBlock, TextBlock

ROMAN = "[IVXLCDM]+"
# \b stops "Chương trình": the roman numeral must end the word.
CHAPTER = re.compile(rf"Chương ({ROMAN})\b(.*)")
SECTION = re.compile(rf"Mục (\d+|{ROMAN})\b(.*)")
ARTICLE = re.compile(r"Điều (\d+)\.(.*)")
CLAUSE = re.compile(r"(\d+)\.(?!\d)")
APPENDIX = re.compile(rf"Phụ lục {ROMAN}")
OPEN_QUOTE = "“"
CLOSE_QUOTE = "”"


@dataclass(frozen=True)
class Unit:
    """One JSONL line; the field order is the key order of spec 002."""

    document: str
    chapter: str
    article: int
    article_title: str
    clause: int | None
    text: str
    citation: str


@dataclass(frozen=True)
class Split:
    units: list[Unit]
    # Chương heading lines, repeats included.
    chapters: int
    # Whole stderr lines, "Lỗi: <id>: ...".
    errors: list[str]
    # Whole stderr lines, "Cảnh báo: <id>: ...".
    warnings: list[str]


def normalize(text: str) -> str:
    """NFC, every whitespace run to one space, no whitespace at either end."""
    return " ".join(unicodedata.normalize("NFC", text).split())


def _heading(pattern: re.Pattern[str], text: str) -> tuple[str, str] | None:
    """Number and name of a Chương/Mục heading, or None when it is content."""
    match = pattern.fullmatch(text)
    if match is None:
        return None
    name = match[2].strip().removeprefix("-").strip()
    if name != name.upper():
        return None
    return match[1], name


def _gap(kind: str, previous: int, number: int) -> str | None:
    """Numbering error of a Điều/khoản; counting goes on from `number`."""
    if number == previous + 1:
        return None
    if previous:
        return f"sau {kind} {previous} là {kind} {number}"
    return f"{kind} đầu tiên là {kind} {number}"


def _where(article: int, clause: int | None) -> str:
    return f"Điều {article}" if clause is None else f"Điều {article} khoản {clause}"


@dataclass
class _Article:
    number: int
    title: str
    chapter: str
    lead: list[str] = field(default_factory=list)
    clauses: list[tuple[int, list[str]]] = field(default_factory=list)

    def lines(self) -> list[str]:
        return self.clauses[-1][1] if self.clauses else self.lead


class _Splitter:
    def __init__(self, document: str, name: str) -> None:
        self.document = document
        self.name = name
        self.units: list[Unit] = []
        self.chapters = 0
        self.phase = "preamble"
        self.chapter = ""
        self.section: str | None = None
        self.expect_name = False
        self.article: _Article | None = None
        self.last_article = 0
        # Where the open quote started, None when no quote is open.
        self.quote_at: str | None = None
        self.errors: list[str] = []
        self.warnings: list[str] = []
        # Paragraphs and tables of the preamble or appendix being skipped.
        self.paragraphs = 0
        self.tables = 0
        self.seen: Counter[str] = Counter()
        # Indexes of "Chương … xuất hiện lần …" lines still waiting for the next Điều.
        self.before_article: list[int] = []

    def feed(self, block: Block) -> None:
        # Tables and images never go into text; images outside the body are not counted.
        if not isinstance(block, TextBlock):
            if self.phase == "body":
                kind = "bảng" if isinstance(block, TableBlock) else "hình"
                self.warn(f"{self.where()}: bỏ qua 1 {kind} (chưa hỗ trợ)")
            elif isinstance(block, TableBlock):
                self.tables += 1
            return
        text = normalize(block.text)
        if self.phase == "preamble":
            if _heading(CHAPTER, text) is None:
                self.paragraphs += 1
                return
            self.skipped("phần mở đầu")
            self.phase = "body"
        elif self.phase == "appendix" or APPENDIX.fullmatch(text):
            if self.phase == "body":
                self.end_body()
                self.phase = "appendix"
            self.paragraphs += 1
            return
        self.read(text)
        if block.numbered:
            self.warn(f"{self.where()}: đoạn có số tự động, số không được giữ")

    def read(self, text: str) -> None:
        """One body paragraph: a heading, or content of the current unit."""
        if self.quote_at is not None:
            self.article.lines().append(text)
            if CLOSE_QUOTE in text:
                self.quote_at = None
            return

        is_heading = any(p.match(text) for p in (CHAPTER, SECTION, ARTICLE))
        if self.expect_name:
            self.expect_name = False
            if not is_heading and text == text.upper():
                return

        if heading := _heading(CHAPTER, text):
            self.close_article()
            self.chapters += 1
            self.chapter, self.section = heading[0], None
            self.expect_name = not heading[1]
            self.seen[self.chapter] += 1
            if (count := self.seen[self.chapter]) > 1:
                self.warn(f"Chương {self.chapter} xuất hiện lần {count}")
                # Written now to keep the order; "(trước Điều N)" is added later.
                self.before_article.append(len(self.warnings) - 1)
        elif heading := _heading(SECTION, text):
            self.close_article()
            self.section = heading[0]
            self.expect_name = not heading[1]
        elif match := ARTICLE.match(text):
            # Close first: "Điều 2 không có nội dung" comes before "sau Điều 2 …".
            self.close_article()
            number = int(match[1])
            if gap := _gap("Điều", self.last_article, number):
                self.error(gap)
            self.last_article = number
            self.article = _Article(number, match[2].strip(), self.chapter)
            for index in self.before_article:
                self.warnings[index] += f" (trước Điều {number})"
            self.before_article.clear()
        elif self.article is not None:
            if match := CLAUSE.match(text):
                clauses = self.article.clauses
                number = int(match[1])
                if gap := _gap("khoản", clauses[-1][0] if clauses else 0, number):
                    self.error(f"Điều {self.article.number}: {gap}")
                clauses.append((number, []))
            self.article.lines().append(text)
            if text.startswith(OPEN_QUOTE) and CLOSE_QUOTE not in text:
                self.quote_at = self.where()
        else:
            # A “ here is content too: it never opens a quote outside a Điều.
            head = text[:40]
            self.error(f'{self.where()}: đoạn nội dung trước Điều đầu tiên: "{head}"')

    def where(self) -> str:
        """Điều/khoản of the current block, else Chương and the Mục if any."""
        if self.article is None:
            section = f" Mục {self.section}" if self.section is not None else ""
            return f"Chương {self.chapter}{section}"
        clauses = self.article.clauses
        return _where(self.article.number, clauses[-1][0] if clauses else None)

    def error(self, message: str) -> None:
        self.errors.append(f"Lỗi: {self.document}: {message}")

    def warn(self, message: str) -> None:
        self.warnings.append(f"Cảnh báo: {self.document}: {message}")

    def skipped(self, part: str) -> None:
        """Warn about the preamble or appendix if it had anything, then reset."""
        if self.paragraphs or self.tables:
            counts = f"{self.paragraphs} đoạn, {self.tables} bảng"
            self.warn(f"bỏ qua {part}: {counts}")
        self.paragraphs = self.tables = 0

    def close_article(self) -> None:
        article, self.article = self.article, None
        if article is None:
            return
        if not article.lead and not article.clauses:
            self.error(f"Điều {article.number} không có nội dung")
        parts = [(None, article.lead)] if article.lead else []
        for clause, lines in parts + article.clauses:
            where = _where(article.number, clause)
            self.units.append(
                Unit(
                    document=self.document,
                    chapter=article.chapter,
                    article=article.number,
                    article_title=article.title,
                    clause=clause,
                    text="\n".join(lines),
                    citation=f"{where} {self.name}",
                )
            )

    def end_body(self) -> None:
        if self.quote_at is not None:
            self.error(f"{self.quote_at}: trích dẫn mở ở đây chưa đóng")
        self.close_article()


def split(blocks: list[Block], *, document: str, name: str) -> Split:
    """Units of the body; `document` is the id, `name` goes into citations."""
    splitter = _Splitter(document, name)
    for block in blocks:
        splitter.feed(block)
    if splitter.phase == "body":
        splitter.end_body()
    elif splitter.phase == "appendix":
        splitter.skipped("phụ lục")
    return Split(splitter.units, splitter.chapters, splitter.errors, splitter.warnings)
