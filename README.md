# 慧工云工业图纸 BOM 原型

当前程序面向低压配电图纸，完成“项目输入附件/PDF 图纸 → 柜体识别 → BOM → 可审计预算报价”的流程。

## 当前流程

1. 从项目目录的 `输入资料` 中读取 PDF 图纸（当前输入处理只对项目A有用）。
2. 将 PDF 渲染为高分辨率 PNG，默认 `400 DPI`。
3. 将页面切分为柜体区域。
   - 根据页面空白分隔区域进行启发式切分；无法可靠切分时使用整页。
4. 将各柜体图片以 Base64 形式并行发送给多模态模型。
5. 多模态模型输出每个柜体的完整文字、元器件和电路排布原生描述。
6. 文本模型根据项目输入附件、原生描述和本地知识库生成柜体 BOM。
   - `drawing_direct`：图纸中直接出现的设备和材料。
   - `rule_inferred`：依据电路和技术要求推断的柜内辅材。
7. 字段优先级为：项目输入明确值 > 模型判断 > 本地知识库默认值；缺价时才进入模型预算估算/人工确认。
8. 汇总所有柜体 BOM，生成项目 JSON、CSV 和 Excel。

## 已完成工作

- 支持 PDF 高 DPI 渲染，默认 400 DPI，可在 `.env` 调整。
- 支持项目 A 四象限切图，并支持其他图纸的基础启发式切分。
- 支持多个柜体图片并行调用多模态模型。
- 每个柜体单独保存切图、原生描述、文本模型响应和 BOM JSON。
- 支持一张切图中识别出多个柜体，并分别生成 BOM。
- 支持项目级 Excel：项目汇总、每个柜体独立工作表、材料汇总。
- 读取输入目录中的 `.xlsx/.docx/.csv/.txt`，并在每个柜体提示词中保存可审计的项目上下文和知识库候选。
- 报价区分表价、人工覆盖、模型估算和待确认，保留价格来源、观察日期与置信度；参考报价只用于校准。
- 已使用项目 A 完成从 PDF 到 Excel BOM 的完整验证。

## 运行方式

### 1. 配置模型

复制 `.env.example` 为 `.env`，至少配置：

```dotenv
HUIGONGYUN_OFFLINE=false
MULTIMODAL_API_KEY=你的多模态模型Key
MULTIMODAL_MODEL=你的多模态模型名称
MULTIMODAL_API_URL=模型接口地址
TEXT_LLM_API_KEY=你的文本模型Key
TEXT_LLM_MODEL=你的文本模型名称
TEXT_LLM_API_URL=模型接口地址
```

常用参数：

```dotenv
HUIGONGYUN_RENDER_DPI=400
CABINET_PARALLEL_WORKERS=4
HUIGONGYUN_REQUEST_TIMEOUT=1200
```

### 2. 启动程序

```powershell
conda activate autopaper
cd D:\本科\大四\huigongyun\huigongyun
python app.py
```

打开 `http://127.0.0.1:8765`，选择项目后点击“分析并生成 BOM”。

生成初稿后，可调用 `POST /api/requote` 批量确认价格：

```json
{
  "project": "项目A_IDC机房配电",
  "price_overrides": [{"item_id": "BOM行的item_id", "unit_price": 1000}],
  "discount_factor": 0.95,
  "extra_costs": {"labor": 0, "freight": 0, "packaging": 0, "commissioning": 0}
}
```

接口会同步 JSON、CSV 和项目 Excel；人工确认只作用于当前报告，不会把一次临时价格自动写入知识库。

## 输出内容

每次运行会生成一个独立目录：

```text
.huigongyun_data/bom_reports/runs/<项目名>/<运行批次>/
```

其中包括：

```text
cabinet_crops/                       # 柜体切图
cabinets/<柜体编号>/
  01_cabinet_crop.png                # 柜体图片
  02_multimodal_raw_description.txt  # 多模态原生识别结果
  03_bom_prompt.txt                  # 注入项目输入和知识库后的 BOM 提示词
  04_text_bom_response.txt           # 文本模型 BOM 原始响应
  05_bom.json                        # 该柜体最终 BOM
<项目名>_BOM.xlsx                    # 项目级 Excel
```

Excel 包含：

- `项目汇总`：全部柜体的 BOM 明细。
- 每个柜体一个工作表。
- `材料汇总`：按物料名称、规格、单位和来源类型汇总。
- `报价汇总`：单价、金额、价格来源、估算行数和待确认行数。

本地知识库优先读取项目根目录的 `knowledge_base/`；为兼容已有工作区，没有该目录时读取 `.huigongyun_data/knowledge_base/`。`sample_calibration.json` 不参与运行时定价，只有 `runtime_eligible=true` 的价格观察才可直接采用。

如果从供应商或公开价格库拿到 CSV/Excel，可批量导入而不是逐项手填：

```powershell
python -m tools.import_price_observations C:\下载\某品牌价格表.xlsx --source-url https://来源页面 --enable
```

表中至少包含“型号/规格”和“单价/价格”列；可选“品牌、日期、含税”。不加 `--enable` 时只入库待核验，不会自动用于报价。

项目级结果还会写入：

```text
.huigongyun_data/bom_reports/<项目名>.json
.huigongyun_data/bom_reports/<项目名>.csv
```

## 代码目录

```text
core/       # 配置和数据模型
pipeline/   # 图纸切分、柜体识别与 BOM 流程
services/   # PDF、OCR、模型调用、Excel 和报告服务
tools/      # 单图测试、BOM 导出等工具
legacy/     # 旧版原型
```
