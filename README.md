# 慧工云：低压成套电气 BOM 与报价辅助系统

慧工云面向低压配电柜、动力柜、控制柜等低压成套电气项目，将 CAD 图纸、PDF 图纸、Excel 清单、DOCX/TXT 技术文件等异构资料，转换为可追溯、可审阅、可继续运行的柜体级 BOM，并在 BOM 确认后进入价格匹配与项目报价汇总。

系统的核心原则是“先独立提取、再统一融合、最后报价”：每种资料先保留自己的证据和结果；只有在多来源同时存在时才进行柜体和物料融合；技术约束在融合 BOM 基础上应用；价格、知识库和网络搜索不参与最初的 BOM 事实提取。系统不会替代工程师对图纸、柜号、型号、数量、品牌和最终报价的审核。

> **项目状态**：项目以本地部署为主。PDF/CAD 多模态识别、文本模型、知识库和网络搜索均可按配置启用；某一类资料缺失或处理失败时，系统会跳过该来源，继续处理其他可用来源。

## 完整处理流程

```text
┌──────────────────────┐
│ 选择项目并盘点资料   │
│ DWG/DXF PDF Excel    │
│ DOCX/TXT              │
└──────────┬───────────┘
           │
           ▼
┌──────────────────────┐
│ 创建统一运行实例     │
│ run_xxx / 检查点     │
└──────────┬───────────┘
           │
     ┌─────┼──────────────┬──────────────┐
     │     │              │              │
     ▼     ▼              ▼              ▼
┌───────┐ ┌────────────┐ ┌────────────┐ ┌──────────────┐
│ CAD   │ │ PDF        │ │ Excel      │ │ DOCX/TXT     │
│Viewer │ │ 渲染/OCR   │ │ 清单识别   │ │ 约束提取     │
└───┬───┘ └─────┬──────┘ └─────┬──────┘ └──────┬───────┘
    │           │              │               │
    ▼           ▼              ▼               ▼
┌────────┐ ┌───────────┐ ┌──────────────┐ ┌──────────────┐
│CAD BOM │ │PDF BOM    │ │Excel BOM     │ │技术约束集合  │
│柜体+物料│ │柜体+物料  │ │或辅助约束    │ │原文保留      │
└───┬────┘ └─────┬─────┘ └──────┬───────┘ └──────┬───────┘
    └────────────┴──────────────┴────────────────┘
                         │
                         ▼
              ┌────────────────────────┐
              │ 多来源 BOM 融合         │
              │ 柜体匹配、物料合并、冲突 │
              │ 记录与来源保留           │
              └───────────┬────────────┘
                          │
                          ▼
              ┌────────────────────────┐
              │ 约束应用                 │
              │ 按柜体批量发送 BOM+约束 │
              │ 输出精简、可审阅 BOM     │
              └───────────┬────────────┘
                          │
              ┌───────────┴────────────┐
              ▼                        ▼
      ┌────────────────┐       ┌────────────────┐
      │ 本地知识库匹配 │       │ 网络搜索价格候选│
      │ 型号/品牌/规则 │       │ 仅作为候选证据  │
      └────────┬───────┘       └────────┬───────┘
               └──────────────┬─────────┘
                              ▼
                   ┌────────────────────┐
                   │ 人工确认与价格阶段 │
                   │ 单柜总价/项目汇总  │
                   └─────────┬──────────┘
                             ▼
                   ┌────────────────────┐
                   │ 最终结果与 Excel    │
                   │ 项目报价汇总        │
                   │ 单柜 BOM 页签       │
                   └────────────────────┘
```

所有主阶段都写入同一个运行实例，并记录检查点。中断后可以从最近一个已完成阶段继续，不需要从头重新处理；输入资料缺失时，对应分支直接跳过，其他分支仍然可以继续。

## 重点阶段说明

### 1. 资料盘点与统一运行

项目打开后先扫描 `输入资料/`，识别文件类型、可处理状态和已有处理结果。用户可以选择新的运行，也可以选择历史 `run_xxx` 恢复状态。每次运行的中间结果、检查点和最终结果集中保存在该运行目录中。

### 2. CAD 图纸处理

CAD 是柜体关系和图纸语义的重要来源。用户可以在 CAD Viewer 中人工框选 Region，也可以使用自动识别；人工框选不是后续自动流程的强制前置条件。如果没有有效 Region，系统会跳过 CAD BOM，继续处理 PDF、Excel 和 DOCX/TXT。

CAD 处理步骤如下：

1. 打开 `DWG` 或 `DXF` 图纸；
2. 对 `DWG` 优先尝试使用 ODA File Converter 转换为 `DXF`；
3. 使用 CAD Viewer 展示图纸，人工框选或自动生成 Region；
4. 保存每个 Region 的图片和文字信息；
5. 先提取 CAD 全局辅助信息；
6. 将全局信息与每个 Region 的图片、文字一起发送给多模态/文本模型，直接生成该柜体 BOM；
7. 单独保存柜体信息和柜内物料信息，并执行 BOM 校验。

项目引用的 CAD 相关组件包括：

- `ezdxf`：解析 DXF 文件、读取实体和文字信息；
- `ODA File Converter`：在本地将 DWG 转换为 DXF；
- `cad-viewer`：基于 `@mlightcad` 相关组件的前端 CAD Viewer，用于图纸展示、缩放、框选和 Region 操作；
- CAD Viewer 发布运行时：提交预构建的 `dist/`、`assets/` 和 `workers/`，普通用户不需要提交或安装 `node_modules`。

