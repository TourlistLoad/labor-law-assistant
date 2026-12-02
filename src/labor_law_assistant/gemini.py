"""Gemini adapter: the only module that knows httpx and the REST format."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from labor_law_assistant.prompts import SYSTEM_INSTRUCTION

DEFAULT_MODEL = "gemini-3.6-flash"
# Thought tokens count toward this limit, so it leaves room for thinking.
MAX_OUTPUT_TOKENS = 8192
API_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)
SAFETY_REASONS = frozenset(
    {"SAFETY", "RECITATION", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII"}
)
# Also used for write and pool.
CONNECT_TIMEOUT_SECONDS = 10
# Seconds without receiving a byte, not the total time of an attempt.
READ_TIMEOUT_SECONDS = 60
# One delay per retry: 3 retries, 4 attempts in total.
RETRY_DELAYS = (1, 2, 4)
RETRYABLE_STATUSES = frozenset({408, 429, 500, 502, 503, 504})
# The request has not reached Gemini, or was not fully sent: nothing was billed.
RETRYABLE_TRANSPORT = (
    httpx.ConnectError,
    httpx.ConnectTimeout,
    httpx.WriteError,
    httpx.WriteTimeout,
    httpx.PoolTimeout,
    httpx.ProxyError,
)
# The program built a bad request that never left this machine: a bug.
LOCAL_TRANSPORT = (httpx.UnsupportedProtocol, httpx.LocalProtocolError)


class Answer(BaseModel):
    # strict: lax mode would turn "true" into True instead of rejecting it.
    model_config = ConfigDict(strict=True, extra="ignore")

    answer: str
    in_scope: bool
    confidence: Literal["high", "medium", "low"]

    @field_validator("answer")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("answer is blank")
        return value


@dataclass(frozen=True)
class Usage:
    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None


@dataclass(frozen=True)
class Reply:
    answer: Answer
    model: str
    usage: Usage


class BlockedError(Exception):
    def __init__(self, reason: str | None) -> None:
        super().__init__(reason)
        self.reason = reason


class TruncatedError(Exception):
    pass


class MalformedError(Exception):
    def __init__(self, finish_reason: str | None) -> None:
        super().__init__(finish_reason)
        self.finish_reason = finish_reason


class GeminiHTTPError(Exception):
    def __init__(self, status: int, message: str, key_invalid: bool) -> None:
        super().__init__(f"HTTP {status}: {message}")
        self.status = status
        self.message = message
        self.key_invalid = key_invalid


class GeminiUnavailable(Exception):
    def __init__(self, last: str) -> None:
        super().__init__(last)
        self.last = last


class GeminiNoReply(Exception):
    """ReadTimeout: the request reached Gemini, so it is not sent again."""

    def __init__(self, attempts: int) -> None:
        super().__init__(attempts)
        self.attempts = attempts


class GeminiDisconnected(Exception):
    """Connection lost after the request may have reached Gemini."""

    def __init__(self, attempts: int) -> None:
        super().__init__(attempts)
        self.attempts = attempts


def make_timeout() -> httpx.Timeout:
    return httpx.Timeout(CONNECT_TIMEOUT_SECONDS, read=READ_TIMEOUT_SECONDS)


def build_request(question: str, *, model: str, key: str) -> httpx.Request:
    return httpx.Request(
        "POST",
        API_URL.format(model=model),
        headers={"x-goog-api-key": key},
        json={
            "systemInstruction": {"parts": [{"text": SYSTEM_INSTRUCTION}]},
            "contents": [{"role": "user", "parts": [{"text": question}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": Answer.model_json_schema(),
                "maxOutputTokens": MAX_OUTPUT_TOKENS,
            },
        },
    )


def parse_response(response: httpx.Response, *, model: str) -> Reply:
    try:
        body: dict[str, Any] = response.json()
    except ValueError:
        raise MalformedError(None) from None

    block_reason = body.get("promptFeedback", {}).get("blockReason")
    if block_reason:
        raise BlockedError(block_reason)
    candidates = body.get("candidates")
    if not candidates:
        raise BlockedError(None)

    candidate = candidates[0]
    finish_reason = candidate.get("finishReason")
    if finish_reason in SAFETY_REASONS:
        raise BlockedError(finish_reason)
    if finish_reason == "MAX_TOKENS":
        raise TruncatedError()
    if finish_reason not in (None, "STOP"):
        raise MalformedError(finish_reason)

    parts = candidate.get("content", {}).get("parts", [])
    text = "".join(part.get("text", "") for part in parts if not part.get("thought"))
    try:
        answer = Answer.model_validate_json(text)
    except ValidationError:
        raise MalformedError(finish_reason) from None

    usage = body.get("usageMetadata", {})
    return Reply(
        answer=answer,
        model=body.get("modelVersion") or model,
        usage=Usage(
            input_tokens=usage.get("promptTokenCount"),
            output_tokens=usage.get("candidatesTokenCount"),
            total_tokens=usage.get("totalTokenCount"),
        ),
    )


def _http_error(response: httpx.Response) -> GeminiHTTPError:
    try:
        body = response.json()
    except ValueError:
        body = None
    error = body.get("error", {}) if isinstance(body, dict) else {}
    details = error.get("details", [])
    return GeminiHTTPError(
        status=response.status_code,
        message=error.get("message") or response.reason_phrase,
        key_invalid=any(d.get("reason") == "API_KEY_INVALID" for d in details),
    )


def retry_reason(error: Exception) -> str | None:
    """Return the reason shown in the retry log, or None if not retryable."""
    if isinstance(error, GeminiHTTPError):
        return f"HTTP {error.status}" if error.status in RETRYABLE_STATUSES else None
    if not isinstance(error, RETRYABLE_TRANSPORT):
        return None
    if isinstance(error, httpx.TimeoutException):
        return f"hết thời gian kết nối {CONNECT_TIMEOUT_SECONDS}s"
    return "lỗi kết nối"


def ask(
    question: str,
    *,
    model: str,
    key: str,
    send: Callable[[httpx.Request], httpx.Response],
    sleep: Callable[[float], None],
    log: Callable[[str], None],
) -> Reply:
    request = build_request(question, model=model, key=key)
    retries = 0
    # The only retry loop in the program.
    while True:
        try:
            response = send(request)
            if response.is_error:
                raise _http_error(response)
        except (GeminiHTTPError, httpx.TransportError) as error:
            reason = retry_reason(error)
            if reason is None:
                if isinstance(error, httpx.ReadTimeout):
                    raise GeminiNoReply(retries + 1) from error
                if isinstance(error, httpx.TransportError) and not isinstance(
                    error, LOCAL_TRANSPORT
                ):
                    raise GeminiDisconnected(retries + 1) from error
                raise
            if retries == len(RETRY_DELAYS):
                last = str(error) if isinstance(error, GeminiHTTPError) else reason
                raise GeminiUnavailable(last) from error
            delay = RETRY_DELAYS[retries]
            retries += 1
            log(f"Đang thử lại ({retries}/{len(RETRY_DELAYS)}) sau {delay}s: {reason}")
            sleep(delay)
        else:
            # Outside the try: a bad response is never retried.
            return parse_response(response, model=model)
