---
title: "文档开发说明"
description: "豆芽儿·聆章文档站的开发说明"
---

本目录存放豆芽儿·聆章的文档，基于 [Fumadocs](https://fumadocs.dev) 构建。

## 本地开发

### 启动开发服务器

在 `docs/` 目录下：

```bash
bun install
bun run dev
```

文档会在 http://localhost:3000 上打开。

### 目录结构

- `content/docs/overview/` —— 面向用户的指南（安装、快速上手、功能走查）
- `content/docs/developer/` —— 架构、后端内部机制与贡献者指南
- `content/docs/api-reference/` —— 由 `openapi.json` 生成的 API 参考页
- `content/docs/index.mdx` —— 首页
- `public/` —— 静态资源（图片、截图、视频）

### 写文档

- 所有文档页一律用 `.mdx` 文件
- 导航由各级 `content/docs/meta.json` 决定
- 可用的 Fumadocs 组件：`Callout`、`Cards` / `Card`、`Tabs` / `Tab`、`Steps` / `Step`、`Accordion` / `AccordionGroup`、`Files` / `Folder` / `File`
- `api-reference/` 下的页面由 `bun run scripts/generate-openapi.ts` 依据 `openapi.json` 重新生成 —— **不要手工编辑**；要改文案请改 `openapi.json`（它就是 API 参考的内容源），再重跑生成命令
- `api-reference/` 各分组的 `meta.json` 里的 `title` 是手工维护的，生成命令不会覆盖它

## 部署

文档站随 `main` 分支的合并自动部署。
