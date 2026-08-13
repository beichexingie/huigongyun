from __future__ import annotations

import json
import os
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from core.settings import Settings
from services.report_service import AnalysisService


ROOT = Path(__file__).resolve().parent
SETTINGS = Settings.load(ROOT)
SERVICE = AnalysisService(SETTINGS)


class AppServer(ThreadingHTTPServer):
    """Small local server tuned for browsers and long-running analyses."""

    # Browser pre-connect sockets must not prevent the process from exiting,
    # and a handful of idle sockets must not fill the default accept queue.
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64

    def handle_error(self, request: object, client_address: object) -> None:
        print(f"处理请求失败（{client_address}）", file=sys.stderr, flush=True)
        super().handle_error(request, client_address)


def project_names() -> list[str]:
    return sorted(
        path.name for path in ROOT.iterdir()
        if path.is_dir() and not path.name.startswith(".")
        and path.name not in {"__pycache__", "core", "legacy", "pipeline", "services", "tools"}
    )


def find_pdf(project: str) -> Path | None:
    if project not in project_names():
        return None
    project_dir = ROOT / project
    if not project_dir.is_dir():
        return None
    candidates = sorted(project_dir.rglob("*.pdf"))
    input_candidates = [path for path in candidates if "输入资料" in path.parts]
    return (input_candidates or candidates or [None])[0]


def run_directory(project: str) -> Path | None:
    report = SERVICE.load(project)
    candidate = report.get("artifacts", {}).get("run_dir") if isinstance(report, dict) else None
    if not candidate:
        return None
    root = SETTINGS.report_dir.resolve()
    path = Path(candidate).resolve()
    try:
        path.relative_to(root)
    except ValueError:
        return None
    return path if path.is_dir() else None


