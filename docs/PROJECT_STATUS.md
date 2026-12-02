# 豆芽儿·聆章 项目状态与路线图

> 最后更新：2026-07-02 | 当前版本：**v0.5.0** | 402 个开放 issue | 88 个开放 PR | 1.3M 次下载 · 34.8k star

---

## 目录

1. [架构概览](#architecture-overview)
2. [当前状态](#current-state)
3. [开放 PR —— 分诊与分析](#open-prs--triage--analysis)
4. [开放 Issue —— 分类](#open-issues--categorized)
5. [既有计划文档 —— 状态](#existing-plan-documents--status)
6. [新模型集成 —— 全景](#new-model-integration--landscape)
7. [架构瓶颈](#architectural-bottlenecks)
8. [建议优先级](#recommended-priorities)

---

## 架构概览 <a id="architecture-overview"></a>

**Tauri 外壳（Rust）**承载着一个 **React 前端**（`app/`），后者通过 `localhost:17493` 上的 HTTP 与 **FastAPI 后端**（`backend/`）通信。

后端提供：

- **`TTSBackend` Protocol**，配有七个具体引擎实现：
  - Qwen3-TTS（按平台选择 PyTorch 或 MLX）
  - Qwen CustomVoice（预置说话人，支持 instruct）
  - LuxTTS（速度快，适合 CPU）
  - Chatterbox Multilingual（23 种语言）
  - Chatterbox Turbo（英文，支持副语言标签）
  - TADA（1B 英文，3B 多语言，经由 HumeAI）
  - Kokoro 82M（预置音色，CPU 实时）
- 面向 Whisper（PyTorch 或 MLX-Whisper）的 **`STTBackend` Protocol**
- 用于持久化与时间线编辑的 **Profiles / History / Stories** 服务

### 关键文件

| 层次 | 文件 | 用途 |
|-------|------|---------|
| 后端入口 | `backend/main.py` | FastAPI 应用，全部 API 路由（约 2850 行） |
| TTS protocol | `backend/backends/__init__.py:32-101` | `TTSBackend` Protocol 定义 |
| 模型注册表 | `backend/backends/__init__.py:17-29,153-366` | `ModelConfig` dataclass 与注册表辅助函数 |
| TTS 工厂 | `backend/backends/__init__.py:382-426` | 线程安全的引擎注册表（双重检查锁） |
| PyTorch TTS | `backend/backends/pytorch_backend.py` | 通过 `qwen_tts` 包实现 Qwen3-TTS |
| MLX TTS | `backend/backends/mlx_backend.py` | 通过 `mlx_audio.tts` 实现 Qwen3-TTS |
| LuxTTS | `backend/backends/luxtts_backend.py` | LuxTTS — 速度快，适合 CPU |
| Chatterbox MTL | `backend/backends/chatterbox_backend.py` | Chatterbox Multilingual — 23 种语言 |
| Chatterbox Turbo | `backend/backends/chatterbox_turbo_backend.py` | Chatterbox Turbo — 英文，支持副语言标签 |
| TADA | `backend/backends/hume_backend.py` | HumeAI TADA — 1B 英文 + 3B 多语言 |
| Kokoro | `backend/backends/kokoro_backend.py` | Kokoro 82M — CPU 实时，预置音色 |
| Qwen CustomVoice | `backend/backends/qwen_custom_voice_backend.py` | Qwen CustomVoice — 预置说话人，支持 instruct |
| 平台检测 | `backend/platform_detect.py` | Apple Silicon → MLX，其他 → PyTorch |
| API 类型 | `backend/models.py` | Pydantic 请求/响应模型 |
| HF 进度 | `backend/utils/hf_progress.py` | HFProgressTracker（用 tqdm 补丁展示下载进度） |
| 音频工具 | `backend/utils/audio.py` | `trim_tts_output()`、归一化、音频读写 |
| 前端 API | `app/src/lib/api/client.ts` | 手写的 fetch 封装 |
| 前端类型 | `app/src/lib/api/types.ts` | TypeScript API 类型 |
| 引擎选择器 | `app/src/components/Generation/EngineModelSelector.tsx` | 通用的引擎/模型下拉选择器 |
| 生成表单 | `app/src/components/Generation/GenerationForm.tsx` | TTS 生成界面 |
| 浮动生成框 | `app/src/components/Generation/FloatingGenerateBox.tsx` | 紧凑版生成界面 |
| 模型管理器 | `app/src/components/ServerSettings/ModelManagement.tsx` | 模型下载/状态/进度界面 |
| GPU 加速 | `app/src/components/ServerSettings/GpuAcceleration.tsx` | CUDA 后端切换界面 |
| 生成表单 hook | `app/src/lib/hooks/useGenerationForm.ts` | 表单校验与提交 |
| 语言常量 | `app/src/lib/constants/languages.ts` | 各引擎的语言映射 |

### TTS 生成的工作方式（当前流程）

```
POST /generate
  1. Look up voice profile from DB
  2. Resolve engine from request (qwen | qwen_custom_voice | luxtts | chatterbox | chatterbox_turbo | tada | kokoro)
  3. Get backend: get_tts_backend_for_engine(engine)  # thread-safe singleton per engine
  4. Check model cache → if missing, trigger background download, return HTTP 202
  5. Load model (lazy): tts_backend.load_model(model_size)
  6. Create voice prompt: profiles.create_voice_prompt_for_profile(engine=engine)
       → tts_backend.create_voice_prompt(audio_path, reference_text)
  7. Generate: tts_backend.generate(text, voice_prompt, language, seed, instruct)
  8. Post-process: trim_tts_output() for Chatterbox engines
  9. Save WAV → data/generations/{id}.wav
  10. Insert history record in SQLite
  11. Return GenerationResponse
```

---

## 当前状态 <a id="current-state"></a>

### 自 v0.5.0 以来的两个月动态（2026-04-25 → 2026-06-27）

**仓库在需求持续攀升之际却沉寂了下来。** 0.5.0（Capture 版）于 2026-04-25 发布。此后两个月里，仅有 **2 个 PR 被合并**（#544 即本次发布本身，#550 一个远程 URL 修复），同时新开了 **150 个 issue**，待合并 PR 队列翻了不止三倍，达到 **88** 个。社区仍在持续贡献——翻译、新引擎、GPU 修复——但始终没有得到评审或合并。这是评审与合并的积压，而不是开发积压。

| 指标 | v0.4.1 时（2026-04-18） | 现在（2026-06-27） | Δ |
|--------|------------------------|------------------|---|
| 开放 issue | 232 | 402 | +170 |
| 开放 PR | 12 | 88 | +76 |
| GitHub star | ~28k | 34.8k | +~7k |
| 下载量 | — | 1.3M | — |

**这两个月实际产出如下（均未合并）：**
- **大量社区翻译** —— pt-BR、de-DE、俄语（+文档）、阿拉伯语+RTL、西班牙语（+文档站）、法语、粤语。约 12 个 i18n PR 建立在 0.5.0 落地的 i18next 基础之上。
- **GPU 覆盖类 PR** —— Windows 上的 AMD ROCm（#538）、Intel XPU（#539）、面向 Intel iGPU 的 DirectML（#674）、Blackwell 诊断（#653）、MLX 线程修复（#789）。
- **单个贡献者投下的 17 个加固 PR**（@neuron-tech-ai，均为 2026-05-14）：CI 流水线、Biome、兼容 OpenAI 的 `/v1/audio/speech`、SQLite WAL + 索引、LIKE 注入 / 上传大小限制 / N+1 修复、平台门控。价值很高，但完全没有被评审。
- **新引擎 PR** —— MiniMax 云端、MOSS-TTS-Nano、Fun-CosyVoice3、Parakeet STT。
- **两个体量巨大的 Linux PR** —— 针对 Wayland 启动 panic 的 `tao` vendored 补丁（#748），以及一套 SRT2Voice 工作流（#673）。

**0.5.0 值得优先分诊的回归问题：**
- macOS Apple Silicon —— 所有 TTS 模型在加载时都会让服务器崩溃（#606、#615）；在 M4/M5 上 MLX 回退到 CPU（#706、#650）。
- 导入音频的采集在 30 秒处被截断（#609、#626）；0.5.0 中粘贴功能失效（#762）。
- MCP 存在粗糙之处 —— 带点号的工具名违反 Claude Desktop 的命名规范（#790），经 MCP 传输的音频出现错乱（#780）。
- 润色功能会悄悄把非英文转录翻译成英文（#603）。

**资金模式 —— `$LISTENAR` 代币（#806）：** 这两个月的空档是独立开发者就长期可持续性做出的决定，而非疏于维护或妥协。`$LISTENAR`（Solana）是**官方、由开发者掌控**的代币，也是选定的收入来源——捐赠与赞助不足以覆盖全职工作。应用保持 100% 免费、开源、本地优先，不做订阅。开发者供应部分正被回购并销毁（已执行两次），流动性被锁定。它已支撑约 2–3 个月的全职工作，因此本周起节奏恢复。#806 的讨论串属于社区关切，已透明回应并妥善解决；同时请留意真正的仿冒/社区代币，那是另一回事。

**其他信任/安全信号：** macOS 恶意软件误报仍在持续（#369）；本地 API+MCP 服务器上的 DNS rebinding / Host 头暴露问题已被报告，并附带修复（#778）。

---

### 已发布内容（v0.5.0 — Capture 版）

发布于 2026-04-25（PR #544）。豆芽儿·聆章从一款声音克隆工具成长为完整的声音工作室——语音输入进、智能体语音出，中间还有一台本地 LLM。

- **语音听写** —— 全局热键采集（按住说话 + 切换组合键）、带实时状态的屏幕悬浮胶囊、自动粘贴到当前焦点输入框（带剪贴板存取恢复）、组合键选择界面。限定范围的辅助功能权限（即使粘贴被拒，转录文本仍会落地）。
- **MCP server** 位于 `http://127.0.0.1:17493/mcp` —— 提供 `listenar_speak` / `listenar_transcribe` / `listenar_list_captures` / `listenar_list_profiles`。以 Streamable HTTP 为主传输，附带 stdio sidecar 转接层，可通过 `X-Listenar-Client-Id` 为每个客户端绑定音色。朗读胶囊始终展示由智能体发起的输出。
- **人格设定** —— 音色档案可携带可选的 ≤2000 字符人设。Compose（随机出一句符合角色的台词）与 Speak-in-character（先改写输入再交给 TTS）都基于本地 Qwen3 LLM，该模型同时充当润色模型。
- **润色** —— 端侧 Qwen3 去除口头禅、修正标点，可选自我纠错改写；按 6 token 阈值剥离 Whisper 幻觉循环；逐次采集的开关快照；模型选择器（0.6B / 1.7B / 4B）。
- **`POST /speak` REST 封装**以及 **i18next 基础**（英文 + zh-CN）也已落地。

### 已发布内容（v0.4.x）

**自 v0.3.0 以来的新增：**
- Kokoro 82M TTS 引擎 + 音色档案类型系统（PR #325）
- Qwen CustomVoice 预置引擎 —— 预置说话人并支持 instruct（PR #328）
- Intel Arc（XPU）GPU 支持（PR #320）
- Blackwell GPU（sm_120）CUDA 支持（PR #401）
- 生成取消流程（PR #444）
- 前端质量门禁 + TypeScript 加固（PR #418）
- macOS Intel（x86_64）PyTorch 兼容性（PR #416）
- Kokoro / Chatterbox Multilingual / scipy / transformers 的冻结二进制导入修复（PR #438）
- Linux PipeWire/PulseAudio 监听源检测（PR #457）
- Windows 上关闭 GUI 后服务器仍存活（PR #402）
- 启动时的 GPU 架构兼容性警告（可识别不受支持的 PyTorch 构建）
- cpal Stream 播放可靠性（PR #405）、音频切分稳定性（PR #403）
- 冻结二进制中 torch.from_numpy 与 numpy 2.x 崩溃（PR #361）
- 异步 CUDA 下载锁（PR #428）、NUMBA_CACHE_DIR 环境变量（PR #425）
- 历史记录中的「清除失败项」按钮（PR #412）
- 外部服务器 GUI 启动 + 数据刷新（PR #319）
- 对已缓存的 Qwen/Whisper 模型强制离线模式（PR #318）
- macOS 11 ScreenCaptureKit 启动崩溃修复（PR #424）

**核心 TTS（累计）：**
- Qwen3-TTS 声音克隆（1.7B 与 0.6B 模型，MLX + PyTorch）
- Qwen CustomVoice（预置说话人，instruct）
- LuxTTS —— 快速、适合 CPU 的英文 TTS（PR #254）
- Chatterbox Multilingual —— 支持 23 种语言，含希伯来语（PR #257）
- Chatterbox Turbo —— 副语言标签、低延迟英文（PR #258）
- HumeAI TADA —— 1B 英文 + 3B 多语言（PR #296）
- Kokoro 82M —— CPU 实时、8 种语言、Apache 2.0（PR #325）
- 多引擎架构与线程安全的后端注册表（PR #254）
- 分块 TTS 生成 —— 与引擎无关，去掉了约 500 字符限制（PR #266）
- 异步生成队列（PR #269）
- 后处理音频特效系统（PR #271）
- 音色档案类型系统（预置 vs 克隆，按引擎兼容性门控）
- 集中的 `ModelConfig` 注册表 —— 不再需要按引擎分别维护分派映射
- 共享的 `EngineModelSelector` 组件

**基础设施（累计）：**
- 通过下载二进制实现 CUDA 后端切换（PR #252）、cu128 升级（PR #316）、Blackwell/sm_120（PR #401）
- CUDA 后端拆分为独立版本管理的 server + libs 压缩包（PR #298）
- Intel Arc XPU 支持（PR #320）
- Docker + web 部署（PR #161）
- 后端重构：模块化架构、风格指南、工具链（PR #285）
- 设置大改版：路由式子标签页、服务器日志、更新日志、关于页面（PR #294）
- Windows 支持：CUDA 检测、跨平台 justfile、服务器生命周期（PR #272、#402）
- 通过 pactl 监听源检测实现 Linux 音频采集（PR #457）
- macOS Intel x86_64 兼容性（PR #416）
- 支持多样本的音色档案
- Stories 编辑器（多轨 DAW 时间线）
- Whisper 转录（base、small、medium、large、turbo 各版本）
- 模型管理界面，内嵌下载进度 + 目录迁移（PR #268）
- 下载取消/清除界面与错误面板（PR #238）
- 带缓存与取消功能的生成历史（PR #444）
- 流式生成端点（仅 MLX）
- 音频播放器卡死修复 + 体验优化（PR #293）
- 将 CORS 限制在已知的本地来源（PR #88）

### 已放弃 / 列入待办的集成

| 模型 | PR / 分支 | 原因 |
|-------|-------------|--------|
| **CosyVoice2/3** | PR #311 | 输出质量太差。依赖沉重、没有 PyPI 包、需要 5 个以上的适配层。该 PR 应当关闭。 |
| **VoxCPM 1.5 / VoxCPM2** | `listenar-new-models` 分支调研（2026-04-18） | **已列入待办。** 详见下方详细分析。 |

#### VoxCPM —— 评估笔记（2026-04-18）

**项目：** [OpenBMB/VoxCPM](https://github.com/OpenBMB/VoxCPM) —— 无 tokenizer 的 TTS，2B 参数（VoxCPM2），端到端 diffusion 自回归架构，30 种语言，48 kHz 输出，Apache 2.0，`pip install voxcpm`。

**它看起来有意思的原因：**
- 干净的 PyPI 安装（`pip install voxcpm`）
- Apache 2.0 —— 商用无虞
- 通过 `reference_wav_path` 进行声音克隆，可选 `prompt_wav_path` + `prompt_text` 实现「终极」克隆
- 通过 `generate_streaming()` 提供的流式 API
- 零样本克隆 + 通过文本中的括号前缀控制风格（`(slightly faster, cheerful tone)...`）
- 从演示来看输出质量相对较高

**我们将其列入待办的原因：**
- **实际上仅支持 CUDA。** README 将 `CUDA ≥ 12.0` 列为硬性要求。源码中的 `from_pretrained(device=None|"auto")` 声称「优先 CUDA，其次 MPS，最后 CPU」，但实际情况是：
  - **MPS（Apple Silicon）在上游就是坏的** —— OpenBMB/VoxCPM 的 issue #232（`NotImplementedError: Output channels > 65536 not supported at the MPS device`）与 #248（M3 Mac 上 `IndexError`）均处于未解决状态。
  - **Python 包不支持 CPU** —— issue #256 显示 `voxcpm --device cpu` 被拒绝，报 `unrecognized arguments`。唯一的 CPU 路径是第三方的 **VoxCPM.cpp** GGML 引擎，那是另一个生态项目，而不是 `pip install voxcpm`。
  - **macOS 源码安装失败** —— issue #233 未解决。
- 需要在 UI 中加入仅 CUDA 的门控（给 `ModelConfig` 增加新的 `requires_cuda` 标志，在 `ModelManagement.tsx` / `EngineModelSelector.tsx` 中加锁形图标与「Requires NVIDIA GPU」提示），并在 `load_model()` 处硬报错作为兜底。做得到，但会引入目前任何其他引擎都没有的一等平台门控机制。
- 豆芽儿·聆章的用户群体偏向 Apple Silicon（MLX 是主力后端）。发布一个仅支持 CUDA 的模型会开创一个先例，值得单独讨论范围（参见 issue #419 引擎泛滥、#420 平台分级、PR #465）。

**哪些变化会改变这一决定：**
- 上游修复 MPS 崩溃（关注 issue #232、#248）。
- 我们在 issue #419 / PR #465 中定义「实验性 / 仅 CUDA」引擎层级，并认定发布在非 NVIDIA 平台上会被隐藏的引擎是可以接受的。
- VoxCPM.cpp 成熟为一条我们可以包装的可行 CPU 路径（目前是独立项目，C++/GGML，使用体验不明朗）。

**若重启集成，形态大致如下：** 零样本克隆天然对应 Chatterbox 式后端（在 voice prompt 字典中保存 `ref_audio` + `ref_text` 路径，生成时再处理）。预计 `voxcpm_backend.py` 约 250 行，加上一个 `ModelConfig` 条目以及在 `backends/__init__.py` 中注册引擎。前端 UI 门控才是更大的工作量。

### 已获资金支持的路线图（2026-H2）

`$LISTENAR` 已支撑约 2–3 个月的全职工作，开发节奏将于 2026-06-27 当周恢复。方向已在 #806 中公开承诺：

| 事项 | 说明 |
|------|-------|
| **恢复合并/发布节奏** | 清理 88 个待合并 PR，恢复常规提交与发布——这是当前的首要任务（见 Tier 1） |
| **移动端配套应用** | 全新形态；已经带来 issue（#773 iPhone 登出） |
| **加密云备份/同步** | 面向音色档案与生成结果——首个云端功能；仍为可选，默认保持本地优先 |
| **更多 TTS 模型** | 引擎候选见下方 Landscape 章节；社区 PR #507/#766/#777 排队中 |
| **更好的 GPU 支持** | Blackwell/sm_120、ROCm、DirectML、Intel——包括付费请有相应硬件的人帮忙测试 |
| **缺陷修复** | 优先处理 0.5.0 的回归问题群（macOS 加载崩溃、采集截断、MCP、润色） |

### 正在进行中

| 特性 | 分支/PR | 状态 |
|---------|-----------|--------|
| 平台支持分级 | PR #465、issue #420 | 正在定义 tier-1（官方支持）与 tier-2（社区支持）平台 |
| 引擎泛滥治理 | issue #419 | 区分一等支持与实验性的 TTS 后端 |
| 前端技术债清理 | issue #421 | 在把 Biome 设为 CI 门禁前先清理 Biome + a11y 债务 |
| Docker 镜像仓库自动发布 | PR #463、issue #453 | 打 tag 时自动推送 ghcr.io 镜像 |
| 新模型调研 | `listenar-new-models` 分支 | 正在评估 Fish Speech、XTTS-v2、Pocket TTS、VibeVoice、Fish Audio S2、index-tts2。**2026-06-27 扫描**新增 dots.tts、LongCat-AudioDiT、SoproTTS、NeuTTS、Nemotron/Cohere STT——见 Landscape → New Candidate Sweep |

### TTS 引擎对比

| 引擎 | 模型名称 | 档案类型 | 语言 | 体积 | 主要特性 | Instruct 支持 |
|--------|-----------|--------------|-----------|------|-------------|-----------------|
| Qwen3-TTS 1.7B | `qwen-tts-1.7B` | 克隆 | 10 种（zh、en、ja、ko、de、fr、ru、pt、es、it） | ~3.5 GB | 质量最高，支持声音克隆 | 不支持（Base 模型没有 instruct 通路） |
| Qwen3-TTS 0.6B | `qwen-tts-0.6B` | 克隆 | 10 | ~1.2 GB | 更轻、更快 | 不支持 |
| Qwen CustomVoice 1.7B | `qwen-custom-voice-1.7B` | 预置 | 10 | ~3.5 GB | 预置说话人，支持 instruct | **支持** |
| Qwen CustomVoice 0.6B | `qwen-custom-voice-0.6B` | 预置 | 10 | ~1.2 GB | 预置说话人，支持 instruct | **支持** |
| LuxTTS | `luxtts` | 克隆 | 英文 | ~300 MB | 适合 CPU，48 kHz，速度快 | 不支持 |
| Chatterbox | `chatterbox-tts` | 克隆 | 23 种（含希伯来语、阿拉伯语、印地语等） | ~3.2 GB | 零样本克隆，多语言 | 部分支持 —— `exaggeration` 浮点值（0-1） |
| Chatterbox Turbo | `chatterbox-turbo` | 克隆 | 英文 | ~1.5 GB | 副语言标签（[laugh]、[cough]），350M 参数，低延迟 | 部分支持 —— 仅限行内标签 |
| TADA 1B | `tada-1b` | 克隆 | 英文 | ~4 GB | HumeAI 语音语言模型，可生成 700 秒以上连贯音频 | 不支持 |
| TADA 3B Multilingual | `tada-3b-ml` | 克隆 | 10 种（en、ar、zh、de、es、fr、it、ja、pl、pt） | ~8 GB | 多语言，文本-声学双对齐 | 不支持 |
| Kokoro 82M | `kokoro` | 预置 | 8 种（en、es、fr、hi、it、pt、ja、zh） | ~350 MB | 82M 参数，CPU 实时，Apache 2.0，预置音色 | 不支持 |

### 多引擎架构（已发布）

- **线程安全的后端注册表**（`_tts_backends` 字典 + `_tts_backends_lock`），采用双重检查锁
- **按引擎的后端实例** —— 每个引擎拥有自己的单例，按需懒加载
- **GenerationRequest 上的 engine 字段** —— 前端发送 `engine: 'qwen' | 'qwen_custom_voice' | 'luxtts' | 'chatterbox' | 'chatterbox_turbo' | 'tada' | 'kokoro'`
- **按引擎的语言过滤** —— 前端使用 `ENGINE_LANGUAGES` 映射，后端正则接受所有语言
- **按引擎的 voice prompt** —— `create_voice_prompt_for_profile()` 分派到正确的后端
- **档案类型系统** —— 预置与克隆档案，UI 将不兼容的引擎置灰，并在选择时自动切换
- **裁剪后处理** —— 对 Chatterbox 引擎执行 `trim_tts_output()`（去掉尾部静音/幻觉）

### 已知限制

- **HF XET 进度**：通过 `hf-xet`（HuggingFace 的新传输后端）下载大文件时，tqdm 更新中会报 `n=0`。下载 `.safetensors` 大文件时进度条可能看起来卡住，实际下载仍在进行。这是已知的上游限制。
- **Chatterbox Turbo 上游 token bug**：`from_pretrained()` 传入 `token=os.getenv("HF_TOKEN") or True`，未存储 HF token 时会失败。我们的后端通过调用 `snapshot_download(token=None)` + `from_local()` 绕开了这一点。
- **chatterbox-tts 必须以 `--no-deps` 安装**：它固定了 `numpy<1.26`、`torch==2.6.0`、`transformers==4.46.3`，与我们的技术栈（Python 3.12、torch 2.10、transformers 4.57.3）全部不兼容。其子依赖已在 `requirements.txt` 中显式列出。
- **Instruct 参数仅部分落地**（#224、#303）：Qwen CustomVoice（PR #328）现已通过预置说话人提供真正的 instruct 支持。其他后端仍会悄悄丢弃 instruct 字段——UI 在多数位置暴露了该字段，但多数引擎并不理会。浮动生成框已打补丁，为 CustomVoice 恢复 instruct（提交 `106aec4`）。
- **流式生成** 仅在 MLX 上的 Qwen 可用。其他引擎使用非流式的 `/generate` 端点。
- **未包含 dicta-onnx**（希伯来语附加符号处理）——上游 Chatterbox 的 bug 要求传入 `model_path` 参数，却调用 `Dicta()` 时不传。没有它希伯来语也能正常工作。
- **Blackwell（RTX 50 系列）CUDA**：cu128 + sm_120 内核支持已发布（PR #401、#316），但用户仍在报告 `cudaErrorNoKernelImageForDevice`（#417、#400、#396、#395、#390、#362）——很可能是升级安装后残留的旧 CUDA 二进制。需要后续的诊断手段或强制重新下载路径。
- **长文本 5 万字符限制**（#464、#365、#354）：即便有分块（PR #266），在 GPU 上仍会触发。分块的可靠性还需要再打磨一轮。
- **RDNA 3/4 上的 ROCm**（#469）：`HSA_OVERRIDE_GFX_VERSION` 是硬编码的，对新显卡有害。
- **每个平台都会出现 `flash-attn is not installed` 警告（属外观问题，常见的用户抱怨）**：我们基于 transformer 的引擎（Chatterbox / Qwen）会在每次启动、每个平台上输出 `Warning: flash-attn is not installed. Will only run the manual PyTorch version. Please install flash-attn for faster inference.`——我们没有在依赖文件中固定 `flash-attn`，因为它的安装过程脆弱且对版本敏感。回退方案是 PyTorch SDPA，在 Ampere 及更新架构上吞吐量接近 FA2，实际运行的正是它。**分平台的实际情况：** (a) **macOS/Apple Silicon**——FlashAttention 仅支持 CUDA，在此处无意义；MLX 有自己的 attention 内核。(b) **Linux**——`pip install flash-attn --no-build-isolation` 可行，但编译需 20 分钟以上。(c) **Windows**——没有官方支持（Dao-AILab 的 README 至今只说「Might work」；在较新的 CUDA/MSVC 上源码构建经常失败，见 issue #1715、#1828、#2395）。Windows 用户可以从 `kingbri1/flash-attention` 或 `bdashore3/flash-attention` 安装社区预编译 wheel（最新 v2.8.3，2025 年 8 月；为 CUDA 12.4/12.8、Torch 2.6–2.9、Python 3.10–3.13 提供 `win_amd64` wheel），以匹配自己确切的 CUDA/Torch/Python 版本，或者改用 WSL2。**值得考虑的原生 Windows 替代方案（构建期替换）**：SageAttention（thu-ml，Apache 2.0，声称比 FA2 快 2–5 倍）和 xformers（有官方 Windows wheel）。**我们要做的：** 故障排查文档现已涵盖此问题（见 `docs/content/docs/overview/troubleshooting.mdx`），并且可以考虑在导入后端时用 `logging.getLogger(...).setLevel(ERROR)` 屏蔽该警告，因为回退方案在功能上没有问题。
- **音频会话被中断后 WebAudio 播放中断**（#41，另有一个内部复现：应用在后台停留足够久）：WaveSurfer 的 `AudioContext` 会被 macOS 挂起——要么是其他应用抢占了音频输出，要么是 WKWebView 在进入后台时做了节流。`play()` 会 resolve，`timeupdate` 仍可能触发，但没有声音送达输出设备。只有重启应用才能恢复。**已经尝试但无效的做法：** (a) 把 WaveSurfer 后端从 WebAudio 换掉——引入了更多问题，不是可行选项；(b) 在播放器上加 remount hook——没有用，因为新建的 `AudioContext` 诞生时就是挂起状态，只有在用户手势中才会恢复。PR #293 是此前的部分修复，未覆盖这条路径。**下一步可以尝试**（尚未尝试——已通过 grep `AudioPlayer.tsx` 确认）：在播放按钮点击时调用 `wavesurfer.getMediaElement().getGainNode().context.resume()`（点击本身就是有效的用户手势），并额外加上 `visibilitychange` + `statechange` 监听作为双保险。代码库中已存在 `ctx.resume()` 的用法，位于 `useStoryPlayback.ts:52`——只是没有接入主播放器。

---

## 开放 PR —— 分诊与分析 <a id="open-prs--triage--analysis"></a>

**88 个开放 PR，0.5.0 以来仅合并 2 个。** 这个队列是当下杠杆最大的一件事——大量已完成的社区成果正等待评审。下面按主题归类。数量为近似值；一个 PR 可能横跨多个类别。

### 0.5.0 以来已合并

| PR | 标题 | 合并时间 |
|----|-------|--------|
| **#550** | 修复远程访问下的 Web API URL | 2026-04-25 |
| **#544** | feat: 0.5.0 Capture 版 —— 听写、MCP、人格 | 2026-04-25 |

### i18n / 翻译（约 12 个）—— 轻松取胜，可解锁大量用户

i18next + zh-CN 基础已在 0.5.0 发布，这些 PR 建立在它之上。建议作为一个批次统一分诊。

| PR | 语言地区 / 范围 |
|----|----------------|
| #528 | 巴西葡萄牙语翻译 |
| #571 | 德语翻译 |
| #599 / #600 / #601 | 俄语 —— 应用、落地页路由、文档 |
| #569 | 阿拉伯语 + RTL 布局修复 |
| #798 / #799 / #801 | 西班牙语 —— 语言包、README/CONTRIBUTING/SECURITY、文档站（做法对齐见 #800） |
| #802 | 法语翻译 |
| #776 | 粤语语言选项 |
| #688 | Compose 跟随所选语言 |

### 新引擎 / 新模型（约 7 个）

| PR | 引擎 | 说明 |
|----|--------|-------|
| #507 | MOSS-TTS-Nano（0.1B、20 种语言、CPU 实时） | 符合我们的跨平台标准——首选引擎候选 |
| #331 / #430 | MiniMax 云端 TTS | 两个 PR，同一供应商——**去重**。走外部 API 路线。 |
| #777 | Fun-CosyVoice3（草稿） | 我们曾因质量问题放弃过 CosyVoice2/3——重启前需重新评估输出 |
| #766 | 将 Parakeet 作为 STT 模型 | Whisper 的替代方案 |
| #563 | 4-bit 量化 Qwen + 俄语缩写 | 更小更快的 Qwen |
| #225 | 自定义 HuggingFace 音色模型 | 存续已久；需要为多引擎架构重做 |
| #195 | 按档案的 LoRA 微调（草稿，+6.2k） | 复杂，涉及 15 个端点——回应 #185/#224 的诉求 |

### GPU / 硬件（约 9 个）

| PR | 范围 |
|----|-------|
| #538 | Windows 上原生 AMD ROCm（+2.8k，解决 #531） |
| #539 | 为 PyTorch 2.9+ 提供可选的 IPEX + 原生 Intel XPU 检测 |
| #674 | 面向 Intel iGPU（Iris/UHD/Arc）的 DirectML——与 #676、#759 中的诉求相呼应 |
| #653 | Blackwell GPU 架构不匹配诊断——直击 sm_120 问题群 |
| #789 | 单线程运行 MLX 加载与推理（修复 #699）——很可能修复 M 系列的加载崩溃 |
| #560 / #561 | Linux NVIDIA 自动检测 + Linux CUDA 后端构建 |
| #736 / #785 / #769 | 清理 ROCm 的 `HSA_OVERRIDE_GFX_VERSION`（解决 #469） |
| #770 | 修复在不支持的平台上的 CUDA 下载 |

### 采集 / 转录 / 润色（约 6 个）—— 修复 0.5.0 回归

| PR | 修复内容 |
|----|-----|
| #602 | 送入 Whisper 前把上传音频重新编码为 PCM WAV——很可能修复 30 秒导入截断（#609/#626） |
| #616 | 在 PyTorch 路径上启用长文本 Whisper |
| #629 | 润色时保留源语言（修复 #603 的英文翻译问题） |
| #637 | MCP/REST 生成的音频被错误地触发自动播放 |
| #712 | 人格 LLM 遵循所选的润色模型 |
| #796 | 采集预览位置设置（#698） |

### 长文本 / Stories / 流式（约 5 个）

| PR | 范围 |
|----|-------|
| #154 | 带分块生成的有声书标签页（早于已发布的分块功能——需对齐） |
| #673 | SRT2Voice 工作流（+14k）——体量大，以字幕驱动生成 |
| #787 | 带自动章节标记的 m4b/mp3 story 导出 |
| #642 | 为 `GET /tts` 增加 `stream=true` 即时音频模式 |
| #804 | 流式传输 MLX TTS 音频分块（草稿） |

### Linux / Wayland（约 5 个）

| PR | 范围 |
|----|-------|
| #748 | 以供应商补丁方式修复 tao 0.34.8 的 Wayland 启动 panic（+39k——vendored 改动很大，需验证做法） |
| #624 | Linux tauri schema + 构建依赖（+6.2k） |
| #747 | 隐藏听写悬浮胶囊时避免 abort |
| #622 / #768 | Linux 音频监听源选择 / 非线程安全的 `PULSE_SOURCE` |
| #677 | HF 缓存权限 + 启动回退 |

### 加固 / CI / 性能 —— @neuron-tech-ai 的那一批（均为 2026-05-14，约 17 个 PR）

一位贡献者在一天之内提交了一整套规模庞大且自洽的质量改进。建议整体评审；其中 #662 是重头戏。

| PR | 范围 |
|----|-------|
| #662 | LIKE 注入、上传大小限制、N+1 查询、SSE 重连、内存泄漏、模型显示名（+6.8k） |
| #654 | CI 流水线 + pre-commit 钩子 + Biome 配置 + 测试套件 |
| #656 | 兼容 OpenAI 的 `/v1/audio/speech` + `/v1/models`（回应 #10） |
| #657 | `ModelConfig` 上的平台门控 + UI（回应瓶颈 #6 / issue #419） |
| #666 / #667 | 高频外键上的数据库索引 + SQLite WAL + busy timeout |
| #659 / #660 / #661 / #663 / #665 / #668 | datetime.utcnow→UTC、MediaRecorder 崩溃 + 采样重排、模型缺失时快速失败、批量 story 计数、Metal 预热、移除调试日志 |
| #652 / #655 / #658 / #664 | AGENTS.md、文档 GitHub Pages、头像大小上限、非致命 actool |

### 构建 / 开发工具 / docker（约 6 个）

#764 后端环境改用 uv · #632 docker GPU 构建 + 缓存 + fastmcp（+7.9k）· #630 ROCm docker 叠加层 · #463 ghcr.io 自动发布 · #543 / #681 setup 脚本修复 · #584 docker 权限修复

### 值得顺带处理的小修复

#786 移除 5 万字符限制（#464）· #621 模型加载时的 broken-pipe 崩溃 · #743 加固 mac 生成状态 + MLX 线程 · #788 缺少普通话男声 Kokoro 音色 · #794 在 Windows 上构建 mcp shim · #527 Chatterbox exaggeration + CFG 滑块 · #253 48kHz 语音 tokenizer

### 陈旧 / 低信息量 —— 关闭或要求修改

#91（草稿，2 月，CoreAudio，+6.2k 未 rebase）· #649（「fix this errors」）· #623 / #782（徽章 / 包配置微调）· #311 一类的废弃引擎——合并任何早于约 4 月的内容之前，先对照 0.5.0 的代码库核实。

---

## 开放 Issue —— 分类 <a id="open-issues--categorized"></a>

**402 个未关闭，0.5.0 以来两个月新增 150 个。** 以下是对所有开放标题做关键词扫描得到的需求快照（各类别之间有重叠）：

| 主题 | ~数量 | 信号 |
|-------|-------|--------|
| 新模型 / 新引擎请求 | ~79 | 最大的类别。Voxtral、OmniVoice、VibeVoice、VoxCPM2、CosyVoice3、Dramabox、Parakeet、GGUF、ONNX/Piper 导出 |
| CUDA / GPU / Blackwell | ~53 | 仍是 *缺陷* 的 #1 来源——sm_120「no kernel image」、ROCm、DirectML、Intel Arc、显存/加载时间 |
| 模型下载 / 服务器启动 | ~42 | 下载卡住、「server process ended unexpectedly」、`loading_model` 挂起 |
| 采集 / 听写 / 转录 | ~31 | 0.5.0 带来的新形态——30 秒截断、粘贴、麦克风权限、润色翻译 |
| 语言 / 语言地区请求 | ~27 | 孟加拉语、乌克兰语、菲律宾语、印尼语、粤语、繁中；以及 UI 本地化 |
| 微调 / 克隆质量 | ~22 | #185（互动最多的 issue）、口音泄漏、「finetunes not working」 |
| 长文本 / 分块 / 导出 | ~16 | 暂停控制、速度控制、有声书导出、超过 5 万字符 |
| Linux / Wayland | ~11 | 构建失败、Wayland panic、Linux 上的 CUDA 打包 |
| MCP / 智能体 / API | ~9 | 带点号的工具名（#790）、音频错乱（#780）、OpenAI 兼容（#10） |
| 安全 / 信任 | ~4 | DNS rebinding（#778）、恶意软件误报（#369）；通过官方 $LISTENAR 代币筹资（#806） |

**互动最多的开放 issue：** #185 微调说明（32c）· #98 连接下载（16c）· #301 CUDA 生成失败（18c）· #20 模型下载失败（13c）· #364 Voxtral-TTS FR（11r）· #341 Arch Linux 构建 · #513 服务器启动失败（12c）· #138 ONNX/Piper 导出（9r）· #10 OpenAI API 兼容。

### 0.5.0 以来新增 —— 需要优先分诊的问题群

- **macOS Apple Silicon 加载崩溃（回归）：** #606、#615——所有 TTS 模型在加载时让服务器崩溃；#706、#650——在 M4/M5 上 MLX 回退到 CPU / 显存加载耗时 7 分钟。PR #789（单线程 MLX，修复 #699）与 #743 是候选修复方案。**最高优先级——破坏了主力平台。**
- **采集截断与粘贴：** #609、#626——导入音频的转录在 30 秒处停止（PR #602 会重新编码 WAV）；#762——0.5.0 中粘贴失效；#698、#577——采集/输出目录位置。
- **MCP 集成：** #790——带点号的工具名违反 Claude Desktop 的 `^[a-zA-Z0-9_-]{1,64}$` 规范；#780——经 MCP 传输的音频错乱；#728——冷启动时反复重新下载 CUDA。
- **润色：** #603——悄悄把非英文转录翻译成英文（PR #629 保留源语言）。
- **GPU 扩展请求：** #676 DirectML（AMD/Intel）、#759 Intel Arc、#684 RTX 5060 Ti CUDA 13、#774 为旧显卡提供 CUDA 11.x、#767 Linux CUDA 安装包实为 Windows `.exe`。
- **新引擎/新语言：** #791 OmniVoice、#633 VoxCPM2、#690 Dramabox、#638 孟加拉语、#754 繁中、#761 菲律宾语。
- **开放的插件接口（#771）：** 社区要求提供引擎/供应商插件 API——与引擎泛滥（#419）和平台门控工作相关。
- **信任/安全：** #806——`$LISTENAR` 是官方、由开发者背书的筹资代币（关切已在讨论串中提出并解决；见上文资金说明）；#778 本地 API+MCP 上的 DNS rebinding/Host 头暴露（已附修复）——确实存在的安全问题；#369 macOS 恶意软件误报（持续中）。

### GPU / 硬件检测 —— 仍是头号类别

**RTX 50 系列（Blackwell / sm_120）问题群 —— 新增：** #417、#400、#396、#395、#390、#362 均报告 `cudaErrorNoKernelImageForDevice` / 「no kernel image available」。sm_120 支持已随 PR #401 发布，cu128 随 PR #316 发布，但升级安装的用户仍会碰到——很可能是旧 CUDA 二进制。需要一个能检测二进制/GPU 架构不匹配并提示重新下载的诊断手段。

**AMD / ROCm —— 新增：** #469 `HSA_OVERRIDE_GFX_VERSION` 为硬编码，导致 RDNA 3/4 显卡无法工作。#313 在 AMD Ryzen AI Max+ 395 上 DirectML 无法工作。

**Intel Arc：** PR #320 已发布 XPU 支持——可能解决 #119。

**通用的 GPU 检测不到（较早）：** #368、#310、#330、#324、#326、#355（多 GPU / eGPU）。

**修复路径：** CUDA 后端切换（PR #252）+ cu128（PR #316）+ sm_120（PR #401）+ GPU 架构警告（`73170d0`）均已就位。剩下的工作是诊断，以及为二进制版本早于内核更新的用户提供重新下载提示。

### 模型下载

仍在被报告。用户会遇到下载卡住、无法续传、离线模式下的边界情况。

**主要 issue：** #475（Mac 上 CustomVoice 安装报错）、#449（macOS 上无限加载）、#445（无法下载 CustomVoice）、#462（Qwen 即使已加载仍要求联网——自 #150 起的回归）、#434（离线时无限重试——PR #443 未合并）、#432（存储位置变更在为空时挂起——PR #439/#433 已部分修复）、#348（TADA 3B Multilingual 下载失败）、#336（应用中未列出 TADA 模型）、#275（下载时报 `No module named 'chatterbox'`）、#304（whisper-base 特征提取器加载报错）、#287（macOS ARM 新版本上 `check_model_inputs` ImportError）、#181、#180。

**修复路径：** PR #443 处理离线无限重试。CustomVoice 特有的下载失败（#475、#445）需要分诊——很可能与 PR #438 中的冻结二进制导入修复有关。TADA 问题群（#336、#348）和 macOS ARM 导入回归（#287、#275、#304）需要专门做一轮分诊。

**Qwen 0.6B 槽位下载成 1.7B 的反馈：** **#485**（2026-04-19）、**#423**（macOS M1）、**#329**。最初是一个回退指向过期的 bug：MLX 支持发布时 `mlx-community/Qwen3-TTS-12Hz-0.6B-Base-bf16` 尚未发布，于是 0.6B 槽位被指向了 1.7B 的仓库。如今 0.6B 的 bf16 转换已经上线，`backend/backends/mlx_backend.py` 与 `backend/backends/__init__.py` 都指向各自正确的仓库。Qwen CustomVoice 不受影响——它在所有平台都通过 PyTorch 运行，两个尺寸始终都有各自的仓库。

### 语言请求（持续中）

需求强烈：匈牙利语（#479）、印尼语（#458、#247）、泰语（#455）、孟加拉语（#454）、阿拉伯语（#379）、波斯语（#162）、IndicF5（#339——印度语言）、乌克兰语（#109）、中文界面（#392、#261）。

**修复路径：** Chatterbox Multilingual（PR #257）覆盖阿拉伯语、丹麦语、德语、希腊语、芬兰语、希伯来语、印地语、荷兰语、挪威语、波兰语、瑞典语、斯瓦希里语、土耳其语。仍然缺少：匈牙利语、印尼语、泰语、孟加拉语、乌克兰语。Issue #411 提供了一个用于 UI i18n 基础的 PR。

### 新模型请求（持续增长）

| Issue | 请求的模型 |
|-------|----------------|
| #478 | CosyVoice3（我们曾尝试并放弃了 CosyVoice2/3——见 #311） |
| #407, #347 | RVC 风格的 voice-to-voice / 种子音色转换（STS） |
| #385 | Fish Audio S2 |
| #380 | OmniVoice |
| #370 | index-tts2 |
| #364 | Voxtral-TTS |
| #335 | Faster-Qwen-TTS |
| #346 | 多模型批量请求 |
| #381 | Microsoft MAI 模型 |
| #339 | IndicF5 |
| #226 | GGUF 支持 |
| #172 | VibeVoice |
| #138 | 导出为 ONNX/Piper 格式 |
| #132 | LavaSR（转录） |
| #147 | Facebook Omnilingual ASR |
| #338 | 默认音色 |

多引擎架构让集成变得直接——见 [`content/docs/developer/tts-engines.mdx`](content/docs/developer/tts-engines.mdx)。按平台区分的门控（例如 VoxCPM 仅限 CUDA）目前还不存在，需要设计。

### 平台范围与质量债务 —— 新增类别

本轮提交的意识类 issue——与引擎泛滥和平台分级工作相关。

- **#419** —— 引擎泛滥：定义一等支持与实验性的 TTS 后端
- **#420** —— 正式定义 tier-1 与 tier-2 的平台支持目标（PR #465 未合并）
- **#421** —— 在把 Biome 设为 CI 门禁之前，追踪并清理前端 Biome + a11y 债务
- **#422** —— 对 web 构建做代码分割（主包 > 1 MB）

### 长文本 / 分块

尽管分块 + 队列已合并，问题仍在被报告。

**主要 issue：** #464（在 16 GB 显存下 GPU 上仍有 5 万字符限制——v0.4.0）、#365（FR：超过 5 万字符）、#363（智能分块以避免机械感）、#354（5 万限制，v0.3.0）。

**修复路径：** 分块（#266）和队列（#269）已发布。剩下的是提高或移除 5 万字符的限制，并针对韵律调整分块边界。

### 功能请求（持续中）

值得关注的：
- **#480** —— 对上传录音进行降噪
- **#448** —— 为非 Qwen 模型提供 API（外部集成）
- **#427** —— 任务状态控制
- **#407, #347** —— voice-to-voice / audio-to-audio 转换
- **#387** —— 下载的生成音色存放位置
- **#383** —— 将参考音频片段拼接进生成音频
- **#382** —— 支持 Lightning.ai
- **#376** —— 远程模式
- **#353** —— 音频转码
- **#317** —— 音高控制
- **#189** —— 「自动」语言选项
- **#173** —— 语调/抑扬控制
- **#165, #270** —— 有声书模式（PR #154 未合并）
- **#242** —— 固定 seed 值
- **#228** —— 始终使用 0.6B 选项
- **#235** —— 微调后的 Qwen3-TTS tokenizer（PR #253 未合并）
- **#144** —— 复制文本到剪贴板

### 日常维护 / 需要分诊

| Issue | 原因 |
|-------|--------|
| **#431**, **#408** | 垃圾内容——中文「免费 Claude API」推广。关闭。 |
| **#398**（「Excelente」） | 无实际内容。关闭。 |
| **#357** | 告知类——项目入选 Awesome MLX。致谢后关闭。 |
| **#374**, **#377** | 版本发布相关提问，没有缺陷。关闭。 |
| **#306**（「voice model」）, **#389**（「New model」）, **#473**（「New functionality」） | 只有标题、没有内容。要求补充细节或关闭。 |
| **#309** | 卸载/清理问题。回复后关闭。 |
| **#241** | 「如何在 Colab 中使用」——支持类提问，不是缺陷。 |
| **#423** / **#485** / **#329** | MLX 回退到 1.7B 仓库的陈旧问题——已修复；0.6B 的 bf16 转换现已在 `mlx-community` 上线，两个后端的注册表都指向正确的仓库。 |
| **#336** / **#348** | TADA 下载/注册问题群——一并分诊。 |
| **#287** / **#275** / **#304** | 新版本上 macOS ARM 的导入回归——很可能是同一个根因。 |
| **#292**, **#349** | 可能已被合并的 PR（#321/#412 与 #345）修复。核实后关闭。 |

**约 70 个较早的 issue（#170 之前）未在上文逐一分类。** 大多是长尾支持类提问，或是已被多引擎 / 模型注册表工作解决的问题的重复项。已经欠一次专门的历史积压清理。

### 缺陷（持续中）

| 类别 | Issue |
|----------|--------|
| 生成失败 | #476、#467、#452、#459（音色克隆获取报错）、#468（tada-1b 被标记为错误）、#437、#300、#301、#282 |
| 音频质量 | #456（削波错误，v0.4.0）、#436（情感标签）、#333（音高/回声）、#307（按模型分类）、#340（所有生成都说「www...」） |
| 转录 | #371（每次都失败）、#291（从生成音频中提取转录） |
| 特效 / 预设 | #349（创建音效预设时报「Failed to save」——可能已被合并的 #345 修复） |
| 文件操作 | #477（冻结的 Windows 构建中缺少 spacy_pkuseg 字典）、#472（存储位置变更）、#283（创建音色时允许更长的文件 + 应用内裁剪）、#350（添加采样失败） |
| 历史记录 | #292（无法删除失败的生成记录——可能已被合并的 #321/#412 修复） |
| Windows | #466（安装问题）、#375（WinError 5 拒绝访问）、#273（8000 端口冲突）、#201（模型无法常驻） |
| Linux | #471（线程安全的 PULSE_SOURCE）、#413（Arch 构建）、#409（Kubuntu 构建）、#351、#341 |
| macOS | #441（较旧的 macOS）、#369（恶意软件误报）、#334（麦克风权限）、#287（`check_model_inputs` ImportError —— 回归）、#171（ARM64 二进制无法启动） |
| 档案/UI | #360（Kokoro 档案隐藏了其他档案——自动切换已部分解决）、#299（Win11 上的拖放）、#329（尺寸选择器状态 bug）、#393（重装到新目录后卡在加载界面） |
| 集成 | #397（SAMMI-bot 422 Unprocessable Entity） |
| 音频播放 / 会话 | **#41**（macOS：其他应用占用音频输出后豆芽儿·聆章静音；重启可恢复）——详见下方深入分析 |
| 数据库 | #174（sqlite3 IntegrityError） |

---

## 既有计划文档 —— 状态 <a id="existing-plan-documents--status"></a>

| 文档 | 目标版本 | 状态 | 关联性 |
|----------|---------------|--------|-----------|
| `TTS_PROVIDER_ARCHITECTURE.md` | v0.1.13 | **部分被取代**（多引擎架构 + CUDA 切换） | 核心概念的实现方式与原计划不同 |
| `CUDA_BACKEND_SWAP.md` | — | **已发布**（PR #252） | CUDA 二进制下载 + 后端重启 |
| `CUDA_BACKEND_SWAP_FINAL.md` | — | **已发布**（PR #252） | 最终实现方案 |
| `EXTERNAL_PROVIDERS.md` | v0.2.0 | **未开始** | 远程服务器支持 |
| `MLX_AUDIO.md` | — | **已发布** | MLX 后端已上线 |
| `DOCKER_DEPLOYMENT.md` | v0.2.0 | **已发布**（PR #161） | Docker + web 部署 |
| `OPENAI_SUPPORT.md` | v0.2.0 | **未开始** | 兼容 OpenAI 的 API 层 |
| `PR33_CUDA_PROVIDER_REVIEW.md` | — | **参考** | 对最初供应商方案的分析 |

---

## 新模型集成 —— 全景 <a id="new-model-integration--landscape"></a>

### 状态快照（2026-04-18）

| 模型 | 克隆 | 速度 | 采样率 | 语言 | 显存 | Instruct | 跨平台？ | 状态 |
|-------|---------|-------|-------------|-----------|------|----------|-----------------|--------|
| **Qwen3-TTS** | 10 秒零样本 | 中等 | 24 kHz | 10 | 中等 | 不支持 | MLX + PyTorch | **已发布** |
| **Qwen CustomVoice** | 预置说话人 | 中等 | 24 kHz | 10 | 中等 | **支持** | PyTorch | **已发布**（PR #328） |
| **LuxTTS** | 3 秒零样本 | 150 倍实时，CPU 可用 | 48 kHz | 英文 | <1 GB | 不支持 | 全部 | **已发布**（PR #254） |
| **Chatterbox MTL** | 5 秒零样本 | 中等 | 24 kHz | 23 | 中等 | 部分支持 —— `exaggeration` | CPU/CUDA | **已发布**（PR #257） |
| **Chatterbox Turbo** | 5 秒零样本 | 快 | 24 kHz | 英文 | 低 | 部分支持 —— 行内标签 | CPU/CUDA | **已发布**（PR #258） |
| **HumeAI TADA 1B/3B** | 零样本 | 比 LLM-TTS 快 5 倍 | 24 kHz | 英文（1B）、10 种（3B） | 中等 | 部分支持 —— 韵律 | PyTorch | **已发布**（PR #296） |
| **Kokoro-82M** | 预置音色 | CPU 实时 | 24 kHz | 8 | 极小（82M） | 不支持 | 全部 | **已发布**（PR #325） |
| ~~**CosyVoice2-0.5B**~~ | 3-10 秒零样本 | 非常快 | 24 kHz | 多语言 | 低 | **支持** | — | **已放弃**（PR #311）——输出质量差 |
| ~~**VoxCPM2**~~ | 零样本 | 约 0.15 RTF 流式 | 48 kHz | 30 | 中等 | 部分支持 —— 括号风格 | **实际上仅限 CUDA** | **已列入待办**（2026-04-18）——见上文笔记 |
| **Fish Speech** | 10-30 秒少样本 | 实时 | 24-44 kHz | 50+ | 中等 | **支持** —— 词级行内 | 全部 | 候选 —— 许可证待定 |
| **Fish Audio S2** | — | — | — | — | — | — | — | 候选（#385） |
| **XTTS-v2** | 6 秒零样本 | 中等 GPU 占用 | 24 kHz | 17+ | 中等 | 部分支持 —— 从参考音频迁移风格 | 全部 | 候选 —— CPML 许可证可能是阻碍 |
| **Pocket TTS**（Kyutai） | 零样本 + 流式 | CPU 上超过 1 倍实时 | — | 英文 + 多种欧洲语言（2026 年 2 月新增 FR/DE/PT/IT/ES） | ~100M | 不支持 | CPU 优先 | 候选 —— MIT |
| **MOSS-TTS-Nano** | 零样本 | **4 核 CPU 上实时** | 48 kHz 立体声 | 20 | 0.1B | 部分支持 —— 配套的 MOSS-VoiceGenerator 可做文本到音色设计 | 全部（ONNX CPU 路径已于 2026-04-17 放弃） | **首选候选** —— Apache 2.0，2026-04-13 发布，支持流式 |
| **VibeVoice**（Microsoft） | — | — | — | 多说话人长文本（最长 90 分钟、4 个说话人） | 1.5B | — | — | 候选（#172）——适合 Stories 编辑器 |
| **index-tts2** | — | — | — | — | — | — | — | 候选（#370） |
| **Voxtral TTS**（Mistral） | 零样本（短片段）+ 20 个预置音色 | 单 GPU | — | — | 4B（`Voxtral-4B-TTS-2603`） | 预置 + 克隆 | CUDA（16 GB 以上显存） | 候选（#364）——宣称前沿质量，开放权重 |
| **Dia / Dia2** | — | — | — | — | — | — | — | 关注 —— 面向情感，但按 4 月的评测「粗糙」/有伪影 |
| **IndicF5** | — | — | — | 印度语言 | — | — | — | 候选（#339）——填补印度语系空缺 |
| **MiniMax Cloud TTS** | — | 云端 | — | — | 不适用（API） | — | 不适用 | 社区 PR #430、#331 —— 新方向（外部 API） |
| **OmniVoice** | — | — | — | — | — | — | — | 候选（#380） |
| **RVC 音色转换** | 不适用（STS） | — | — | — | — | 不适用 | 全部 | 新形态，非 TTS（#407、#347） |

**关注列表：** MioTTS-2.6B（基于 LLM 的快速英文/日文，兼容 vLLM）、Oolel-Voices（Soynade Research，富有表现力的模块化控制）、Faster-Qwen-TTS（#335）、Orpheus / Sesame CSM（端侧微调相关讨论）、Fish Audio S2 Pro / Fish Speech V1.5（基准测试领先，但为研究/非商业许可——与 Fish Speech 同样的阻碍）。

**深度调研（2026-04-18）：** MOSS-TTS-Nano 被认定为最新鲜且契合度最高的候选——依据 [OpenMOSS/MOSS-TTS](https://github.com/OpenMOSS/MOSS-TTS) 的 README 核实（0.1B 参数、Apache 2.0、48 kHz 立体声、4 核 CPU 实时、流式、2026-04-13 发布）。独立仓库：[OpenMOSS/MOSS-TTS-Nano](https://github.com/OpenMOSS/MOSS-TTS-Nano)。Voxtral TTS 已在 HF 上核实为 `mistralai/Voxtral-4B-TTS-2603`。

#### 本轮总结的评估标准

1. **跨平台优先。** MLX 是我们 Apple Silicon 用户群体的主力后端。仅支持 CUDA 的模型需要目前还不存在的平台门控——发布一个就会开创先例（见 VoxCPM 笔记、issue #419/#420）。
2. **优先选择 PyPI + Apache/MIT 许可。** 沉重的依赖、只能从 git 安装以及 `--no-deps` 变通方案，维护成本高昂（Chatterbox 已经给了我们教训）。
3. **输出质量没有商量余地。** 即便拥有最好的 instruct API，CosyVoice 仍被放弃。
4. **Instruct 支持填补的是真实空白**（#173、#224、#303）。Qwen CustomVoice 通过预置说话人部分解决了这一点；零样本克隆加 instruct 仍未实现。
5. **长文本 + 流式是用户明确提出的需求**（#363、#365、#464）。原生支持流式的候选（Pocket TTS、Fish Speech）会被额外加权。

### 新候选扫描（2026-06-27）

这是又一次深度调研，筛选时对照所有已在跟踪的对象——已发布的引擎，加上 MOSS-TTS-Nano、Pocket TTS、IndicF5、VibeVoice、Voxtral、Fish/Fish Audio、XTTS-v2、index-tts2、VoxCPM2、OmniVoice、MioTTS、Oolel、Faster-Qwen、Orpheus/Sesame、MiniMax、RVC、Parakeet、Qwen3-ASR、Moshi、GLM-4-Voice、Qwen2.5-Omni——只保留存在**更新的同族/变体**、足以改变评估结论的条目。沿用 04-18 那轮的标准：跨平台、PyPI/干净的打包、宽松的许可证、质量、instruct/风格控制、长文本、流式。

**新增 TTS 候选 TOP 榜**

| 候选 | 定位为 | 值得关注的原因 | 注意事项 |
|-----------|--------|----------------|--------|
| **[dots.tts](https://github.com/rednote-hilab/dots.tts)**（soar / mf） | **新增 TTS 首选候选** | 2B 全连续端到端自回归 TTS，48 kHz AudioVAE 输出，通过提示音频/文本实现零样本克隆，代码与权重均为 Apache-2.0，另有 MeanFlow 蒸馏版本用于低延迟。是路线图上还没有的、最新鲜的「严肃克隆引擎」。 | 需要带约束从 git 源码安装，并非干净的 PyPI 包。需要 Windows/macOS 打包 + 显存/CPU 冒烟测试；在平台门控到位之前很可能只能算实验性。 |
| **[MOSS-TTS family](https://github.com/OpenMOSS/MOSS-TTS)** / v1.5 / Local-Transformer-v1.5 | **把 MOSS-Nano 条目升级为 MOSS 家族 epic** | 我们目前只跟踪 Nano，但 MOSS 已涵盖 MOSS-TTS、TTSD（长篇多说话人对话）、VoiceGenerator（文本提示的音色设计）、TTS-Realtime、SoundEffect。v1.5 增加了更广的语言支持、长参考音频克隆、暂停控制、48 kHz 立体声、MLX/vLLM 支持，Apache-2.0。 | 完整的 4B/8B 变体并不是 Nano 那种轻量级收益。应把它当作多个引擎/特性，而不是一个勾选项。 |
| **[LongCat-AudioDiT](https://arxiv.org/html/2603.29339v1)** | **Apple Silicon 高优先级候选** | 3.5B 非自回归 diffusion TTS，直接在波形隐空间建模，支持零样本克隆，已有可通过 `mlx_audio` 使用的 MLX 转换版本——与我们的 Apple Silicon 用户基础契合度罕见地高。 | 仅支持中文/英文，非实时。属于质量型选项，而非低延迟智能体语音。 |
| **[SoproTTS](https://github.com/samuel-vitorino/sopro)** | **轻量的 CPU/流式克隆 TTS** | 135M 零样本克隆，`pip install -U sopro`，同时提供流式与非流式 API，3–12 秒参考音频，声称在 M3 CPU 上首包延迟 250 ms / 0.05 RTF。与本地优先、低维护的取向高度契合。 | 以英文为主，自述效果不稳定——在提升到实验级之上之前需先做质量测试。 |
| **[NeuTTS Air / Nano](https://github.com/neuphonic/neutts)** | **GGUF / 端侧克隆 TTS** | 端侧即时克隆，已可转 GGUF，约 3 秒参考音频，面向笔记本/手机/Pi 设备。Air 版为 Apache-2.0。 | 需要 GGUF/llama.cpp 式的封装，而不是普通的 PyTorch 后端。Nano 采用单独的 NeuTTS Open License——拆分方案需要评估。 |
| **[X-Voice](https://github.com/sunnyxrxrx/X-Voice)** | **小型多语言克隆** | 0.4B 多语言零样本克隆，30 种语言，IPA 风格的统一表征，声称无需提示转写文本——直击克隆体验中的真实痛点。 | 需核实许可证、打包方式以及权重/代码的生产就绪度。 |
| **[FireRedTTS-2](https://huggingface.co/FireRedTeam/FireRedTTS2)** | **Stories / 播客 / 多说话人** | Apache-2.0 的长文本流式，3 分钟 / 4 说话人对话，支持跨语言语码切换的克隆，首包延迟低。 | 更适合作为 Stories 编辑器引擎，而非通用默认引擎。需要平台/显存测试。 |
| **[Maya1](https://huggingface.co/maya-research/maya1)** | **富有表现力的英文音色设计** | 3B、Apache-2.0，支持音色设计、流式、情感/风格标签，兼容 vLLM，24 kHz，单 GPU。适合「声音人格」/游戏对白。 | 仅支持英文，需要 16 GB 以上显存——必须做平台门控。 |

**MOSS 现在是一个家族，而不是一个勾选项。** 上表中单独的 `MOSS-TTS-Nano` 一行应升级为 epic：保留 Nano 作为对 CPU 友好的模型，并在其下跟踪 v1.5 / Local-Transformer-v1.5、Realtime、TTSD、VoiceGenerator 与 SoundEffect 等同族条目。

**STT / 采集候选**（为规划中的流式转录路线图提供输入）

| 候选 | 定位为 | 值得关注的原因 | 注意事项 |
|-----------|--------|----------------|--------|
| **[Nemotron 3.5 ASR Streaming 0.6B](https://huggingface.co/mlx-community/nemotron-3.5-asr-streaming-0.6b)** | **新增 STT 首选候选** | 带缓存的流式 FastConformer-RNNT，40 种语言地区，支持标点/大小写、语言 ID 条件控制，有 MLX 转换路径——与规划中的流式转录契合度最高。 | 源自 NVIDIA；需核实许可证以及非 CUDA（MLX/CPU）性能。 |
| **[Cohere Transcribe 03-2026](https://huggingface.co/blog/CohereLabs/cohere-transcribe-03-2026-release)** | **高质量离线 STT** | 2B、Apache-2.0，14 种语言，提供跨 CPU / Apple Silicon / GPU 的 ONNX/INT8 导出。看起来是最干净的离线 `/transcribe` + 采集候选。 | 相比 Nemotron，流式听写模型属性没那么明确。 |
| **[ARK-ASR 3B / 0.6B](https://huggingface.co/AutoArk-AI/ARK-ASR-3B)** | **多语言 STT 关注项** | 新家族，覆盖广泛的欧洲/亚洲语言，排行榜成绩亮眼，提供面向边缘设备的 INT8 ONNX。 | 非常新，很可能会用到 `trust_remote_code`。先验证稳定性。 |
| **[IBM Granite Speech 4.1 2B / NAR](https://huggingface.co/ibm-granite/granite-speech-4.1-2b)** | **ASR + 语音翻译** | 紧凑的多语言 ASR + 双向语音翻译（en/fr/de/es/pt/ja）；另有适合低延迟场景的 NAR 变体。 | 如果我们扩展到翻译而不只是听写，会更有吸引力。 |

**关注列表 / 受阻**（需要先落地许可或平台方面的工作）：LEMAS-TTS、Supertonic 3、KugelAudio、GLM-TTS、KittenTTS、TinyTTS（预置/端侧，非克隆）；Sarashina2.2、Higgs Audio v3、T5Gemma-TTS、Step-Audio-EditX、MisoTTS（非商用条款或重度依赖 CUDA）；MegaTTS3（WaveVAE 编码器分发不完整）；PFluxTTS、LongCat-Next（仅有论文 / 范围过大）。**Qwen 家族的低成本变体：** `Qwen3-TTS-VoiceDesign`（以极小改动补齐文本到音色设计）和 ZipVoice/ZipVoice-Dialog（仅当它能带来我们已发布的 LuxTTS 尚未覆盖的中英混说/对话行为时才考虑）。

**本次扫描对路线图的补充**（已体现在下方 Tier 3 中）：
1. 把 `MOSS-TTS-Nano` 这个勾选项替换为 **MOSS-TTS 家族** epic（Nano 作为 CPU 模型单独跟踪）。
2. 新增的 Tier 3 TTS 候选，依次为：**dots.tts → LongCat-AudioDiT → SoproTTS → NeuTTS → X-Voice → FireRedTTS-2 → Maya1**。
3. 新增的 STT 扩展候选，依次为：**Nemotron 3.5 → Cohere Transcribe → ARK-ASR → Granite Speech**。
4. Sarashina2.2、Higgs v3、T5Gemma、Step-Audio-EditX、MisoTTS、MegaTTS3、PFluxTTS 保持受阻/仅关注状态。
5. **在发布仅 GPU 的引擎之前先完成平台门控**（瓶颈 #6 / `ModelConfig.requires`）——在它到位之前，Maya1、Step-Audio-EditX、MisoTTS，以及可能的 dots.tts 都只能算实验性。

### 新增一个引擎（现在很简单）

有了模型配置注册表和共享的 `EngineModelSelector` 组件，新增一个 TTS 引擎需要：

1. **创建 `backend/backends/<engine>_backend.py`** —— 实现 `TTSBackend` protocol（约 200-300 行）
2. **在 `backend/backends/__init__.py` 中注册** —— 添加 `ModelConfig` 条目 + `TTS_ENGINES` 条目 + 工厂函数中的 elif 分支
3. **更新 `backend/models.py`** —— 把引擎名加入正则
4. **更新前端** —— 加入引擎联合类型、`EngineModelSelector` 选项、表单 schema、语言映射、档案类型门控（按 grep `kokoro` 的结果，约涉及 9 个文件）

`main.py` **无需任何改动** —— 注册表会自动处理全部分派。

**平台门控目前还不存在。** 如果我们加入仅支持 CUDA 的模型（例如 VoxCPM），需要给 `ModelConfig` 增加新的 `requires_cuda`（更通用的形式是 `requires: list[device]`）标志，通过 `/models` API 透出，并在 `ModelManagement.tsx` 与 `EngineModelSelector.tsx` 中以锁形图标加「Requires NVIDIA GPU」状态呈现。后端应在 `load_model()` 处硬报错作为兜底。

总工作量：对于文档完善、有 PyPI 包且跨平台的模型约 **1 天**；需要平台门控时约 **2 天**。完整指南见 [`content/docs/developer/tts-engines.mdx`](content/docs/developer/tts-engines.mdx)。

---

## 架构瓶颈 <a id="architectural-bottlenecks"></a>

### ~~1. 单例后端~~ —— 已解决

单例 TTS 后端已在 PR #254 中被替换为线程安全的按引擎注册表。现在可以同时加载多个引擎。

### ~~2. `main.py` 分派点重复~~ —— 已解决

此前，每新增一个引擎都要同步修改 `main.py` 中 6 处以上硬编码的分派映射（约 320 行 if/elif 链）。现在 `backend/backends/__init__.py` 中的模型配置注册表集中管理全部模型元数据（`ModelConfig` dataclass），并配有辅助函数（`load_engine_model()`、`check_model_loaded()`、`engine_needs_trim()` 等）。新增引擎无需改动 `main.py`。

### ~~3. 模型配置分散~~ —— 已解决

模型标识符、HF 仓库 ID、显示名称与引擎元数据现已统一收进 `ModelConfig` 注册表。与后端相关的分支判断（例如 MLX 与 PyTorch 各自的 Qwen 仓库 ID）都放在注册表内部完成。前端模型选项集中在 `EngineModelSelector.tsx` 中。

### 4. Voice Prompt 缓存假定使用 PyTorch 张量

`backend/utils/cache.py` 使用 `torch.save()` / `torch.load()`。LuxTTS、Chatterbox 与 Kokoro 后端的做法是绕开它——在 voice prompt 字典中存参考音频路径（或预置音色 ID）而不是张量。不够理想，但能正常工作。

### 5. ~~前端假定模型尺寸只有 Qwen 系列~~ —— 已解决

生成表单现使用扁平的模型下拉框，并按引擎路由。按引擎的语言过滤已就位。模型尺寸只在 Qwen / Qwen CustomVoice 时发送。

### 6. 模型缺少平台门控 —— 新增

`ModelConfig` 无法表达硬件要求。每个引擎都会展示给所有用户，不管它是否真的能加载。非 CUDA 平台的用户只能在加载时才发现失败（或者根本发现不了——有些会悄悄回退到 CPU 然后永远跑不完）。这阻碍了发布仅支持 CUDA 的引擎（VoxCPM），而今天就能改善 Intel Arc / ROCm / 纯 CPU 的用户体验。参见 `ModelConfig` 的 TODO：增加 `requires: list[Literal["cuda", "mps", "xpu", "cpu", "rocm"]]` 或等价字段，通过 `/models` API 透出，并在 `ModelManagement.tsx` + `EngineModelSelector.tsx` 中渲染。

### 7. 引擎泛滥 —— 新增

已发布八个 TTS 引擎，还有更多候选在排队。Issue #419 要求区分一等支持与实验性引擎。相关地，issue #420 要求把平台支持分级正式化。两者结合，能让我们更有把握地发布更多引擎，也给用户更清晰的预期。

---

## 建议优先级 <a id="recommended-priorities"></a>

### Tier 1 —— 立即发布（下个版本基本是一次合并 + 修复）

这两个月的空档意味着杠杆最高的并不是新代码——而是评审那 88 个待合并 PR，并把已经写好的 0.5.0 回归修复发布出去。

| 优先级 | PR/事项 | 影响 | 工作量 |
|----------|---------|--------|--------|
| 1 | **macOS Apple Silicon 加载崩溃**（#606、#615、#706、#650）—— 评审/合并 PR #789（单线程 MLX）+ #743 | 0.5.0 上破坏了主力平台 | 低（PR 已存在） |
| 2 | **采集 30 秒导入截断**（#609、#626）—— 评审 PR #602；粘贴失效 #762 | 0.5.0 的核心功能受损 | 低–中 |
| 3 | **润色把内容翻译成英文**（#603）—— 合并 PR #629 | 非英文用户遭遇静默数据丢失 | 低 |
| 4 | **MCP 带点号的工具名**（#790）—— 导致 Claude Desktop 不可用；音频错乱 #780 | 旗舰集成对部分客户端失效 | 低–中 |
| 5 | **Blackwell / sm_120 诊断**—— 评审 PR #653；旧二进制重新下载路径 | 规模最大的 GPU 缺陷群 | 中 |
| 6 | **清空 i18n 批次**（#528、#571、#599–601、#569、#798–801、#802、#776） | 约 12 个已完成的 PR，覆盖大量用户 | 低（受评审进度限制） |
| 7 | **评审 @neuron-tech-ai 的加固批次**—— 从 #662、#657（平台门控）、#656（OpenAI API）、#654（CI）入手 | 一轮下来同时解决安全、性能与瓶颈 #6 | 中（受评审进度限制） |
| 8 | **移除 5 万字符限制**（#464）—— 合并 PR #786；调整分块边界 | 长期存在的回归问题 | 低 |
| 9 | 日常维护—— 对 MiniMax #331/#430 去重，重新评估 CosyVoice #777，关闭垃圾/空 issue（#805、#775） | 分诊卫生 | 低 |

### Tier 2 —— 功能开发

| 优先级 | 事项 | 影响 | 工作量 |
|----------|------|--------|--------|
| 1 | **引擎层级体系**（#419）—— 一等支持与实验性的区分，在 `ModelConfig` 中做平台门控 | 解除仅 CUDA 引擎（VoxCPM 等）与前端打磨的阻塞 | 中 |
| 2 | **前端技术债清理**（#421）+ 代码分割（#422） | 为把 Biome 设为 CI 门禁做准备 | 中 |
| 3 | **#154** —— 有声书标签页 | 长文本用户。分块 + 队列已发布。 | 中 |
| 4 | **UI i18n**（#411 的 PR 提议、#392、#261） | 中文界面 + 通用本地化 | 中 |
| 5 | **#225** —— 自定义 HuggingFace 模型 | 用户自带的模型。需要重做。 | 高 |
| 6 | 兼容 OpenAI 的 API（已有计划文档）—— 另见 #448（非 Qwen 的 API） | API 稳定后工作量很低 | 低 |
| 7 | LoRA 微调（PR #195） | 复杂，需要为多引擎重做 | 非常高 |
| 8 | 非 MLX 引擎的流式支持 | 目前仅支持 MLX | 中 |
| 9 | Voice-to-voice / RVC（#407、#347） | 新形态——架构形态不同 | 高 |

### Tier 3 —— 未来引擎（优先跨平台）

沿用已承诺的排序（04-18 那轮），再补上 2026-06-27 扫描新增的条目。完整理由见 Landscape → New Candidate Sweep。

| 优先级 | 事项 | 说明 |
|----------|------|-------|
| 1 | **MOSS-TTS 家族**（原 MOSS-TTS-Nano） | 先做 Nano：0.1B、Apache 2.0、4 核 CPU 实时、48 kHz 立体声、流式、20 种语言。与我们的标准契合度最高。随后把 v1.5 / Realtime / TTSD / VoiceGenerator / SoundEffect 作为同族条目放在同一个 epic 下跟踪。 |
| 2 | **Pocket TTS**（Kyutai） | CPU 优先的 100M 模型。MIT。不依赖 CUDA 即可补上流式空缺。2026 年 2 月已新增多种欧洲语言。 |
| 3 | **IndicF5** | 填补印度语言空缺（#339）。可关闭大量语言请求类 issue。 |
| 4 | **VibeVoice**（Microsoft，#172） | 1.5B，长文本多说话人（最长 90 分钟、4 个说话人）。非常适合 Stories 编辑器。 |
| 5 | **Voxtral TTS**（Mistral，#364） | 4B，预置 + 克隆。宣称前沿质量，但需要 16 GB 以上显存——需先完成平台分级工作。 |
| 6 | **Fish Speech / Fish Audio S2** | 50+ 种语言，词级 instruct。**先厘清许可证。**（#385） |
| 7 | **XTTS-v2** | 17+ 种语言，pip 生态成熟。CPML 很可能无法商用——需核实。 |
| 8 | **index-tts2**（#370） | 尚未审查。 |
| — | ~~**VoxCPM2**~~ | **已列入待办** —— 上游仅支持 CUDA。等层级体系上线或上游修复 MPS bug 后再重新评估。 |
| — | *新增（06-27 扫描），依次为* → | |
| 9 | **dots.tts** | 2B 端到端自回归，48 kHz，Apache-2.0 + 快速 MeanFlow 变体。首选新候选。需从 git 源码安装——对打包与显存做冒烟测试；在平台门控到位前很可能只能算实验性。 |
| 10 | **LongCat-AudioDiT** | 3.5B diffusion，有 MLX/`mlx_audio` 路径——最适合 Apple Silicon。仅支持中英，非实时。 |
| 11 | **SoproTTS** | 135M，`pip install sopro`，流式，在 M3 CPU 上约 250 ms TTFA / 0.05 RTF。先做质量测试。 |
| 12 | **NeuTTS Air/Nano** | 端侧 GGUF 克隆，约 3 秒参考音频。需要 GGUF 封装；Air 为 Apache-2.0，Nano 的许可拆分需要评估。 |
| 13 | **X-Voice** | 0.4B，30 种语言，无需提示转写文本。需核实许可证与打包。 |
| 14 | **FireRedTTS-2** | Apache-2.0 的长文本多说话人/播客流式。Stories 编辑器引擎；需要显存测试。 |
| 15 | **Maya1** | 3B、Apache-2.0、富有表现力的音色设计，带情感标签。仅支持英文，需要 16 GB 以上显存——放到平台分级之后。 |

### Tier 3b —— STT / 采集候选（06-27 扫描）

为规划中的流式转录路线图提供输入；Whisper 的替代方案。

| 优先级 | 事项 | 说明 |
|----------|------|-------|
| 1 | **Nemotron 3.5 ASR Streaming 0.6B** | 带缓存的流式 FastConformer-RNNT，40 种语言地区，有 MLX 路径。最适合流式听写。需核实许可证与非 CUDA 性能。 |
| 2 | **Cohere Transcribe 03-2026** | 2B、Apache-2.0，14 种语言，跨 CPU/Apple Silicon/GPU 的 ONNX/INT8。最干净的离线 `/transcribe` 候选。 |
| 3 | **ARK-ASR 3B / 0.6B** | 广泛的多语言覆盖，面向边缘设备的 INT8 ONNX。非常新，很可能会用到 `trust_remote_code`——需验证稳定性。 |
| 4 | **IBM Granite Speech 4.1 2B / NAR** | ASR + 语音翻译（en/fr/de/es/pt/ja）。如果扩展到翻译会更有吸引力。 |

### ~~此前排定的优先项 —— 现已完成~~

- ~~Kokoro 82M —— 完成集成~~ **已发布**（PR #325）
- ~~Qwen CustomVoice~~ **已发布**（PR #328）
- ~~Intel Arc（XPU）支持~~ **已发布**（PR #320）
- ~~Blackwell CUDA~~ **已发布**（PR #401，后续工作仍在进行）
- ~~生成取消~~ **已发布**（PR #444）
- ~~macOS Intel x86_64~~ **已发布**（PR #416）

---

## 分支清单

| 分支 | PR | 状态 | 说明 |
|--------|-----|--------|-------|
| `listenar-new-models` | — | **进行中** | 新模型调研（Fish Speech、Pocket TTS、VibeVoice 等）；VoxCPM 已评估并列入待办 |
| `fix/kokoro-pyinstaller-source-files` | — | 进行中 | Kokoro 冻结构建的源码打包（`listenar-new-models` 的上游分支） |
| `feat/cosyvoice-engine` | #311 | 开放 —— 将关闭 | CosyVoice2/3 —— 已放弃，质量太差 |
| `feat/kokoro` | #325 | **已合并** | Kokoro 82M + 音色档案类型系统 |
| `feat/qwen-custom-voice` | #328 | **已合并** | Qwen CustomVoice 预置引擎 |
| `feat/chatterbox-turbo` | #258 | **已合并** | Chatterbox Turbo + 按引擎区分的语言 |
| `feat/chatterbox` | #257 | **已合并** | Chatterbox Multilingual |
| `feat/luxtts` | #254 | **已合并** | LuxTTS + 多引擎架构 |

---

## 快速参考：API 端点

<details>
<summary>当前全部端点</summary>

| 端点 | 方法 | 用途 |
|----------|--------|---------|
| `/health` | GET | 健康检查，模型/GPU 状态 |
| `/profiles` | POST, GET | 创建/列出音色档案 |
| `/profiles/{id}` | GET, PUT, DELETE | 档案增删改查 |
| `/profiles/{id}/samples` | POST, GET | 添加/列出音色采样 |
| `/profiles/{id}/avatar` | POST, GET, DELETE | 头像管理 |
| `/profiles/{id}/export` | GET | 将档案导出为 ZIP |
| `/profiles/import` | POST | 从 ZIP 导入档案 |
| `/generate` | POST | 生成语音（engine 参数决定使用哪个 TTS 后端） |
| `/generate/stream` | POST | 流式生成语音（仅 MLX） |
| `/history` | GET | 列出生成历史 |
| `/history/{id}` | GET, DELETE | 获取/删除生成记录 |
| `/history/{id}/export` | GET | 将生成记录导出为 ZIP |
| `/history/{id}/export-audio` | GET | 仅导出音频 |
| `/transcribe` | POST | 转录音频（Whisper） |
| `/models/status` | GET | 全部模型状态（Qwen、LuxTTS、Chatterbox、Chatterbox Turbo、TADA、Whisper） |
| `/models/download` | POST | 触发模型下载 |
| `/models/download/cancel` | POST | 取消/忽略下载 |
| `/models/{name}` | DELETE | 删除已下载的模型 |
| `/models/load` | POST | 将模型加载到内存 |
| `/models/unload` | POST | 卸载模型 |
| `/models/progress/{name}` | GET | SSE 下载进度 |
| `/tasks/active` | GET | 进行中的下载/生成（内嵌进度） |
| `/stories` | POST, GET | 创建/列出 stories |
| `/stories/{id}` | GET, PUT, DELETE | Story 增删改查 |
| `/stories/{id}/items` | POST, GET | Story 条目增删改查 |
| `/stories/{id}/export` | GET | 导出 story 音频 |
| `/channels` | POST, GET | 音频通道增删改查 |
| `/channels/{id}` | PUT, DELETE | 通道更新/删除 |
| `/cache/clear` | POST | 清除 voice prompt 缓存 |
| `/server/cuda/status` | GET | CUDA 二进制可用性 |
| `/server/cuda/download` | POST | 下载 CUDA 二进制 |
| `/server/cuda/switch` | POST | 切换到 CUDA 后端 |

</details>
