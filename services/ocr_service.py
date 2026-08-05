from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any


def run_ocr(root: Path, images: list[Path], timeout: int = 180) -> dict[str, Any]:
    """Run the repository's local tesseract.js script when dependencies exist."""
    node = shutil.which("node.exe") or shutil.which("node")
    asset_dir = Path(__file__).resolve().parent / "ocr_assets"
    script = asset_dir / "ocr_drawing.js"
    module = root / "node_modules" / "tesseract.js"
    if not images:
        return {"status": "skipped", "reason": "没有可供 OCR 识别的渲染图片", "rows": []}
    if not node:
        return {"status": "skipped", "reason": "未找到 Node.js，未执行 OCR", "rows": []}
    if not script.exists() or not module.exists():
        return {"status": "skipped", "reason": "未安装本地 tesseract.js，未执行 OCR", "rows": []}
    try:
        result = subprocess.run(
            [node, str(script), str(module), *[str(image) for image in images]],
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"status": "error", "reason": f"OCR 超时（>{timeout}s）", "rows": []}
    if result.returncode != 0:
        return {
            "status": "error",
            "reason": "OCR 子进程失败",
            "stdout": result.stdout,
            "stderr": result.stderr,
            "rows": [],
        }
    try:
        rows = json.loads(result.stdout)
    except json.JSONDecodeError:
        return {
            "status": "error",
            "reason": "OCR 输出不是有效 JSON",
            "stdout": result.stdout,
            "stderr": result.stderr,
            "rows": [],
        }
    return {"status": "completed", "rows": rows, "stderr": result.stderr}
