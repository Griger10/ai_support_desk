from collections.abc import Generator

from ai_support_desk.llm import (
    Message,
    ToolLoopStreamEvent,
    ToolLoopStreamCompleted,
    ToolLoopTextDelta,
)
from ai_support_desk.tools import ToolLoopResult, ToolLoopError


class FakeToolLoop:
    def __init__(self) -> None:
        self.calls: list[list[Message]] = []

    def stream(self, messages: list[Message]) -> Generator[ToolLoopStreamEvent]:
        self.calls.append(messages)
        parts = ("Ваш заказ ", "находится в пути.")

        for part in parts:
            yield ToolLoopTextDelta(text=part)

        yield ToolLoopStreamCompleted(
            result=ToolLoopResult(
                text="".join(parts),
                model="fake-model",
                prompt_tokens=10,
                completion_tokens=5,
                total_tokens=15,
                response_ids=("fake-response-id",),
                model_steps=1,
                tool_calls_count=0,
                tool_names=(),
                audit_records=(),
                confirmation=None,
            )
        )


class FailingAfterDeltaToolLoop:
    def stream(self, messages: list[Message]) -> Generator[ToolLoopStreamEvent]:
        yield ToolLoopTextDelta(text="Начало ответа")
        raise ToolLoopError("Искусственный сбой")


class UnusedSummaryService:
    def summarize(self, previous_summary: str | None, messages: list[Message]) -> str:
        raise AssertionError("Summary не должно вызываться")
