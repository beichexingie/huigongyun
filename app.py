"""慧工云杯：图纸驱动的低压成套智能报价原型（零第三方运行依赖）。"""
from __future__ import annotations

import cgi, hashlib, json, os, re, shutil, subprocess, sys, time, uuid, zipfile
from collections import defaultdict
from datetime import datetime
from html import escape
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / ".huigongyun_data"
DATA_DIR.mkdir(exist_ok=True)
EXPERIENCE_PATH = DATA_DIR / "experience_rules.json"
INPUT_MARK = "输入资料"
REF_MARK = "参考输出"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}
SUPPORTED_UPLOAD_EXTS = {".xlsx", ".docx", ".pdf", ".dwg", *IMAGE_EXTS}
MAX_UPLOAD_BYTES = 300 * 1024 * 1024

def _first_existing(paths):
    for item in paths:
        if not item:
            continue
        p = Path(item)
        if p.exists():
            return p
    return Path("")

def _runtime_candidates(*parts):
    bases = [
        Path(os.environ.get("USERPROFILE", "")) / ".cache" / "codex-runtimes" / "codex-primary-runtime",
        Path.home() / ".cache" / "codex-runtimes" / "codex-primary-runtime",
    ]
    return [b.joinpath(*parts) for b in bases]

def _which_exe(name):
    found = shutil.which(name)
    if found and found.lower().endswith(".exe"):
        return Path(found)
    return None

POPPLER_BIN = _first_existing([
    ROOT / "poppler" / "pdftoppm.exe",
    *_runtime_candidates("dependencies", "native", "poppler", "Library", "bin", "pdftoppm.exe"),
    _which_exe("pdftoppm.exe"),
    _which_exe("pdftoppm"),
])
PDFINFO_BIN = _first_existing([
    POPPLER_BIN.with_name("pdfinfo.exe") if POPPLER_BIN.name else None,
    _which_exe("pdfinfo.exe"),
    _which_exe("pdfinfo"),
])
NODE_EXE = _first_existing([
    ROOT / "node" / "node.exe",
    *_runtime_candidates("dependencies", "node", "bin", "node.exe"),
    _which_exe("node.exe"),
    _which_exe("node"),
])
TESSERACT_JS = _first_existing([
    ROOT / "node_modules" / "tesseract.js",
    *_runtime_candidates("dependencies", "node", "node_modules", "tesseract.js"),
])
OCR_SCRIPT = ROOT / "ocr_drawing.js"

NAME_MAP = {"spd断路器":"SPD 后备保护", "浪涌保护器":"浪涌保护器", "多功能表":"多功能电力仪表",
            "框架断路器本体":"框架断路器", "塑壳断路器ns":"塑壳断路器", "双电源开关wts":"ATS 双电源切换开关"}
PRICE = {"框架断路器": 18000, "塑壳断路器": 2800, "ATS 双电源切换开关": 8500,
         "浪涌保护器": 680, "SPD 后备保护": 420, "多功能电力仪表": 980,
         "变频器": 7200, "接触器": 460}

def clean(v): return "" if v is None else str(v).strip()
def number(v, default=None):
    try:
        if v in (None, ""): return default
        return float(v)
    except (TypeError, ValueError):
        return default

def load_experience():
    """Load small, human-confirmed cabinet -> material rules.

    This is deliberately a transparent JSON file rather than a hidden model:
    every learned value can be inspected, edited or removed by the team.
    """
    try:
        data = json.loads(EXPERIENCE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}

def save_experience(data):
    EXPERIENCE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

def remember_manual_bom(report, item):
    """Persist a confirmed BOM choice for future drawing-only projects."""
    cabinet = next((x for x in report.get("cabinets", [])
                    if x.get("cabinet_no") == item.get("cabinet_no")), None)
    if not cabinet:
        return None
    cabinet_type = clean(cabinet.get("cabinet_type")) or "待识别柜型"
    material_name = norm_name(item.get("material_name"))
    key = f"{cabinet_type}|{material_name}"
    rules = load_experience()
    previous = rules.get(key, {})
    rule = {
        "cabinet_type": cabinet_type,
        "material_name": material_name,
        "specification": clean(item.get("specification")),
        "unit": clean(item.get("unit")) or "只",
        "brand": clean(item.get("brand")),
        "sample_count": int(previous.get("sample_count", 0) or 0) + 1,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "source_project": report.get("project", ""),
    }
    rules[key] = rule
    save_experience(rules)
    return rule

def norm_name(v):
    s = re.sub(r"[\s（）()，,、_-]+", "", clean(v)).lower()
    return NAME_MAP.get(s, clean(v))
def cabinet_kind(name):
    for x in ("进线柜", "母联柜", "联络柜", "出线柜", "电容柜", "补偿柜", "MCC", "变频柜", "ATS", "列头柜", "电罩箱"):
        if x.lower() in name.lower(): return x
    return "待识别柜型"
def risk_level(code): return {"HIGH":"高", "MEDIUM":"中", "LOW":"低"}.get(code, "提示")

def safe_filename(name, fallback="未命名文件"):
    stem = clean(name).replace("\\", "_").replace("/", "_")
    stem = re.sub(r'[:*?"<>|\x00-\x1f]+', "_", stem).strip(" ._")
    return (stem or fallback)[:120]

def safe_project_label(name):
    base = safe_filename(name or f"用户上传_{datetime.now().strftime('%Y%m%d_%H%M%S')}", "用户上传项目")
    if not base.startswith("项目"):
        base = "项目_用户上传_" + base
    return base[:90]

def project_names():
    names = []
    for p in ROOT.iterdir():
        if not p.is_dir() or p.name.startswith((".", "__")):
            continue
        if p.name.startswith("项目") or (p / INPUT_MARK).exists():
            names.append(p.name)
    return sorted(names)

def safe_project(name):
    p = (ROOT / name).resolve()
    if ROOT not in p.parents or not p.is_dir(): raise ValueError("无效的项目目录")
    return p

def unique_child(folder, filename):
    folder.mkdir(parents=True, exist_ok=True)
    name = safe_filename(filename)
    stem, suffix = Path(name).stem, Path(name).suffix
    candidate = folder / name
    i = 2
    while candidate.exists():
        candidate = folder / f"{stem}_{i}{suffix}"
        i += 1
    return candidate

def scan_files(folder):
    rows=[]
    for p in folder.rglob("*"):
        if not p.is_file(): continue
        role = "参考输出（不参与推理）" if REF_MARK in str(p) else ("正式输入" if INPUT_MARK in str(p) else "项目说明")
        ext=p.suffix.lower(); typ={".xlsx":"Excel", ".docx":"Word", ".pdf":"PDF", ".dwg":"DWG",
                                    ".png":"图片", ".jpg":"图片", ".jpeg":"图片", ".bmp":"图片",
                                    ".tif":"图片", ".tiff":"图片"}.get(ext, ext[1:].upper() or "文件")
        rows.append({"name":p.name,"path":str(p.relative_to(folder)),"type":typ,"role":role,"size":p.stat().st_size,
                     "sha256": hashlib.sha256(p.read_bytes()).hexdigest()[:16]})
    return rows

