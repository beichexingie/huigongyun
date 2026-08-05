from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


class PdfRenderer:
    def __init__(self, output_root: Path, dpi: int = 160) -> None:
        self.output_root = output_root
        self.dpi = dpi

    def _find_pdftoppm(self) -> str | None:
        candidates = [
            shutil.which("pdftoppm.exe"),
            shutil.which("pdftoppm"),
        ]
        for candidate in candidates:
            if candidate:
                return candidate
        return None

    def render(self, pdf_path: Path, project: str, max_pages: int = 20) -> list[Path]:
        if not pdf_path.exists():
            raise FileNotFoundError(pdf_path)
        executable = self._find_pdftoppm()
        # Keep render caches separate so a later DPI increase never reuses a low-DPI page.
        output_dir = self.output_root / project / pdf_path.stem / f"dpi_{self.dpi}"
        output_dir.mkdir(parents=True, exist_ok=True)
        existing = sorted(output_dir.glob("p1-*.png"))
        if existing:
            return existing
        if not executable:
            return self._render_with_pymupdf(pdf_path, output_dir, max_pages)
        prefix = output_dir / "p1"
        command = [
            executable,
            "-png",
            "-r", str(self.dpi),
            "-f", "1",
            "-l", str(max_pages),
            str(pdf_path),
            str(prefix),
        ]
        subprocess.run(command, check=False, capture_output=True, timeout=180)
        return sorted(output_dir.glob("p1-*.png"))

    def _render_with_pymupdf(self, pdf_path: Path, output_dir: Path, max_pages: int) -> list[Path]:
        try:
            import fitz
        except ImportError:
            return []
        document = fitz.open(pdf_path)
        scale = self.dpi / 72
        matrix = fitz.Matrix(scale, scale)
        paths: list[Path] = []
        for index, page in enumerate(document[:max_pages], start=1):
            target = output_dir / f"p{index}-1.png"
            page.get_pixmap(matrix=matrix, alpha=False).save(target)
            paths.append(target)
        return paths
