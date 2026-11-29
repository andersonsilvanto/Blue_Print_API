import asyncio
import json
import logging
from collections.abc import AsyncIterator, Iterable, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter, time
from typing import Annotated, Any, Literal
from uuid import uuid4

import litellm
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from openai import APIError as ProviderAPIError
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.models_config import (
    DataClass,
    ModelsConfig,
    get_telemetry_retention_days,
    load_models_config,
)
from app.routing import resolve_alias
from app.security import require_gateway_key
from app.telemetry import TelemetryStore, TelemetryStoreError
from app.telemetry.store import (
    TelemetryErrorCode,
    TelemetryResult,
    purge_expired_telemetry,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
logger = logging.getLogger(__name__)
telemetry_store = TelemetryStore(
    PROJECT_ROOT / "data" / "telemetry.sqlite3",
    allowed_root=PROJECT_ROOT,
)
load_dotenv(PROJECT_ROOT / ".env")
litellm.turn_off_message_logging = True
litellm.set_verbose = False
ModelsConfigDependency = Annotated[ModelsConfig, Depends(load_models_config)]


async def _purge_expired_telemetry_on_startup() -> None:
    try:
        retention_days = get_telemetry_retention_days()
        await asyncio.to_thread(purge_expired_telemetry, retention_days)
    except Exception:
        logger.warning(
            "Telemetry retention cleanup failed during startup.",
            exc_info=True,
        )


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    application.state.telemetry_purge_task = asyncio.create_task(
        _purge_expired_telemetry_on_startup()
    )
    yield


app = FastAPI(
    dependencies=[Depends(require_gateway_key)],
    docs_url=None,
    openapi_url=None,
    redoc_url=None,
    lifespan=lifespan,
)


class ToolCallFunction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    arguments: str


class MessageToolCall(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    type: Literal["function"]
    function: ToolCallFunction


class ToolFunctionDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    description: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    strict: bool | None = None


class ChatTool(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["function"]
    function: ToolFunctionDefinition


class ToolChoiceFunction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)


class NamedToolChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["function"]
    function: ToolChoiceFunction


class StreamOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    include_usage: bool = False


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["system", "developer", "user", "assistant", "tool"]
    content: str | None
    name: str | None = None
    tool_call_id: str | None = Field(default=None, min_length=1)
    tool_calls: list[MessageToolCall] | None = None

    @field_validator("content", mode="before")
    @classmethod
    def normalize_content(cls, value: object) -> str | None:
        if value is None or isinstance(value, str):
            return value

        if not isinstance(value, list) or not value:
            raise ValueError(
                "Message content must be a string or a non-empty list of text parts."
            )

        text_parts: list[str] = []
        for part in value:
            if (
                not isinstance(part, dict)
                or set(part) != {"type", "text"}
                or part.get("type") != "text"
                or not isinstance(part.get("text"), str)
            ):
                raise ValueError(
                    "Each content part must contain only type='text' and string text."
                )
            text_parts.append(part["text"])

        return "".join(text_parts)

    @model_validator(mode="after")
    def validate_tool_message_fields(self) -> "ChatMessage":
        if self.tool_calls and self.role != "assistant":
            raise ValueError("Only assistant messages may contain tool_calls.")
        if self.tool_call_id is not None and self.role != "tool":
            raise ValueError("tool_call_id is only valid on tool messages.")
        if self.role == "tool" and self.tool_call_id is None:
            raise ValueError("Tool messages require tool_call_id.")
        if self.content is None and not (self.role == "assistant" and self.tool_calls):
            raise ValueError("Only assistant tool-call messages may omit content.")
        return self


class ChatCompletionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str
    messages: list[ChatMessage] = Field(min_length=1)
    stream: bool = False
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, gt=0)
    reasoning_effort: Literal["low", "medium", "high"] | None = None
    stream_options: StreamOptions | None = None
    tools: list[ChatTool] | None = None
    tool_choice: Literal["none", "auto", "required"] | NamedToolChoice | None = None

    @model_validator(mode="after")
    def validate_tool_choice(self) -> "ChatCompletionRequest":
        if self.tool_choice is not None and not self.tools:
            raise ValueError("tool_choice requires at least one tool.")
        return self


def openai_error(
    message: str,
    error_type: str,
    code: str,
    param: str | None = None,
) -> dict[str, Any]:
    return {
        "error": {
            "message": message,
            "type": error_type,
            "param": param,
            "code": code,
        }
    }


@app.exception_handler(RequestValidationError)
async def request_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    del request
    content_error = any(
        "content" in error.get("loc", ()) for error in exc.errors()
    )
    message = (
        "Message content must be a string or a non-empty list of text parts."
        if content_error
        else "The request payload is invalid."
    )
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content=openai_error(
            message,
            "invalid_request_error",
            "invalid_request",
        ),
    )


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    del request
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        content = exc.detail
    else:
        content = openai_error(
            str(exc.detail),
            "authentication_error"
            if exc.status_code == status.HTTP_401_UNAUTHORIZED
            else "service_unavailable",
            "authentication_error"
            if exc.status_code == status.HTTP_401_UNAUTHORIZED
            else "request_failed",
        )
    return JSONResponse(
        status_code=exc.status_code,
        content=content,
        headers=exc.headers,
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/v1/models")
def list_models(config: ModelsConfigDependency) -> dict[str, Any]:
    return {
        "object": "list",
        "data": [
            {"id": alias, "object": "model", "created": 0, "owned_by": "orquestrador"}
            for alias in config.aliases
        ],
    }


def _usage_token_counts(usage: object) -> dict[str, int]:
    if not isinstance(usage, dict):
        return {}
    return {
        field: usage[field]
        for field in ("prompt_tokens", "completion_tokens", "total_tokens")
        if type(usage.get(field)) is int and usage[field] >= 0
    }


def _telemetry_error_response() -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content=openai_error(
            "Operational telemetry is unavailable; the request cannot be completed.",
            "service_unavailable",
            "telemetry_unavailable",
        ),
    )


