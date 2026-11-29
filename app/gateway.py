from collections.abc import Callable
from typing import TypeVar

from app.models_config import DataClass, ModelsConfig, Tier
from app.quota import ProviderQuotaManager, QuotaExceededError
from app.resilience import (
    NoAvailableProviderError,
    ProviderHealthRegistry,
    ProviderInvocationResult,
    invoke_with_resilience,
)
from app.routing import ProviderCandidate, eligible_candidates

T = TypeVar("T")


def prepare_gateway_candidates(
    config: ModelsConfig,
    alias: str,
    data_class: DataClass,
    health: ProviderHealthRegistry,
    quota_manager: ProviderQuotaManager,
    *,
    min_tier: Tier | None = None,
    max_tokens: int | None = None,
) -> list[ProviderCandidate]:
    candidates = eligible_candidates(
        config,
        alias,
        data_class,
        min_tier=min_tier,
    )
    healthy_candidates = [
        candidate
        for candidate in candidates
        if health.can_attempt(candidate.name)
    ]
    if not healthy_candidates:
        raise NoAvailableProviderError("All eligible providers are in cooldown.")

    token_eligible_candidates = [
        candidate
        for candidate in healthy_candidates
        if max_tokens is None
        or max_tokens
        <= config.providers[candidate.name].max_tokens_per_request
    ]
    if not token_eligible_candidates:
        raise QuotaExceededError(
            "No eligible provider can honor the requested token limit."
        )

    available_candidates = [
        candidate
        for candidate in token_eligible_candidates
        if quota_manager.can_reserve(
            candidate.name,
            config.providers[candidate.name],
        )
    ]
    if not available_candidates:
        raise QuotaExceededError(
            "All eligible providers have exhausted configured quotas."
        )
    return available_candidates


def invoke_gateway_candidates(
    candidates: list[ProviderCandidate],
    operation: Callable[[ProviderCandidate], T],
    config: ModelsConfig,
    health: ProviderHealthRegistry,
    quota_manager: ProviderQuotaManager,
    *,
    defer_success: bool = False,
) -> ProviderInvocationResult[T]:
    return invoke_with_resilience(
        candidates,
        operation,
        health,
        defer_success=defer_success,
        reserve_attempt=lambda candidate: quota_manager.try_reserve(
            candidate.name,
            config.providers[candidate.name],
        ),
    )
