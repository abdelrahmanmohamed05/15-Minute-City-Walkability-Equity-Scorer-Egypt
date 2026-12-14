"""Request and response contracts for the city assistant."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AssistantMessage(BaseModel):
    """One chat turn.

    The role is restricted to ``user`` and ``assistant`` so a client can never
    inject a ``system`` or ``tool`` turn; FastAPI rejects anything else with 422.
    Length is checked in the endpoint so the refusal message stays friendly.
    """

    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str


class AssistantChatRequest(BaseModel):
    """Body of ``POST /api/v1/assistant/chat``."""

    model_config = ConfigDict(extra="forbid")

    area_id: str | None = Field(default=None, max_length=64)
    messages: list[AssistantMessage] = Field(default_factory=list, max_length=10)


class AssistantStatusResponse(BaseModel):
    """Whether the floating assistant should be shown to visitors."""

    enabled: bool


class AssistantChatResponse(BaseModel):
    """The assistant's answer. It never says which provider produced it."""

    answer: str
