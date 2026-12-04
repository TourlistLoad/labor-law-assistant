"""Gemini adapter: the only module that knows httpx and the REST format."""

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from labor_law_assistant.prompts import SYSTEM_INSTRUCTION

DEFAULT_MODEL = "gemini-3.6-flash"
# Thought tokens count toward this limit. Measured 27/11 and 02/12: ~550-1050 thinking
# + ~400 answer tokens, so 8192 gives ~8x headroom. Raising it raises the worst-case
# cost per call and the time to first byte (non-streaming call, read timeout 60s).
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
RATE_LIMIT_STATUS = 429
# A longer suggested wait stops the command instead of keeping it waiting.
MAX_RETRY_AFTER_SECONDS = 30
RETRY_INFO_TYPE = "type.googleapis.com/google.rpc.RetryInfo"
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
    def __init__(
        self,
        status: int,
        message: str,
        key_invalid: bool,
        retry_after: int | None = None,
        failed_precondition: bool = False,
    ) -> None:
        super().__init__(f"HTTP {status}: {message}")
        self.status = status
        self.message = message
        self.key_invalid = key_invalid
        # Seconds the server suggests waiting, rounded up; None if absent or unreadable.
        self.retry_after = retry_after
        # error.status is FAILED_PRECONDITION: billing or region, any HTTP code.
        self.failed_precondition = failed_precondition


class GeminiUnavailable(Exception):
    def __init__(self, last: str, rate_limited: bool = False) -> None:
        super().__init__(last)
        self.last = last
        # The last attempt failed with 429.
        self.rate_limited = rate_limited


class GeminiRetryTooLong(Exception):
    """429 whose suggested wait is above MAX_RETRY_AFTER_SECONDS."""

    def __init__(self, message: str, seconds: int) -> None:
        super().__init__(message)
        self.message = message
        self.seconds = seconds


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
        retry_after=_retry_after(details, response.headers),
        failed_precondition=error.get("status") == "FAILED_PRECONDITION",
    )


def _seconds(text: object) -> int | None:
    """Whole seconds rounded up, or None unless text is a finite positive number."""
    if not isinstance(text, str):
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    if not math.isfinite(value) or value <= 0:
        return None
    return math.ceil(value)


def _retry_after(details: list[Any], headers: httpx.Headers) -> int | None:
    """First readable suggestion: retryDelay ("6.2s"), then Retry-After."""
    for detail in details:
        if detail.get("@type") != RETRY_INFO_TYPE:
            continue
        delay = detail.get("retryDelay")
        if isinstance(delay, str) and delay.endswith("s"):
            seconds = _seconds(delay.removesuffix("s"))
            if seconds is not None:
                return seconds
    return _seconds(headers.get("Retry-After"))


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
            # Only 429 uses the server's suggestion; 408 and 5xx keep RETRY_DELAYS.
            rate_limited = False
            retry_after = None
            if isinstance(error, GeminiHTTPError) and error.status == RATE_LIMIT_STATUS:
                rate_limited = True
                retry_after = error.retry_after
                # Checked before running out of attempts.
                if retry_after is not None and retry_after > MAX_RETRY_AFTER_SECONDS:
                    raise GeminiRetryTooLong(error.message, retry_after) from error
            if retries == len(RETRY_DELAYS):
                last = str(error) if isinstance(error, GeminiHTTPError) else reason
                raise GeminiUnavailable(last, rate_limited=rate_limited) from error
            # Values <= 0 were already rejected, so `or` is safe.
            delay = retry_after or RETRY_DELAYS[retries]
            retries += 1
            log(f"Đang thử lại ({retries}/{len(RETRY_DELAYS)}) sau {delay}s: {reason}")
            sleep(delay)
        else:
            # Outside the try: a bad response is never retried.
            return parse_response(response, model=model)
