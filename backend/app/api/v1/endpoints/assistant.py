"""City assistant endpoints: availability status and grounded chat."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.schemas.assistant import (
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantStatusResponse,
)
from app.schemas.common import ErrorResponse
from app.services.assistant_service import (
    MAX_USER_CHARS,
    AssistantRateLimitError,
    AssistantService,
    get_assistant_service,
)

router = APIRouter(prefix="/assistant", tags=["assistant"])

_RESPONSES = {
    422: {"model": ErrorResponse, "description": "The question is empty, too long, or malformed."},
    429: {"model": ErrorResponse, "description": "Too many questions from this visitor."},
    503: {"model": ErrorResponse, "description": "The city assistant is switched off."},
}


def _error(status_code: int, error_code: str, message: str) -> JSONResponse:
    payload = ErrorResponse(error_code=error_code, message=message, detail=None)
    return JSONResponse(status_code=status_code, content=payload.model_dump())


@router.get("/status", response_model=AssistantStatusResponse)
def assistant_status(
    service: AssistantService = Depends(get_assistant_service),
) -> AssistantStatusResponse:
    """Report whether the assistant is configured; the rest of the site is unaffected."""
    return AssistantStatusResponse(enabled=service.is_enabled())


@router.post("/chat", response_model=AssistantChatResponse, responses=_RESPONSES)
def assistant_chat(
    payload: AssistantChatRequest,
    request: Request,
    service: AssistantService = Depends(get_assistant_service),
) -> AssistantChatResponse | JSONResponse:
    """Answer a question from this project's own data only."""
    if not service.is_enabled():
        return _error(
            503,
            "ASSISTANT_DISABLED",
            "The city assistant is not available right now.",
        )

    messages = payload.messages
    if not messages:
        return _error(422, "EMPTY_MESSAGE", "Type a question to get started.")
    if messages[-1].role != "user":
        return _error(422, "INVALID_REQUEST", "The last message must be a question.")
    for message in messages:
        if message.role != "user":
            continue
        text = message.content.strip()
        if not text:
            return _error(422, "EMPTY_MESSAGE", "Type a question to get started.")
        if len(text) > MAX_USER_CHARS:
            return _error(
                422,
                "MESSAGE_TOO_LONG",
                f"Please keep each question under {MAX_USER_CHARS} characters.",
            )

    client_key = request.client.host if request.client else "anonymous"
    try:
        answer = service.chat(
            payload.area_id,
            [{"role": message.role, "content": message.content} for message in messages],
            client_key,
        )
    except AssistantRateLimitError:
        return _error(
            429,
            "ASSISTANT_RATE_LIMITED",
            "You have asked several questions already. Please try again in a minute.",
        )
    return AssistantChatResponse(answer=answer.answer)
