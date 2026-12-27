<div align="center">

# 🎬 BiliNote · B站视频多模态智能总结工具

**把 30~40 分钟的 B 站长视频，快速压缩成一份带时间空降与关键帧配图的结构化知识文档。**

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?style=flat-square&logo=fastapi&logoColor=white)
![Whisper](https://img.shields.io/badge/ASR-faster--whisper%20%2F%20API-FB7299?style=flat-square)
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

## 🚀 核心功能

### 1. 分层视频内容解析（字幕优先，音频兜底）
- **支持多种 B 站链接格式**：完整链接（`bilibili.com/video/BV...` / `av...`）、手机短链（`b23.tv/...`）、分享文案直接粘贴、裸 BV 号以及 **多 P 视频分集选择**。
- **优先直取官方/AI 字幕**：通过 B 站 WBI 接口与 `yt-dlp` 优先拉取 CC 字幕及 AI 字幕（支持选填 `SESSDATA` 提高获取率）。
- **内置音频识别（ASR）**：无字幕或勾选「强制音频转写」时，自动直连下载纯音轨（DASH 流 + `yt-dlp` 双兜底），支持：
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
- **多格式导出**：一键复制 Markdown、下载 `.md` 文件、导出包含本地关键帧图片的 `.zip` 图文归档包（自动重写图片相对路径，直接适配 Obsidian / Typora）。
- **静默托盘与通知提醒（Windows）**：
  - 支持 **无终端黑框窗口** 后台运行，驻留桌面右下角系统托盘；
  - 解析完成或异常时自动弹出 **Windows 原生桌面通知** + 浏览器后台通知；
  - 支持在设置或托盘菜单中自由勾选 **Windows 开机自启动**（默认关闭）。

---

## 🧩 工作原理

```mermaid
flowchart LR
    A["粘贴 B 站链接<br/>(BV / av / b23.tv / 多P)"] --> B["解析元信息与封面"]
    B --> C{"是否存在字幕?"}
    C -- "有字幕" --> D["直取 CC / AI 字幕"]
    C -- "无字幕 / 强制转写" --> E["下载音轨 → FFmpeg 解码<br/>faster-whisper / ASR API"]
    D --> F["可选：低清流抽帧<br/>场景检测 + dHash 去重 → 视觉模型识图"]
    E --> F
    F --> G["大模型融合总结<br/>纠错 · 去广告 · 拆章节 · 嵌配图"]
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

### 第二步：（可选）配置 B 站 `SESSDATA` 以获取官方 AI 字幕

如果不填 `SESSDATA`，工具依然能通过音频识别正常工作；填入后可优先秒级拉取 B 站官方 AI 字幕，省去语音转写时间：
1. 在浏览器登录 [bilibili.com](https://www.bilibili.com/)；
2. 按 `F12` 打开开发者工具 → 切换到 **Application（应用）** → **Cookies** → `https://www.bilibili.com`；
3. 复制 `SESSDATA` 对应的值，粘贴到「接口设置 → 4. B 站登录凭据」中保存即可（仅保存在本地 `data/config.json`）。

### 第三步：提交视频并阅读/导出文档

1. 在首页粘贴任意 B 站视频链接，工具会自动预览封面、标题、UP 主与多 P 列表；
2. 选择总结深度（**精简速览 / 标准笔记 / 深度精读**），按需勾选「音频识别」「图像识别辅助」及关键帧数量上限；
3. 点击 **「开始总结」**，你可以最小化浏览器继续忙别的事，解析完成后桌面右下角会自动弹出提醒；
4. 在结果页可以：
   - 点击正文或右侧目录中的 **`[MM:SS]`** 直接空降 B 站对应秒数；
   - 切换 **「关键帧画廊」** 放大查看视频中的 PPT 与图表；
   - 切换 **「原始逐字稿」** 按关键词检索口播原文；
   - 点击 **「复制 Markdown」「下载 .md」** 或 **「导出图文包 .zip」** 保存到你的知识库。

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
│   ├── bilibili.py       # B 站链接解析、WBI 字幕拉取、DASH 流与 yt-dlp 下载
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
