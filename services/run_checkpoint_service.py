from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any


class RunCheckpoint:
    """Persist resumable stage state alongside a single project run."""

    def __init__(self, run_dir: Path, project: str = "", run_id: str = "") -> None:
        self.run_dir = run_dir
        self.path = run_dir / "00_run_manifest.json"
        self.project = project
        self.run_id = run_id

    def begin(self, stage: str) -> None:
        manifest = self._load()
        entry = self._entry(manifest, stage)
        entry.update({"status": "running", "startedAt": self._now(), "error": None})
        self._save(manifest)

    def complete(self, stage: str, artifacts: list[Path] = [], reused: bool = False) -> None:
        manifest = self._load()
        entry = self._entry(manifest, stage)
        entry.update({
            "status": "completed",
            "completedAt": self._now(),
            "error": None,
            "reused": reused,
            "artifacts": [self._relative(path) for path in artifacts if path.is_file()],
        })
        self._save(manifest)

    def fail(self, stage: str, error: Exception | str) -> None:
        manifest = self._load()
        entry = self._entry(manifest, stage)
        entry.update({"status": "failed", "failedAt": self._now(), "error": str(error)})
        self._save(manifest)

    def reusable(self, stage: str, artifacts: list[Path]) -> bool:
        if not artifacts or not all(path.is_file() and path.stat().st_size > 0 for path in artifacts):
            return False
        manifest = self._load()
        entry = self._entry(manifest, stage)
        if entry.get("status") != "completed":
            entry.update({
                "status": "completed",
                "completedAt": self._now(),
                "reused": True,
                "error": None,
                "artifacts": [self._relative(path) for path in artifacts],
            })
            self._save(manifest)
        return True

    def _load(self) -> dict[str, Any]:
        try:
            value = json.loads(self.path.read_text(encoding="utf-8")) if self.path.is_file() else {}
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            value = {}
        if not isinstance(value, dict):
            value = {}
        if self.project:
            value.setdefault("project", self.project)
        if self.run_id:
            value.setdefault("runId", self.run_id)
        value.setdefault("checkpoints", {})
        return value

    def _save(self, manifest: dict[str, Any]) -> None:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def _now() -> str:
        return datetime.now().isoformat(timespec="seconds")

    @staticmethod
    def _entry(manifest: dict[str, Any], stage: str) -> dict[str, Any]:
        checkpoints = manifest.setdefault("checkpoints", {})
        entry = checkpoints.setdefault(stage, {})
        if not isinstance(entry, dict):
            entry = {}
            checkpoints[stage] = entry
        return entry

    def _relative(self, path: Path) -> str:
        try:
            return str(path.resolve().relative_to(self.run_dir.resolve())).replace("\\", "/")
        except (OSError, ValueError):
            return str(path)
