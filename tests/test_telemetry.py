import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.telemetry import TelemetryStore, TelemetryStoreError
from app.telemetry import store as telemetry_store_module
from app.telemetry.store import TelemetryResult, purge_expired_telemetry


def test_telemetry_rejects_database_outside_allowed_root(tmp_path: Path) -> None:
    with pytest.raises(TelemetryStoreError):
        TelemetryStore(
            tmp_path.parent / "outside.sqlite3",
            allowed_root=tmp_path,
        )


def test_telemetry_fails_closed_on_unrecognized_schema(tmp_path: Path) -> None:
    database_path = tmp_path / "telemetry.sqlite3"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "CREATE TABLE telemetry_events (id INTEGER PRIMARY KEY, prompt TEXT)"
        )

    store = TelemetryStore(database_path, allowed_root=tmp_path)

    with pytest.raises(TelemetryStoreError, match="schema is not trusted"):
        store.start_event(
            provider="ollama",
            model="llama3.1:8b",
            alias="local",
            data_class="private",
        )


def seed_telemetry_event(database_path: Path, timestamp: datetime) -> None:
    store = TelemetryStore(database_path, allowed_root=database_path.parent)
    store.start_event(
        provider="ollama",
        model="llama3.1:8b",
        alias="local",
        data_class="private",
    )
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "UPDATE telemetry_events SET timestamp = ?",
            (timestamp.isoformat(),),
        )


def test_purge_expired_telemetry_deletes_old_records(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database_path = tmp_path / "data" / "telemetry.sqlite3"
    seed_telemetry_event(database_path, datetime.now(UTC) - timedelta(days=31))
    monkeypatch.setattr(telemetry_store_module, "PROJECT_ROOT", tmp_path)

    deleted = purge_expired_telemetry(retention_days=30)

    assert deleted == 1
    with sqlite3.connect(database_path) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM telemetry_events"
        ).fetchone()[0]
        assert count == 0


def test_purge_expired_telemetry_preserves_recent_records(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database_path = tmp_path / "data" / "telemetry.sqlite3"
    seed_telemetry_event(database_path, datetime.now(UTC) - timedelta(days=29))
    monkeypatch.setattr(telemetry_store_module, "PROJECT_ROOT", tmp_path)

    deleted = purge_expired_telemetry(retention_days=30)

    assert deleted == 0
    with sqlite3.connect(database_path) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM telemetry_events"
        ).fetchone()[0]
        assert count == 1


def test_dashboard_history_returns_only_recent_sanitized_metadata(
    tmp_path: Path,
) -> None:
    store = TelemetryStore(
        tmp_path / "telemetry.sqlite3",
        allowed_root=tmp_path,
    )
    event_ids: list[int] = []
    for index in range(22):
        event_ids.append(
            store.start_event(
                provider="ollama",
                model=f"model-{index}",
                alias="local",
                data_class="private",
            )
        )
    for event_id in event_ids:
        store.finish_event(
            event_id,
            TelemetryResult(latency_ms=1, status="success", attempts=1),
        )

    events = store.list_recent_events()

    assert len(events) == 20
    assert events[0].model == "model-21"
    assert events[-1].model == "model-2"
    assert set(events[0].model_dump()) == {
        "timestamp",
        "provider",
        "model",
        "alias",
        "data_class",
        "latency_ms",
        "status",
    }
