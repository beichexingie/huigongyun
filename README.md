# 慧工云：低压成套电气 BOM 与报价辅助系统

面向低压成套电气项目的资料解析、BOM 整理与报价辅助系统。

慧工云从 CAD 图纸、PDF、Excel 和技术文档中提取柜体、元器件及技术约束，生成可审阅的柜体 BOM，并在人工确认后补充价格和导出项目报价表。系统适用于低压配电柜、动力柜、控制柜等场景，但不替代工程师对图纸、型号、数量和最终报价的审核。

> **项目状态**：当前项目以本地部署和内部验证为主。模型服务、ODA File Converter 和 CAD Viewer 按场景启用，部署前请阅读“部署”和“配置”章节。

## 功能概览

- **多来源资料处理**：支持 `DWG`、`DXF`、`PDF`、`XLSX`、`XLS`、`DOCX` 和 `TXT`。
- **CAD 区域分析**：在 CAD Viewer 中人工框选或使用自动识别结果，提取区域图片和文字摘要。
- **独立来源提取**：各类资料先分别处理，再按证据进行柜体匹配与 BOM 融合。
- **柜体与物料分层**：分开保存柜体数量和单台柜内物料数量，避免数量口径混淆。
- **技术约束应用**：将技术文档中的品牌、结构和配置要求用于 BOM 复核，并保留审计信息。
- **断点续跑**：处理过程按运行实例保存，可以查看历史运行并从已有阶段继续。
- **报价与 Excel 导出**：支持价格候选、人工确认状态、项目汇总和单柜 BOM 页签导出。
- **离线优先**：未配置模型和网络搜索时，仍可运行资料盘点、Excel 处理和本地结果管理。

## 工作流程

```text
项目资料 → 资料盘点与来源分析 → 独立来源 BOM
                                  ↓
                 柜体匹配、物料融合、冲突记录
                                  ↓
                 技术约束复核与价格候选
                                  ↓
                 人工审核 → 报价汇总 / BOM Excel
```

系统尽量保留来源、证据和冲突信息；模型识别、OCR 结果、网络价格和自动匹配结果都必须由专业人员复核。

## 部署

### 环境要求

| 组件 | 版本建议 | 必需 | 用途 |
| --- | --- | --- | --- |
| Python | `3.10`–`3.12` | 是 | 后端服务和资料处理 |
| Git | 当前稳定版 | 是 | 获取和更新代码 |
| pip | 随 Python 提供 | 是 | 安装 Python 依赖 |
| ODA File Converter | 与操作系统匹配 | 处理 DWG 时推荐 | 将 DWG 转换为 DXF |
| Node.js / pnpm | 仅维护前端源码时需要 | 否 | 当前发布形态使用预构建 CAD Viewer |

### 1. 获取代码

```bash
git clone <repository-url>
cd huigongyun
```

将 `<repository-url>` 替换为实际仓库地址。后续命令均在包含 `app.py` 的项目根目录执行。

### 2. 创建 Python 虚拟环境

Windows PowerShell：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

如果 PowerShell 阻止激活脚本，可只对当前终端临时放行：

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Linux / macOS：

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 3. 创建 `.env`

```bash
cp .env.example .env
```

Windows PowerShell 使用 `Copy-Item .env.example .env`。首次启动建议保持离线模式：

```dotenv
HUIGONGYUN_OFFLINE=true
```

需要启用模型处理 PDF/CAD 图像、BOM 融合或技术约束时，再填写模型配置并设置 `HUIGONGYUN_OFFLINE=false`。

### 4. 配置 ODA File Converter

`DXF` 可以由 `ezdxf` 直接解析；`DWG` 通常需要先转换为 `DXF`。安装 ODA File Converter 后，在 `.env` 中填写本机实际路径：

```dotenv
ODA_FILE_CONVERTER=C:/Program Files/ODA/ODAFileConverter/ODAFileConverter.exe
ODA_FILE_CONVERTER_TIMEOUT=300
```

如果项目同时提供同名 DXF，系统会复用可用的 DXF。ODA 未安装或转换失败时，CAD 来源会被跳过，其他资料类型仍可继续处理。

### 5. 启动服务

```bash
python app.py
```

浏览器访问 <http://127.0.0.1:8765>。项目首页、资料工作台、CAD 工作区和 CAD Viewer 静态资源由同一个 Python 服务提供，正常使用不需要额外启动前端服务。

## 配置说明

配置优先级为：**系统环境变量 > 项目根目录 `.env` > 代码默认值**。`.env` 只用于本地部署，包含密钥时不得提交到 Git。

### 基础配置

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `HUIGONGYUN_OFFLINE` | `true` | 是否关闭外部模型和网络能力 |
| `HUIGONGYUN_REQUEST_TIMEOUT` | `1200` | 单次模型请求超时，单位为秒 |
| `HUIGONGYUN_RENDER_DPI` | `400` | PDF 渲染分辨率，越高越清晰但更耗时 |
| `HUIGONGYUN_USE_SYSTEM_PROXY` | `false` | 是否使用系统代理 |
| `CABINET_PARALLEL_WORKERS` | `4` | 柜体处理并发数，资源有限时可调低 |
| `ODA_FILE_CONVERTER` | 空 | ODA 可执行文件路径 |
| `ODA_FILE_CONVERTER_TIMEOUT` | `300` | DWG 转换超时时间，单位为秒 |

### 模型配置

模型接口应兼容 OpenAI Chat Completions 格式。多模态模型负责 PDF/CAD 图像理解，文本模型负责结构化提取、BOM 融合和技术约束应用。

