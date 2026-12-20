"""Single-flight run lock (EC-ORCH-02)."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from src.orchestrator.errors import OrchestratorError


class RunLock:
    """Exclusive lockfile; second concurrent run aborts."""

    def __init__(self, path: Path, *, run_id: str) -> None:
        self.path = path
        self.run_id = run_id
        self._held = False

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
        try:
            fd = os.open(self.path, flags)
        except FileExistsError as exc:
            existing = _safe_read(self.path)
            raise OrchestratorError(
                f"concurrent run lock held at {self.path} ({existing})",
                code="EC-ORCH-02",
            ) from exc
        try:
            payload = {
                "run_id": self.run_id,
                "pid": os.getpid(),
                "acquired_at": _now_iso(),
            }
            os.write(fd, (json.dumps(payload) + "\n").encode("utf-8"))
        finally:
            os.close(fd)
        self._held = True

    def release(self) -> None:
        if not self._held:
            return
        try:
            if self.path.is_file():
                self.path.unlink()
        finally:
            self._held = False

    def __enter__(self) -> RunLock:
        self.acquire()
        return self

    def __exit__(self, *args: object) -> None:
        self.release()


def _safe_read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return "unreadable"


def _now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )
