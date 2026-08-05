from __future__ import annotations

from pathlib import Path

from PIL import Image


# Fill this path when using the script on another drawing.
ROOT = Path(__file__).resolve().parents[1]
INPUT_IMAGE = ROOT / ".huigongyun_data" / "drawing_pages" / "项目A_IDC机房配电" / "项目A_系统图" / "p1-1_400dpi.png"
OUTPUT_DIR = INPUT_IMAGE.parent / "split_four"


def split_into_four(image_path: Path, output_dir: Path) -> list[Path]:
    if not image_path.is_file():
        raise FileNotFoundError(f"图片不存在: {image_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    with Image.open(image_path) as image:
        width, height = image.size
        middle_x = width // 2
        middle_y = height // 2

        regions = {
            "top_left": (0, 0, middle_x, middle_y),
            "top_right": (middle_x, 0, width, middle_y),
            "bottom_left": (0, middle_y, middle_x, height),
            "bottom_right": (middle_x, middle_y, width, height),
        }

        outputs: list[Path] = []
        for name, box in regions.items():
            target = output_dir / f"{image_path.stem}_{name}.png"
            cropped = image.crop(box)
            cropped.save(target, format="PNG")
            outputs.append(target)
            print(f"{name}: box={box}, size={cropped.size}, output={target.resolve()}")
        return outputs


if __name__ == "__main__":
    split_into_four(INPUT_IMAGE, OUTPUT_DIR)
