from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CabinetCrop:
    cabinet_id: str
    page_number: int
    box: tuple[int, int, int, int]
    image_path: Path
    strategy: str


def _blank_cut(image, axis: str) -> int | None:
    gray = image.convert("L")
    width, height = gray.size
    pixels = gray.load()
    if axis == "x":
        values = [sum(pixels[x, y] < 235 for y in range(height)) / height for x in range(width)]
        limit, center = width, width // 2
    else:
        values = [sum(pixels[x, y] < 235 for x in range(width)) / width for y in range(height)]
        limit, center = height, height // 2
    runs: list[tuple[int, int]] = []
    for index, density in enumerate(values):
        if density >= 0.015:
            continue
        if not runs or index > runs[-1][1] + 1:
            runs.append((index, index))
        else:
            runs[-1] = (runs[-1][0], index)
    valid = [run for run in runs if run[1] - run[0] + 1 >= max(12, limit // 80)]
    candidates = [run for run in valid if abs((run[0] + run[1]) // 2 - center) <= limit * 0.3]
    if not candidates:
        return None
    run = min(candidates, key=lambda item: abs((item[0] + item[1]) // 2 - center))
    return (run[0] + run[1]) // 2


def _boxes(image, project: str) -> tuple[list[tuple[str, tuple[int, int, int, int]]], str]:
    width, height = image.size
    if "项目A" in project:
        x, y = width // 2, height // 2
        return [("cabinet_01", (0, 0, x, y)), ("cabinet_02", (x, 0, width, y)), ("cabinet_03", (0, y, x, height)), ("cabinet_04", (x, y, width, height))], "project_a_quadrants"
    x, y = _blank_cut(image, "x"), _blank_cut(image, "y")
    if x and y:
        return [("cabinet_01", (0, 0, x, y)), ("cabinet_02", (x, 0, width, y)), ("cabinet_03", (0, y, x, height)), ("cabinet_04", (x, y, width, height))], "central_whitespace_grid"
    if x:
        return [("cabinet_01", (0, 0, x, height)), ("cabinet_02", (x, 0, width, height))], "vertical_whitespace_gutter"
    if y:
        return [("cabinet_01", (0, 0, width, y)), ("cabinet_02", (0, y, width, height))], "horizontal_whitespace_gutter"
    return [("cabinet_01", (0, 0, width, height))], "whole_page_fallback"


def split_cabinet_regions(pages: list[Path], project: str, output_dir: Path) -> list[CabinetCrop]:
    from PIL import Image
    output_dir.mkdir(parents=True, exist_ok=True)
    results: list[CabinetCrop] = []
    for page_number, page_path in enumerate(pages, start=1):
        with Image.open(page_path) as image:
            boxes, strategy = _boxes(image, project)
            for cabinet_id, box in boxes:
                target = output_dir / f"p{page_number:02d}_{cabinet_id}.png"
                image.crop(box).save(target, "PNG")
                results.append(CabinetCrop(cabinet_id, page_number, box, target, strategy))
    return results
