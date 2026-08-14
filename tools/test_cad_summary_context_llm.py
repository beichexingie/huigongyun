from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.settings import Settings
from services.llm_client import CompatibleChatClient, LlmError


DEFAULT_PROMPT = (
    ROOT
    / ".huigongyun_data"
    / "project_runs"
    / "项目B_学校配电工程"
    / "run_20260814T004336_365fcc2d"
    / "cad-run"
    / "cad_summary_context_prompt_01.txt"
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure the CAD summary prompt response time for the configured text LLM.")
    parser.add_argument("--prompt", type=Path, default=DEFAULT_PROMPT, help="UTF-8 prompt text file to send")
    parser.add_argument("--output", type=Path, help="Optional response output file")
    parser.add_argument(
        "--production-options",
        action="store_true",
        help="Reuse the current production TEXT_LLM_JSON_MODE setting instead of forcing plain text mode.",
    )
    args = parser.parse_args()

    prompt_path = args.prompt.resolve()
    if not prompt_path.is_file():
        print(f"Prompt file not found: {prompt_path}", file=sys.stderr)
        return 2
    prompt = prompt_path.read_text(encoding="utf-8")
    settings = Settings.load(ROOT)
    if not (settings.text_api_url and settings.text_api_key and settings.text_model):
        print("TEXT_LLM_API_URL, TEXT_LLM_API_KEY, or TEXT_LLM_MODEL is not configured.", file=sys.stderr)
        return 2

    client = CompatibleChatClient(
        settings.text_api_url,
        settings.text_api_key,
        settings.text_model,
        settings.request_timeout,
        settings.use_system_proxy,
        settings.text_llm_max_tokens,
        settings.text_llm_reasoning_effort,
        settings.text_llm_thinking,
        json_mode=settings.text_llm_json_mode if args.production_options else False,
    )
    print(f"Prompt: {prompt_path}")
    print(f"Prompt characters: {len(prompt)}")
    print(f"Configured timeout: {settings.request_timeout}s")
    print(f"Model: {settings.text_model}")
    print(f"JSON mode: {client.json_mode}")
    print("Sending request...", flush=True)
    started = time.perf_counter()
    try:
        response = client.chat([{"role": "user", "content": prompt}])
    except LlmError as exc:
        elapsed = time.perf_counter() - started
        print(f"Request failed after {elapsed:.2f}s: {exc}", file=sys.stderr)
        return 1

    elapsed = time.perf_counter() - started
    target = args.output.resolve() if args.output else prompt_path.with_name("cad_summary_context_test_response.txt")
    target.write_text(response, encoding="utf-8")
    print(f"Response received in {elapsed:.2f}s")
    print(f"Response characters: {len(response)}")
    print(f"Response saved to: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
