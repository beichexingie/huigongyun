from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from core.settings import Settings
from pipeline.fact_extractor import VISION_PROMPT
from services.llm_client import CompatibleChatClient, image_to_base64_data_url


ROOT = Path(__file__).resolve().parents[1]
PROJECT = "项目A_IDC机房配电"


def main() -> int:
    settings = Settings.load(ROOT)
    image_dir = ROOT / ".huigongyun_data" / "drawing_pages" / PROJECT / "项目A_系统图"
    image = image_dir / "p1-1_400dpi.png"
    if not image.exists():
        image = image_dir / "p1-1.png"
    if not image.exists():
        raise FileNotFoundError(f"未找到渲染图: {image}")
    if settings.offline_mode:
        raise RuntimeError("当前为离线模式，请在 .env 将 HUIGONGYUN_OFFLINE 设置为 false")

    run_dir = ROOT / ".huigongyun_data" / "bom_reports" / "raw_extractions" / PROJECT
    run_dir.mkdir(parents=True, exist_ok=True)
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    partial_path = run_dir / f"{run_id}.partial.txt"
    final_path = run_dir / f"{run_id}.txt"
    manifest_path = run_dir / f"{run_id}.json"
    manifest_path.write_text(json.dumps({
        "project": PROJECT,
        "image": str(image),
        "image_transport": "data:image/png;base64",
        "model": settings.multimodal_model,
        "timeout_seconds": settings.request_timeout,
        "prompt": VISION_PROMPT,
        "partial_output": str(partial_path),
        "final_output": str(final_path),
        "started_at": datetime.now().isoformat(timespec="seconds"),
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    client = CompatibleChatClient(
        settings.multimodal_api_url,
        settings.multimodal_api_key,
        settings.multimodal_model,
        settings.request_timeout,
        settings.use_system_proxy,
        settings.multimodal_max_tokens,
    )

    with partial_path.open("w", encoding="utf-8") as output:
        def save_delta(delta: str) -> None:
            output.write(delta)
            output.flush()

        response = client.chat([
            {"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": image_to_base64_data_url(image, 0)}},
                {"type": "text", "text": VISION_PROMPT},
            ]}
        ], stream=True, on_delta=save_delta)

    # Keep the partial stream as an audit copy and write a stable final file.
    final_path.write_text(response, encoding="utf-8")
    print(f"OUTPUT={final_path}")
    print(f"CHARS={len(response)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
