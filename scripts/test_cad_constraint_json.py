from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.settings import Settings
from services.llm_client import LlmError, extract_json
from services.report_service import AnalysisService


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="复现 CAD 约束补全的文本模型 JSON 输出")
    parser.add_argument("--project", required=True, help="项目目录名称")
    parser.add_argument("--run-id", required=True, help="要复现的运行目录 ID")
    parser.add_argument("--attempts", type=int, default=3, help="最多请求次数，默认 3")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.attempts < 1:
        raise ValueError("--attempts 必须大于 0")

    run_dir = ROOT / ".huigongyun_data" / "project_runs" / args.project / args.run_id
    prompt_path = run_dir / "cad-run" / "cad_bom_constraint_prompt.txt"
    if not prompt_path.is_file():
        raise FileNotFoundError(f"未找到 CAD 约束补全提示词：{prompt_path}")

    prompt = prompt_path.read_text(encoding="utf-8")
    output_dir = run_dir / "cad-run" / "test_cad_constraint_json"
    output_dir.mkdir(parents=True, exist_ok=True)
    settings = Settings.load(ROOT)
    _, text_client = AnalysisService(settings)._clients()
    if text_client is None:
        raise LlmError("未配置文本模型")

    messages = [{"role": "user", "content": prompt}]
    attempts: list[dict[str, object]] = []
    for index in range(1, args.attempts + 1):
        response = text_client.chat(messages)
        response_path = output_dir / f"attempt_{index:02d}_response.txt"
        response_path.write_text(response, encoding="utf-8")
        record: dict[str, object] = {
            "attempt": index,
            "responseFile": response_path.name,
            "responseLength": len(response),
        }
        try:
            payload = extract_json(response)
        except LlmError as exc:
            record["validJson"] = False
            record["error"] = str(exc)
            attempts.append(record)
            print(f"第 {index} 次：JSON 无效：{exc}")
            if index >= args.attempts:
                break
            messages = [
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": response[-30_000:]},
                {
                    "role": "user",
                    "content": (
                        "上一次回答不是可解析的 JSON 对象。请在不改变原任务事实和约束的前提下，"
                        "仅修复输出格式：直接返回一个严格合法的 JSON 对象，不要 Markdown、"
                        "不要解释、不要额外文本。"
                    ),
                },
            ]
            continue
        record["validJson"] = True
        record["topLevelKeys"] = sorted(payload.keys())
        attempts.append(record)
        print(f"第 {index} 次：JSON 有效，顶层字段：{', '.join(sorted(payload.keys()))}")
        break

    summary = {
        "testedAt": datetime.now().isoformat(timespec="seconds"),
        "project": args.project,
        "runId": args.run_id,
        "promptFile": str(prompt_path.relative_to(run_dir)).replace("\\", "/"),
        "promptLength": len(prompt),
        "attempts": attempts,
    }
    summary_path = output_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"测试记录已保存：{summary_path}")
    return 0 if attempts and attempts[-1].get("validJson") else 2


if __name__ == "__main__":
    raise SystemExit(main())
