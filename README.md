<p align="center">
  <img src=".github/assets/icon-dark.webp" alt="豆芽儿·聆章" width="120" height="120" />
</p>

<h1 align="center">豆芽儿·聆章</h1>

<p align="center">
  <strong>开箱即用的本地 AI 声音工作室。</strong><br/>
  克隆任何声音，生成语音，往任何应用里说话，让智能体用属于你的声音开口。<br/>
  完整的「声音输入／输出」链路，全部跑在你自己的机器上。
</p>

<p align="center">
  <a href="https://github.com/perfectckgmail/listenar/releases">
    <img src="https://img.shields.io/github/downloads/perfectckgmail/listenar/total?style=flat&color=blue" alt="下载量" />
  </a>
  <a href="https://github.com/perfectckgmail/listenar/releases/latest">
    <img src="https://img.shields.io/github/v/release/perfectckgmail/listenar?style=flat" alt="版本" />
  </a>
  <a href="https://github.com/perfectckgmail/listenar/stargazers">
    <img src="https://img.shields.io/github/stars/perfectckgmail/listenar?style=flat" alt="Star 数" />
  </a>
  <a href="https://github.com/perfectckgmail/listenar/blob/main/LICENSE">
    <img src="https://img.shields.io/github/license/perfectckgmail/listenar?style=flat" alt="许可证" />
  </a>
  <a href="https://deepwiki.com/perfectckgmail/listenar">
    <img src="https://img.shields.io/static/v1?label=Ask&message=DeepWiki&color=5B6EF7" alt="询问 DeepWiki" />
  </a>
</p>

<p align="center">
  <a href="https://github.com/perfectckgmail/listenar">GitHub</a> •
  <a href="https://github.com/perfectckgmail/listenar/tree/main/docs">文档</a> •
  <a href="#下载">下载</a> •
  <a href="#功能">功能</a> •
  <a href="#api">API</a> •
  <a href="docs/content/docs/overview/troubleshooting.mdx">排错</a>
</p>

<br/>

<p align="center">
  <a href="https://github.com/perfectckgmail/listenar">
    <img src=".github/assets/app-screenshot-1.webp" alt="豆芽儿·聆章 界面截图" width="800" />
  </a>
</p>

<br/>

<p align="center">
  <img src=".github/assets/app-screenshot-2.webp" alt="豆芽儿·聆章 声音管理" width="800" />
</p>

<p align="center">
  <img src=".github/assets/app-screenshot-3.webp" alt="豆芽儿·聆章 模型管理" width="800" />
</p>

<br/>

---

## 这是什么

豆芽儿·聆章是一个**本地优先的 AI 声音工作室**——一个应用里同时给出 **ElevenLabs**（声音输出）和 **WisprFlow**（声音输入）两个免费开源的替代品。用几秒音频就能克隆声音，用 8 个 TTS 引擎生成 23 种语言的语音，用全局热键往任何输入框里说话，还能让任何懂 MCP 的 AI 智能体用你指定的声音开口。

那两家云服务各占声音链路的一半：ElevenLabs 管输出，WisprFlow 管输入。豆芽儿·聆章两头都做，中间用随附的本地大模型做润色和「性格设定」，而且整条链路都跑在你自己的机器上。

- **隐私完整**——模型、声音数据、录音都不会离开你的机器
- **8 个 TTS 引擎**——Qwen3-TTS、Qwen CustomVoice、Qwen VoiceDesign、LuxTTS、Chatterbox Multilingual、Chatterbox Turbo、HumeAI TADA、Kokoro
- **声音克隆与预设音色**——用一段参考音频零样本克隆，或从 Kokoro 与 Qwen CustomVoice 里挑 50 多个精选预设音色
- **23 种语言**——从英语到阿拉伯语、日语、印地语、斯瓦希里语等等
- **后处理效果**——变调、混响、延迟、合唱、压缩与各种滤波器
- **富有表现力的朗读**——Chatterbox Turbo 支持 `[laugh]`、`[sigh]`、`[gasp]` 这类副语言标记；Qwen CustomVoice 支持用自然语言控制语气；Qwen VoiceDesign 能用文字描述直接造声
- **长度不限**——长稿、文章、章节都会自动分段并交叉淡化
- **故事编辑器**——多轨时间线，适合对话、播客和叙事
- **语音输入**——全局听写热键，支持按住说话和切换模式；macOS 上经过无障碍验证的自动粘贴；每个输入框都有麦克风按钮；基于 Whisper 的语音转文字
- **智能体语音输出**——一次工具调用（`listenar_speak`），任何懂 MCP 的智能体（Claude Code、Cursor、Cline）都能用你克隆过的声音对你说话
- **声音性格**——给任意音色挂一段自由描述的「性格」设定，然后用随附的本地大模型进行续写、改写或应答——智能体通过 MCP 也能用同一套模式
- **API 优先**——REST API 加内置 MCP 服务器，方便接进你自己的应用和智能体
- **原生性能**——用 Tauri（Rust）构建，不是 Electron
- **到处都能跑**——macOS（MLX/Metal）、Windows（CUDA）、Linux、AMD ROCm、Intel Arc、Docker

