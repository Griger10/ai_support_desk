import logging

from ai_support_desk.llm.cost import LLMCostEstimator

logger = logging.getLogger(__name__)


class LLMObserver:
    def __init__(
        self,
        cost_estimator: LLMCostEstimator,
    ) -> None:
        self._cost_estimator = cost_estimator

    def record_success(
        self,
        operation: str,
        model: str,
        finish_reason: str | None,
        prompt_tokens: int | None,
        completion_tokens: int | None,
        total_tokens: int | None,
        response_id: str,
        duration_seconds: float,
    ) -> None:
        estimate = self._cost_estimator.estimate(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

        estimated_cost: float | None = None
        cost_currency: str | None = None

        if estimate is not None:
            estimated_cost = float(estimate.amount)
            cost_currency = estimate.currency

        logger.info(
            "llm_call_completed",
            extra={
                "operation": operation,
                "model": model,
                "finish_reason": finish_reason,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "estimated_cost": estimated_cost,
                "cost_currency": cost_currency,
                "response_id": response_id,
                "duration_seconds": duration_seconds,
            },
        )

    def record_failure(
        self,
        operation: str,
        error_type: str,
        duration_seconds: float,
    ) -> None:
        logger.error(
            "llm_call_failed",
            extra={
                "operation": operation,
                "error_type": error_type,
                "duration_seconds": duration_seconds,
            },
        )
