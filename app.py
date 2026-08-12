from __future__ import annotations

import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from core.settings import Settings
from services.cad_region_service import CadRegionError, CadRegionService
from services.dwg_converter_service import DwgConversionError, DwgConverterService
from services.report_service import AnalysisService


ROOT = Path(__file__).resolve().parent
SETTINGS = Settings.load(ROOT)
SERVICE = AnalysisService(SETTINGS)
CAD_REGION_SERVICE = CadRegionService(ROOT)
DWG_CONVERTER_SERVICE = DwgConverterService(
    ROOT,
    executable=SETTINGS.oda_file_converter or None,
    timeout_seconds=SETTINGS.oda_file_converter_timeout,
)
MAX_REQUEST_BYTES = 180 * 1024 * 1024


def project_names() -> list[str]:
    return sorted(
        path.name for path in ROOT.iterdir()
        if path.is_dir() and not path.name.startswith(".")
        and path.name not in {"__pycache__", "core", "frontend", "legacy", "pipeline", "services", "tools"}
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
    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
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
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(filename)}")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.end_headers()

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/cad/drawings/convert":
            self.handle_dwg_conversion()
            return
        if parsed.path != "/api/cad/regions/analyze":
            self.send_json({"error": "接口不存在"}, 404)
            return
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_json({"error": "Content-Length 无效"}, 400)
            return
        if content_length <= 0 or content_length > MAX_REQUEST_BYTES:
            self.send_json({"error": "请求为空或超过 160 MB"}, 413)
            return
        if "application/json" not in self.headers.get("Content-Type", ""):
            self.send_json({"error": "仅支持 application/json"}, 415)
            return
        try:
            payload = json.loads(self.rfile.read(content_length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise CadRegionError("请求体必须是 JSON 对象")
            self.send_json(CAD_REGION_SERVICE.analyze(payload))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self.send_json({"error": f"JSON 请求无效：{exc}"}, 400)
        except CadRegionError as exc:
            self.send_json({"error": str(exc)}, 400)
        except Exception as exc:
            self.send_json({"error": f"区域分析失败：{exc}"}, 500)

    def handle_dwg_conversion(self) -> None:
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_json({"error": "Content-Length 无效"}, 400)
            return
        if content_length <= 0 or content_length > MAX_REQUEST_BYTES:
            self.send_json({"error": "上传请求为空或超过 160 MB"}, 413)
            return
        if "application/json" not in self.headers.get("Content-Type", ""):
            self.send_json({"error": "仅支持 application/json"}, 415)
            return
        try:
            payload = json.loads(self.rfile.read(content_length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise DwgConversionError("请求体必须是 JSON 对象")
            self.send_json(DWG_CONVERTER_SERVICE.convert_payload(payload))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self.send_json({"error": f"JSON 请求无效：{exc}"}, 400)
        except DwgConversionError as exc:
            self.send_json({"error": str(exc)}, 400)
        except Exception as exc:
            self.send_json({"error": f"DWG 转换失败：{exc}"}, 500)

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
                cabinets.append({
                    "cabinet_no": cabinet_no,
                    "cabinet_name": row.get("cabinet_name") or cabinet_no,
                    "bom_count": len(row.get("bom") or []),
                    "error": row.get("error"),
                    "image_url": f"/api/cabinet-file?project={project}&cabinet={cabinet_no}&name=01_cabinet_crop.png",
                    "raw_url": f"/api/cabinet-file?project={project}&cabinet={cabinet_no}&name=02_multimodal_raw_description.txt",
                    "bom_url": f"/api/cabinet-file?project={project}&cabinet={cabinet_no}&name=04_bom.json",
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
            allowed = {"01_cabinet_crop.png", "02_multimodal_raw_description.txt", "04_bom.json"}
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
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Disposition", f"attachment; filename={project or 'bom'}_report.json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        if parsed.path == "/api/export/csv":
            project = query.get("project", [""])[0]
            target = SERVICE.csv_path(project)
            if not target.exists():
                self.send_json({"error": "尚未生成 BOM 表格"}, 404)
                return
            payload = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", f"attachment; filename={project or 'bom'}_bom.csv")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        if parsed.path == "/api/export/excel":
            project = query.get("project", [""])[0]
            run_dir = run_directory(project)
            candidates = sorted(run_dir.glob("*_BOM.xlsx")) if run_dir else []
            if not candidates:
                self.send_json({"error": "尚未生成项目 Excel"}, 404)
                return
            self.send_file(candidates[0], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", candidates[0].name)
            return
        return super().do_GET()


if __name__ == "__main__":
    print("慧工云 BOM 服务启动: http://127.0.0.1:8765")
    ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
