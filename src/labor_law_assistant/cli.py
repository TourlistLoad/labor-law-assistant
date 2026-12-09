"""Command line entry point: `lla ask <question...>` and `lla corpus build`."""

import argparse
import functools
import json
import os
import sys
import time
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict

import httpx

from labor_law_assistant.corpus import build as build_corpus
from labor_law_assistant.gemini import (
    DEFAULT_MODEL,
    RATE_LIMIT_STATUS,
    READ_TIMEOUT_SECONDS,
    RETRY_DELAYS,
    BlockedError,
    GeminiDisconnected,
    GeminiHTTPError,
    GeminiNoReply,
    GeminiRetryTooLong,
    GeminiUnavailable,
    MalformedError,
    Reply,
    TruncatedError,
    make_timeout,
)
from labor_law_assistant.gemini import ask as gemini_ask

MAX_QUESTION_LENGTH = 2000
# Longest piece of exception text that goes into an error message.
MAX_DETAIL_LENGTH = 300
KEY_HINT = "Kiểm tra GEMINI_API_KEY."
PAYMENT_REQUIRED_STATUS = 402
BILLING_HINT = "Kiểm tra thanh toán (billing) và khu vực của tài khoản Gemini."
# 400 is not here: it gets KEY_HINT only with API_KEY_INVALID.
HINTS = {
    401: KEY_HINT,
    403: "Kiểm tra GEMINI_API_KEY, và API đã được bật"
    " hay khu vực có được hỗ trợ không.",
    404: "Kiểm tra GEMINI_MODEL.",
}
RATE_LIMIT_HINT = (
    "Nếu lỗi kéo dài, kiểm tra hạn mức và thanh toán của tài khoản Gemini."
)


class InputError(Exception):
    """Bad input or configuration that the user can fix."""


def _mask(text: str, key: str) -> str:
    # An empty key would match between every character.
    return text.replace(key, "***") if key else text


def _snip(text: str, key: str) -> str:
    # Mask first: clipping first could cut the key in half and leak its front part.
    return _mask(text, key)[:MAX_DETAIL_LENGTH]


def _in_parens(value: str | None) -> str:
    return f" ({value})" if value else ""


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lla")
    commands = parser.add_subparsers(dest="command", required=True)
    ask = commands.add_parser("ask", help="hỏi một câu về luật lao động Việt Nam")
    ask.add_argument("question", nargs="+", help="câu hỏi, có thể gồm nhiều từ")
    corpus = commands.add_parser("corpus", help="kho văn bản luật")
    actions = corpus.add_subparsers(dest="action", required=True)
    actions.add_parser("build", help="tạo data/corpus/*.jsonl từ data/raw/")
    return parser


def _describe(error: Exception, key: str) -> tuple[str, int]:
    """Turn an exception into the stderr message and exit code from the spec."""
    match error:
        case InputError():
            return f"Lỗi: {error}", 2
        case GeminiHTTPError():
            detail = f"(HTTP {error.status}): {_snip(error.message, key)}"
            # Order from spec 001b, section 7; retryable codes never reach here.
            if error.status == 400 and error.key_invalid:
                hint = KEY_HINT
            elif error.status == PAYMENT_REQUIRED_STATUS or error.failed_precondition:
                hint = BILLING_HINT
            else:
                hint = HINTS.get(error.status)
            if hint:
                return f"Lỗi từ Gemini {detail} {hint}", 2
            if error.status >= 500:
                return f"Lỗi từ Gemini {detail}", 3
            return f"Lỗi chương trình: Gemini từ chối request {detail}", 1
        case GeminiUnavailable():
            attempts = len(RETRY_DELAYS) + 1
            last = _snip(error.last, key)
            message = f"Lỗi: Gemini không phản hồi sau {attempts} lần thử ({last})"
            if error.rate_limited:
                message += f" {RATE_LIMIT_HINT}"
            return message, 3
        case GeminiRetryTooLong():
            return (
                f"Lỗi từ Gemini (HTTP {RATE_LIMIT_STATUS}):"
                f" {_snip(error.message, key)}"
                f" Gemini đề nghị chờ {error.seconds}s; hãy thử lại sau."
                f" {RATE_LIMIT_HINT}",
                3,
            )
        case GeminiNoReply():
            return (
                f"Lỗi: Gemini không gửi gì trong {READ_TIMEOUT_SECONDS}s"
                f" (đã thử {error.attempts} lần)."
                " Không thử lại để tránh chờ lâu và bị tính phí lại.",
                3,
            )
        case GeminiDisconnected():
            return (
                "Lỗi: mất kết nối với Gemini khi đang chờ trả lời"
                f" (sau {error.attempts} lần thử)."
                " Không thử lại để tránh bị tính phí nhiều lần.",
                3,
            )
        case BlockedError():
            return "Lỗi: phản hồi bị chặn" + _in_parens(error.reason), 4
        case TruncatedError():
            return "Lỗi: phản hồi bị cắt vì hết giới hạn token", 4
        case MalformedError():
            message = "Lỗi: phản hồi của model không đúng định dạng"
            return message + _in_parens(error.finish_reason), 4
        case _:
            detail = _snip(str(error), key)
            return f"Lỗi không mong đợi: {type(error).__name__}: {detail}", 1


def _ask(
    words: Sequence[str],
    *,
    key: str,
    env: Mapping[str, str],
    ask: Callable[..., Reply],
    err: Callable[[str], None],
) -> int:
    if not key:
        raise InputError(
            "chưa có GEMINI_API_KEY. Copy .env.example thành .env rồi điền key."
        )
    question = unicodedata.normalize("NFC", " ".join(words)).strip()
    if not question:
        raise InputError("câu hỏi rỗng.")
    if len(question) > MAX_QUESTION_LENGTH:
        raise InputError(
            f"câu hỏi dài {len(question)} ký tự, tối đa {MAX_QUESTION_LENGTH}."
        )
    model = env.get("GEMINI_MODEL", "").strip() or DEFAULT_MODEL

    reply = ask(question, model=model, key=key, log=err)

    usage = asdict(reply.usage)
    output = reply.answer.model_dump() | {"model": reply.model, "usage": usage}
    print(_mask(json.dumps(output, ensure_ascii=False), key))
    missing = [name for name, value in usage.items() if value is None]
    if missing:
        err(f"Cảnh báo: API không trả số token: {', '.join(missing)}")
    return 0


def main(
    argv: Sequence[str], *, env: Mapping[str, str], ask: Callable[..., Reply]
) -> int:
    """Run the CLI; `ask` has the signature of gemini.ask without send and sleep."""
    try:
        args = _parser().parse_args(argv)
    except SystemExit as exit_:
        # argparse has already printed usage to stderr: 2 for bad syntax, 0 for -h.
        return int(exit_.code or 0)

    if args.command == "corpus":
        # Before the key is read: building the corpus uses neither env nor ask.
        return build_corpus()

    key = env.get("GEMINI_API_KEY", "").strip()

    def err(line: str) -> None:
        # Every stderr line goes through here, retry log included.
        print(_mask(line, key), file=sys.stderr)

    try:
        return _ask(args.question, key=key, env=env, ask=ask, err=err)
    except KeyboardInterrupt:
        err("Đã hủy")
        return 130
    except Exception as error:
        message, code = _describe(error, key)
        err(message)
        return code


def run() -> None:
    """Console script `lla`: the only place that builds a real HTTP client."""
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    with httpx.Client(timeout=make_timeout()) as client:
        ask = functools.partial(gemini_ask, send=client.send, sleep=time.sleep)
        code = main(sys.argv[1:], env=os.environ, ask=ask)
    sys.exit(code)