---

## 下载

| 平台                  | 下载                                                        |
| --------------------- | ----------------------------------------------------------- |
| macOS（Apple 芯片）   | [下载 DMG](https://github.com/perfectckgmail/listenar/releases/latest/download/Listenar-macOS-arm64.dmg) |
| Windows               | [下载 setup.exe](https://github.com/perfectckgmail/listenar/releases/latest/download/Listenar-Windows-x64-setup.exe) |
| Docker                | `docker compose up`                                        |

> **[查看全部二进制文件 →](https://github.com/perfectckgmail/listenar/releases/latest)**

> **Linux** — 目前还没有预编译的二进制文件。自行编译的步骤见[安装指南](docs/content/docs/overview/installation.mdx)。

> **macOS** — 这个 DMG 是在本地构建并测试的，没有用 Apple 开发者证书签名，所以 Gatekeeper 会提示「无法验证开发者」。照样可以打开：右键点下载下来的 DMG，选**打开**，再点一次**打开**。或者在终端里执行：`xattr -dr com.apple.quarantine /Volumes/豆芽儿·聆章/豆芽儿·聆章.app`。目前只覆盖 Apple 芯片（M1 及更新机型）。

> **Windows** — 安装程序会检查机器上缺什么并自动补齐（WebView2、Visual C++ 运行库）；不需要装 Python、不需要装编译工具，也不需要做任何手工配置。模型在第一次使用时才下载，所以安装包本身很小。包里有什么、怎么自己构建，见 [docs/WINDOWS.md](docs/WINDOWS.md)。

> **遇到问题？** 安装、生成、模型下载和显卡方面的常见问题，见[排错指南](docs/content/docs/overview/troubleshooting.mdx)。

---

## 功能

### 多引擎声音克隆

八个各有长处的 TTS 引擎，每次生成都能切换：

| 引擎                        | 语言数 | 长处                                                                                                                           |
| --------------------------- | ------ | ------------------------------------------------------------------------------------------------------------------------------ |
| **Qwen3-TTS**（0.6B / 1.7B） | 10     | 高质量多语种克隆，支持朗读指示（「慢一点」「压低声音」）                                                                       |
| **Qwen CustomVoice**        | 10     | 9 个精选预设音色，支持用自然语言控制语气——不需要参考音频                                                                      |
| **Qwen VoiceDesign**        | 10     | 按文字描述造出声音——不需要参考音频，也不需要预设                                                                              |
| **LuxTTS**                  | 英语   | 轻量（约 1GB 显存），48kHz 输出，CPU 上 150 倍实时                                                                            |
| **Chatterbox Multilingual** | 23     | 语言覆盖最广——阿拉伯语、丹麦语、芬兰语、希腊语、希伯来语、印地语、马来语、挪威语、波兰语、斯瓦希里语、瑞典语、土耳其语等              |
| **Chatterbox Turbo**        | 英语   | 350M 快速模型，支持带情绪与拟声标记                                                                                            |
| **TADA**（1B / 3B）          | 10     | HumeAI 语音语言模型——700 秒以上的连贯音频，文本与声学双重对齐                                                                  |
| **Kokoro**                  | 8      | 50 个精选预设音色，模型只有 82M，CPU 上推理很快                                                                               |

### 情绪与副语言标记

只有 **Chatterbox Turbo** 会理解 `[laugh]`、`[sigh]` 这类副语言标记。Qwen3-TTS、LuxTTS、Chatterbox Multilingual 和 HumeAI TADA 会把它们当成普通文字念出来。

选中 **Chatterbox Turbo** 后，在输入框里敲 `/` 打开标记插入器，边写边插：

声音：`[laugh]` `[chuckle]` `[gasp]` `[cough]` `[sigh]` `[groan]` `[sniff]` `[shush]` `[clear throat]`

语气：`[angry]` `[crying]` `[dramatic]` `[fear]` `[happy]` `[narration]` `[sarcastic]` `[surprised]` `[whispering]` `[advertisement]`

### 后处理效果

8 种音频效果，基于 Spotify 的 `pedalboard` 库。生成之后可以套用，能实时试听，也能存成可复用的预设。

| 效果             | 说明                       |
| ---------------- | -------------------------- |
| 变调 Pitch Shift | 上下最多 12 个半音          |
| 混响 Reverb     | 房间大小、阻尼、干湿比可调   |
| 延迟 Delay      | 回声，延时、反馈与混合可调  |
| 合唱 / 镶边     | 调制延迟，做出金属或柔和质感 |
| 压缩 Compressor | 动态范围压缩                |
| 增益 Gain       | 音量调整（-40 到 +40 dB）   |
| 高通滤波器      | 去掉低频                    |
| 低通滤波器      | 去掉高频                    |

内置 4 个预设（机器人、收音机、空洞混响、低沉嗓音），也支持自定义预设。效果可以按音色分别指定为默认。

### 长度不限

长文本会按句子自动切分，每段独立生成，再交叉淡化拼回去。所有引擎都支持。

- 自动分段长度可调（100–5,000 字）
- 交叉淡化滑块（0–200 毫秒），过渡更自然
- 单次最长 50,000 字
- 智能切分会避开缩写、中日韩标点和 `[标记]`

### 生成版本

每次生成都支持多个版本，并记录来源关系：

- **原始版**——干净的 TTS 输出，始终保留
- **效果版本**——在任意来源版本上套不同的效果链
- **重录**——换一个随机种子重新生成，得到不同版本
- **来源追踪**——每个版本都记着自己的来路
- **收藏**——给生成加星标，方便快速找到

### 异步生成队列

生成不会卡住界面。提交完立刻就能接着写下一条。

- 串行执行队列，避免显卡抢资源
- SSE 实时状态流
- 失败的生成可以重试
- 崩溃留下的半截任务会在启动时自动恢复

### 音色管理

- 用音频文件创建音色，或直接在应用里录
- 导入／导出音色，方便分享和备份
- 一个音色可以放多段样本，克隆质量更高
- 每个音色可以设默认效果链
- 用描述和语言标签整理音色

### 故事编辑器

多音轨时间线编辑器，适合对话、播客和叙事。

- 拖拽式的多轨编排
- 就地裁剪和切分音频
- 自动播放，播放头同步
- 每个轨道片段可以锁定版本

### 全局听写与语音输入

声音链路的另一半。在系统任何位置按住热键、说话、松手——在 macOS 上，转写结果会直接粘贴进当前获得焦点的输入框。或者点任意豆芽儿·聆章输入框边上的麦克风，直接对着应用说话。

- **热键可自定义**——按住说话和点按切换两种组合键，都能在应用内的热键选择器里重新绑定。按住说话时中途点一下 `空格`，会无缝转成切换模式
- **只贴到光标所在处（macOS）**——用无障碍接口把文字注入当前输入框，剪贴板先存后还原，不会把你的剪贴板弄乱
- **首次运行的权限引导**——应用内的引导页一步步带你打开 macOS 的「辅助功能」和「输入监控」，并直接跳到系统设置
- **每个输入框都有麦克风**——生成框、音色描述、故事标题，凡是能打字的地方都能说
- **大模型润色**——可选地在粘贴前清掉「呃」「那个」和说错重说的部分
- **屏幕上的悬浮条**——用悬浮条显示「录音中」「转写中」「润色中」「朗读中」。智能体说话时用的是同一条悬浮条，两个方向共用一套心智模型

### 语音转文字

豆芽儿·聆章用 OpenAI Whisper 做转写——听写、「录音」页和 `/transcribe` API 用的都是它。按平台不同，跑在 MLX（Apple 芯片）或 PyTorch（CUDA / ROCm / DirectML / CPU）上。

| 尺寸                            | 说明                          |
| ------------------------------- | ----------------------------- |
| Base / Small / Medium / Large  | Whisper 标准质量梯度           |
| Turbo                           | 比 Whisper Large 快约 8 倍，质量损失很小 |

还在规划更多引擎（Parakeet v3、Qwen3-ASR）——见[路线图](#路线图)。

### 录音

每一次听写、应用内录音和上传的音频都会进「录音」页——原始音频和转写文本成对保存，随时可查。

- **重放、重新转写、润色**——可以用任意尺寸的 Whisper 重跑识别，或把原始转写交给本地大模型换个方式再处理（去口水词、去说错重说、保留技术名词）
- **就地编辑**——改完转写，失焦即存
- **当作音色来播**——一键把任意录音用克隆的声音念出来
- **升级为音色样本**——把某段录音的音频和转写，用作任意音色的参考样本
- **本地保存**——原始音频和转写留在你的豆芽儿·聆章数据目录里，设置页里有快捷入口

### 智能体语音输出

每个智能体都能有自己的声音。一次工具调用，任何懂 MCP 的智能体就能用你克隆过的声音对你说话——任务完成、提问、通知。听写时用的那条悬浮条，智能体说话时也会亮起，你始终看得见机器在说什么。

```ts
// 在任何懂 MCP 的智能体里：
await listenar_speak({
  text: "Deploy complete.",
  profile: "Morgan",
});
```

不懂 MCP 的东西也能用——同样的能力暴露为 `POST /speak`，ACP、A2A、shell 脚本、自定义工具链都能调。

- **双向悬浮条**——「录音中」「转写中」「润色中」「朗读中」都是同一条系统级悬浮条的状态，听写和智能体说话共用一个界面
- **按客户端绑定音色**——在**设置 → MCP** 里把 Claude Code 绑到 Morgan、Cursor 绑到 Scarlett，不用看就知道是哪个在说话。每个客户端还有 `last_seen_at` 时间戳，确认安装确实生效了
- **始终可见**——不会在后台悄悄朗读；每次智能体发起的朗读都会显示悬浮条和音色名，全程可见
- **HTTP + stdio 两种传输**——在 Claude Code / Cursor / Windsurf / VS Code 的 MCP 里填 URL 就能用；只支持 stdio 的客户端可以指向应用自带的 `listenar-mcp` 二进制

### 声音性格

给任意音色挂一段自由描述的「性格」——这个声音是谁、怎么说话、在意什么。设好性格后，生成框上会多出两个动作，背后是随附的、完全本地运行的 Qwen3 大模型。

- **续写**——一个「换一句」按钮，往输入框里丢一句符合这个性格的新台词；改完直接念，或者再点一次换一个
- **用性格说话**——一个开关，把你的输入先交给性格大模型改写成这个声音的口吻，再送去合成

智能体通过 MCP 也能走同一条改写路径：给 `listenar_speak` 传 `personality: true`，工具就变成「文本 → 性格大模型 → TTS」的流水线。同一套大模型也负责听写时的润色——应用里只有一个大模型、一份模型缓存、一块显存占用。

**本地大模型可选：** Qwen3 0.6B / 1.7B / 4B，和 TTS 共用同一套运行时（Apple 芯片用 MLX，其他平台用 PyTorch）。

适合的场景：智能体开发时的人机对练（把问题念出来，用克隆的声音听答案）、游戏和叙事工具里的互动角色、让无法用原声说话的人获得语音辅助。

### 模型管理

- 按模型卸载，腾出显存但不删下载
- 用 `LISTENAR_MODELS_DIR` 指定模型目录
- 迁移模型目录，带进度显示
- 下载可取消、可清除

### 显卡支持

| 平台                  | 后端             | 说明                                 |
| --------------------- | ---------------- | ------------------------------------ |
| macOS（Apple 芯片）   | MLX（Metal）     | 靠神经网络引擎快 4–5 倍              |
| Windows（NVIDIA）     | PyTorch（CUDA）  | 应用内自动下载 CUDA 运行时           |
| Linux（NVIDIA）       | PyTorch（CUDA）  | 用带 CUDA PyTorch 的本地／远程后端     |
| Linux（AMD）          | PyTorch（ROCm）  | 自动配置 HSA_OVERRIDE_GFX_VERSION     |
| Windows（任意显卡）   | DirectML         | 通用的 Windows 显卡支持               |
| Intel Arc             | IPEX/XPU         | Intel 独显加速                       |
| 任意平台              | CPU              | 哪儿都能跑，只是慢一点                |

---

## API

豆芽儿·聆章提供 REST API，方便把「声音输入／输出」接进你自己的应用和智能体。

```bash
# 生成语音
curl -X POST http://127.0.0.1:17493/generate \
  -H "Content-Type: application/json" \
  -d '{"text": "Hello world", "profile_id": "abc123", "language": "en"}'

# 智能体语音输出——任何应用或脚本都能用克隆的声音说话
curl -X POST http://127.0.0.1:17493/speak \
  -H "Content-Type: application/json" \
  -H "X-Listenar-Client-Id: my-script" \
  -d '{"text": "Deploy complete.", "profile": "Morgan"}'

# 转写一个音频文件
curl -X POST http://127.0.0.1:17493/transcribe \
  -F "audio=@recording.wav" \
  -F "model=whisper-turbo"

# 列出所有音色
curl http://127.0.0.1:17493/profiles
```

`POST /speak` 的 `profile` 可以填名字（不区分大小写）也可以填 id，解析顺序和 MCP 工具一致：显式参数 → 按客户端的绑定 → `capture_settings.default_playback_voice_id`。

### MCP 服务器

豆芽儿·聆章内置了 **Model Context Protocol** 服务器，任何懂 MCP 的智能体（Claude Code、Cursor、Windsurf、Cline、VS Code 的 MCP 扩展）都能说话、转写、查看录音和音色。

**Claude Code 一行接入：**

```
claude mcp add listenar \
  --transport http \
  --url http://127.0.0.1:17493/mcp \
  --header "X-Listenar-Client-Id: claude-code"
```

**任何 HTTP MCP 客户端**（Cursor、Windsurf、VS Code 等）：

```json
{
  "mcpServers": {
    "listenar": {
      "url": "http://127.0.0.1:17493/mcp",
      "headers": { "X-Listenar-Client-Id": "cursor" }
    }
  }
}
```

**只支持 stdio 的客户端**——指向应用自带的 `listenar-mcp` 二进制：

```json
{
  "mcpServers": {
    "listenar": {
      "command": "/Applications/豆芽儿·聆章.app/Contents/MacOS/listenar-mcp",
      "env": { "LISTENAR_CLIENT_ID": "claude-desktop" }
    }
  }
}
```

随附四个工具：`listenar_speak`、`listenar_transcribe`、`listenar_list_captures`、`listenar_list_profiles`。按客户端绑定音色在**豆芽儿·聆章 → 设置 → MCP** 里管理。工具签名、解析优先级、朗读悬浮条的约定和安全注意事项，见[完整 MCP 指南](docs/content/docs/overview/mcp-server.mdx)。

```ts
// 在任何懂 MCP 的智能体里：
await listenar_speak({
  text: "Tests passing. Ready to merge.",
  profile: "Morgan",      // 可选——不填就退回按客户端的绑定
  personality: true,      // 可选——先用这个音色的性格大模型改写一遍
});
```

**适合的场景：**智能体开发时的人机对练（进去是声音，出来还是声音）、游戏对话、播客制作、无障碍工具、语音助手、内容自动化。

完整 API 文档在 `http://127.0.0.1:17493/docs`。

---

## 技术栈

| 层次           | 技术                                                                        |
| -------------- | --------------------------------------------------------------------------- |
| 桌面应用       | Tauri（Rust）                                                               |
| 前端           | React、TypeScript、Tailwind CSS                                            |
| 状态管理       | Zustand、React Query                                                       |
| 后端           | FastAPI（Python）                                                           |
| TTS 引擎       | Qwen3-TTS、Qwen CustomVoice、Qwen VoiceDesign、LuxTTS、Chatterbox、Chatterbox Turbo、TADA、Kokoro |
| STT            | Whisper / Whisper Turbo（PyTorch 或 MLX）                                   |
| 本地大模型     | Qwen3（0.6B / 1.7B / 4B），与 TTS／STT 共用运行时                            |
| MCP 服务器     | 挂在 `/mcp` 的 FastMCP（Streamable HTTP）+ 随附的 stdio 转接二进制          |
| 原生模块       | Rust（跑在 Tauri 里），负责全局热键、粘贴注入、焦点探测                     |
| 音效           | Pedalboard（Spotify）                                                       |
| 推理           | MLX（Apple 芯片）/ PyTorch（CUDA/ROCm/XPU/CPU）                             |
| 数据库         | SQLite                                                                      |
| 音频           | WaveSurfer.js、librosa                                                      |

---

## 路线图

| 功能                     | 说明                                                             |
| ------------------------ | ---------------------------------------------------------------- |
| **Windows / Linux 自动粘贴** | 补齐听写粘贴能力——Windows 用 `SendInput`，Linux 用 `uinput` / AT-SPI |
| **扩展 STT 引擎**        | 在 Whisper 之外加入 Parakeet v3 和 Qwen3-ASR——50 多种语言，非英语质量更好 |
| **流水线编排**           | 可配置的「来源 → 变换 → 去处」链路，支持 webhook 与 MCP 去处，带预设编辑器 |
| **流式转写**             | WebSocket `/transcribe/stream`，边说边出字                          |
| **端到端语音大模型**     | Moshi、GLM-4-Voice、Qwen2.5 Omni——真正的语音进语音出，中间不经过文字 |
| **声音设计**             | 用文字描述直接造出新声音                                           |
| **长时录制**             | 双路录音（麦克风 + 系统声音），带摘要大模型变换                     |
| **平台对接**             | Apple 备忘录、Obsidian 等可选集成                                  |
| **插件架构**             | 用自定义模型、变换和去处扩展                                        |
| **手机端**               | 用手机操控豆芽儿·聆章                                             |

想看**完整的工程状态、问题分诊和优先级排序**，见 [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md)——一份持续更新的文档，记录了什么已经发布、什么在做、正在评估的 TTS 引擎，以及为什么某些集成被接受或被排后。

---

## 开发

详细的环境准备和贡献指南见 [CONTRIBUTING.md](CONTRIBUTING.md)。

### 快速开始

```bash
git clone https://github.com/perfectckgmail/listenar.git
cd listenar

just setup   # 建 Python 虚拟环境，装好全部依赖
just dev     # 同时启动后端和桌面应用
```

安装 [just](https://github.com/casey/just)：`brew install just` 或 `cargo install just`。用 `just --list` 看全部命令。

**前置条件：**[Bun](https://bun.sh)、[Rust](https://rustup.rs)、[Python 3.12](https://python.org)、[Tauri 前置依赖](https://v2.tauri.app/start/prerequisites/)，macOS 上还需要 [Xcode](https://developer.apple.com/xcode/)。

仓库根目录自带一个配好的 `.mcp.json`——在这个检出目录里跑 Claude Code，开发应用一启动就会自动接上豆芽儿·聆章的 MCP 工具。

### 本地构建

```bash
just build          # 构建 CPU 版服务端二进制 + Tauri 应用
just build-local    # （Windows）构建 CPU 与 CUDA 版服务端二进制 + Tauri 应用
```

### 添加新的声音模型

多引擎架构让接入新的 TTS 引擎并不复杂。[逐步指南](docs/content/docs/developer/tts-engines.mdx)覆盖了完整流程：调研依赖、实现后端协议、接前端、PyInstaller 打包。

这份指南是给 AI 编程智能体优化的。[智能体技能](.agents/skills/add-tts-engine/SKILL.md)可以只拿到一个模型名就自主完成整条接入流程——你只要在本地验一下构建就行。

### 项目结构

```
listenar/
├── app/              # 共用的 React 前端
├── tauri/            # 桌面应用（Tauri + Rust）
├── web/              # 网页版部署
├── backend/          # Python FastAPI 服务端
└── scripts/          # 构建与发布脚本
```

---

## 贡献

欢迎贡献！贡献指南见 [CONTRIBUTING.md](CONTRIBUTING.md)。

1. Fork 仓库
2. 建一个功能分支
3. 提交改动
4. 发起 PR

## 安全

发现安全漏洞？请负责任地报告，详见 [SECURITY.md](SECURITY.md)。

---

## 许可证

MIT 许可证——详见 [LICENSE](LICENSE)。

豆芽儿·聆章是开源项目 [Voicebox](https://github.com/jamiepine/voicebox) 的分支，沿用同样的 MIT 许可证。

---

<p align="center">
  <a href="https://github.com/perfectckgmail/listenar">Douyaer · Listenar</a>
</p>