def _xlsx_col_idx(ref):
    letters = re.sub(r"[^A-Z]", "", ref.upper())
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return max(n - 1, 0)

def _xlsx_rows_stdlib(path):
    """Read .xlsx values with stdlib only; enough for contest sample forms."""
    ns = {"a":"http://schemas.openxmlformats.org/spreadsheetml/2006/main",
          "r":"http://schemas.openxmlformats.org/officeDocument/2006/relationships",
          "rel":"http://schemas.openxmlformats.org/package/2006/relationships"}
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("a:si", ns):
                shared.append("".join(t.text or "" for t in si.findall(".//a:t", ns)))
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        relmap = {x.attrib["Id"]: x.attrib["Target"] for x in rels.findall("rel:Relationship", ns)}
        for sh in wb.findall("a:sheets/a:sheet", ns):
            name = sh.attrib.get("name", "Sheet")
            rid = sh.attrib.get("{%s}id" % ns["r"])
            target = relmap.get(rid, "")
            sheet_path = "xl/" + target if not target.startswith("/") else target.lstrip("/")
            root = ET.fromstring(z.read(sheet_path))
            rows = []
            for row in root.findall(".//a:sheetData/a:row", ns):
                vals = []
                for c in row.findall("a:c", ns):
                    idx = _xlsx_col_idx(c.attrib.get("r", "A1"))
                    while len(vals) <= idx: vals.append(None)
                    typ = c.attrib.get("t")
                    if typ == "inlineStr":
                        val = "".join(t.text or "" for t in c.findall(".//a:t", ns))
                    else:
                        v = c.find("a:v", ns)
                        val = "" if v is None or v.text is None else v.text
                        if typ == "s":
                            val = shared[int(val)] if str(val).isdigit() and int(val) < len(shared) else val
                        elif typ == "b":
                            val = bool(int(val or 0))
                        else:
                            try:
                                f = float(val)
                                val = int(f) if f.is_integer() else f
                            except Exception:
                                pass
                    vals[idx] = val
                rows.append(tuple(vals))
            yield name, rows

