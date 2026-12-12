"""Зберегти завершений результат перевірки в окремому записі історії."""

import json
import os
from datetime import datetime, timezone
from uuid import uuid4


SCHEMA_VERSION = 1


def record_identity():
    return {
        "schema_version": SCHEMA_VERSION,
        "run_id": str(uuid4()),
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
    }


def save_record(history_dir, record):
    run_dir = history_dir.absolute() / record["run_id"]
    run_dir.mkdir(parents=True, exist_ok=False)
    destination = run_dir / "report.json"
    pending = run_dir / ".report.tmp"
    stored = {**record, "history_path": str(destination), "admitted": record["status"] == "PASSED"}
    with pending.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(stored, output, indent=2, allow_nan=False)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())
    pending.replace(destination)
    return stored
