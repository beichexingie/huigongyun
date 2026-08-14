from __future__ import annotations

import json
import re
import shutil
from dataclasses import asdict, is_dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


class TraceStore:
    """Persists every analysis stage so model decisions can be audited."""

    def __init__(self, root: Path, project: str, run_dir: Path | None = None) -> None:
        safe_project = re.sub(r'[\\/:*?"<>|]+', "_", project).strip() or "unnamed_project"
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.run_dir = run_dir or root / "runs" / safe_project / run_id
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.artifacts: dict[str, Any] = {"run_dir": str(self.run_dir), "files": {}}

    def write_text(self, name: str, text: str) -> Path:
        target = self.run_dir / name
        target.write_text(text, encoding="utf-8")
        self.artifacts["files"][name] = str(target)
        return target

    def write_json(self, name: str, value: Any) -> Path:
        def serialize(item: Any) -> Any:
            if is_dataclass(item):
                return asdict(item)
            return str(item)

        return self.write_text(name, json.dumps(value, ensure_ascii=False, indent=2, default=serialize))

    def copy_file(self, source: Path, category: str) -> Path:
        folder = self.run_dir / category
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / source.name
        shutil.copy2(source, target)
        self.artifacts["files"][f"{category}/{source.name}"] = str(target)
        return target

    def write_manifest(self, value: dict[str, Any]) -> Path:
        return self.write_json("00_manifest.json", value)