### 3. PDF 图纸处理

PDF 先按页渲染为 PNG，再执行 OCR 或多模态识别。系统会评估页面是否具有足够的文字和有效内容：空白页、文字过少或识别质量明显不足的页面会被跳过，不会继续进入 BOM 融合，避免把无效图片发送给模型。

有效 PDF 结果会按柜体提取柜号、柜名、柜体数量和柜内元器件，并保留页面、图片和识别证据。

### 4. Excel 处理

Excel 会先判断表格类型，而不是仅根据文件名决定处理方式：

- **柜体/元器件清单**：提取为 Excel 基线 BOM，直接作为独立 BOM 来源；
- **辅助材料或约束表**：保留完整表格内容，作为后续 BOM 约束材料；
- **无法判断或结构异常**：记录警告，不强行把表头、设备编号或其他字段当作柜号。

Excel BOM 与表格行之间保留来源关系，同时区分柜体数量和柜内物料数量。

### 5. DOCX/TXT 技术文档处理

DOCX 和 TXT 默认作为 BOM 约束资料。系统保留文档的完整有效内容，不再只抽取少量规则化字段。约束内容包括柜型、尺寸、防护等级、进出线方式、品牌、断路器配置、母排规格、安装方式和特殊技术要求等。

### 6. 多来源 BOM 融合

CAD、PDF 和 Excel 柜体清单都可以独立产生 BOM；某个来源缺失时不阻塞其他来源。融合阶段主要处理两个问题：

- **柜体一致性**：综合柜号、柜体名称、柜型、规格、进出线关系以及柜内物料集合判断是否为同一个柜体；
- **物料一致性**：按材料名称、型号/规格、品牌、单位和柜体归属合并重复物料，并合并数量。

融合时优先使用明确图纸或清单证据；对 `1D1`、`出线柜` 等不同命名但可能指向同一柜体的情况，先进行候选匹配，再由文本模型结合来源证据做最终判断。系统同时使用不依赖额外模型的文本归一化和余弦相似度计算进行候选召回，设置阈值后再交给 LLM 判断，避免把相似但不同的柜体直接合并。

最终采用双层结构：

- **柜体层**：柜号、柜体名称、柜型、柜体规格、柜体数量；
- **物料层**：材料名称、型号/规格、单位、单台数量、品牌、必要的来源证据。

报价字段不进入初始融合 BOM，在后续报价阶段再补充单价、金额、价格来源等字段。

### 7. 技术约束应用

融合 BOM 完成后，系统按一个或多个柜体组成批次，把 BOM 和 DOCX/TXT/辅助 Excel 约束一起发送给文本模型。批次目标约为 80 个物料项，并根据柜体物料数量自适应调整，避免单次上下文过大或请求数量过少。

该阶段只输出根据约束修订后的 BOM，不重新进行多来源融合，也不输出价格。每批完成后立即写入运行目录，支持失败重试、JSON 解析重试和阶段断点续跑。

### 8. 本地知识库

知识库用于补充已有的品牌、型号、规格和选型规则。它不是独立的 BOM 来源，也不会无依据地创造物料；只有在当前资料无法确定且知识库存在明确匹配时，才作为候选信息参与后续审核。知识库结果会保留匹配规则和来源，供工程师确认。

### 9. 网络搜索

网络搜索用于获取型号、品牌和价格相关的外部候选信息。搜索结果只作为报价阶段的候选证据，不直接覆盖图纸、Excel 或技术文档中的明确事实。系统会保存搜索来源、时间和匹配信息，最终价格仍需要人工确认。

### 10. 报价与结果输出

报价阶段在已确认的 BOM 上补充价格字段：

- 单个柜体页签展示该柜的 BOM 和柜体总价；
- 项目汇总页只展示每种柜体的数量、单价和总价；
- Excel 导出同时包含项目报价汇总和各柜体 BOM 页签；
- 未确认的型号、数量、品牌或价格会标记为待确认。

系统尽量保留来源、证据和冲突信息；模型识别、OCR 结果、知识库匹配、网络价格和自动柜体匹配结果都必须由专业人员复核。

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



## 第三方使用说明

- Github开源库：本项目在处理CAD文件时使用了https://github.com/mlightcad/cad-viewer 为基础进行改写。CAD-Viewer 是全球首个完全运行在浏览器端、无需依赖任何后端服务的 Web 版 DXF/DWG 查看与编辑器。本项目在开源项目可渲染CAD的基础上进行业务改造，增加区域识别，区域信息提取，区域图片生成的业务功能。在此特别感谢CAD-Viewer无私的开源工作！ 
- Python开源库：openpyxl 负责 Excel 报表生成与格式写入 ；PyMuPDF、Pillow 负责 PDF 渲染、图像缩放与预处理； ezdxf 负责 DXF 图元解析与区域分析。
- 开源软件：ODA File Converter 将DWG转换为 DXF。
-  第三方联网检索 API：Serper，用于为大模型提供实时互联网搜索能力。业务链路：当知识库缺失元件品牌、型号、价格等关键信息时，文本模型生成检索指令，调用 Serper 执行网页查询；再由大模型校验搜索结果。
