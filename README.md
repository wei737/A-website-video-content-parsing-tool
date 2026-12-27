<div align="center">

# 🎬 BiliNote · 全平台视频多模态智能总结工具

**深度适配 B 站，同时支持 YouTube、抖音、小红书、TikTok、Vimeo 等主流视频站 —— 把 30~40 分钟长视频，快速压缩成一份带时间空降与关键帧配图的结构化知识文档。**

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?style=flat-square&logo=fastapi&logoColor=white)
![Whisper](https://img.shields.io/badge/ASR-faster--whisper%20%2F%20API-FB7299?style=flat-square)
![Platforms](https://img.shields.io/badge/Sites-Bilibili%20%2B%20YouTube%20%2B%201000%2B-FF4B4B?style=flat-square)
![Platform](https://img.shields.io/badge/Platform-Windows%20Tray%20%7C%20Web-00AEEC?style=flat-square)

</div>

---

## ✨ 为什么做这个工具？

逛 B 站经常刷到三四十分钟的硬核科普、技术教程或深度访谈：
- **没耐心完整看完**，想先用 1 分钟摸清核心结论与知识脉络；
- **纯字幕总结经常漏重点**，很多视频的关键公式、PPT 表格、代码演示只在画面里出现；
- **很多视频没有字幕**，需要自动听写音轨；
- 希望**数据留在本地、模型自由切换、界面简洁好看**，看完还能一键导出到 Obsidian / Notion。

**BiliNote** 是一个运行在你自己电脑上的本地 Web 小工具，融合了 **字幕抓取 + 本地/云端语音识别（ASR） + 关键帧视觉识图 + 大模型综合提炼**，开箱即用。

---

## 🌐 支持的视频网站

BiliNote 采用 **「B 站深度适配 + 基于 `yt-dlp` 的通用视频站解析」** 双引擎架构，所有平台共享字幕/语音转写、关键帧识图、外语自动翻译总结与文档导出能力：

| 平台 | 适配级别 | 支持链接示例 | 字幕 / 时间空降 | 额外说明 |
| :--- | :--- | :--- | :--- | :--- |
| **B 站（Bilibili）** | **深度适配** | `bilibili.com/video/BV...`、`av...`、`b23.tv/...`、裸 `BV` 号 | WBI AI/CC 字幕直取、DASH 直连、多 P 分集、`?p=N&t=秒` 空降 | 可选填 `SESSDATA` 提升 AI 字幕获取率；支持直连不走代理 |
| **YouTube** | **主流适配** | `youtube.com/watch?v=...`、`youtu.be/...`、`shorts/...` | 手动字幕 + 自动生成字幕（JSON3/VTT/SRT 去重）、`&t=秒s` 空降 | 英文等外语视频自动翻译整理为中文笔记；按需配置代理 |
| **抖音（Douyin）** | 通用解析 | `douyin.com/video/...`、`iesdouyin.com/...` | 音频识别 + 关键帧识图 | 部分视频需在设置中提供浏览器导出的 `cookies.txt` |
| **TikTok** | 通用解析 | `tiktok.com/@.../video/...` | 字幕 / 音频识别 + 关键帧识图 | 按需配置代理与 `cookies.txt` |
| **小红书** | 通用解析 | `xiaohongshu.com/...`、`xhslink.com/...` | 音频识别 + 关键帧识图 | 按需配置 `cookies.txt` |
| **西瓜视频** | 通用解析 | `ixigua.com/...`、`xigua.com/...` | 字幕 / 音频识别 + 关键帧识图 | — |
| **微博 / 知乎** | 通用解析 | `weibo.com/...`、`zhihu.com/...` | 音频识别 + 关键帧识图 | 部分内容按需提供 `cookies.txt` |
| **Vimeo** | 主流适配 | `vimeo.com/...` | 字幕 / 音频识别、`#t=秒s` 空降 | 按需配置代理 |
| **Twitch** | 主流适配 | `twitch.tv/videos/...` | 音频识别 + 关键帧、`?t=HhMmSs` 空降 | 按需配置代理 |
| **X (Twitter)** | 通用解析 | `x.com/...`、`twitter.com/...` | 音频识别 + 关键帧识图 | 按需配置代理 |
| **TED / Coursera** | 通用解析 | `ted.com/talks/...`、`coursera.org/...` | 多语种字幕优先 + 中文总结 | 非常适合长英文公开课精读 |
| **爱奇艺 / 优酷 / 腾讯视频** | 通用解析 | `iqiyi.com/...`、`youku.com/...`、`v.qq.com/...` | 公开免费片段 / 音频识别 | 受 DRM 加密的会员剧集无法解析 |
| **其他 1000+ 站点** | 通用解析 | 任意 `yt-dlp` 支持的公开视频网页链接 | 自动识别提取器与字幕/音视频流 | 自动拦截内网/私网地址，防范 SSRF |

---

## 🚀 核心功能

### 1. 分层视频内容解析（字幕优先，音频兜底）
- **B 站深度适配**：完整支持 `bilibili.com/video/BV...`、`av...`、`b23.tv` 短链、分享文案粘贴、裸 BV 号及 **多 P 视频分集选择**；内置 WBI AI/CC 字幕直取与 DASH 音视频流直连下载。
- **主流平台通用解析**：基于 `yt-dlp` 自动路由解析 YouTube、抖音、TikTok、小红书、西瓜视频、微博、Vimeo、Twitch、X、TED 等上千个公开视频网站；支持手动字幕与自动生成字幕（JSON3/VTT/SRT，内置 YouTube 滚动字幕去重），外语视频自动整理为中文笔记并保留关键专业术语。
- **内置音频识别（ASR）**：无字幕或勾选「强制音频转写」时，自动提取纯音轨（对混流站点自动剥离音轨），支持：
  - **本地离线 `faster-whisper`**（免费离线、支持 Silero VAD 静音过滤、支持 **NVIDIA GPU CUDA 12 加速** 与 CPU `int8` 自动回退）；
  - **云端 ASR API**（兼容 OpenAI `/audio/transcriptions` 接口，内置硅基流动 `SenseVoiceSmall`、Groq Whisper、OpenAI Whisper 预设）。

### 2. 图像关键帧辅助分析（看得懂 PPT、图表与代码）
- 自动下载轻量低清视频流（≤480p），通过内置 FFmpeg 做 **场景切换检测** + `Pillow` **感知哈希（dHash）去重**，剔除重复/黑屏帧。
- 调用视觉大模型结合附近时间点的口播内容，提取画面中的 **PPT 要点、图表数据、公式与代码**，并直接嵌入到最终总结文档与「关键帧画廊」中。
- 若配置的模型不支持图片输入，系统会自动平滑降级并保留截图，不会中断总结任务。

### 3. 自由接入主流大模型 API
- 全面兼容 **OpenAI 格式 API**，支持「主总结模型 / 视觉识图模型 / 语音识别接口」独立配置或一键复用主 API。
- 内置常用一键预设：**DeepSeek、通义千问（DashScope）、硅基流动（SiliconFlow）、智谱 GLM、OpenAI、Gemini OpenAI 兼容接口、Ollama 本地模型**。
- 支持一键测试各接口连通性；已保存的 API Key 默认密文显示，点击可查看明文，仅在内容实际变更时才覆盖保存。

### 4. 简洁美观的本地 Web 界面与原生桌面体验
- **现代阅读工作区**：浅色 / 深色双主题切换、TL;DR 核心速览、关键词标签、右侧黏性 **章节空降导航**（点击时间戳直达 B 站 `?t=秒` 对应位置）、关键帧画廊大图灯箱、可搜索原始逐字稿。
- **实时可控**：SSE 实时推送各阶段进度与日志，支持任务 **秒级取消** 与本地 SQLite 历史缓存。
- **多格式导出与媒体下载**：
  - 一键复制 Markdown、下载 `.md` 文件、导出包含本地关键帧图片的 `.zip` 图文归档包（自动重写图片相对路径，直接适配 Obsidian / Typora）；
  - **内置视频与纯音频下载**：支持全平台 **下载视频（MP4，可选最高画质 / 1080P / 720P / 480P）** 与 **仅下载音频（MP3 / M4A）**，在首页预览卡片、总结结果页与右上角「下载中心」均可一键发起、实时查看进度、取消下载、浏览器另存或直接在资源管理器中定位文件。
- **静默托盘与通知提醒（Windows）**：
  - 支持 **无终端黑框窗口** 后台运行，驻留桌面右下角系统托盘；
  - 解析完成或异常时自动弹出 **Windows 原生桌面通知** + 浏览器后台通知；
  - 支持在设置或托盘菜单中自由勾选 **Windows 开机自启动**（默认关闭）。

---

## 🧩 工作原理

```mermaid
flowchart LR
    A["粘贴视频链接<br/>(B站 / YouTube / 抖音 / 1000+站)"] --> B["路由分发 & 解析元信息<br/>(B站深度引擎 / yt-dlp通用引擎)"]
    B --> C{"是否存在字幕?"}
    C -- "有字幕" --> D["直取官方 / 自动字幕<br/>(WBI / JSON3 / VTT / SRT)"]
    C -- "无字幕 / 强制转写" --> E["下载音轨 → FFmpeg 解码<br/>faster-whisper(GPU/CPU) / ASR API"]
    D --> F["可选：低清流抽帧<br/>场景检测 + dHash 去重 → 视觉模型识图"]
    E --> F
    F --> G["大模型融合总结<br/>纠错 · 翻译 · 去广告 · 拆章节 · 嵌配图"]
    G --> H["Web 阅读 / 桌面弹窗提醒<br/>导出 .md 或图文 .zip"]
```

---

## 📦 安装与快速开始

> **环境要求**：Python 3.10 及以上（已在 Python 3.14 Windows 实测通过）。项目通过 `imageio-ffmpeg` 自动在虚拟环境内自带静态 FFmpeg，**无需手动安装 FFmpeg，也无需修改系统环境变量**。

### 1. 克隆项目并创建虚拟环境

```powershell
git clone https://github.com/<你的用户名>/<你的仓库名>.git
cd <你的仓库名>

# 创建并初始化独立虚拟环境
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\pip.exe install -r requirements.txt
```

### 2. （可选）开启 NVIDIA 显卡 CUDA 加速本地语音识别

如果你电脑配有 **NVIDIA 独立显卡**，推荐直接在虚拟环境内补装 CUDA 12 运行时库（纯虚拟环境隔离，无需改 Windows 系统 PATH）：

```powershell
.\.venv\Scripts\pip.exe install nvidia-cublas-cu12 nvidia-cudnn-cu12
```

- 启动时程序会自动预加载虚拟环境中的 cuBLAS/cuDNN 并启用 `cuda/float16` 加速（实测 RTX 5070 转写 13 分钟 B 站视频仅约 **11 秒**，约 68x 实时速度）。
- 无独显或未安装上述包时，会自动平滑回退到 `cpu/int8`，同样开箱可用。

### 3. 启动工具

| 启动方式 | 操作方法 | 适用场景 |
| :--- | :--- | :--- |
| **静默托盘模式（推荐）** | 双击 `BiliNote.vbs` 或 `start.bat` | 日常使用：无黑框终端窗口，驻留右下角托盘，自动打开浏览器 `http://127.0.0.1:8000` |
| **调试终端模式** | 双击 `start_console.bat` 或执行 `.\.venv\Scripts\python.exe run.py` | 开发调试或查看控制台实时输出 |

> 提示：可将 `BiliNote.vbs` 右键「发送到 → 桌面快捷方式」，像普通桌面软件一样双击即用；若服务已在后台运行，再次双击会直接打开网页而不会重复启动。

---

## 📖 使用教程

### 第一步：配置模型与接口

首次打开 `http://127.0.0.1:8000` 后，点击右上角 **「接口设置」**：

1. **主大模型 API（必填）**：从预设模板选择服务商（如 DeepSeek、通义千问、硅基流动、OpenAI、Gemini、智谱等），填入 API Key 与模型名，点击「测试连通性」。
2. **图像识别模型（按需开启）**：如需解析 PPT/图表/公式，请配置支持图片输入的视觉模型（如 `qwen-vl-max`、`Qwen/Qwen2.5-VL-72B-Instruct`、`gpt-4o-mini`、`gemini-2.5-flash`）。
3. **音频语音识别（ASR）**：
   - **本地 `faster-whisper`（推荐，离线免费）**：引擎模式选「本地 faster-whisper」，模型默认 `small`（有大显存独显可选 `medium` 或 `large-v3-turbo`）；首次使用时会自动下载模型权重到 `data/models/`。
   - **云端 ASR API**：无需本地算力，可选硅基流动 `FunAudioLLM/SenseVoiceSmall`、Groq Whisper 或 OpenAI Whisper。
4. **桌面通知与开机自启动**：在设置最下方「5. 桌面通知与后台运行」中，可一键测试桌面弹窗、自由勾选「Windows 开机自启动」。

#### 💡 推荐配置方案参考

| 方案 | 主总结模型 | 视觉模型 | 语音识别（ASR） | 特点 |
| :--- | :--- | :--- | :--- | :--- |
| **高性价比日常组合** | DeepSeek (`deepseek-chat`) | 硅基流动 / 通义 `Qwen-VL` | 本地 `faster-whisper (small)` | 语音完全免费离线，文本与识图成本极低 |
| **一站式省心组合** | OpenAI / Gemini / 通义 | 复用主 API 多模态模型 | 硅基流动 `SenseVoiceSmall` 或 Groq | 零本地模型下载，轻薄本流畅运行 |
| **全本地隐私组合** | Ollama 本地模型 | Ollama `llava` / `qwen2.5vl` | 本地 `faster-whisper` | 全链路离线本地运行 |

### 第二步：（可选）平台凭据、网络代理与 Cookies 配置

在「接口设置 → 4. 平台凭据与网络代理」中按需配置：

- **B 站 `SESSDATA`（可选）**：不填也可通过音频识别正常工作；填入后可优先秒级拉取 B 站官方 AI 字幕：
  1. 在浏览器登录 [bilibili.com](https://www.bilibili.com/)；
  2. 按 `F12` 打开开发者工具 → **Application（应用）** → **Cookies** → `https://www.bilibili.com`；
  3. 复制 `SESSDATA` 的值粘贴保存即可。
- **网络代理（访问 YouTube / TikTok / Vimeo / X 时可选）**：填入本地代理地址（如 `http://127.0.0.1:7890` 或 `socks5://127.0.0.1:7890`），默认勾选 **「B 站直连不走代理」**，兼顾 B 站满速与外网访问。
- **通用 `cookies.txt`（可选）**：如需解析要求登录的抖音、小红书或受限 YouTube 视频，可用浏览器扩展导出 Netscape 格式的 `cookies.txt`，并在设置中填写该文件本地路径。

### 第三步：提交视频并阅读/导出文档

1. 在首页粘贴任意 B 站视频链接，工具会自动预览封面、标题、UP 主与多 P 列表；
2. 选择总结深度（**精简速览 / 标准笔记 / 深度精读**），按需勾选「音频识别」「图像识别辅助」及关键帧数量上限；
3. 点击 **「开始总结」**，你可以最小化浏览器继续忙别的事，解析完成后桌面右下角会自动弹出提醒；
4. 在结果页可以：
   - 点击正文或右侧目录中的 **`[MM:SS]`** 直接空降原视频对应秒数；
   - 切换 **「关键帧画廊」** 放大查看视频中的 PPT 与图表；
   - 切换 **「原始逐字稿」** 按关键词检索口播原文；
   - 点击 **「复制 Markdown」「下载 .md」** 或 **「导出图文包 .zip」** 保存到你的知识库；
   - 点击 **「⬇ 下载视频」** 或 **「🎵 仅下音频」** 将当前视频保存为 MP4 或纯音频 MP3/M4A（也可在首页粘贴链接出现预览卡片后直接下载，无需先跑大模型总结）。
5. 右上角 **「⬇ 下载中心」** 会实时显示所有视频/音频下载进度，完成后支持「浏览器保存」「打开本地目录（`data/downloads/`）」与一键清理，并会同步触发桌面通知。

---

## 🗂️ 项目结构

```text
├── BiliNote.vbs          # Windows 零黑框静默启动脚本（推荐日常使用）
├── start.bat             # Windows 静默后台启动批处理
├── start_console.bat     # 前台控制台调试启动批处理
├── tray_app.py           # Windows 系统托盘守护进程与单实例管理
├── run.py                # Uvicorn 服务直接启动入口
├── requirements.txt      # Python 依赖清单
├── backend/
│   ├── main.py           # FastAPI 路由、SSE 推送、导出与封面代理
│   ├── pipeline.py       # 异步任务编排、进度广播与协作式取消
│   ├── providers.py      # 多平台路由分发、yt-dlp 通用解析、VTT/JSON3 字幕与 SSRF 防护
│   ├── downloader.py     # 多平台视频 (MP4) / 纯音频 (MP3/M4A) 异步下载与 FFmpeg 封装
│   ├── bilibili.py       # B 站深度解析、WBI 字幕拉取、DASH 流直连与多 P 处理
│   ├── audio_asr.py      # FFmpeg 音频解码、本地 faster-whisper(GPU/CPU) 与云端 ASR
│   ├── vision.py         # FFmpeg 场景抽帧、Pillow dHash 去重与视觉模型分析
│   ├── summarizer.py     # 多模态信息融合与结构化 Markdown 生成
│   ├── config.py         # 本地配置读写、预设模板与密钥脱敏
│   ├── storage.py        # SQLite 历史记录持久化与缓存
│   ├── desktop.py        # Windows 原生桌面通知与可选开机自启动
│   └── models.py         # Pydantic v2 数据模型定义
├── frontend/
│   ├── index.html        # 单页应用结构（无外部 CDN 依赖）
│   ├── styles.css        # 浅色/深色双主题与响应式样式
│   └── app.js            # 交互逻辑、SSE 订阅与安全 Markdown 渲染器
├── tests/
│   └── test_backend.py   # 后端单元与集成测试
└── data/                 # 运行时本地数据（已加入 .gitignore，不会提交到仓库）
    ├── config.json       # 本地 API 密钥与偏好配置
    ├── history.db        # SQLite 任务与总结历史库
    ├── models/           # 本地 faster-whisper 模型权重
    ├── tasks/            # 关键帧截图缓存
    ├── downloads/        # 下载的视频 (MP4) 与音频 (MP3/M4A) 文件
    └── server.log        # 后台托盘模式运行日志
```

---

## 🧪 运行测试

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

---

## ❓ 常见问题（FAQ）

<details>
<summary><strong>1. 首次使用本地 faster-whisper 下载模型慢或连不上 HuggingFace 怎么办？</strong></summary>

可在当前终端临时指定镜像源后预下载模型（不会改动系统环境变量）：
```powershell
$env:HF_ENDPOINT = "https://hf-mirror.com"
.\.venv\Scripts\python.exe -c "from huggingface_hub import snapshot_download; snapshot_download('Systran/faster-whisper-small', local_dir='data/models/faster-whisper-small')"
```
下载完成后即可完全离线运行。
</details>

<details>
<summary><strong>2. 如何完全退出后台运行的 BiliNote？</strong></summary>

右键 Windows 桌面右下角系统托盘中的 **BiliNote 粉色图标**（可能在 `^` 折叠托盘内），点击 **「退出 BiliNote」** 即可安全停止本地服务。
</details>

<details>
<summary><strong>3. 我的 API Key 和 B 站 SESSDATA 安全吗？</strong></summary>

所有配置与密钥仅保存在你电脑本地的 `data/config.json` 中，且 `data/` 目录已在 `.gitignore` 中排除，不会上传至任何第三方服务器。服务仅监听本机 `127.0.0.1:8000`。
</details>

<details>
<summary><strong>4. 为什么有些视频没开图像识别或视觉分析被跳过了？</strong></summary>

请检查「接口设置 → 2. 图像识别模型」中配置的模型是否支持图片输入（例如 `deepseek-chat` 是纯文本模型，需单独指定视觉模型如 `qwen-vl-max` 或 `gpt-4o-mini`）。若模型不支持识图，工具会自动降级为纯文本总结并保留已提取的关键帧截图。
</details>

---

## 📄 声明

本项目仅用于个人学习、知识整理与效率提升，请遵守 B 站相关使用条款并尊重视频创作者的原创版权，切勿用于批量抓取或商业用途。
