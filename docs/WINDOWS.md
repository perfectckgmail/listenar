# Windows 安装包（setup.exe）

这一篇讲清楚「豆芽儿·聆章」的 Windows 版是怎么打出来的、装出来的东西里有什么、没有什么，以及怎么在别人电脑上装。

---

## 一句话版本

给别人的就一个文件：`Listenar-Windows-x64-setup.exe`。对方双击它，弹一次管理员授权，装完直接能打开用。对方**不需要**装 Python、不需要装运行库、不需要手动下模型，也不需要做任何环境准备。

---

## 安装程序会做什么

安装器是 Tauri 的 NSIS setup，在 `tauri/src-tauri/tauri.windows.conf.json` 里配置，装的时候按顺序做这些事：

1. **装 WebView2 运行时**（如果缺）。Tauri 自己带了一个约 1.8 MB 的引导程序，缺就静悄悄装上，不弹任何窗口。这台机器上已经有的（Windows 10/11 基本都自带 Edge）就直接跳过。
2. **检查系统版本**。低于 Windows 10（build 10240）会明确告诉对方装不了，而不是装到一半才崩。
3. **检查并补装 Visual C++ 运行库**（如果缺）。程序里带着的 Python 引擎自带了一份运行库，所以这一步其实只是保险；缺了会从微软官方地址静默下载并安装，全程没有弹窗。
4. **把程序装到 `C:\Program Files\豆芽儿·聆章`**，写开始菜单快捷方式。
5. **装完直接启动**，桌面上也有快捷方式。

安装界面是中文的（系统语言不是中文时自动用英文），不用用户选语言。

---

## 安装包里有什么、没有什么

| | 在包里 | 不在包里 |
| --- | --- | --- |
| 程序本体 | ✅ | |
| Python 引擎（打包成单个 exe） | ✅ | |
| 模型权重（Qwen3-TTS、Kokoro、Chatterbox 等） | | ❌ 首次使用时按需下载 |
| 测试数据、测试脚本 | | ❌ |
| Python 运行环境、编译器 | | ❌ 用不到 |

模型是**用的时候才下**的：用户选了哪个音色，程序才去下哪个模型。下完了存在本机，以后离线可用。这是安装包能控制在几百 MB 的唯一原因——Qwen3-TTS 1.7B 一个模型就 3.5 GB。

测试数据不进包：打包用的 PyInstaller 会把第三方包里的 `tests` 子目录一起收进去，那些文件会连带把 pytest、pluggy 一起拖进二进制。`backend/build_binary.py` 里已经明确把这几个包排除掉了。

数据目录在 `%APPDATA%\sh.douyaer.lingzhang`，第一次启动时新建，里面只有内置的音色预设，没有任何历史记录或测试数据。

---

## 体积

- macOS 的安装包是 556 MB，Windows 的会**更小**：macOS 版额外带了 MLX（Metal 着色器就占 200 MB），Windows 用不到。
- Windows 侧边车里最大的两块是 torch 的 CPU 版（约 400 MB）和 llvmlite（约 87 MB），压缩后进 NSIS 大概 **300 MB 上下**。
- 想再瘦，就得砍引擎——每个引擎的依赖都是实打实的体积。这条路留着以后再说。

**别让 pip 装成 CUDA 版 torch。** Windows 上 `pip install torch` 默认装的是 CUDA 版，光它就 2.5 GB，PyInstaller 会把它整个打进安装包。CI 和本地脚本都先装 CPU 版（`--index-url https://download.pytorch.org/whl/cpu`），就是为了这个。

---

## 怎么打出来

### 方式一：GitHub Actions（推荐）

打 tag 就行：

```bash
git tag v0.6.1
git push origin main --tags
```

`release` 工作流里 `windows-latest` 这一格会：

1. 装 CPU 版 torch 和全部 Python 依赖；
2. 用 PyInstaller 打两个 sidecar（`listenar-server.exe`、`listenar-mcp.exe`）；
3. 打前端；
4. 用 Tauri 打 NSIS setup；
5. 把安装包传到这个 release 里，名字是 `Listenar-Windows-x64-setup.exe`。

工作流文件：`.github/workflows/release.yml`。

### 方式二：在自己的 Windows 电脑上打

需要：Python 3.12、Rust（MSVC 工具链）、Visual Studio 生成工具的 C++ 组件、Bun。

```powershell
git clone https://github.com/perfectckgmail/listenar.git
cd listenar
pwsh -File scripts\build-windows-installer.ps1
```

这个脚本会依次做：建虚拟环境 → 装 CPU 版 torch → 装依赖 → 打 sidecar → 装前端依赖 → 打前端 → 打 setup。产物在：

```
tauri\src-tauri\target\release\bundle\nsis\豆芽儿·聆章_0.6.1_x64-setup.exe
```

只要 sidecar、不想重打前端的话：

```powershell
pwsh -File scripts\build-server.ps1
pwsh -File scripts\build-windows-installer.ps1 -SkipSidecars -SkipFrontend
```

> 目标机器上没有网络的时候，setup 里那 1.8 MB 的 WebView2 引导程序就装不上运行库。这种机器很少见（Windows 11 自带 Edge 就带着 WebView2），真遇到了把 `webviewInstallMode` 改成 `offlineInstaller` 再重打，安装包会变大约 127 MB。

---

## 相关文件

| 文件 | 干什么的 |
| --- | --- |
| `tauri/src-tauri/tauri.windows.conf.json` | Windows 打包配置：安装模式、界面语言、WebView2、安装器图标、钩子 |
| `tauri/src-tauri/hooks/windows/listenar.nsh` | 安装器钩子：查系统版本、查并补装 VC++ 运行库 |
| `scripts/build-server.ps1` | 在 Windows 上打 Python sidecar |
| `scripts/build-windows-installer.ps1` | 在 Windows 上打整个安装包 |
| `backend/build_binary.py` | PyInstaller 参数；排除测试工具链和 CUDA 依赖 |
| `.github/workflows/release.yml` | CI：Windows 这一格产安装包 |
