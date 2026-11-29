import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime

from app.models_config import ProviderConfig


@dataclass
class _UsageCounters:
    minute_window: datetime | None = None
    day_window: date | None = None
    minute_used: int = 0
    day_used: int = 0


@dataclass(frozen=True)
class QuotaSnapshot:
    minute_used: int
    minute_limit: int
    minute_remaining: int
    day_used: int
    day_limit: int
    day_remaining: int


class QuotaExceededError(RuntimeError):
    pass


class ProviderQuotaManager:
    def __init__(
        self,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._clock = clock or (lambda: datetime.now(UTC))
        self._lock = threading.Lock()
        self._counters: dict[tuple[str, str], _UsageCounters] = {}

    def snapshot(
        self,
        provider_name: str,
        provider: ProviderConfig,
    ) -> QuotaSnapshot:
        now = self._now()
        key = (provider_name, provider.model)
        with self._lock:
            counters = self._counters.setdefault(key, _UsageCounters())
            self._reset_expired_windows(counters, now)
            return QuotaSnapshot(
                minute_used=counters.minute_used,
                minute_limit=provider.rpm_limit,
                minute_remaining=max(
                    0,
                    provider.rpm_limit - counters.minute_used,
                ),
                day_used=counters.day_used,
                day_limit=provider.rpd_limit,
                day_remaining=max(
                    0,
                    provider.rpd_limit - counters.day_used,
                ),
            )

    def can_reserve(
        self,
        provider_name: str,
        provider: ProviderConfig,
    ) -> bool:
        snapshot = self.snapshot(provider_name, provider)
        return snapshot.minute_remaining > 0 and snapshot.day_remaining > 0

    def try_reserve(
        self,
        provider_name: str,
        provider: ProviderConfig,
    ) -> bool:
        now = self._now()
        key = (provider_name, provider.model)
        with self._lock:
            counters = self._counters.setdefault(key, _UsageCounters())
            self._reset_expired_windows(counters, now)
            if (
                counters.minute_used >= provider.rpm_limit
                or counters.day_used >= provider.rpd_limit
            ):
                return False
            counters.minute_used += 1
            counters.day_used += 1
            return True

    def _now(self) -> datetime:
        now = self._clock()
        return now.replace(tzinfo=UTC) if now.tzinfo is None else now.astimezone(UTC)

    @staticmethod
    def _reset_expired_windows(counters: _UsageCounters, now: datetime) -> None:
        minute_window = now.replace(second=0, microsecond=0)
        day_window = now.date()
        if counters.minute_window != minute_window:
            counters.minute_window = minute_window
            counters.minute_used = 0
        if counters.day_window != day_window:
            counters.day_window = day_window
            counters.day_used = 0
