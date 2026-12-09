"""`lla corpus build`: data/raw/<id>.docx -> data/corpus/<id>.jsonl (spec 002)."""

import json
import sys
from dataclasses import asdict
from pathlib import Path

from labor_law_assistant.docx_reader import read_docx
from labor_law_assistant.splitter import Split, split

# Relative to the working directory, never to this file (spec 002).
RAW = Path("data/raw")
CORPUS = Path("data/corpus")
# id -> name used in citations; the input is data/raw/<id>.docx.
DOCUMENTS = {
    "blld-2019": "Bộ luật Lao động 2019",
    "nd-145-2020": "Nghị định 145/2020/NĐ-CP",
}


def build() -> int:
    """Split every document first; write files only when none has an error."""
    results: dict[str, Split] = {}
    errors: list[str] = []
    for document, name in DOCUMENTS.items():
        path = RAW / f"{document}.docx"
        if not path.is_file():
            errors.append(f"Lỗi: {document}: không tìm thấy {path.as_posix()}")
            continue
        results[document] = split(read_docx(path), document=document, name=name)
        errors.extend(results[document].errors)

    # Errors last, so they stay on screen below the warnings.
    for result in results.values():
        for line in result.warnings:
            print(line, file=sys.stderr)
    for line in errors:
        print(line, file=sys.stderr)
    if errors:
        return 2

    CORPUS.mkdir(parents=True, exist_ok=True)
    for document, result in results.items():
        out = CORPUS / f"{document}.jsonl"
        lines = (json.dumps(asdict(u), ensure_ascii=False) + "\n" for u in result.units)
        # Bytes, not text: no "\r\n" on Windows, so reruns stay byte-identical.
        out.write_bytes("".join(lines).encode("utf-8"))
        articles = len({u.article for u in result.units})
        print(
            f"{document}: {result.chapters} chương, {articles} điều, "
            f"{len(result.units)} đơn vị -> {out.as_posix()}"
        )
    return 0
