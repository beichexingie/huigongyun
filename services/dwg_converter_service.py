from __future__ import annotations

import base64
import ctypes
import binascii
import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from services.cad_file_quality_service import CadFileQualityService

DEFAULT_ODA_EXECUTABLE = Path(os.environ.get("ODA_FILE_CONVERTER", "D:/Program Files/ODA/ODAFileConverter 27.1.0/ODAFileConverter.exe"))
DEFAULT_TIMEOUT_SECONDS = 300
MAX_DWG_BYTES = 128 * 1024 * 1024

class DwgConversionError(ValueError):
    pass

class DwgConverterService:
    def __init__(self, root: Path, executable: Path | None = None, timeout_seconds: int | None = None) -> None:
        self.root = root.resolve()
        self.data_root = self.root / ".huigongyun_data" / "dwg_conversion"
        self.oda_executable = executable or DEFAULT_ODA_EXECUTABLE
        self.timeout_seconds = timeout_seconds or int(os.environ.get("ODA_FILE_CONVERTER_TIMEOUT", DEFAULT_TIMEOUT_SECONDS))
        self.quality_service = CadFileQualityService(self.root)

    def convert_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        project = self._safe_name(str(payload.get("project") or ""), "项目名称无效")
        drawing_name = self._safe_name(str(payload.get("drawingName") or ""), "DWG 文件名无效")
        encoded = payload.get("fileDataBase64")
        if not isinstance(encoded, str) or not encoded:
            raise DwgConversionError("缺少 DWG 文件内容")
        if not drawing_name.lower().endswith(".dwg"):
            raise DwgConversionError("上传文件必须是 DWG 格式")
        try:
            data = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise DwgConversionError("DWG 文件内容不是有效的 Base64") from exc
        if not data or len(data) > MAX_DWG_BYTES:
            raise DwgConversionError("DWG 文件为空或超过 128 MB 限制")
        project_dir = (self.root / project).resolve()
        try:
            project_dir.relative_to(self.root)
        except ValueError as exc:
            raise DwgConversionError("项目路径无效") from exc
        if not project_dir.is_dir():
            raise DwgConversionError(f"项目不存在：{project}")
        input_dir = next((p for p in project_dir.rglob("输入资料") if p.is_dir()), project_dir)
        input_dir.mkdir(parents=True, exist_ok=True)
        dwg_path = input_dir / drawing_name
        dxf_path = input_dir / (Path(drawing_name).stem + ".dxf")
        if dxf_path.is_file() and dxf_path.stat().st_size > 0:
            quality = self.quality_service.inspect_pair(
                dwg_path if dwg_path.is_file() else None,
                dxf_path,
                project=project,
                drawing_name=dxf_path.name,
            )
            if quality.get("cadStatus") != "failed":
                return {
                    "project": project,
                    "drawingName": drawing_name,
                    "dwgPath": str(dwg_path) if dwg_path.is_file() else None,
                    "dxfPath": str(dxf_path),
                    "dxfSize": dxf_path.stat().st_size,
                    "reusedExistingDxf": True,
                    "quality": quality,
                    "message": "已发现同名 DXF，直接复用，跳过 ODA 转换",
                }
        dwg_path.write_bytes(data)
        if not self.oda_executable.is_file():
            raise DwgConversionError(f"未找到 ODAFileConverter：{self.oda_executable}")
        job = self.data_root / uuid.uuid4().hex
        source, output = job / "source", job / "output"
        source.mkdir(parents=True, exist_ok=True)
        output.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dwg_path, source / drawing_name)
        command = [str(self.oda_executable), str(source), str(output), "ACAD2018", "DXF", "0", "1"]
        try:
            startupinfo = None
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            if os.name == "nt":
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = 0
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                startupinfo=startupinfo,
                creationflags=creationflags,
            )
            self._hide_process_windows(process.pid)
            try:
                stdout, stderr = process.communicate(timeout=self.timeout_seconds)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate()
                raise
            result = subprocess.CompletedProcess(
                command,
                process.returncode,
                stdout,
                stderr,
            )
        except subprocess.TimeoutExpired as exc:
            raise DwgConversionError(f"ODA 转换超时（超过 {self.timeout_seconds} 秒）") from exc
        except OSError as exc:
            raise DwgConversionError(f"无法启动 ODAFileConverter：{exc}") from exc
        candidates = [output / (Path(drawing_name).stem + ".dxf"), *sorted(output.glob("*.dxf"))]
        generated = next((p for p in candidates if p.is_file()), None)
        if result.returncode != 0 or generated is None:
            detail = (result.stderr or result.stdout or "无额外输出").strip()
            raise DwgConversionError(f"ODA 转换失败，退出码 {result.returncode}：{detail[-1000:]}")
        shutil.copy2(generated, dxf_path)
        quality = self.quality_service.inspect_pair(
            dwg_path,
            dxf_path,
            project=project,
            drawing_name=drawing_name,
        )
        if quality["cadStatus"] == "failed":
            raise DwgConversionError(f"DXF 已生成，但结构校验失败：{quality['message']}")
        return {
            "project": project,
            "drawingName": drawing_name,
            "dwgPath": str(dwg_path),
            "dxfPath": str(dxf_path),
            "dxfSize": dxf_path.stat().st_size,
            "quality": quality,
            "message": quality["message"],
        }

    @staticmethod
    def _hide_process_windows(process_id: int) -> None:
        if os.name != "nt":
            return
        user32 = ctypes.windll.user32
        enum_windows = user32.EnumWindows
        get_window_thread_process_id = user32.GetWindowThreadProcessId
        show_window = user32.ShowWindow
        is_window = user32.IsWindow
        callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            def callback(hwnd: int, _lparam: int) -> bool:
                if not is_window(hwnd):
                    return True
                owner = ctypes.c_ulong()
                get_window_thread_process_id(hwnd, ctypes.byref(owner))
                if owner.value == process_id:
                    show_window(hwnd, 0)
                return True
            enum_windows(callback_type(callback), 0)
            time.sleep(0.05)

    @staticmethod
    def _safe_name(value: str, message: str) -> str:
        value = value.strip()
        if not value or value in {".", ".."} or Path(value).name != value:
            raise DwgConversionError(message)
        return value
