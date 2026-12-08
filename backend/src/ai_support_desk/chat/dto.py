import json
from dataclasses import dataclass, field
from threading import Lock
from typing import Literal

from ai_support_desk.llm import Message
from ai_support_desk.tools import ToolAuditRecord


@dataclass(frozen=True, slots=True)
class ChatReply:
    text: str
    model: str
    session_id: str
    prompt_id: str
    prompt_version: str
    elapsed_seconds: float
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    response_id: str
    response_ids: tuple[str, ...]
    tool_calls_count: int
    tool_names: tuple[str, ...]
    requires_confirmation: bool
    history_messages: int
    context_history_messages: int
    removed_history_messages: int
    estimated_prompt_tokens: int
    summary_updated: bool = False
    has_summary: bool = False


@dataclass(slots=True)
class ChatSession:
    messages: list[Message] = field(default_factory=list)
    summary: str | None = None
    pending_confirmation_id: str | None = None
    lock: Lock = field(default_factory=Lock)

    def to_json(self) -> str:
        data = {
            "messages": self.messages,
            "summary": self.summary,
            "pending_confirmation_id": self.pending_confirmation_id,
        }
        return json.dumps(data)

    @staticmethod
    def from_json(json_data: str) -> ChatSession:
        data = json.loads(json_data)
        return ChatSession(**data)


@dataclass(frozen=True, slots=True)
class ChatHistoryMessage:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True, slots=True)
class ChatSessionSnapshot:
    session_id: str
    messages: tuple[ChatHistoryMessage, ...]
    history_messages: int
    has_summary: bool
    pending_confirmation: bool


@dataclass(frozen=True, slots=True)
class ChatTextDelta:
    text: str


@dataclass(frozen=True, slots=True)
class ChatStreamCompleted:
    result: ChatReply


@dataclass(frozen=True, slots=True)
class ToolActionReply:
    text: str
    audit: ToolAuditRecord


type ChatStreamEvent = ChatTextDelta | ChatStreamCompleted
