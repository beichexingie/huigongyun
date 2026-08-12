# 慧工云 CAD 前端

本目录包含慧工云项目使用的 CAD 浏览器前端，基于 `@mlightcad/cad-simple-viewer-example` 定制。

## 目录说明

- `packages/cad-simple-viewer-example`：当前应用入口。
- `packages/cad-simple-viewer`：CAD 数据库、视图、DWG/DXF 加载和渲染核心。
- `packages/cad-simple-ui-plugin`：右侧 CAD 工具栏。
- `packages/cad-html-plugin`、`packages/cad-pdf-plugin`、`packages/cad-svg-plugin`：HTML、PDF、SVG 导出能力。

## 安装与构建

在本目录执行：

```powershell
corepack enable
corepack pnpm install
corepack pnpm --filter @mlightcad/cad-simple-viewer-example build
```

开发运行：

```powershell
corepack pnpm --filter @mlightcad/cad-simple-viewer-example dev
```

开发服务器启动后，前端通过 `VITE_CAD_REGION_API_URL` 和 `VITE_DWG_CONVERTER_API_URL` 访问慧工云后端接口；未设置时默认访问 `http://127.0.0.1:8765`。

## 注意

`node_modules`、`dist`、`lib` 和缓存目录不提交到 GitHub。DWG/DXF 文件及识别结果由内部项目后端管理。