def _record_telemetry_result(
    event_id: int,
    started_at: float,
    event_status: Literal["success", "error"],
    error_code: TelemetryErrorCode | None = None,
    token_counts: dict[str, int] | None = None,
) -> bool:
    try:
        telemetry_store.finish_event(
            event_id,
            TelemetryResult(
                latency_ms=max(0, int((perf_counter() - started_at) * 1000)),
                status=event_status,
                attempts=1,
                error_code=error_code,
                **(token_counts or {}),
            ),
        )
    except TelemetryStoreError:
        return False
    return True


def _stream_chat_chunks(
    response: Iterable[Any],
    model_alias: str,
    event_id: int,
    started_at: float,
) -> Iterator[str]:
    stream_id = f"chatcmpl-{uuid4().hex}"
    created = int(time())
    event_status: Literal["success", "error"] = "error"
    error_code: TelemetryErrorCode | None = "invalid_provider_response"
    token_counts: dict[str, int] = {}
    telemetry_failed = False
    try:
        for chunk in response:
            if isinstance(chunk, dict):
                payload = dict(chunk)
            elif hasattr(chunk, "model_dump"):
                payload = chunk.model_dump(exclude_none=True, mode="json")
            elif hasattr(chunk, "dict"):
                payload = chunk.dict(exclude_none=True)
            else:
                raise TypeError("The model provider returned an invalid stream chunk.")
            if not isinstance(payload, dict):
                raise TypeError("The model provider returned an invalid stream chunk.")

            payload.setdefault("id", stream_id)
            payload.setdefault("object", "chat.completion.chunk")
            payload.setdefault("created", created)
            payload["model"] = model_alias
            token_counts.update(_usage_token_counts(payload.get("usage")))
            yield f"data: {json.dumps(payload, separators=(',', ':'), ensure_ascii=False)}\n\n"
        event_status = "success"
        error_code = None
    except GeneratorExit:
        error_code = "stream_interrupted"
        raise
    except (ProviderAPIError, litellm.exceptions.APIError):
        error_code = "provider_unavailable"
        error = openai_error(
            "The local model provider is unavailable.",
            "service_unavailable",
            "provider_unavailable",
        )
        yield f"data: {json.dumps(error, separators=(',', ':'))}\n\n"
    except (TypeError, ValueError, RuntimeError):
        error_code = "invalid_provider_response"
        error = openai_error(
            "The model provider returned an invalid response.",
            "provider_error",
            "invalid_provider_response",
        )
        yield f"data: {json.dumps(error, separators=(',', ':'))}\n\n"
    finally:
        close = getattr(response, "close", None)
        if callable(close):
            try:
                close()
            except (TypeError, ValueError, RuntimeError):
                if event_status == "success":
                    event_status = "error"
                    error_code = "invalid_provider_response"
        telemetry_failed = not _record_telemetry_result(
            event_id,
            started_at,
            event_status,
            error_code,
            token_counts,
        )
    if telemetry_failed:
        error = openai_error(
            "Operational telemetry could not be recorded.",
            "service_unavailable",
            "telemetry_unavailable",
        )
        yield f"data: {json.dumps(error, separators=(',', ':'))}\n\n"
    yield "data: [DONE]\n\n"