```dotenv
HUIGONGYUN_OFFLINE=false
MULTIMODAL_API_KEY=replace-with-your-key
MULTIMODAL_MODEL=replace-with-your-multimodal-model
MULTIMODAL_API_URL=https://your-provider.example/v1/chat/completions
TEXT_LLM_API_KEY=replace-with-your-key
TEXT_LLM_MODEL=replace-with-your-text-model
TEXT_LLM_API_URL=https://your-provider.example/v1/chat/completions
TEXT_LLM_JSON_MODE=true
```

相关变量还包括 `MULTIMODAL_MAX_IMAGE_DIMENSION`、`MULTIMODAL_JPEG_QUALITY`、`MULTIMODAL_MAX_TOKENS`、`TEXT_LLM_MAX_TOKENS`、`TEXT_LLM_REASONING_EFFORT` 和 `TEXT_LLM_THINKING`。不同供应商支持的参数不同，不支持时应清空或关闭对应选项。

### 网络搜索（可选）

配置 `SERPER_API_KEY`、`SERPER_API_URL`、`SERPER_NUM_RESULTS`、`WEB_RESEARCH_MAX_ITEMS`、`WEB_RESEARCH_CACHE_DAYS` 和 `WEB_RESEARCH_ARCHIVE_CANDIDATES`。不配置 `SERPER_API_KEY` 时网络搜索保持关闭；搜索结果只是待审核候选，不应直接作为正式报价依据。

## CAD Viewer

当前发布形态使用预构建 CAD Viewer。普通使用者不需要安装 Node.js、pnpm 或 `node_modules`，但开源发行包必须保留：

```text
frontend/cad-viewer/packages/cad-simple-viewer-example/dist/
├── index.html
├── viewer-runtime.iife.js
├── assets/
└── workers/
```

`dist/workers/` 是运行所需资源，遗漏后可能出现 Viewer 一直加载或页面报 `404`。当前工作区没有前端根 `package.json`、`pnpm-lock.yaml` 和完整 `src` 源码，因此不把前端源码构建写成普通用户的安装步骤。若要提供可复现构建，需要同时发布完整前端 workspace、锁文件、构建脚本和源代码。

## 使用说明

1. 启动 `python app.py` 并打开首页。
2. 选择项目，系统扫描项目目录中的可处理资料。
3. 如需处理 CAD，进入 CAD 工作区进行人工框选或自动识别，也可以跳过 CAD。
4. 点击“自动处理”，系统创建或继续一个 `run_xxx` 运行实例。
5. 检查来源分析、BOM 融合、冲突记录和技术约束结果。
6. 在价格阶段确认品牌、型号、单价和价格来源。
7. 导出项目汇总和单柜 BOM Excel。

### 支持的资料类型

| 类型 | 处理方式 | 缺失或失败时 |
| --- | --- | --- |
| `DWG` / `DXF` | CAD 解析、区域图片和文字摘要 | 跳过 CAD，继续其他来源 |
| `PDF` | 页面渲染、OCR/多模态识别 | 跳过无效页面或 PDF 来源 |
| `XLSX` / `XLS` | 识别设备清单或辅助约束 | 没有 Excel 基线时继续使用其他来源 |
| `DOCX` / `TXT` | 提取技术约束和说明 | 跳过约束应用 |

Excel 是否属于“柜体清单”由表头、行结构和内容综合判断，不依赖固定文件名。被判断为辅助资料的 Excel 会保留为约束，不直接生成 BOM。

### BOM 数量口径

- `cabinet_quantity` 表示项目中该类柜体的台数。
- `items[].quantity` 默认表示单台柜内数量。
- 柜体总价 = 单台柜体总价 × `cabinet_quantity`。
- `needs_confirmation=true` 或缺少价格来源的记录必须人工确认。

## 数据目录

项目输入资料默认放在仓库根目录下的项目文件夹中：

```text
项目名称/
└── 输入资料/
    ├── *.dwg / *.dxf
    ├── *.pdf
    ├── *.xlsx / *.xls
    ├── *.docx
    └── *.txt
```

运行数据默认保存到 `.huigongyun_data/`：

```text
project_runs/       # 运行实例、检查点和结果
cad_regions/        # CAD 区域及相关图片
drawing_pages/      # PDF 页面渲染结果
dwg_conversion/     # DWG 转换临时文件
knowledge_base/     # 本地知识库
web_search_cache/   # 网络搜索缓存
```

完整结果归档在对应的 `run_xxx` 目录，项目根目录的 `current_run.json` 只用于定位最近一次运行。运行产物可能包含图纸、设备信息、模型输入输出和价格数据，请按项目保密要求配置访问权限和备份策略。

## 开发与维护

```text
app.py                         # 本地 HTTP 服务、API 路由和运行编排
index.html                     # 项目首页与结果展示
cad_workspace.html             # CAD 工作区页面
core/                          # 配置、数据模型、知识库和项目上下文
pipeline/                      # PDF、柜体和 BOM 处理流程
services/                      # CAD、模型、融合、报价和报表服务
frontend/cad-viewer/           # 预构建 CAD Viewer
scripts/                       # 辅助脚本
tools/                         # 导入、导出和排查工具
requirements.txt               # Python 依赖
.env.example                   # 配置模板
```

启动前自检：

```bash
python -c "import app; print('app import ok')"
python app.py
```

至少验证首页、资料识别、CAD Viewer 的 `assets/` 和 `workers/`、Excel BOM、`run_xxx` 创建以及 BOM Excel 下载。

