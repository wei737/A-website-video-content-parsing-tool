import asyncio
import threading
from pathlib import Path
from tempfile import TemporaryDirectory

from . import bilibili, config, desktop, storage
from .audio_asr import transcribe_audio
from .models import CreateTaskRequest
from .summarizer import generate_summary
from .vision import analyze_keyframes, extract_keyframes

TERMINAL = {"completed", "failed", "cancelled"}


def failure(exc):
    code = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
    return type(exc).__name__ + (f" HTTP {code}" if code else "")


class TaskManager:
    def __init__(self):
        self.active_tasks: dict[str, asyncio.Task] = {}
        self.cancel_events: dict[str, threading.Event] = {}
        self.subscribers: dict[str, list[asyncio.Queue]] = {}

    async def start_task(self, req: CreateTaskRequest) -> tuple[str, bool]:
        cfg = config.load_config()
        meta = await bilibili.fetch_video_meta(req.url, req.page, cfg.bilibili.sessdata)
        if not req.force_refresh and not req.force_asr:
            cached = storage.find_cached_task(meta.bvid, meta.page, req.detail_level, req.enable_vision)
            if (cached and cached.options.enable_audio == req.enable_audio
                    and cached.options.max_frames == req.max_frames
                    and not cached.options.force_asr):
                return cached.id, True
        task = storage.create_task(meta, req)
        cancel_event = threading.Event()
        self.cancel_events[task.id] = cancel_event
        self.log(task.id, "parsing", 0, "已解析 B 站链接，等待处理")
        job = asyncio.create_task(self.run(task, cfg, cancel_event))
        self.active_tasks[task.id] = job
        job.add_done_callback(lambda done: self.finished(task.id, done))
        return task.id, False

    async def cancel_task(self, tid: str) -> str:
        ev = self.cancel_events.get(tid)
        if ev:
            ev.set()
        job = self.active_tasks.get(tid)
        if job and not job.done():
            if not job.cancelling():
                job.cancel()
            try:
                await asyncio.wait_for(asyncio.shield(job), timeout=2.5)
            except (TimeoutError, asyncio.CancelledError, Exception):
                pass
        task = storage.get_task(tid)
        if task and task.status not in TERMINAL:
            self.log(tid, "cancelled", task.progress, "任务已取消", "warn", status="cancelled")
            return "cancelled"
        return task.status if task else "cancelled"

    def finished(self, tid, job):
        self.active_tasks.pop(tid, None)
        self.cancel_events.pop(tid, None)
        if job.cancelled():
            task = storage.get_task(tid)
            if task and task.status not in TERMINAL:
                self.log(tid, "cancelled", task.progress, "任务已取消", "warn", status="cancelled")

    def log(self, tid, stage, progress, message, level="info", **changes):
        task = storage.append_log(tid, stage, progress, message, level, **changes)
        event = dict(type="progress", status=task.status, title=task.title,
                     error=task.error, **task.logs[-1].model_dump())
        for queue in self.subscribers.get(tid, []):
            queue.put_nowait(event)

    async def run(self, task, cfg, cancel_event: threading.Event | None = None):
        tid, meta, req = task.id, task.meta, task.options
        cookie = cfg.bilibili.sessdata
        ev = cancel_event or threading.Event()

        def emit(*args, **kwargs):
            self.log(tid, *args, **kwargs)

        async def audio_status(msg):
            if not ev.is_set():
                emit("audio_asr", 30, msg)

        async def audio_progress(i, total):
            if not ev.is_set():
                label = f"本地语音识别进度 {i}%" if total == 100 else f"已转写音频 {i}/{total}"
                emit("audio_asr", 32 + int(19*i/total), label)

        async def vision_progress(i, total):
            if not ev.is_set():
                emit("vision", 60 + int(14*i/total), f"已分析画面 {i}/{total}")

        try:
            emit("parsing", 10, f"已获取视频信息：{meta.title}", status="running")
            emit("subtitle", 12, "跳过字幕，强制转写" if req.force_asr else "正在查找 B 站字幕和 AI 字幕")
            transcript = [] if req.force_asr else await bilibili.fetch_subtitles(meta, cookie)
            source = "subtitle" if transcript else "none"
            emit("subtitle", 27, f"获取到 {len(transcript)} 条字幕")
            folder = storage.get_task_dir(tid)
            folder.mkdir(parents=True, exist_ok=True)
            frames = []
            with TemporaryDirectory(dir=folder, ignore_cleanup_errors=True) as work:
                temp = Path(work)
                if not transcript and req.enable_audio and cfg.asr.enabled:
                    emit("audio_asr", 28, "下载音频并进行语音识别")
                    try:
                        audio = await bilibili.download_audio(meta, temp, cookie)
                        transcript = await transcribe_audio(
                            audio, temp, cfg.asr, cfg.llm, audio_progress,
                            cancel_event=ev, on_status=audio_status,
                        )
                        if transcript:
                            source = "asr"
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        hint = "请切换 API 模式或安装 faster-whisper" if cfg.asr.mode == "local" else "请检查 ASR 配置或登录状态"
                        emit("audio_asr", 51, f"转写失败（{failure(exc)}），{hint}", "warn")
                emit("vision", 52, "检查视觉分析设置", transcript=transcript, transcript_source=source)
                if req.enable_vision and cfg.vision.enabled:
                    try:
                        emit("vision", 54, "下载低清视频并提取关键画面")
                        dest = storage.get_frames_dir(tid)
                        video = await bilibili.download_video_for_frames(meta, temp, cookie)
                        frames = await extract_keyframes(video, dest, tid, meta,
                            req.max_frames or cfg.vision.max_frames, cfg.vision.scene_threshold)
                        emit("vision", 60, f"提取到 {len(frames)} 张关键画面")
                        frames, warnings = await analyze_keyframes(frames, dest, meta, transcript,
                                                                  cfg.vision, cfg.llm, vision_progress)
                        for warning in warnings:
                            emit("vision", 74, warning, "warn")
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        emit("vision", 74, f"画面提取失败（{failure(exc)}），继续处理", "warn")
            emit("summarizing", 75, "整理字幕、语音与画面信息", keyframes=frames, has_vision=bool(frames))
            if not transcript and not any(f.description or f.extracted_text for f in frames):
                emit("summarizing", 78, "缺少字幕和画面解读，仅依据视频简介生成有限笔记", "warn")
            emit("summarizing", 80, "正在生成结构化笔记")
            md, tldr, keywords, chapters = await generate_summary(meta, transcript, frames,
                                                                  req.detail_level, cfg.llm, tid)
            emit("summarizing", 96, "保存笔记与章节")
            emit("completed", 100, "笔记已生成，可以导出", "done", status="completed",
                 summary_md=md, tldr=tldr, keywords=keywords, chapters=chapters)
            if cfg.system.desktop_notify:
                desktop.notify_task_finished(meta.title, True, tldr)
        except asyncio.CancelledError:
            cur = storage.get_task(tid)
            if cur and cur.status not in TERMINAL:
                emit("cancelled", cur.progress, "任务已取消", "warn", status="cancelled")
            raise
        except Exception as exc:
            message = f"任务失败（{failure(exc)}），请检查模型、API Key 和网络连接"
            emit("failed", storage.get_task(tid).progress, message, "error", status="failed", error=message)
            if cfg.system.desktop_notify:
                desktop.notify_task_finished(meta.title, False, message)
