from pathlib import Path
from time import time
from typing import Annotated, Any, Literal
from uuid import uuid4

import litellm
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from openai import APIError as ProviderAPIError
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models_config import DataClass, ModelsConfig, load_models_config
from app.routing import resolve_alias
from app.security import require_gateway_key

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")
litellm.turn_off_message_logging = True
litellm.set_verbose = False
ModelsConfigDependency = Annotated[ModelsConfig, Depends(load_models_config)]

app = FastAPI(
    dependencies=[Depends(require_gateway_key)],
    docs_url=None,
    openapi_url=None,
    redoc_url=None,
)


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["system", "developer", "user", "assistant", "tool"]
    content: str

    @field_validator("content", mode="before")
    @classmethod
    def normalize_content(cls, value: object) -> str:
        if isinstance(value, str):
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


class ChatCompletionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str
    messages: list[ChatMessage] = Field(min_length=1)
    stream: bool = False
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, gt=0)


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


@app.post("/v1/chat/completions", response_model=None)
def create_chat_completion(
    body: ChatCompletionRequest,
    config: ModelsConfigDependency,
    x_data_class: Annotated[str | None, Header(alias="X-Data-Class")] = None,
) -> dict[str, Any] | JSONResponse:
    data_class: DataClass = (
        x_data_class
        if x_data_class in {"public", "internal", "private"}
        else "private"
    )

    if body.stream:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=openai_error(
                "Streaming is not supported by this endpoint.",
                "invalid_request_error",
                "stream_not_supported",
                "stream",
            ),
        )

    target = resolve_alias(config, body.model, data_class)
    completion_options: dict[str, Any] = {
        "model": f"{target.provider}/{target.model}",
        "messages": [message.model_dump() for message in body.messages],
        "api_base": target.base_url,
        "stream": False,
    }
    if body.temperature is not None:
        completion_options["temperature"] = body.temperature
    if body.max_tokens is not None:
        completion_options["max_tokens"] = body.max_tokens

    try:
        response = litellm.completion(**completion_options)
    except (ProviderAPIError, litellm.exceptions.APIError) as exc:
        del exc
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
    choices = response_data.get("choices", [])
    if not choices:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content=openai_error(
                "The model provider returned an invalid response.",
                "provider_error",
                "invalid_provider_response",
            ),
        )

    return {
        "id": response_data.get("id", f"chatcmpl-{uuid4().hex}"),
        "object": "chat.completion",
        "created": response_data.get("created", int(time())),
        "model": body.model,
        "choices": choices,
        "usage": response_data.get("usage"),
    }
