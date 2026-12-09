import hashlib
import json
import shutil
from pathlib import Path

import pytest

from labor_law_assistant.cli import main

REPO_RAW = Path(__file__).parents[1] / "data" / "raw"
KEYS = ["document", "chapter", "article", "article_title", "clause", "text", "citation"]
BLLD_WARNING = "Cảnh báo: blld-2019: bỏ qua phần mở đầu: 1 đoạn, 0 bảng"
ND = "Cảnh báo: nd-145-2020"
ND_WARNINGS = [
    f"{ND}: bỏ qua phần mở đầu: 9 đoạn, 1 bảng",
    f"{ND}: Điều 55 khoản 1: bỏ qua 1 bảng (chưa hỗ trợ)",
    f"{ND}: Điều 55 khoản 2: bỏ qua 1 bảng (chưa hỗ trợ)",
    f"{ND}: Điều 56 khoản 1: bỏ qua 1 hình (chưa hỗ trợ)",
    f"{ND}: Điều 56 khoản 2: bỏ qua 1 hình (chưa hỗ trợ)",
    f"{ND}: Điều 57 khoản 1: bỏ qua 1 hình (chưa hỗ trợ)",
    f"{ND}: Điều 57 khoản 2: bỏ qua 1 hình (chưa hỗ trợ)",
    f"{ND}: Chương XI xuất hiện lần 2 (trước Điều 114)",
    f"{ND}: Điều 115: bỏ qua 1 bảng (chưa hỗ trợ)",
    f"{ND}: bỏ qua phụ lục: 502 đoạn, 39 bảng",
]


def never_ask(*args, **kwargs):
    raise AssertionError("corpus build must not call the LLM")


def build():
    return main(["corpus", "build"], env={}, ask=never_ask)


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    """A working directory with a copy of data/raw; data/corpus of the repo is safe."""
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    for docx in REPO_RAW.glob("*.docx"):
        shutil.copy(docx, raw)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_real_data_exit_0_without_env_or_llm(workdir, capsys):
    assert build() == 0
    out, err = capsys.readouterr()
    assert out.splitlines() == [
        "blld-2019: 17 chương, 220 điều, 682 đơn vị -> data/corpus/blld-2019.jsonl",
        "nd-145-2020: 12 chương, 115 điều, 402 đơn vị -> data/corpus/nd-145-2020.jsonl",
    ]
    assert err.splitlines() == [BLLD_WARNING, *ND_WARNINGS]


def test_real_data_files(workdir):
    build()
    corpus = workdir / "data" / "corpus"
    blld = read_jsonl(corpus / "blld-2019.jsonl")
    nd = read_jsonl(corpus / "nd-145-2020.jsonl")

    assert (len(blld), len(nd)) == (682, 402)
    assert all(list(row) == KEYS for row in blld + nd)
    assert sorted({row["article"] for row in blld}) == list(range(1, 221))
    assert sorted({row["article"] for row in nd}) == list(range(1, 116))
    # ensure_ascii=False: Vietnamese is written as is, not as \u escapes.
    assert "Bộ luật Lao động 2019" in (corpus / "blld-2019.jsonl").read_text("utf-8")

    article_219 = [row for row in blld if row["article"] == 219]
    assert [row["clause"] for row in article_219] == [1, 2]
    assert "“Điều 54." in article_219[0]["text"]
    assert "“Điều 55." in article_219[0]["text"]
    assert "“Điều 32." in article_219[1]["text"]
    assert "\n1a." in article_219[1]["text"]
    assert {row["chapter"] for row in nd if row["article"] in (114, 115)} == {"XI"}


def test_two_runs_byte_identical(workdir):
    corpus = workdir / "data" / "corpus"

    def hashes():
        return {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(corpus.glob("*.jsonl"))
        }

    build()
    first = hashes()
    build()
    assert len(first) == 2
    assert hashes() == first


def test_missing_inputs_one_error_each(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert build() == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert err.splitlines() == [
        "Lỗi: blld-2019: không tìm thấy data/raw/blld-2019.docx",
        "Lỗi: nd-145-2020: không tìm thấy data/raw/nd-145-2020.docx",
    ]
    assert not (tmp_path / "data" / "corpus").exists()


def test_error_writes_no_file_and_keeps_old_ones(workdir, capsys):
    (workdir / "data" / "raw" / "nd-145-2020.docx").unlink()
    corpus = workdir / "data" / "corpus"
    corpus.mkdir()
    (corpus / "blld-2019.jsonl").write_text("old\n", encoding="utf-8")

    assert build() == 2
    out, err = capsys.readouterr()
    assert out == ""
    # Warnings first, errors last.
    assert err.splitlines() == [
        BLLD_WARNING,
        "Lỗi: nd-145-2020: không tìm thấy data/raw/nd-145-2020.docx",
    ]
    assert (corpus / "blld-2019.jsonl").read_text(encoding="utf-8") == "old\n"
    assert not (corpus / "nd-145-2020.jsonl").exists()