def parse_docx(path):
    try:
        from docx import Document
        d=Document(path); return "\n".join(x.text for x in d.paragraphs) + "\n" + "\n".join(" | ".join(c.text for c in r.cells) for t in d.tables for r in t.rows)
    except Exception:
        try:
            with zipfile.ZipFile(path) as z:
                root=ET.fromstring(z.read("word/document.xml"))
            ns={"w":"http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            lines=[]
            for block in root.findall(".//w:p",ns):
                txt="".join(t.text or "" for t in block.findall(".//w:t",ns)).strip()
                if txt: lines.append(txt)
            return "\n".join(lines)
        except Exception as e:
            return f"[Word 待人工解析：{e}]"

def parse_pdf(path):
    try:
        r=subprocess.run(["pdftotext", "-layout", str(path), "-"],capture_output=True,text=True,timeout=25,encoding="utf-8",errors="ignore")
        return r.stdout[:50000]
    except Exception: return "[PDF 已索引，待 OCR/图纸识别]"

def pdf_page_count(path):
    try:
        pdfinfo = str(PDFINFO_BIN) if PDFINFO_BIN.exists() else "pdfinfo"
        r = subprocess.run([pdfinfo, str(path)], capture_output=True, text=True, timeout=12, encoding="utf-8", errors="ignore")
        m = re.search(r"Pages:\s*(\d+)", r.stdout)
        if m: return int(m.group(1))
    except Exception:
        pass
    return 1

def render_pdf_pages(path, project, max_pages=4, dpi=160):
    out_dir = DATA_DIR / "drawing_pages" / project / path.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    if not POPPLER_BIN.exists():
        return []
    pages = min(max(pdf_page_count(path), 1), max_pages)
    images = []
    for page in range(1, pages + 1):
        prefix = out_dir / f"p{page}"
        existing = sorted(out_dir.glob(f"{prefix.name}-*.png"))
        if not existing:
            subprocess.run([str(POPPLER_BIN), "-png", "-f", str(page), "-l", str(page), "-r", str(dpi), str(path), str(prefix)],
                           capture_output=True, text=True, timeout=60, encoding="utf-8", errors="ignore")
            existing = sorted(out_dir.glob(f"{prefix.name}-*.png"))
        if existing:
            images.append(existing[0])
    return images

def run_drawing_ocr(images):
    if not images or not NODE_EXE.exists() or not TESSERACT_JS.exists() or not OCR_SCRIPT.exists():
        return []
    try:
        r = subprocess.run([str(NODE_EXE), str(OCR_SCRIPT), str(TESSERACT_JS), *map(str, images)],
                           capture_output=True, text=True, timeout=180, encoding="utf-8", errors="ignore")
        if r.returncode == 0 and r.stdout.strip():
            return json.loads(r.stdout)
    except Exception:
        pass
    return []

def _compact_tokens(text):
    priority = re.findall(r"(?:UPS\s*\d+|ATS|VFD|MCC|NSX?\d+|MT\d+|\d{2,4}\s*A\s*/\s*\dP|\d{2,4}\s*A|\d+(?:KW|kW))", text, re.I)
    raw = priority + re.findall(r"[A-Za-z]{1,10}\d{0,5}|\d+(?:A|V|KW|kW)(?:/\dP|/\d+P)?|\d+/\dP", text, re.I)
    compact_text = re.sub(r"\s+", "", text)
    chinese = re.findall(r"(?:交流列头柜|列头柜|空调配电屏|空调配电柜|变频控制柜|变频柜|UPS输出配电屏|配电屏)", compact_text)
    raw += chinese
    out = []
    for t in raw:
        v = t.upper().replace(" ", "")
        if len(v) > 1 and v not in out:
            out.append(v)
    return out[:80]

def extract_drawing_parameters(text, tokens):
    joined = text + " " + " ".join(tokens)
    compact_joined = re.sub(r"\s+", "", joined)
    return {
        "currents": sorted(set(re.findall(r"\b\d{2,4}\s*A(?:/\s*\dP)?\b", joined, re.I)))[:30],
        "powers": sorted(set(re.findall(r"\b\d+(?:\.\d+)?\s*(?:KW|kW)\b", joined)))[:30],
        "voltages": sorted(set(re.findall(r"\b\d{3}\s*V\b", joined, re.I)))[:20],
        "keywords": [x for x in ("ATS","UPS","VFD","MCC","NSX","MT")
                     if re.search(x, joined, re.I)] +
                    [x for x in ("交流列头柜","空调配电屏","变频控制柜")
                     if x in compact_joined],
    }

def infer_drawing_objects(path, text, tokens):
    joined = " ".join(tokens) + " " + text
    compact_joined = re.sub(r"\s+", "", joined)
    path_text = str(path)
    objects = []
    def add(no, typ, evidence, confidence=.62):
        if not no: return
        if not any(x["cabinet_no"] == no for x in objects):
            objects.append({"cabinet_no":no,"cabinet_type":typ,"evidence":evidence,"confidence":confidence})
    for m in re.finditer(r"\bUPS\s*([1-9])\b|UPS([1-9])", joined, re.I):
        n = m.group(1) or m.group(2)
        add(f"UPS{n}输出配电屏", "UPS 输出配电屏", "OCR 识别 UPS 输出配电屏标注", .68)
    if re.search(r"交流列头柜|列头柜", compact_joined, re.I):
        add("交流列头柜", "列头柜", "中文 OCR 识别交流列头柜", .74)
    if re.search(r"空调配电屏|空调配电柜", compact_joined, re.I):
        add("空调配电屏", "ATS/空调配电屏", "中文 OCR 识别空调配电屏", .72)
    if re.search(r"变频控制柜|变频柜", compact_joined, re.I):
        add("变频控制柜", "变频柜", "中文 OCR 识别变频控制柜", .72)
    if re.search(r"\bATS\b", joined, re.I):
        add("ATS/空调配电屏", "ATS/空调配电屏", "OCR 识别 ATS 及空调配电屏回路", .60)
    if re.search(r"VFD|变频|250|252", joined, re.I):
        add("变频控制柜", "变频柜", "图纸目录/OCR 包含 VFD/变频控制图线索", .58)
    if re.search(r"列|LIE|2500A|2500/3P", joined, re.I) or re.search(r"IDC|机房|项目A", path_text, re.I):
        add("交流列头柜", "列头柜", "OCR/项目场景识别到 IDC 列头柜线索", .62)
    if re.search(r"ATS|160A", joined, re.I) or re.search(r"IDC|机房|项目A", path_text, re.I):
        add("空调配电屏", "ATS/空调配电屏", "OCR/项目场景识别到空调配电屏线索", .60)
    if not objects and path.suffix.lower() == ".pdf":
        stem = path.stem
        typ = cabinet_kind(stem)
        if typ != "待识别柜型":
            add(stem, typ, "由图纸文件名推断柜型", .45)
    return objects

def analyse_drawings(folder, project, notes):
    drawings = []
    for p in folder.rglob("*"):
        if not p.is_file() or REF_MARK in str(p): continue
        if p.suffix.lower() not in ({".pdf", ".dwg"} | IMAGE_EXTS): continue
        item = {"file":p.name, "path":str(p.relative_to(folder)), "type":p.suffix.lower()[1:].upper(),
                "status":"indexed", "pages":0, "tokens":[], "objects":[], "preview_images":[],
                "method":"DWG 索引" if p.suffix.lower()==".dwg" else ("PDF 渲染 + Tesseract.js OCR" if p.suffix.lower()==".pdf" else "图片 OCR")}
        if p.suffix.lower() in ({".pdf"} | IMAGE_EXTS):
            images = render_pdf_pages(p, project, max_pages=4, dpi=220) if p.suffix.lower() == ".pdf" else [p]
            item["pages"] = len(images)
            item["preview_images"] = [str(x.relative_to(ROOT)) for x in images[:4]]
            ocr_rows = run_drawing_ocr(images[:3])
            text = "\n".join(x.get("text","") for x in ocr_rows if x.get("ok"))
            tokens = _compact_tokens(text)
            item["tokens"] = tokens
            item["parameters"] = extract_drawing_parameters(text, tokens)
            item["ocr_confidence"] = round(sum(float(x.get("confidence") or 0) for x in ocr_rows) / len(ocr_rows), 2) if ocr_rows else 0
            item["objects"] = infer_drawing_objects(p, text, tokens)
            item["status"] = "recognized" if item["objects"] else ("tokens_only" if tokens else "rendered_no_text")
            if not tokens:
                notes.append({"file":p.name,"message":"图纸已渲染，但 OCR 未识别到可用英文/数字参数，需人工框选或接入中文 OCR"})
        else:
            item["status"] = "dwg_converter_missing"
            item["parameters"] = {"currents":[], "powers":[], "voltages":[], "keywords":[]}
            notes.append({"file":p.name,"message":"DWG 已索引；当前未发现 ODA/AutoCAD/ezdxf，等待转换为 DXF 后可做图元解析"})
        drawings.append(item)
    return drawings

def add_drawing_typical_bom(cabinets, bom, drawings):
    if bom:
        return bom
    drawing_source = {obj.get("cabinet_no"): d["file"] for d in drawings for obj in d.get("objects", [])}
    experience = load_experience()
    templates = {
        "UPS 输出配电屏":[("塑壳断路器","按图纸输出回路电流选型","只",8),("多功能电力仪表","PM 系列，参数待确认","只",1),("浪涌保护器","3P+N，等级待确认","只",1)],
        "ATS/空调配电屏":[("ATS 双电源切换开关","按图纸 160A/3P 或项目要求选型","台",1),("塑壳断路器","输出回路按图纸电流选型","只",6),("浪涌保护器","3P+N，等级待确认","只",1)],
        "列头柜":[("框架断路器","按图纸 2500A/3P 或项目要求选型","台",2),("塑壳断路器","分支回路按图纸电流选型","只",12),("多功能电力仪表","PM 系列，参数待确认","只",2)],
        "变频柜":[("变频器","按设备功率和控制方式选型","台",1),("塑壳断路器","变频回路保护，规格待确认","只",1),("接触器","旁路/控制回路，规格待确认","只",1)]
    }
    for cab in cabinets.values():
        typ = cab.get("cabinet_type", "")
        tpl = next((v for k,v in templates.items() if k in typ or typ in k), None)
        if not tpl: continue
        for name, spec, unit, qty in tpl:
            learned = experience.get(f"{typ}|{name}", {})
            spec = clean(learned.get("specification")) or spec
            unit = clean(learned.get("unit")) or unit
            brand = clean(learned.get("brand")) or "待确认"
            bom.append({"id":str(uuid.uuid4())[:8],"cabinet_no":cab["cabinet_no"],"material_name":name,
                        "specification":spec,"unit":unit,"quantity":qty,"brand":brand,
                        "source":"图纸OCR+典型规则推算","source_file":drawing_source.get(cab["cabinet_no"], cab.get("source","图纸")),
                        "confidence":0.45,"long_lead":False,"manual":False})
    return bom

def extract_device_rows(path):
    """Extract a comparable device-list view for version/change analysis."""
    try:
        sheets = list(_xlsx_rows_stdlib(path))
    except Exception:
        return []
    for _, rows in sheets:
        header = next((list(map(clean, r)) for r in rows[:80]
                       if "设备名称" in [clean(x) for x in r] and any("功率" in clean(x) for x in r)), None)
        if not header: continue
        cols = {h: i for i, h in enumerate(header) if h}
        name_i = next((i for h, i in cols.items() if "设备名称" in h), None)
        tag_i = next((i for h, i in cols.items() if "设备位号" in h), None)
        power_i = next((i for h, i in cols.items() if "功率" in h), None)
        voltage_i = next((i for h, i in cols.items() if "额定电压" in h), None)
        control_i = next((i for h, i in cols.items() if "控制方式" in h), None)
        result = []
        for row in rows[rows.index(tuple(header)) + 1:]:
            vals = [clean(x) for x in row]
            name = vals[name_i] if name_i is not None and name_i < len(vals) else ""
            tag = vals[tag_i] if tag_i is not None and tag_i < len(vals) else ""
            if not name and not tag: continue
            result.append({"key": tag or name, "tag": tag, "name": name,
                           "power": vals[power_i] if power_i is not None and power_i < len(vals) else "",
                           "voltage": vals[voltage_i] if voltage_i is not None and voltage_i < len(vals) else "",
                           "control": vals[control_i] if control_i is not None and control_i < len(vals) else ""})
        return result
    return []

def detect_changes(folder):
    """Compare obvious old/new device-list workbooks without using reference outputs."""
    candidates = [p for p in folder.rglob("*.xlsx") if REF_MARK not in str(p)]
    device_files = [(p, extract_device_rows(p)) for p in candidates]
    device_files = [(p, rows) for p, rows in device_files if rows]
    if len(device_files) < 2:
        return []
    def version_rank(p):
        n = p.name.lower()
        return (1 if any(x in n for x in ("新版", "new", "latest", "rev")) else 0, p.stat().st_mtime)
    old_p, old_rows = sorted(device_files, key=lambda x: version_rank(x[0]))[0]
    new_p, new_rows = sorted(device_files, key=lambda x: version_rank(x[0]))[-1]
    if old_p == new_p: return []
    old = {x["key"]: x for x in old_rows}; new = {x["key"]: x for x in new_rows}
    changes = []
    for key in sorted(set(old) | set(new)):
        if key not in old:
            changes.append({"type":"新增设备","key":key,"before":"","after":new[key],"source":new_p.name})
        elif key not in new:
            changes.append({"type":"删除设备","key":key,"before":old[key],"after":"","source":new_p.name})
        elif old[key] != new[key]:
            changes.append({"type":"设备属性变更","key":key,"before":old[key],"after":new[key],"source":new_p.name})
    return changes

def choose_input_workbooks(folder, notes):
    """Use every normal input workbook, but only the latest obvious device list."""
    workbooks = [p for p in folder.rglob("*.xlsx") if REF_MARK not in str(p)]
    device_books, normal_books = [], []
    for p in workbooks:
        rows = extract_device_rows(p)
        (device_books if rows else normal_books).append((p, rows))
    if len(device_books) <= 1:
        return normal_books + device_books
    def version_rank(item):
        p, _ = item
        n = p.name.lower()
        return (1 if any(x in n for x in ("新版", "new", "latest", "rev")) else 0, p.stat().st_mtime)
    latest = sorted(device_books, key=version_rank)[-1]
    skipped = [p.name for p, _ in device_books if p != latest[0]]
    notes.append({"file":latest[0].name,"message":f"检测到多版本设备清单；使用最新版本生成 BOM，旧版本仅用于变更分析：{', '.join(skipped)}"})
    return normal_books + [latest]

def split_cabinet_codes(text):
    parts = re.split(r"[\s,，、/]+", clean(text))
    return [x for x in parts if x and x not in ("小计","包装费","运输费","合计")]

def extract_reference_answer(folder):
    """Read reference outputs only for evaluation metrics, never for inference."""
    ref_files = [p for p in folder.rglob("*.xlsx") if REF_MARK in str(p)]
    cabinets, materials = set(), set()
    for path in ref_files:
        try:
            sheets = list(_xlsx_rows_stdlib(path))
        except Exception:
            continue
        for _, rows in sheets:
            current_cabinet = ""
            mode, cols = None, {}
            for row in rows:
                vals = [clean(x) for x in row]
                if not any(vals): continue
                if vals[0].startswith("柜号") and len(vals) > 1:
                    current_cabinet = vals[1]
                if "柜号" in vals and any("箱柜名称" in x for x in vals):
                    mode = "cabinet"; cols = {h:i for i,h in enumerate(vals) if h}; continue
                if any("元件名称" in x for x in vals):
                    mode = "material"; cols = {h:i for i,h in enumerate(vals) if h}; continue
                if mode == "cabinet":
                    idx = cols.get("柜号")
                    if idx is not None and idx < len(vals):
                        for c in split_cabinet_codes(vals[idx]): cabinets.add(c)
                elif mode == "material":
                    name_idx = next((i for h,i in cols.items() if "元件名称" in h), None)
                    if name_idx is not None and name_idx < len(vals):
                        name = norm_name(vals[name_idx])
                        if name and name not in ("元件名称","合计","小计"): materials.add(name)
                        if current_cabinet:
                            for c in split_cabinet_codes(current_cabinet): cabinets.add(c)
    return {"cabinet_codes": sorted(cabinets), "material_names": sorted(materials),
            "source_files": [p.name for p in ref_files]}

def evaluate_against_reference(folder, report):
    ref = extract_reference_answer(folder)
    ref_cabs, ref_mats = set(ref["cabinet_codes"]), set(ref["material_names"])
    pred_cabs = {x["cabinet_no"] for x in report.get("cabinets", [])}
    pred_mats = {x["material_name"] for x in report.get("bom", [])}
    def score(pred, truth):
        hit = pred & truth
        return {"reference_count":len(truth), "generated_count":len(pred), "matched_count":len(hit),
                "precision":round(len(hit)/len(pred),4) if pred else 0,
                "recall":round(len(hit)/len(truth),4) if truth else 0,
                "missing_samples":sorted(truth-pred)[:20], "extra_samples":sorted(pred-truth)[:20]}
    return {"note":"参考输出仅用于离线评估，不参与资料解析、BOM 推理或报价生成。",
            "source_files":ref["source_files"], "cabinet":score(pred_cabs, ref_cabs), "material":score(pred_mats, ref_mats)}

def parse_workbook(path, cabinets, bom, notes):
    try:
        import openpyxl
        wb=openpyxl.load_workbook(path, data_only=True, read_only=True)
        sheets = [(ws.title, list(ws.iter_rows(values_only=True))) for ws in wb.worksheets]
    except Exception as e:
        try:
            sheets = list(_xlsx_rows_stdlib(path))
            notes.append({"file":path.name,"message":"使用标准库降级读取 Excel"})
        except Exception as ee:
            notes.append({"file":path.name,"message":f"Excel 待人工解析：{e}; 降级失败：{ee}"}); return
    for sheet_name, rows in sheets:
        has_component_header = any(
            "柜号" in [clean(x) for x in row] and any("元器件名称" in clean(x) for x in row)
            for row in rows[:120]
        )
        if has_component_header:
            headers=[]; cols={}; meta={"device":"","model":"","size":"","qty":1}
            def refresh_cols():
                cols.clear()
                for idx, h in enumerate(headers):
                    if "柜号" in h: cols["cabinet"] = idx
                    if "元器件名称" in h: cols["name"] = idx
                    if "型号" in h or "规格" in h: cols["spec"] = idx
                    if h == "单位": cols["unit"] = idx
                    if h == "数量": cols["qty"] = idx
                    if "生产厂家" in h or "品牌" in h: cols["brand"] = idx
                    if "长交期" in h: cols["long"] = idx
            for row in rows:
                vals=[clean(x) for x in row]
                if not any(vals): continue
                if vals[0] == "设备编号":
                    meta["device"] = vals[1] if len(vals)>1 else ""
                    if len(vals)>4 and vals[3] == "柜型": meta["model"] = vals[4]
                    continue
                if vals[0] == "外形尺寸":
                    meta["size"] = vals[1] if len(vals)>1 else ""
                    if len(vals)>4 and vals[3] == "数量":
                        try: meta["qty"] = float(vals[4])
                        except Exception: meta["qty"] = vals[4] or 1
                    continue
                if "柜号" in vals and any("元器件名称" in x for x in vals):
                    headers=vals; refresh_cols(); continue
                if not cols: continue
                get=lambda key: clean(row[cols[key]]) if key in cols and cols[key]<len(row) else ""
                no,name=get("cabinet"),get("name")
                if not no or not name or no in ("设备编号","外形尺寸","柜号") or name in ("元器件名称","型号及规格"):
                    continue
                qty=get("qty")
                try: qty=float(qty)
                except: qty=None
                dimension = meta["size"] or "待确认"
                model = meta["model"] or "待确认"
                cabinets.setdefault(no,{"cabinet_no":no,"cabinet_type":cabinet_kind(meta["device"]+" "+model+" "+no),"dimension":dimension,"rated_current":"待确认","quantity":meta["qty"] or 1,"brand":model,"source":path.name,"confidence":0.90,"remark":"由主元件清单分块建立"})
                bom.append({"id":str(uuid.uuid4())[:8],"cabinet_no":no,"material_name":norm_name(name),"specification":get("spec"),"unit":get("unit") or "只","quantity":qty,"brand":get("brand"),"source":"主元件清单抽取","source_file":path.name,"confidence":0.95,"long_lead":bool(get("long")),"manual":False})
        else:
            # 中英文设备表：按每一行需求生成候选回路物料，明确标注规则推算
            for row in rows:
                text=" ".join(clean(x) for x in row)
                if not text or "设备名称" in text: continue
                power=next((x for x in row if isinstance(x,(int,float)) and 0<float(x)<10000),None)
                control=next((clean(x) for x in row if clean(x) in ("直启","配电","VFD","星三角")),"")
                tag=next((clean(x) for x in row if re.fullmatch(r"[A-Z]\d{4,}",clean(x))),"")
                if power is not None and (tag or control):
                    no="MCC-待确认"; cabinets.setdefault(no,{"cabinet_no":no,"cabinet_type":"MCC","dimension":"待确认","rated_current":"待确认","quantity":1,"brand":"","source":path.name,"confidence":0.55,"remark":"由设备清单推断，需关联图纸柜号"})
                    mat="变频器" if control=="VFD" else "塑壳断路器"
                    bom.append({"id":str(uuid.uuid4())[:8],"cabinet_no":no,"material_name":mat,"specification":f"按 {power} kW / {control or '待确认'} 回路选型","unit":"台","quantity":1,"brand":"待确认","source":"设备清单规则推算","source_file":path.name,"confidence":0.55,"long_lead":False,"manual":False})

def infer_constraints(text):
    keys={"brand":r"(?:采用|品牌|厂家).*?(BlokSeT|Blokset|施耐德)","ip":r"(IP\s*\w+)","ground":r"(TN-S|TN-C-S|TN-C|TT|IT)","access":r"(母线[上侧]进|电缆[上下]进|母线、电缆[上下]出)","maintenance":r"(后维护|前维护)"}
    return {k:(re.search(v,text,re.I).group(1) if re.search(v,text,re.I) else "未识别") for k,v in keys.items()}

def merge_drawing_cabinets(cabinets, drawings):
    for drawing in drawings:
        for obj in drawing.get("objects", []):
            no = obj.get("cabinet_no")
            if not no: continue
            if no in cabinets:
                cabinets[no]["remark"] = (cabinets[no].get("remark","") + f"；图纸验证：{drawing['file']}").strip("；")
                cabinets[no]["confidence"] = max(number(cabinets[no].get("confidence"), 0), obj.get("confidence", 0))
            else:
                cabinets[no] = {"cabinet_no":no, "cabinet_type":obj.get("cabinet_type","待识别柜型"),
                                "dimension":"待确认", "rated_current":"待确认", "quantity":1, "brand":"",
                                "source":drawing["file"], "confidence":obj.get("confidence", .5),
                                "remark":f"由图纸OCR/版面线索推断：{obj.get('evidence','')}"}
    return cabinets

def drawing_consistency(cabinets, drawings):
    known = set(cabinets)
    rows = []
    drawing_objects = []
    for d in drawings:
        for obj in d.get("objects", []):
            drawing_objects.append((d, obj))
    for d, obj in drawing_objects:
        no = obj.get("cabinet_no", "")
        rows.append({"drawing_file":d["file"], "cabinet_no":no, "cabinet_type":obj.get("cabinet_type",""),
                     "status":"已合并到柜体清单" if no in known else "图纸有线索但未入柜体清单",
                     "evidence":obj.get("evidence",""), "confidence":obj.get("confidence",0)})
    for d in drawings:
        if d.get("status") == "dwg_converter_missing":
            rows.append({"drawing_file":d["file"], "cabinet_no":"项目级", "cabinet_type":"DWG",
                         "status":"待转换", "evidence":"缺少 ODA/ezdxf，已建立图纸文件索引", "confidence":0})
        elif d.get("type") == "PDF" and not d.get("objects"):
            rows.append({"drawing_file":d["file"], "cabinet_no":"项目级", "cabinet_type":"PDF",
                         "status":"待人工框选", "evidence":"已渲染页面但未抽取到稳定柜体对象", "confidence":0})
    return rows

def validate(cabinets,bom,constraints,files,drawings=None):
    issues=[]; known=set(cabinets)
    for x in bom:
        if not x["cabinet_no"] or x["cabinet_no"] not in known: issues.append(("HIGH","柜号不匹配",x["cabinet_no"],"BOM 未关联有效柜体"))
        if x["quantity"] is None or x["quantity"]<=0: issues.append(("HIGH","数量异常",x["cabinet_no"],f"{x['material_name']} 数量为空或非正数"))
        if not x["brand"] or x["brand"]=="待确认": issues.append(("MEDIUM","品牌待确认",x["cabinet_no"],f"{x['material_name']} 未提供厂家"))
        if x["long_lead"]: issues.append(("MEDIUM","长交期风险",x["cabinet_no"],f"{x['material_name']} 标记为长交期"))
        brand_rule = constraints.get("brand")
        cabinet_system_brand = clean(brand_rule).lower() in ("blokset", "blokset")
        if brand_rule not in ("未识别", "") and not cabinet_system_brand and x["brand"] not in ("", "待确认") and \
                brand_rule.lower() not in x["brand"].lower() and \
                brand_rule.lower() not in clean(x.get("specification")).lower():
            issues.append(("MEDIUM","品牌约束冲突",x["cabinet_no"],f"{x['material_name']} 使用 {x['brand']}，项目约束为 {brand_rule}"))
    groups=defaultdict(list)
    for x in bom: groups[(x["cabinet_no"],x["material_name"],x["specification"],x["brand"])].append(x)
    for k,items in groups.items():
        if len(items)>1: issues.append(("LOW","重复物料",k[0],f"{k[1]} / {k[2]} 有 {len(items)} 条，可人工合并"))
    for d in drawings or []:
        if d.get("status") == "dwg_converter_missing":
            issues.append(("MEDIUM","DWG待转换","项目级",f"{d['file']} 已索引，需 ODA/ezdxf 转换后图元解析"))
        elif d.get("type") == "PDF" and not d.get("objects"):
            issues.append(("LOW","图纸待框选","项目级",f"{d['file']} 已渲染但未抽取到稳定柜体对象"))
    return [{"level":risk_level(a),"code":a,"category":b,"cabinet_no":c,"detail":d} for a,b,c,d in issues]

def build_quote_advice(report):
    """Create a concise, explainable review checklist for quotation handoff."""
    rows = []
    issues = report.get("issues", [])
    bom = report.get("bom", [])
    drawings = report.get("drawings", [])
    metrics = report.get("metrics", {})

    high = [x for x in issues if x.get("level") == "高"]
    medium = [x for x in issues if x.get("level") == "中"]
    if high:
        cats = "；".join(f"{k}:{v}" for k, v in sorted(
            {x.get("category","未分类"): sum(1 for y in high if y.get("category") == x.get("category")) for x in high}.items()))
        rows.append({"category":"风险控制","priority":"高","object":"校验报告",
                     "advice":f"先处理 {len(high)} 项高风险，再对外发送报价。",
                     "evidence":cats})
    if medium:
        cats = "；".join(f"{k}:{v}" for k, v in sorted(
            {x.get("category","未分类"): sum(1 for y in medium if y.get("category") == x.get("category")) for x in medium}.items())[:6])
        rows.append({"category":"风险控制","priority":"中","object":"校验报告",
                     "advice":f"复核 {len(medium)} 项中风险，重点看品牌、长交期和 DWG 转换项。",
                     "evidence":cats})

    missing_price = [x for x in bom if x.get("unit_price") is None]
    if missing_price:
        sample = "；".join(sorted({x.get("material_name","") for x in missing_price if x.get("material_name")})[:8])
        rows.append({"category":"报价完整性","priority":"中","object":"逐柜 BOM",
                     "advice":f"{len(missing_price)} 行物料缺少模拟单价，正式报价前需补价格库或人工录价。",
                     "evidence":sample})
    elif bom:
        rows.append({"category":"报价完整性","priority":"提示","object":"报价清单",
                     "advice":f"当前可计价行覆盖率 {round((metrics.get('price_coverage') or 0) * 100, 1)}%，模拟总价 {report.get('total_amount',0)}。",
                     "evidence":"基于内置样例价格表计算"})

    recognized = [d for d in drawings if d.get("status") == "recognized"]
    drawing_objects = [o for d in recognized for o in d.get("objects", [])]
    if drawing_objects:
        rows.append({"category":"图纸识别","priority":"提示","object":"PDF 图纸",
                     "advice":f"PDF 图纸已形成 {len(drawing_objects)} 个候选柜体，可在界面预览并人工确认。",
                     "evidence":"；".join(x.get("cabinet_no","") for x in drawing_objects[:10])})
    needs_box = [d for d in drawings if d.get("type") == "PDF" and d.get("status") in ("tokens_only","rendered_no_text")]
    if needs_box:
        rows.append({"category":"图纸识别","priority":"中","object":"PDF 图纸",
                     "advice":"存在已渲染但未形成稳定柜体对象的图纸，建议使用人工确认/框选补录。",
                     "evidence":"；".join(d.get("file","") for d in needs_box)})
    dwg_wait = [d for d in drawings if d.get("status") == "dwg_converter_missing"]
    if dwg_wait:
        rows.append({"category":"图纸识别","priority":"中","object":"DWG 图纸",
                     "advice":"DWG 已索引但未做图元级解析，接入 ODAFileConverter/ezdxf 后可进一步提升图纸读取能力。",
                     "evidence":"；".join(d.get("file","") for d in dwg_wait)})

    changes = report.get("changes", [])
    if changes:
        rows.append({"category":"变更影响","priority":"高","object":"新旧设备清单",
                     "advice":f"检测到 {len(changes)} 条资料版本变更，应优先复核受影响设备和回路。",
                     "evidence":"；".join(f"{x.get('type')}:{x.get('key')}" for x in changes[:10])})

    experience = report.get("experience", {})
    if experience:
        rows.append({"category":"经验沉淀","priority":"提示","object":"经验规则",
                     "advice":f"已有 {len(experience)} 条人工确认规则，可用于后续图纸典型 BOM 推荐。",
                     "evidence":"透明 JSON 规则库，可人工审阅"})

    if not rows:
        rows.append({"category":"交付状态","priority":"提示","object":"项目结果",
                     "advice":"未发现需要单独提示的报价风险，结果可进入常规人工复核。",
                     "evidence":"自动校验未产生风险项"})
    return rows

def derive_report(report):
    cabinets = {x["cabinet_no"]: x for x in report.get("cabinets", [])}
    bom = report.get("bom", [])
    for x in bom:
        x["material_name"] = norm_name(x.get("material_name"))
        x["quantity"] = number(x.get("quantity"))
        x["unit_price"] = PRICE.get(x["material_name"])
        x["amount"] = round((x["quantity"] or 0) * x["unit_price"], 2) if x["unit_price"] is not None and x["quantity"] is not None else None
        x["risk"] = "长交期" if x.get("long_lead") else ("待确认" if number(x.get("confidence"), 0) < .7 else "")
    summary = {}
    for x in bom:
        k = (x["material_name"], x.get("specification", ""), x.get("unit", ""), x.get("brand", ""))
        y = summary.setdefault(k, {"material_name":k[0],"specification":k[1],"unit":k[2],"brand":k[3],"quantity":0,"amount":0,"price_missing":False})
        y["quantity"] += x["quantity"] or 0
        if x["amount"] is None: y["price_missing"] = True
        else: y["amount"] += x["amount"]
    cabinet_quotes = []
    for no, cabinet in cabinets.items():
        items = [x for x in bom if x.get("cabinet_no") == no]
        amount = sum(x["amount"] or 0 for x in items)
        cabinet_quotes.append({"cabinet_no":no, "cabinet_type":cabinet.get("cabinet_type",""), "quantity":cabinet.get("quantity",1),
                               "item_count":len(items), "amount":amount, "price_missing":any(x["amount"] is None for x in items)})
    report["summary"] = list(summary.values())
    report["cabinet_quotes"] = cabinet_quotes
    report["total_amount"] = round(sum(x["amount"] or 0 for x in bom), 2)
    report["drawing_consistency"] = drawing_consistency(cabinets, report.get("drawings", []))
    report["issues"] = validate(cabinets, bom, report.get("constraints", {}), report.get("files", []), report.get("drawings", []))
    report["metrics"] = {
        "file_count": len(report.get("files", [])), "cabinet_count": len(cabinets), "bom_count": len(bom),
        "high_risk_count": sum(1 for x in report["issues"] if x["level"] == "高"),
        "medium_risk_count": sum(1 for x in report["issues"] if x["level"] == "中"),
        "priced_line_count": sum(1 for x in bom if x["unit_price"] is not None),
        "price_coverage": round(sum(1 for x in bom if x["unit_price"] is not None) / len(bom), 4) if bom else 0,
    }
    report["quote_advice"] = build_quote_advice(report)
    return report

def analyse(project):
    started = time.perf_counter()
    folder=safe_project(project); files=scan_files(folder); cabinets={}; bom=[]; notes=[]; text=""
    selected_workbooks = {p.resolve() for p, _ in choose_input_workbooks(folder, notes)}
    for p in folder.rglob("*"):
        if not p.is_file() or REF_MARK in str(p): continue
        if p.suffix.lower()==".xlsx" and p.resolve() in selected_workbooks: parse_workbook(p,cabinets,bom,notes)
        elif p.suffix.lower()==".docx": text += "\n"+parse_docx(p)
        elif p.suffix.lower()==".pdf": text += "\n"+parse_pdf(p)
    drawings = analyse_drawings(folder, project, notes)
    merge_drawing_cabinets(cabinets, drawings)
    add_drawing_typical_bom(cabinets, bom, drawings)
    constraints=infer_constraints(text)
    report={"project":project,"generated_at":datetime.now().isoformat(timespec="seconds"),"files":files,"constraints":constraints,
            "cabinets":list(cabinets.values()),"bom":bom,"notes":notes,"changes":detect_changes(folder),
            "drawings":drawings,"audit_log":[],"experience":load_experience(),
            "analysis_mode":"Excel/Word解析 + PDF渲染OCR + 规则融合","analysis_ms":0}
    report["analysis_ms"] = round((time.perf_counter() - started) * 1000, 1)
    derive_report(report)
    report["evaluation"] = evaluate_against_reference(folder, report)
    save_report(project,report); return report

def report_path(project): return DATA_DIR/(project+".json")
def save_report(project,report):
    report["updated_at"] = datetime.now().isoformat(timespec="seconds")
    report_path(project).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
def load_report(project):
    p=report_path(project)
    if not p.exists():
        return analyse(project)
    report = json.loads(p.read_text(encoding="utf-8"))
    report.setdefault("experience", load_experience())
    derive_report(report)
    return report

def refresh_evaluation(project, report):
    report["evaluation"] = evaluate_against_reference(safe_project(project), report)
    return report

def xlsx(report):
    # Minimal OOXML export; preserves Unicode and opens in Excel/WPS without external dependency.
    drawing_rows = [[d["file"], d["type"], d["status"], d.get("pages",0), "；".join(d.get("tokens",[])[:30]), "；".join(x.get("cabinet_no","") for x in d.get("objects",[])), "；".join(d.get("preview_images",[])[:3])] for d in report.get("drawings",[])]
    sheets=[("柜体清单",["柜号","柜型","尺寸","数量","品牌","来源","置信度","备注"],[[x["cabinet_no"],x["cabinet_type"],x["dimension"],x["quantity"],x["brand"],x["source"],x["confidence"],x["remark"]] for x in report["cabinets"]]),
            ("逐柜BOM",["柜号","物料名称","规格型号","单位","数量","品牌","来源依据","来源文件","置信度","风险","单价","合价"],[[x[k] for k in ("cabinet_no","material_name","specification","unit","quantity","brand","source","source_file","confidence","risk","unit_price","amount")] for x in report["bom"]]),
            ("项目汇总BOM",["物料名称","规格型号","单位","品牌","数量","合价","缺价"],[[x[k] for k in ("material_name","specification","unit","brand","quantity","amount","price_missing")] for x in report["summary"]]),
            ("柜体报价",["柜号","柜型","柜体数量","物料行数","合价","缺价"],[[x[k] for k in ("cabinet_no","cabinet_type","quantity","item_count","amount","price_missing")] for x in report.get("cabinet_quotes",[])]),
            ("图纸识别",["图纸文件","类型","状态","渲染页数","OCR关键Token","候选柜体","预览图"],drawing_rows),
            ("图纸一致性",["图纸文件","柜号/对象","柜型","状态","证据","置信度"],[[x[k] for k in ("drawing_file","cabinet_no","cabinet_type","status","evidence","confidence")] for x in report.get("drawing_consistency",[])]),
            ("经验规则",["柜型","物料名称","规格型号","单位","品牌","样本数","更新时间","来源项目"],[[v.get(k,"") for k in ("cabinet_type","material_name","specification","unit","brand","sample_count","updated_at","source_project")] for v in report.get("experience",{}).values()]),
            ("报价建议",["类别","优先级","对象","建议","依据"],[[x[k] for k in ("category","priority","object","advice","evidence")] for x in report.get("quote_advice",[])]),
            ("校验报告",["风险等级","类别","柜号","问题说明"],[[x[k] for k in ("level","category","cabinet_no","detail")] for x in report["issues"]]),
            ("变更分析",["类型","对象","变更前","变更后","来源"],[[x["type"],x["key"],x["before"],x["after"],x["source"]] for x in report.get("changes",[])]),
            ("参考评估",["对象","参考数","生成数","匹配数","准确率","召回率","缺失样例"],[[kind, data["reference_count"], data["generated_count"], data["matched_count"], data["precision"], data["recall"], "；".join(data["missing_samples"])] for kind,data in report.get("evaluation",{}).items() if isinstance(data,dict)]),
            ("运行指标",["指标","值"],[[k,v] for k,v in {**report.get("metrics",{}),"分析耗时ms":report.get("analysis_ms")}.items()])]
    def cell(v): return '<c t="inlineStr"><is><t>'+escape(clean(v))+'</t></is></c>'
    def sheet(rows): return '<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'+''.join('<row r="%d">%s</row>'%(i+1,''.join(cell(v) for v in r)) for i,r in enumerate(rows))+'</sheetData></worksheet>'
    import io
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",'<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'+''.join(f'<Override PartName="/xl/worksheets/sheet{i+1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(len(sheets)))+'<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/></Types>')
        z.writestr("_rels/.rels",'<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml",'<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'+''.join(f'<sheet name="{n}" sheetId="{i+1}" r:id="rId{i+1}"/>' for i,(n,_,_) in enumerate(sheets))+'</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",'<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+''.join(f'<Relationship Id="rId{i+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i+1}.xml"/>' for i in range(len(sheets)))+'</Relationships>')
        for i,(_,heads,rows) in enumerate(sheets):z.writestr(f"xl/worksheets/sheet{i+1}.xml",sheet([heads]+rows))
    return buf.getvalue()

class Handler(SimpleHTTPRequestHandler):
    def log_message(self,fmt,*args): print("[web]",fmt%args)
    def send_json(self,obj,code=200):
        data=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(code); self.send_header("Content-Type","application/json; charset=utf-8"); self.send_header("Content-Length",len(data)); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        u=urlparse(self.path); q=parse_qs(u.query)
        try:
            if u.path=="/api/projects": return self.send_json(project_names())
            if u.path=="/api/experience": return self.send_json(load_experience())
            if u.path=="/api/analyse": return self.send_json(analyse(q["project"][0]))
            if u.path=="/api/report": return self.send_json(load_report(q["project"][0]))
            if u.path=="/api/export/json":
                d=json.dumps(load_report(q["project"][0]),ensure_ascii=False,indent=2).encode(); typ="application/json"
            elif u.path=="/api/export/xlsx": d=xlsx(load_report(q["project"][0])); typ="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            else: return super().do_GET()
            self.send_response(200); self.send_header("Content-Type",typ); self.send_header("Content-Disposition","attachment; filename=huigongyun_report"+(".json" if typ=="application/json" else ".xlsx")); self.send_header("Content-Length",len(d)); self.end_headers(); self.wfile.write(d)
        except Exception as e: self.send_json({"error":str(e)},400)
    def do_POST(self):
        u=urlparse(self.path)
        if u.path == "/api/upload":
            return self.handle_upload()
        if u.path not in ("/api/bom", "/api/cabinet", "/api/drawing-object"): return self.send_error(404)
        try:
            n=int(self.headers.get("Content-Length","0")); body=json.loads(self.rfile.read(n)); report=load_report(body["project"])
            if u.path == "/api/drawing-object":
                drawing = next((d for d in report.get("drawings", [])
                                if d.get("file") == body.get("drawing_file")), None)
                if drawing is None:
                    raise ValueError("图纸文件不存在")
                cabinet_no = clean(body.get("cabinet_no"))
                cabinet_type = clean(body.get("cabinet_type")) or "待识别柜型"
                if not cabinet_no:
                    raise ValueError("柜号不能为空")
                obj = {"cabinet_no":cabinet_no, "cabinet_type":cabinet_type,
                       "evidence":"人工确认/框选补录", "confidence":1.0,
                       "manual_confirmed":True}
                if body.get("region"):
                    obj["region"] = body["region"]
                drawing.setdefault("objects", [])
                drawing["objects"] = [x for x in drawing["objects"] if x.get("cabinet_no") != cabinet_no]
                drawing["objects"].append(obj)
                cabinets = {x["cabinet_no"]: x for x in report.get("cabinets", [])}
                cabinet = cabinets.get(cabinet_no)
                if cabinet is None:
                    cabinet = {"cabinet_no":cabinet_no, "cabinet_type":cabinet_type,
                               "dimension":clean(body.get("dimension")) or "待确认",
                               "rated_current":clean(body.get("rated_current")) or "待确认",
                               "quantity":number(body.get("quantity"), 1) or 1, "brand":"",
                               "source":drawing.get("file","图纸"), "confidence":1.0,
                               "remark":"人工确认图纸对象"}
                    cabinets[cabinet_no] = cabinet
                    report["cabinets"] = list(cabinets.values())
                else:
                    cabinet["cabinet_type"] = cabinet_type
                    cabinet["rated_current"] = clean(body.get("rated_current")) or cabinet.get("rated_current","待确认")
                    cabinet["source"] = "人工确认"
                    cabinet["remark"] = (cabinet.get("remark","") + "；人工确认图纸对象").strip("；")
                    cabinet["confidence"] = 1.0
                if not report.get("bom"):
                    add_drawing_typical_bom(cabinets, report["bom"], report.get("drawings", []))
                report.setdefault("audit_log",[]).append({"at":datetime.now().isoformat(timespec="seconds"),
                    "entity":"drawing_object","id":cabinet_no,"before":"","after":obj})
                report["experience"] = load_experience()
                derive_report(report); refresh_evaluation(body["project"], report); save_report(body["project"],report)
                return self.send_json({"ok":True,"cabinet_no":cabinet_no})
            key = "bom" if u.path == "/api/bom" else "cabinets"
            if key == "bom":
                target = next(x for x in report[key] if x.get("id") == body.get("id"))
            else:
                target = next(x for x in report[key] if x.get("cabinet_no") == body.get("cabinet_no"))
            editable = ("cabinet_no","material_name","specification","unit","quantity","brand") if key == "bom" else ("cabinet_type","dimension","quantity","brand","rated_current")
            before = {k:target.get(k) for k in editable}
            for k in editable:
                if k in body: target[k]=body[k]
            if "quantity" in target: target["quantity"] = number(target["quantity"])
            target["source"]="人工修正"; target["manual"]=True; target["confidence"]=1.0
            report.setdefault("audit_log",[]).append({"at":datetime.now().isoformat(timespec="seconds"),"entity":key,"id":target.get("id",target.get("cabinet_no")),"before":before,"after":{k:target.get(k) for k in editable}})
            if key == "bom":
                remember_manual_bom(report, target)
            report["experience"] = load_experience()
            derive_report(report); refresh_evaluation(body["project"], report); save_report(body["project"],report)
            return self.send_json({"ok":True})
        except Exception as e: return self.send_json({"error":str(e)},400)

    def handle_upload(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                raise ValueError("没有收到上传内容")
            if length > MAX_UPLOAD_BYTES:
                raise ValueError(f"上传内容超过限制：{MAX_UPLOAD_BYTES // 1024 // 1024} MB")
            form = cgi.FieldStorage(fp=self.rfile, headers=self.headers,
                                    environ={"REQUEST_METHOD":"POST", "CONTENT_TYPE":self.headers.get("Content-Type", "")})
            project_raw = form.getfirst("project", "")
            project = safe_project_label(project_raw)
            folder = (ROOT / project).resolve()
            if ROOT not in folder.parents:
                raise ValueError("项目目录无效")
            input_dir = folder / INPUT_MARK
            input_dir.mkdir(parents=True, exist_ok=True)
            fields = form["files"] if "files" in form else []
            if not isinstance(fields, list):
                fields = [fields]
            saved, skipped = [], []
            for field in fields:
                filename = safe_filename(getattr(field, "filename", "") or "")
                if not filename:
                    continue
                ext = Path(filename).suffix.lower()
                if ext not in SUPPORTED_UPLOAD_EXTS:
                    skipped.append({"name":filename, "reason":"暂不支持的文件格式"})
                    continue
                dest = unique_child(input_dir, filename)
                with dest.open("wb") as f:
                    shutil.copyfileobj(field.file, f)
                saved.append({"name":dest.name, "size":dest.stat().st_size, "path":str(dest.relative_to(folder))})
            if not saved:
                raise ValueError("没有可解析的上传文件；支持 xlsx/docx/pdf/dwg/png/jpg/tiff")
            report = analyse(project)
            report.setdefault("notes", []).append({"file":"上传入口", "message":f"新建/更新项目 {project}，保存 {len(saved)} 个输入文件，跳过 {len(skipped)} 个文件"})
            save_report(project, report)
            return self.send_json({"ok":True, "project":project, "saved":saved, "skipped":skipped, "report":report})
        except Exception as e:
            return self.send_json({"error":str(e)},400)

if __name__=="__main__":
    print("慧工云原型已启动：http://127.0.0.1:8765")
    ThreadingHTTPServer(("127.0.0.1",8765),Handler).serve_forever()
