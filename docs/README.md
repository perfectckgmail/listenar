# fumadocs-ui-template

这是用 [Create Fumadocs](https://github.com/fuma-nama/fumadocs)
生成的 Next.js 应用。

启动开发服务器：

```bash
bun run dev
```

用浏览器打开 http://localhost:3000 即可看到结果。

## 探索

在项目里可以看到：

- `lib/source.ts`：内容源适配器的代码，[`loader()`](https://fumadocs.dev/docs/headless/source-api) 提供了访问内容的接口。
- `lib/layout.shared.tsx`：布局的共享配置，可选，但建议保留。

| 路由                     | 说明                                               |
| ------------------------- | ------------------------------------------------------ |
| `app/(home)`              | 落地页以及其他页面的路由组。                        |
| `app/docs`                | 文档布局与页面。                                    |
| `app/api/search/route.ts` | 搜索的 Route Handler。                              |

### Fumadocs MDX

项目里已经包含 `source.config.ts` 配置文件，你可以按需调整 frontmatter schema 等选项。

更多细节请阅读[介绍](https://fumadocs.dev/docs/mdx)。

## 了解更多

想进一步了解 Next.js 和 Fumadocs，可以看看下面这些
资源：

- [Next.js 文档](https://nextjs.org/docs) - 了解 Next.js 的
  功能与 API。
- [学习 Next.js](https://nextjs.org/learn) - 交互式 Next.js 教程。
- [Fumadocs](https://fumadocs.dev) - 了解 Fumadocs
