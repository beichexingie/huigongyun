from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(path: Path) -> dict[str, str]:
    """Read a small .env file without introducing a runtime dependency."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        values[key] = value
    return values


@dataclass
class Settings:
    root: Path
    data_dir: Path
    report_dir: Path
    multimodal_api_key: str = ""
    multimodal_model: str = "doubao-seed-2-1-turbo-260628"
    multimodal_api_url: str = "https://ark.cn-beijing.volces.com/api/v3/chat/completions"
    text_api_key: str = ""
    text_model: str = ""
    text_api_url: str = ""
    request_timeout: int = 1200
    offline_mode: bool = True
    render_dpi: int = 400
    use_system_proxy: bool = False
    multimodal_max_image_dimension: int = 2560
    multimodal_jpeg_quality: int = 88
    multimodal_max_tokens: int = 16384
    text_llm_max_tokens: int = 8192
    text_llm_reasoning_effort: str = ""
    text_llm_thinking: str = ""
    text_llm_json_mode: bool = True
    cabinet_parallel_workers: int = 4
    oda_file_converter: str = ""
    oda_file_converter_timeout: int = 300
    serper_api_key: str = ""
    serper_api_url: str = "https://google.serper.dev/search"
    serper_num_results: int = 5
    web_research_max_items: int = 8
    web_research_cache_days: int = 7
    web_research_archive_candidates: bool = True
    web_research_candidate_max_records: int = 3000

    @classmethod
    def load(cls, root: Path) -> "Settings":
        dotenv = load_dotenv(root / ".env")

        def get(name: str, default: str) -> str:
            return os.environ.get(name, dotenv.get(name, default))

        offline_mode = get("HUIGONGYUN_OFFLINE", "true").lower()
        text_api_url = get("TEXT_LLM_API_URL", "").rstrip("/")
        if text_api_url and not text_api_url.endswith("/chat/completions"):
            text_api_url = f"{text_api_url}/chat/completions"

        settings = cls(
            root=root,
            data_dir=root / ".huigongyun_data",
            report_dir=root / ".huigongyun_data" / "bom_reports",
            multimodal_api_key=get("MULTIMODAL_API_KEY", ""),
            multimodal_model=get("MULTIMODAL_MODEL", "doubao-seed-2-1-turbo-260628"),
            multimodal_api_url=get("MULTIMODAL_API_URL", "https://ark.cn-beijing.volces.com/api/v3/chat/completions"),
            text_api_key=get("TEXT_LLM_API_KEY", ""),
            text_model=get("TEXT_LLM_MODEL", ""),
            text_api_url=text_api_url,
            request_timeout=int(get("HUIGONGYUN_REQUEST_TIMEOUT", "1200")),
            offline_mode=offline_mode in {"1", "true", "yes", "on"},
            render_dpi=int(get("HUIGONGYUN_RENDER_DPI", "400")),
            use_system_proxy=get("HUIGONGYUN_USE_SYSTEM_PROXY", "false").lower() in {"1", "true", "yes", "on"},
            multimodal_max_image_dimension=int(get("MULTIMODAL_MAX_IMAGE_DIMENSION", "2560")),
            multimodal_jpeg_quality=int(get("MULTIMODAL_JPEG_QUALITY", "88")),
            multimodal_max_tokens=int(get("MULTIMODAL_MAX_TOKENS", "16384")),
            text_llm_max_tokens=int(get("TEXT_LLM_MAX_TOKENS", "8192")),
            text_llm_reasoning_effort=get("TEXT_LLM_REASONING_EFFORT", "").strip().lower(),
            text_llm_thinking=get("TEXT_LLM_THINKING", "").strip().lower(),
            text_llm_json_mode=get("TEXT_LLM_JSON_MODE", "true").lower() in {"1", "true", "yes", "on"},
            cabinet_parallel_workers=int(get("CABINET_PARALLEL_WORKERS", "4")),
            oda_file_converter=get("ODA_FILE_CONVERTER", ""),
            oda_file_converter_timeout=int(get("ODA_FILE_CONVERTER_TIMEOUT", "300")),
            serper_api_key=get("SERPER_API_KEY", ""),
            serper_api_url=get("SERPER_API_URL", "https://google.serper.dev/search"),
            serper_num_results=max(1, min(int(get("SERPER_NUM_RESULTS", "5")), 10)),
            web_research_max_items=max(0, min(int(get("WEB_RESEARCH_MAX_ITEMS", "8")), 30)),
            web_research_cache_days=max(0, int(get("WEB_RESEARCH_CACHE_DAYS", "7"))),
            web_research_archive_candidates=get("WEB_RESEARCH_ARCHIVE_CANDIDATES", "true").lower() in {"1", "true", "yes", "on"},
            web_research_candidate_max_records=max(100, min(int(get("WEB_RESEARCH_CANDIDATE_MAX_RECORDS", "3000")), 20_000)),
        )
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        settings.report_dir.mkdir(parents=True, exist_ok=True)
        return settings
