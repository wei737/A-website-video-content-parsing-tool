import asyncio
import io
import json
import os
import re
import subprocess
import time
import wave
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import quote, urlsplit

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openai import AsyncOpenAI
from PIL import Image

from . import bilibili, config, desktop, providers, storage
from .audio_asr import check_local_asr, recognize
from .downloader import DownloadManager
from .models import CreateDownloadRequest, DownloadJobItem
from .models import AppConfig, AutostartRequest, ConfigTestRequest, CreateTaskRequest, VideoPreviewRequest
from .pipeline import TaskManager, TERMINAL, failure
from .vision import image_part

manager = TaskManager()
download_manager = DownloadManager()
FRONTEND = Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def lifespan(app):
    storage.init_db()
    try:
        yield
    finally:
        jobs = list(manager.active_tasks.values())
        for job in jobs:
            job.cancel()
        await asyncio.gather(download_manager.shutdown(), *jobs, return_exceptions=True)


app = FastAPI(lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origin_regex=r"https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?",
                   allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Content-Type"])


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # FastAPI's default error includes the raw rejected input, possibly a secret.
    return JSONResponse(status_code=422, content={"detail": [
        {k: error[k] for k in ("loc", "msg", "type")} for error in exc.errors()]})


@app.get("/api/health")
def health():
    return {"status": "ok", "ok": True, "tray_mode": desktop.is_tray_mode()}


@app.get("/api/system/status")
def system_status():
    cfg = config.load_config()
    return {
        "autostart": desktop.get_autostart_enabled(),
        "tray_mode": desktop.is_tray_mode(),
        "desktop_notify": cfg.system.desktop_notify,
        "browser_notify": cfg.system.browser_notify,
    }


@app.put("/api/system/autostart")
def update_autostart(req: AutostartRequest):
    try:
        enabled = desktop.set_autostart_enabled(req.enabled)
        return {"ok": True, "autostart": enabled}
    except Exception as exc:
        raise HTTPException(500, f"设置开机自启动失败：{exc}") from exc


@app.post("/api/system/notify-test")
def test_notification():
    sent = desktop.send_desktop_notification(
        "BiliNote · 通知测试",
        "解析文档完成后，系统会像这样在桌面右下角自动提醒你查看。",
    )
    return {"ok": sent, "message": "已发送桌面通知" if sent else "当前平台不支持系统通知"}


@app.get("/api/config")
def read_config():
    return config.get_masked_config_response()


@app.get("/api/config/secrets")
def read_config_secrets():
    cfg = config.load_config()
    return {
        "llm_api_key": cfg.llm.api_key,
        "vision_api_key": cfg.vision.api_key,
        "asr_api_key": cfg.asr.api_key,
        "bilibili_sessdata": cfg.bilibili.sessdata,
    }


@app.put("/api/config")
def write_config(cfg: AppConfig):
    config.save_config(cfg)
    return read_config()


@app.post("/api/config/test")
async def test_config(req: ConfigTestRequest):
    cfg = config.load_config()
    section = getattr(cfg, req.target)
    if req.target != "llm" and req.use_main_api is not None:
        section.use_main_api = req.use_main_api
    start = time.monotonic()
    if req.target == "asr" and (req.mode or cfg.asr.mode) == "local":
        try:
            info = await bilibili.worker(check_local_asr, req.model or cfg.asr.model)
            return dict(ok=True, message=info, latency_ms=int((time.monotonic() - start) * 1000))
        except Exception as exc:
            return dict(ok=False, message=f"本地识别测试失败：{exc}")
    base, key, model = config.credentials(section, cfg.llm)
    override = req.base_url.rstrip("/") if req.base_url else base
    if req.api_key is not None and req.api_key not in ("__KEEP__", config.mask(key)):
        key = req.api_key
    elif override != base:
        key = ""
    try:
        base, key, model = config.checked(override, key, req.model or model)
        if req.target == "asr":
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wav:
                wav.setparams((1, 2, 16000, 0, "NONE", ""))
                wav.writeframes(bytes(32000))
            async with httpx.AsyncClient(timeout=30) as client:
                await recognize(client, base, key, model, cfg.asr.language, "test.wav", buf.getvalue())
        else:
            content = "请回复 OK"
            if req.target == "vision":
                buf = io.BytesIO()
                Image.new("RGB", (64, 64), "red").save(buf, "JPEG")
                content = [{"type": "text", "text": "图片是什么颜色？"}, image_part(buf.getvalue())]
            async with AsyncOpenAI(api_key=key, base_url=base, timeout=30, max_retries=0) as client:
                await client.chat.completions.create(model=model, messages=[{"role": "user", "content": content}])
        return dict(ok=True, message="连接成功", latency_ms=int((time.monotonic()-start)*1000))
    except Exception as exc:
        return dict(ok=False, message=f"测试失败（{failure(exc)}），请检查地址、密钥和模型能力")


async def resolve(operation):
    try:
        return await operation
    except ValueError as exc:
        message = str(exc) if str(exc) in (providers.INVALID_URL, bilibili.INVALID, "分 P 不存在", "无法获取视频 BV 号") else providers.INVALID_URL
        raise HTTPException(400, message) from exc
    except Exception as exc:
        raise HTTPException(502, f"视频获取失败（{failure(exc)}），请检查链接和登录状态") from exc


@app.post("/api/video/preview")
async def preview(req: VideoPreviewRequest):
    return await resolve(providers.fetch_video_meta(req.url, None, config.load_config()))


@app.post("/api/downloads")
async def create_download(req: CreateDownloadRequest) -> DownloadJobItem:
    return await resolve(download_manager.start_download(req))


@app.get("/api/downloads")
async def downloads() -> list[DownloadJobItem]:
    return download_manager.list_jobs()


@app.get("/api/downloads/{job_id}")
async def download_detail(job_id: str) -> DownloadJobItem:
    try:
        return download_manager.get_job(job_id)
    except KeyError:
        raise HTTPException(404, "下载任务不存在") from None


@app.post("/api/downloads/{job_id}/cancel")
async def cancel_download(job_id: str) -> DownloadJobItem:
    try:
        return await download_manager.cancel_job(job_id)
    except KeyError:
        raise HTTPException(404, "下载任务不存在") from None


def _download_file(job_id):
    try:
        return download_manager.get_safe_file(job_id)
    except (KeyError, OSError):
        raise HTTPException(404, "下载文件不存在") from None


@app.get("/api/downloads/{job_id}/file")
async def download_file(job_id: str):
    job, path = _download_file(job_id)
    media = {".mp4": "video/mp4", ".mp3": "audio/mpeg", ".m4a": "audio/mp4"}
    disposition = (f'attachment; filename="{job.id}{path.suffix}"; '
                   f"filename*=UTF-8''{quote(job.filename, safe='')}")
    return FileResponse(path, media_type=media[path.suffix], headers={"Content-Disposition": disposition})


@app.post("/api/downloads/{job_id}/reveal")
async def reveal_download(job_id: str):
    _, path = _download_file(job_id)
    if os.name != "nt":
        raise HTTPException(501, "仅支持 Windows 资源管理器")
    try:
        subprocess.Popen(["explorer", f"/select,{path}"])
    except OSError:
        raise HTTPException(500, "无法打开资源管理器") from None
    return {"ok": True}


@app.delete("/api/downloads/{job_id}")
async def delete_download(job_id: str):
    try:
        await download_manager.delete_job(job_id)
    except KeyError:
        raise HTTPException(404, "下载任务不存在") from None
    except OSError:
        raise HTTPException(409, "无法删除文件，请检查文件是否被占用") from None
    return {"ok": True}


@app.post("/api/tasks")
async def create(req: CreateTaskRequest):
    tid, cached = await resolve(manager.start_task(req))
    return {"task_id": tid, "cached": cached}


@app.get("/api/tasks")
def history():
    return storage.list_tasks()


@app.get("/api/tasks/{task_id}")
def detail(task_id: str):
    task = storage.get_task(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    return task


@app.get("/api/tasks/{task_id}/events")
async def events(task_id: str):
    detail(task_id)

    async def stream():
        queue = asyncio.Queue()
        listeners = manager.subscribers.setdefault(task_id, [])
        listeners.append(queue)
        try:
            task = storage.get_task(task_id)
            if not task:
                return
            event = dict(type="snapshot", **task.model_dump(exclude={"transcript", "summary_md", "keyframes"}))
            while True:
                yield "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"
                if event.get("status") in TERMINAL:
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                except TimeoutError:
                    event = {"type": "ping"}
        finally:
            listeners.remove(queue)
            if not listeners:
                manager.subscribers.pop(task_id, None)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/tasks/{task_id}/cancel")
async def cancel(task_id: str):
    detail(task_id)
    status = await manager.cancel_task(task_id)
    return {"ok": True, "status": status}


@app.delete("/api/tasks/{task_id}")
async def delete(task_id: str):
    if task_id in manager.active_tasks:
        await manager.cancel_task(task_id)
    if not storage.delete_task(task_id):
        raise HTTPException(404, "任务不存在")
    return {"ok": True}


def safe_frame(task_id, filename):
    if (not re.fullmatch("[a-f0-9]{12}", task_id) or Path(filename).name != filename
            or not re.fullmatch(r"frame_[0-9a-zA-Z_]+\.jpg", filename)):
        raise HTTPException(404, "图片不存在")
    path = storage.get_frames_dir(task_id) / filename
    if not path.is_file() or path.resolve() != path.absolute():
        raise HTTPException(404, "图片不存在")
    return path


@app.get("/api/tasks/{task_id}/frames/{filename}")
def frame(task_id: str, filename: str):
    return FileResponse(safe_frame(task_id, filename), media_type="image/jpeg")


@app.get("/api/tasks/{task_id}/export")
def export(task_id: str, format: Literal["md", "zip"] = "md"):
    task = detail(task_id)
    if task.status != "completed":
        raise HTTPException(409, "任务尚未完成")
    prefix = re.sub(r"[^0-9A-Za-z_-]+", "_", task.bvid)
    headers = {"Content-Disposition": f'attachment; filename="{prefix}_p{task.page}.{format}"'}
    if format == "md":
        return Response(task.summary_md, media_type="text/markdown", headers=headers)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("summary.md", task.summary_md.replace(f"/api/tasks/{task_id}/frames/", "./frames/"))
        for path in storage.get_frames_dir(task_id).glob("frame_*.jpg"):
            archive.write(safe_frame(task_id, path.name), "frames/" + path.name)
    return Response(buf.getvalue(), media_type="application/zip", headers=headers)


@app.get("/api/proxy/image")
async def proxy(url: str):
    try:
        parts = urlsplit(url)
        if (parts.scheme not in ("http", "https") or parts.username is not None
                or parts.port not in (None, 80, 443)
                or not providers.is_allowed_cover_host(parts.hostname or "")
                or not parts.netloc.isascii() or "\\" in url or any(ord(c) <= 32 for c in url)):
            raise ValueError
        async with httpx.AsyncClient(headers=bilibili.HEADERS, timeout=15, follow_redirects=False) as client:
            async with client.stream("GET", url) as upstream:
                upstream.raise_for_status()
                mime = upstream.headers.get("content-type", "").split(";")[0].lower()
                if mime not in {"image/jpeg", "image/png", "image/gif", "image/webp", "image/avif"}:
                    raise HTTPException(502, "无效图片格式")
                data = bytearray()
                async for chunk in upstream.aiter_bytes():
                    if len(data) + len(chunk) > 12*1024*1024:
                        raise HTTPException(413, "图片过大")
                    data.extend(chunk)
                return Response(bytes(data), media_type=mime, headers={
                    "Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"})
    except (ValueError, httpx.InvalidURL) as exc:
        raise HTTPException(400, "不支持的封面图片链接") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(502, "图片获取失败") from exc


if FRONTEND.is_dir():
    app.mount("/static", StaticFiles(directory=FRONTEND), name="static")


@app.get("/")
def index():
    path = FRONTEND / "index.html"
    return FileResponse(path) if path.is_file() else health()