class Handler(SimpleHTTPRequestHandler):
    def setup(self) -> None:
        super().setup()
        # Chromium may open sockets before sending an HTTP request.  Do not
        # leave such connections occupying worker threads forever.
        self.connection.settimeout(30)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def send_json(self, body: dict, status: int = 200) -> None:
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def send_file(self, path: Path, content_type: str, filename: str) -> None:
        payload = path.read_bytes()
        self.send_bytes(payload, content_type, filename)

    def send_bytes(self, payload: bytes, content_type: str, filename: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        # Header values are Latin-1 encoded by BaseHTTPRequestHandler.  Keep
        # an ASCII fallback and put the real (possibly Chinese) name in the
        # RFC 5987 filename* parameter.
        safe_name = Path(filename).name
        self.send_header(
            "Content-Disposition",
            f'attachment; filename="download"; filename*=UTF-8\'\'{quote(safe_name)}',
        )
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/api/requote":
            self.send_json({"error": "不支持的 POST 接口"}, 404)
            return
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0 or length > 2_000_000:
            self.send_json({"error": "请求体为空或超过 2MB"}, 400)
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_json({"error": "请求体必须是 UTF-8 JSON"}, 400)
            return
        project = str(payload.get("project") or "") if isinstance(payload, dict) else ""
        if project not in project_names():
            self.send_json({"error": "无效项目"}, 404)
            return
        result = SERVICE.requote(project, payload)
        self.send_json(result, 200 if not result.get("error") else 404)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/api/projects":
            self.send_json({"projects": project_names()})
            return
        if parsed.path == "/api/report":
            project = query.get("project", [""])[0]
            self.send_json(SERVICE.load(project))
            return
        if parsed.path == "/api/cabinets":
            project = query.get("project", [""])[0]
            run_dir = run_directory(project)
            result_path = run_dir / "cabinets" / "cabinet_results.json" if run_dir else None
            if not result_path or not result_path.is_file():
                self.send_json({"cabinets": []})
                return
            rows = json.loads(result_path.read_text(encoding="utf-8"))
            cabinets = []
            for row in rows:
                cabinet_no = str(row.get("cabinet_no") or "")
                cabinet_dir = run_dir / "cabinets" / cabinet_no
                if not cabinet_no or not cabinet_dir.is_dir():
                    continue
                bom_name = "05_bom.json" if (cabinet_dir / "05_bom.json").is_file() else "04_bom.json"
                cabinets.append({
                    "cabinet_no": cabinet_no,
                    "cabinet_name": row.get("cabinet_name") or cabinet_no,
                    "bom_count": len(row.get("bom") or []),
                    "error": row.get("error"),
                    "image_url": f"/api/cabinet-file?project={project}&cabinet={cabinet_no}&name=01_cabinet_crop.png",
                    "raw_url": f"/api/cabinet-file?project={project}&cabinet={cabinet_no}&name=02_multimodal_raw_description.txt",
                    "bom_url": f"/api/cabinet-file?project={project}&cabinet={cabinet_no}&name={bom_name}",
                })
            self.send_json({"cabinets": cabinets})
            return
        if parsed.path == "/api/analyse":
            project = query.get("project", [""])[0]
            pdf_path = find_pdf(project)
            if not pdf_path:
                self.send_json({"error": "没有找到项目 PDF 输入文件"}, 404)
                return
            self.send_json(SERVICE.analyze(project, pdf_path).to_dict())
            return
        if parsed.path == "/api/cabinet-file":
            project = query.get("project", [""])[0]
            cabinet = query.get("cabinet", [""])[0]
            name = query.get("name", [""])[0]
            allowed = {"01_cabinet_crop.png", "02_multimodal_raw_description.txt", "03_bom_prompt.txt", "03_text_bom_response.txt", "04_text_bom_response.txt", "04_text_bom_request_diagnostics.txt", "04_bom.json", "05_bom.json"}
            if not cabinet or name not in allowed:
                self.send_json({"error": "无效的柜体文件请求"}, 400)
                return
            run_dir = run_directory(project)
            target = run_dir / "cabinets" / cabinet / name if run_dir else None
            if not target or not target.is_file():
                self.send_json({"error": "未找到柜体结果文件"}, 404)
                return
            content_type = "image/png" if name.endswith(".png") else "application/json; charset=utf-8" if name.endswith(".json") else "text/plain; charset=utf-8"
            self.send_file(target, content_type, name)
            return
        if parsed.path == "/api/export/json":
            project = query.get("project", [""])[0]
            payload = json.dumps(SERVICE.load(project), ensure_ascii=False, indent=2).encode("utf-8")
            self.send_bytes(payload, "application/json; charset=utf-8", f"{project or 'bom'}_report.json")
            return
        if parsed.path == "/api/export/csv":
            project = query.get("project", [""])[0]
            target = SERVICE.csv_path(project)
            if not target.exists():
                self.send_json({"error": "尚未生成 BOM 表格"}, 404)
                return
            payload = target.read_bytes()
            self.send_bytes(payload, "text/csv; charset=utf-8", f"{project or 'bom'}_bom.csv")
            return
        if parsed.path == "/api/export/excel":
            project = query.get("project", [""])[0]
            run_dir = run_directory(project)
            # Current reports use ``项目BOM.xlsx`` while older runs may use
            # ``<project>_BOM.xlsx``.  Accept both naming conventions.
            candidates = []
            if run_dir:
                preferred = run_dir / "项目BOM.xlsx"
                if preferred.is_file():
                    candidates.append(preferred)
                candidates.extend(
                    path for path in sorted(run_dir.glob("*_BOM.xlsx"))
                    if path not in candidates
                )
            if not candidates:
                self.send_json({"error": "尚未生成项目 Excel"}, 404)
                return
            self.send_file(candidates[0], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", candidates[0].name)
            return
        return super().do_GET()


def main() -> int:
    host = os.getenv("HUIGONGYUN_HOST", "127.0.0.1")
    try:
        port = int(os.getenv("HUIGONGYUN_PORT", "8765"))
    except ValueError:
        print("启动失败：HUIGONGYUN_PORT 必须是整数。", file=sys.stderr, flush=True)
        return 2

    try:
        server = AppServer((host, port), Handler)
    except OSError as exc:
        reason = "端口已被其他进程占用" if exc.errno in {48, 98, 10048} else str(exc)
        print(
            f"启动失败：无法监听 http://{host}:{port}（{reason}）。\n"
            "请先关闭旧服务，再重新运行 python app.py。",
            file=sys.stderr,
            flush=True,
        )
        return 1

    print(f"慧工云 BOM 服务已启动: http://{host}:{port}", flush=True)
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\n慧工云 BOM 服务已停止。", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