@app.post("/v1/chat/completions", response_model=None)
def create_chat_completion(
    body: ChatCompletionRequest,
    config: ModelsConfigDependency,
    x_data_class: Annotated[str | None, Header(alias="X-Data-Class")] = None,
) -> dict[str, Any] | JSONResponse | StreamingResponse:
    data_class: DataClass = (
        x_data_class
        if x_data_class in {"public", "internal", "private"}
        else "private"
    )

    target = resolve_alias(config, body.model, data_class)
    uses_tools = bool(body.tools) or any(message.tool_calls for message in body.messages)
    provider_model = (
        f"ollama_chat/{target.model}"
        if target.provider == "ollama" and uses_tools
        else f"{target.provider}/{target.model}"
    )
    messages: list[dict[str, Any]] = []
    for message in body.messages:
        serialized_message = message.model_dump(exclude_none=True)
        if message.role == "assistant" and message.tool_calls and message.content is None:
            serialized_message["content"] = None
        messages.append(serialized_message)

    completion_options: dict[str, Any] = {
        "model": provider_model,
        "messages": messages,
        "api_base": target.base_url,
        "stream": body.stream,
    }
    if body.temperature is not None:
        completion_options["temperature"] = body.temperature
    if body.max_tokens is not None:
        completion_options["max_tokens"] = body.max_tokens
    if body.reasoning_effort is not None and target.provider != "ollama":
        completion_options["reasoning_effort"] = body.reasoning_effort
    if body.tools is not None:
        completion_options["tools"] = [
            tool.model_dump(exclude_none=True) for tool in body.tools
        ]
    if body.tool_choice is not None:
        completion_options["tool_choice"] = (
            body.tool_choice.model_dump(exclude_none=True)
            if isinstance(body.tool_choice, NamedToolChoice)
            else body.tool_choice
        )
    if body.stream_options is not None and body.stream:
        completion_options["stream_options"] = body.stream_options.model_dump(exclude_none=True)

    try:
        event_id = telemetry_store.start_event(
            provider=target.provider,
            model=target.model,
            alias=body.model,
            data_class=data_class,
        )
    except TelemetryStoreError:
        return _telemetry_error_response()
    started_at = perf_counter()

    if body.stream:
        try:
            response = litellm.completion(**completion_options)
        except (ProviderAPIError, litellm.exceptions.APIError):
            if not _record_telemetry_result(
                event_id, started_at, "error", "provider_unavailable"
            ):
                return _telemetry_error_response()
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content=openai_error(
                    "The local model provider is unavailable.",
                    "service_unavailable",
                    "provider_unavailable",
                ),
            )
        return StreamingResponse(
            _stream_chat_chunks(response, body.model, event_id, started_at),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    try:
        response = litellm.completion(**completion_options)
    except (ProviderAPIError, litellm.exceptions.APIError):
        if not _record_telemetry_result(
            event_id, started_at, "error", "provider_unavailable"
        ):
            return _telemetry_error_response()
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=openai_error(
                "The local model provider is unavailable.",
                "service_unavailable",
                "provider_unavailable",
            ),
        )

    response_data = (
        response.model_dump(exclude_none=True)
        if hasattr(response, "model_dump")
        else response
    )
    choices = response_data.get("choices", []) if isinstance(response_data, dict) else []
    if not isinstance(choices, list) or not choices:
        if not _record_telemetry_result(
            event_id, started_at, "error", "invalid_provider_response"
        ):
            return _telemetry_error_response()
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content=openai_error(
                "The model provider returned an invalid response.",
                "provider_error",
                "invalid_provider_response",
            ),
        )

    if not _record_telemetry_result(
        event_id,
        started_at,
        "success",
        token_counts=_usage_token_counts(response_data.get("usage")),
    ):
        return _telemetry_error_response()

    return {
        "id": response_data.get("id", f"chatcmpl-{uuid4().hex}"),
        "object": "chat.completion",
        "created": response_data.get("created", int(time())),
        "model": body.model,
        "choices": choices,
        "usage": response_data.get("usage"),
    }
