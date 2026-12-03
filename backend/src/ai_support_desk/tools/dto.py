from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from re import fullmatch
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

if TYPE_CHECKING:
    from ai_support_desk.llm import ToolCall


class ToolAccess(StrEnum):
    READ_ONLY = "read_only"
    WRITE = "write"


@dataclass(frozen=True, slots=True)
class RegisteredTool[ArgumentsT: BaseModel, ResultT: BaseModel]:
    name: str
    description: str
    arguments_model: type[ArgumentsT]
    handler: Callable[[ArgumentsT], ResultT]
    tool_access: ToolAccess = ToolAccess.READ_ONLY
    timeout_seconds: float = 2.0

    def __post_init__(self) -> None:
        if fullmatch(r"[a-z][a-z0-9_]{0,63}", self.name) is None:
            raise ValueError(
                "Имя инструмента должно начинаться "
                "с буквы и содержать только "
                "строчные буквы, цифры и _."
            )

        if not self.description.strip():
            raise ValueError("Описание инструмента не должно быть пустым.")

        if self.timeout_seconds <= 0:
            raise ValueError("Timeout инструмента должен быть больше нуля.")

    def to_api_schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description.strip(),
                "strict": True,
                "parameters": self.arguments_model.model_json_schema(),
            },
        }


class ToolExecutionStatus(StrEnum):
    SUCCESS = "success"
    BUSINESS_ERROR = "business_error"
    REJECTED = "rejected"
    TIMEOUT = "timeout"
    TECHNICAL_ERROR = "technical_error"
    CONFIRMATION_REQUIRED = "confirmation_required"
    CANCELLED = "cancelled"


@dataclass(frozen=True, slots=True)
class ToolAuditRecord:
    call_id: str
    tool_name: str
    started_at: str
    duration_seconds: float
    status: ToolExecutionStatus
    error_code: str | None


@dataclass(frozen=True, slots=True)
class ToolExecutionResult:
    content: str
    audit: ToolAuditRecord


@dataclass(frozen=True, slots=True)
class ToolLoopResult:
    text: str
    model: str
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    response_ids: tuple[str, ...]
    model_steps: int
    tool_calls_count: int
    tool_names: tuple[str, ...]
    audit_records: tuple[ToolAuditRecord, ...]
    confirmation: ToolConfirmationRequest | None


@dataclass(frozen=True, slots=True)
class ToolConfirmationRequest:
    confirmation_id: str
    tool_name: str
    arguments_json: str


@dataclass(frozen=True, slots=True)
class _PendingToolExecution:
    tool_call: ToolCall
    tool: RegisteredTool[Any, Any]
    arguments: BaseModel
