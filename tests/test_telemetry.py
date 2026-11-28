import sqlite3
from pathlib import Path

import pytest

from app.telemetry import TelemetryStore, TelemetryStoreError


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
