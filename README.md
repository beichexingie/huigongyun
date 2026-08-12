# 慧工云工业图纸 BOM 原型

当前程序面向低压配电图纸，完成“PDF 图纸 → 柜体识别 → 柜体 BOM”的流程。当前不处理价格和报价。

## 当前流程

1. 从项目目录的 `输入资料` 中读取 PDF 图纸（当前输入处理只对项目A有用）。
2. 将 PDF 渲染为高分辨率 PNG，默认 `400 DPI`。
3. 将页面切分为柜体区域。
   - 根据页面空白分隔区域进行启发式切分；无法可靠切分时使用整页。
4. 将各柜体图片以 Base64 形式并行发送给多模态模型。
5. 多模态模型输出每个柜体的完整文字、元器件和电路排布原生描述。
6. 文本模型根据原生描述生成柜体 BOM。
   - `drawing_direct`：图纸中直接出现的设备和材料。
   - `rule_inferred`：依据电路和技术要求推断的柜内辅材。
7. 汇总所有柜体 BOM，生成项目 JSON、CSV 和 Excel。

## 已完成工作

- 支持 PDF 高 DPI 渲染，默认 400 DPI，可在 `.env` 调整。
- 支持项目 A 四象限切图，并支持其他图纸的基础启发式切分。
- 支持多个柜体图片并行调用多模态模型。
- 每个柜体单独保存切图、原生描述、文本模型响应和 BOM JSON。
- 支持一张切图中识别出多个柜体，并分别生成 BOM。
- 支持项目级 Excel：项目汇总、每个柜体独立工作表、材料汇总。
- 已使用项目 A 完成从 PDF 到 Excel BOM 的一个基本流程验证。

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
  03_text_bom_response.txt           # 文本模型 BOM 原始响应
  04_bom.json                        # 该柜体最终 BOM
<项目名>_BOM.xlsx                    # 项目级 Excel
```

Excel 包含：

- `项目汇总`：全部柜体的 BOM 明细。
- 每个柜体一个工作表。
- `材料汇总`：按物料名称、规格、单位和来源类型汇总。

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

## DWG 自动转换 DXF

浏览器选择本地 DWG 时，查看器会先将文件上传到后端。后端调用 ODAFileConverter，默认路径为：

```text
D:/Program Files/ODA/ODAFileConverter 27.1.0/ODAFileConverter.exe
```

转换成功后，DXF 会保存到对应项目的 `输入资料` 目录，并供 `ezdxf` 后端结构化提取使用。若转换失败，查看器仍会继续打开原始 DWG，不影响人工框选 baseline。

可通过环境变量覆盖转换器路径或超时：

```powershell
$env:ODA_FILE_CONVERTER = 'D:/Program Files/ODA/ODAFileConverter 27.1.0/ODAFileConverter.exe'
$env:ODA_FILE_CONVERTER_TIMEOUT = '300'
```


## CAD ??????

??????????????????????????????????????????????????????????

```text
.huigongyun_data/cad_regions/<???>/<run_id>/
  run_summary.json
  regions/<??ID>/
    region.png
    client_region.json
    server_region.json
```

`run_summary.json` ??????????????????????????

- `imageId`???/?? ID?
- `imageFile`?PNG ?????
- `text`????????? TEXT?MTEXT ???????

????? + ??????????????????? JSON??????????????????????????????????????????????????????
