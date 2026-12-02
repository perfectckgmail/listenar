# 为 豆芽儿·聆章 做贡献

感谢你关注豆芽儿·聆章！本文档说明参与贡献时需要遵循的规范与步骤。

## 行为准则

- 尊重他人，包容差异
- 欢迎新人并帮助他们熟悉项目
- 聚焦建设性的反馈
- 尊重不同的观点与经历

## 快速上手

### 前置条件

- **[Bun](https://bun.sh)** - 快速的 JavaScript 运行时与包管理器
  ```bash
  curl -fsSL https://bun.sh/install | bash
  ```

- **[Python 3.12](https://python.org)** - 用于后端开发。豆芽儿·聆章把虚拟环境固定在 3.12，以与 CI 保持一致，因为部分依赖还没有 3.13 版本。在 Debian/Ubuntu 上还需要安装 `python3.12-venv`。
  ```bash
  python3.12 --version  # Should be 3.12.x
  ```

- **[Rust](https://rustup.rs)** - 用于 Tauri 桌面应用（由 Tauri CLI 自动安装）
  ```bash
  rustc --version  # Check if installed
  ```
- **[Tauri 前置依赖](https://v2.tauri.app/start/prerequisites)** - Tauri 所需的系统依赖（随操作系统而异）。

- **Git** - 版本控制

### 开发环境搭建

安装 [just](https://github.com/casey/just)（`brew install just`、`cargo install just` 或 `winget install Casey.Just`），然后：

```bash
git clone https://github.com/YOUR_USERNAME/listenar.git
cd listenar

just setup   # creates venv, installs Python + JS deps
just dev     # starts backend + desktop app
```

`just setup` 会自动处理所有事情，包括：
- 创建一个固定在 3.12 的 Python 虚拟环境（如果已有 venv 的版本不对，会重建）
- 安装 Python 依赖（在 Windows 上检测到 NVIDIA GPU 时安装 CUDA 版 PyTorch）
- 在 Apple 芯片上安装 MLX 依赖
- 安装 JavaScript 依赖

`just dev` 会同时启动后端和桌面应用。如果后端已经在运行（例如在另一个终端里执行了 `just dev-backend`），它会检测到并只启动前端。

其他常用命令：

```bash
just dev-web       # backend + web app (no Tauri/Rust build)
just dev-backend   # backend only
just dev-frontend  # Tauri app only (backend must be running)
just kill          # stop all dev processes
just clean-all     # nuke everything and start fresh
just --list        # see all available commands
```

> **注意：** 开发模式下，应用连接的是手动启动的 Python 服务。
> 随应用打包的服务端二进制只在正式构建中才会使用。

#### Windows 注意事项

justfile 在 Windows 上通过 PowerShell 原生运行，不需要 WSL 或 Git Bash。在带 NVIDIA GPU 的 Windows 机器上，`just setup` 会自动安装支持 CUDA 的 PyTorch 以启用 GPU 加速。Python 3.12 通过 `py -3.12` 启动器定位；如果没装，可以用 `winget install -e --id Python.Python.3.12` 装上。

### 模型下载

模型会在首次使用时从 HuggingFace Hub 自动下载：
- **Whisper**（转写）：首次转写时自动下载
- **Qwen3-TTS**（声音克隆）：首次生成时自动下载（约 2-4GB）

首次使用会因为下载模型而稍慢，之后的运行会直接使用缓存中的模型。

### 构建

**构建正式版应用：**

```bash
just build        # Build CPU server binary + Tauri installer
```

在 Windows 上，如果要构建带 CUDA 支持的版本用于本地测试：

```bash
just build-local  # Build CPU + CUDA server binaries + Tauri installer
```

这会构建 CPU 版 sidecar（与应用一起分发）、CUDA 二进制（放在 `%APPDATA%/sh.douyaer.lingzhang/backends/` 下，供运行时切换 GPU 后端），以及可安装的 Tauri 应用。

会在 `tauri/src-tauri/target/release/bundle/` 下生成对应平台的安装包（`.dmg`、`.msi`、`.AppImage`）。

**单独构建某个目标：**

```bash
just build-server       # CPU server binary only
just build-server-cuda  # CUDA server binary only (Windows)
just build-tauri        # Tauri desktop app only
just build-web          # Web app only
```

**使用本地 Qwen3-TTS 开发版构建：**

如果你正在开发或修改 Qwen3-TTS 库，把环境变量 `QWEN_TTS_PATH` 指向你的本地克隆：

```bash
export QWEN_TTS_PATH=~/path/to/your/Qwen3-TTS
just build-server
```

这样 PyInstaller 会使用你本地的 qwen-tts 版本，而不是 pip 安装的包。

### 生成 OpenAPI 客户端

启动后端服务后：
```bash
./scripts/generate-api.sh
```
这会下载 OpenAPI schema，并在 `app/src/lib/api/` 中生成 TypeScript 客户端。

### 把资源转成 Web 格式

为了优化网页里的图片和视频，运行：
```bash
bun run convert:assets
```
该脚本会：
- 把 PNG 转成 WebP（压缩率更好，画质不变）
- 把 MOV 转成 WebM（VP9 编码，文件更小）
- 处理 `docs/public/` 下的文件
- **转换成功后删除原文件**

**前置要求：** 安装 `webp` 和 `ffmpeg`：
```bash
brew install webp ffmpeg
```

> **注意：** 提交新的图片或视频前先跑一遍这个命令，可以让仓库体积保持精简。

## 开发流程

### 1. 创建分支

```bash
git checkout -b feature/your-feature-name
# or
git checkout -b fix/your-bug-fix
```

### 2. 编写改动

- 写出干净、可读的代码
- 遵循现有的代码风格
- 为复杂逻辑补充注释
- 按需更新文档

### 3. 测试你的改动

- 在应用里手动测试
- 确认后端 API 端点可用
- 检查 TypeScript/Python 报错
- 确认 UI 组件渲染正确

### 4. 提交改动

写清楚、有描述性的提交信息：

```bash
git commit -m "Add feature: voice profile export"
git commit -m "Fix: audio playback stops after 30 seconds"
```

### 5. 推送并创建 Pull Request

```bash
git push origin feature/your-feature-name
```

然后在 GitHub 上创建 Pull Request，并包含：
- 清晰的改动说明
- 截图（涉及 UI 改动时）
- 关联的 issue

## 代码风格

### TypeScript/React

- 开启 TypeScript strict 模式
- 遵循 React 最佳实践
- 使用带 hooks 的函数式组件
- 优先使用具名导出
- 用 Biome 格式化（会自动执行）

```typescript
// Good
export function ProfileCard({ profile }: { profile: Profile }) {
  return <div>{profile.name}</div>;
}

// Avoid
export const ProfileCard = (props) => { ... }
```

### Python

- 遵循 PEP 8 风格指南
- 使用类型注解
- I/O 操作使用 async/await
- 用 Black 格式化（如果已配置）

```python
# Good
async def create_profile(name: str, language: str) -> Profile:
    """Create a new voice profile."""
    ...

# Avoid
def create_profile(name, language):
    ...
```

### Rust

- 遵循 Rust 惯例
- 使用有意义的变量名
- 显式处理错误
- 用 `rustfmt` 格式化

## 项目结构

```
listenar/
├── app/              # Shared React frontend
│   └── src/
│       ├── components/   # UI components
│       ├── lib/          # Utilities and API client
│       └── hooks/        # React hooks
├── backend/          # Python FastAPI server
│   ├── main.py       # API routes
│   ├── tts.py        # Voice synthesis
│   └── ...
├── tauri/            # Desktop app wrapper
│   └── src-tauri/    # Rust backend
└── scripts/          # Build scripts
```

## 可参与的方向

### 🐛 缺陷修复

- 先看看已有的 issue 里有没有待修的缺陷
- 充分测试你的修复
- 条件允许时补上测试

### ✨ 新功能

- 提出方案前，先看 README.md 里的路线图，以及 [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) 里的工程状态——里面按优先级列出了任务（Tier 1 → 3）、已知的架构瓶颈，以及正在评估中的候选 TTS 引擎（包括其中一些被排后的原因）
- 大型功能先在 issue 里讨论
- 功能要聚焦，边界要清晰

### 📚 文档

- 提升 README 的清晰度
- 补充代码注释
- 编写 API 文档
- 编写教程或指南

### 🎨 UI/UX 改进

- 改善无障碍体验
- 提升视觉设计
- 优化性能
- 增加动画与过渡效果

### 🔧 工程基础设施

- 改进构建流程
- 完善 CI/CD
- 优化打包体积
- 补充测试基础设施

## API 开发

新增 API 端点时：

1. **在 `backend/main.py` 中添加路由**
2. **在 `backend/models.py` 中创建 Pydantic 模型**
3. **在合适的模块中实现业务逻辑**
4. **更新 OpenAPI schema**（FastAPI 会自动完成）
5. **重新生成 TypeScript 客户端：**
   ```bash
   bun run generate:api
   ```
6. **在 `backend/README.md` 中补充端点文档**

## 测试

目前测试以手动为主。新增测试时：

- **后端**：用 pytest 写 Python 测试
- **前端**：用 Vitest 写 React 组件测试
- **端到端**：用 Playwright 写端到端测试（未来计划）

## Pull Request 流程

1. **按需更新文档**
2. **确认代码符合风格规范**
3. **充分测试你的改动**
4. **在 CHANGELOG.md 中记录改动**
5. **请维护者 review**

### PR 检查清单

- [ ] 代码符合风格规范
- [ ] 文档已更新
- [ ] 改动已测试
- [ ] 没有破坏性改动（或已写明）
- [ ] CHANGELOG.md 已更新

## 发布流程

发布由维护者负责：

1. **用 bumpversion 提升版本号：**
   ```bash
   # Install bumpversion (if not already installed)
   pip install bumpversion
   
   # Bump patch version (0.1.0 -> 0.1.1)
   bumpversion patch
   
   # Or bump minor version (0.1.0 -> 0.2.0)
   bumpversion minor
   
   # Or bump major version (0.1.0 -> 1.0.0)
   bumpversion major
   ```
   
   这会自动：
   - 更新所有文件里的版本号（`tauri.conf.json`、`Cargo.toml`、所有 `package.json`、`backend/main.py`）
   - 创建一个记录版本变更的 git commit
   - 创建一个 git tag（例如 `v0.1.1`、`v0.2.0`）

2. **在 CHANGELOG.md 中写发布说明**

3. **推送 commit 和 tag：**
   ```bash
   git push
   git push --tags
   ```

4. **推送 tag 后，GitHub Actions 会自动构建并发布**

## 排错

常见问题与解决办法见 [docs/content/docs/overview/troubleshooting.mdx](docs/content/docs/overview/troubleshooting.mdx)。

**快速排查：**

- **后端起不来**：检查 Python 版本（必须是 3.12），确认 venv 已激活，安装依赖
- **Tauri 构建失败**：确认已安装 Rust，用 `cd tauri/src-tauri && cargo clean` 清理后重新构建
- **OpenAPI 客户端生成失败**：确认后端正在运行，检查 `curl http://localhost:17493/openapi.json`

## 有问题？

- 缺陷或功能需求请开 issue
- 先看看已有的 issue 和讨论
- 阅读代码库，理解现有的实现模式
- 常见问题见 [docs/content/docs/overview/troubleshooting.mdx](docs/content/docs/overview/troubleshooting.mdx)

## 更多资料

- [README.md](README.md) - 项目概览
- [backend/README.md](backend/README.md) - API 文档
- [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) - 持续更新的工程路线图：架构、已发布与进行中的工作、优先级排序的开放 issue、正在评估中的候选 TTS 引擎、架构瓶颈。发布了重要功能、关闭或搁置了某个模型集成、又发现了新的瓶颈时，记得更新它。
- [docs/AUTOUPDATER_QUICKSTART.md](docs/AUTOUPDATER_QUICKSTART.md) - 自动更新器配置
- [SECURITY.md](SECURITY.md) - 安全策略
- [CHANGELOG.md](CHANGELOG.md) - 版本历史

## 许可证

一旦参与贡献，即表示你同意你的贡献将按 MIT 许可证授权。

---

感谢你为豆芽儿·聆章做贡献！🎉
