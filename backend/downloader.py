import asyncio
import re
import threading
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import httpx
import imageio_ffmpeg
import yt_dlp
from yt_dlp.downloader import DashSegmentsFD, HlsFD, HttpFD, get_suitable_downloader
from yt_dlp.networking import Request

from . import audio_asr, bilibili, config, desktop, providers
from .models import CreateDownloadRequest, DownloadJobItem


def downloads_dir() -> Path:
    return config.DATA_DIR / "downloads"


def sanitize_filename(title: str, suffix: str, ext: str) -> str:
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title)
    title = " ".join(title.split()).strip(" .")[:64].rstrip(" .") or "视频"
    suffix = re.sub(r"[^A-Za-z0-9_-]", "", suffix)[:64] or "media"
    ext = re.sub(r"[^A-Za-z0-9]", "", ext)[:8] or "mp4"
    return f"{title}_{suffix}.{ext}"


def _check_cancel(event):
    if event.is_set():
        raise asyncio.CancelledError


async def _audio(meta, temp, cfg, fmt, progress, event):
    progress(10, "正在下载音频…")
    src = await providers.download_audio(meta, temp, cfg)
    _check_cancel(event)
    progress(65, f"正在转换为 {fmt.upper()}…")
    out = temp / f"converted.{fmt}"
    args = ("-i", src, "-vn", "-c:a")
    if fmt == "mp3":
        await audio_asr.ffmpeg(*args, "libmp3lame", "-q:a", "2", out)
    else:
        if src.suffix.lower() in {".m4a", ".m4s", ".aac"}:
            try:
                await audio_asr.ffmpeg(*args, "copy", out)
                return out
            except RuntimeError:
                _check_cancel(event)
        await audio_asr.ffmpeg(*args, "aac", "-b:a", "192k", out)
    return out


async def _stream(client, track, path, start, end, progress, event):
    url = track.get("baseUrl") or track["base_url"]
    await asyncio.to_thread(providers._check_destination, url)
    async with client.stream("GET", url) as response:
        response.raise_for_status()
        total = int(response.headers.get("content-length") or 0)
        with path.open("wb") as file:
            async for chunk in response.aiter_bytes(131072):
                _check_cancel(event)
                file.write(chunk)
                if total:
                    progress(start + (end - start) * min(file.tell(), total) // total, "正在下载媒体流…")
            if not file.tell():
                raise ValueError("媒体流为空")


async def _mux(temp, paths, progress):
    progress(93, "正在封装 MP4…")
    dest = temp / "output.mp4"
    inputs = [arg for path in paths for arg in ("-i", path)]
    try:
        await audio_asr.ffmpeg(*inputs, "-c", "copy", "-movflags", "+faststart", dest)
    except RuntimeError:
        await audio_asr.ffmpeg(*inputs, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", dest)
    return dest


async def _download_bilibili_dash_video(meta, temp, cfg, quality, on_progress, cancel_event):
    options = providers._bili_options(cfg)
    targets = {"best": (112, 80), "1080p": (80,), "720p": (64,), "480p": (32,)}
    async with bilibili.client(cfg.bilibili.sessdata, **options) as session:
        images = (await bilibili.fetch(session, "web-interface/nav"))["wbi_img"]
        for qn in targets[quality]:
            _check_cancel(cancel_event)
            params = bilibili.signed_params(images, bvid=meta.bvid, cid=meta.cid, fnval=16, qn=qn)
            data = await bilibili.fetch(session, "player/wbi/playurl", **params)
            dash = data.get("dash") or {}
            if dash.get("video") and dash.get("audio"):
                break

    def bandwidth(track):
        return int(track.get("bandwidth") or 0)

    def height(track):
        return int(track.get("height") or 0)

    videos = dash["video"]
    if quality != "best":
        capped = [v for v in videos if 0 < height(v) <= int(quality[:-1])]
        videos = capped or videos
    video = max(videos, key=lambda v: (height(v), bandwidth(v)))
    audio = max(dash["audio"], key=bandwidth)
    v, a = temp / "video.m4s", temp / "sound.m4s"
    # Do not forward login cookies or follow unchecked CDN redirects.
    async with httpx.AsyncClient(headers=bilibili.HEADERS, timeout=60, **options) as client:
        await _stream(client, video, v, 5, 78, on_progress, cancel_event)
        await _stream(client, audio, a, 78, 90, on_progress, cancel_event)
    return await _mux(temp, [v, a], on_progress)


async def _download_generic_video(meta, temp, cfg, quality, on_progress, cancel_event):
    loop = asyncio.get_running_loop()
    cap = "" if quality == "best" else f"[height<={quality[:-1]}]"

    def download():
        def hook(state):
            if cancel_event.is_set():
                raise yt_dlp.utils.DownloadCancelled()
            total = state.get("total_bytes") or state.get("total_bytes_estimate")
            if total:
                fraction = min(1, (state.get("downloaded_bytes") or 0) / total)
                value = 5 + int(85 * (index + fraction) / len(tracks))
                loop.call_soon_threadsafe(on_progress, value, "正在下载视频…")

        opts = dict(quiet=True, no_warnings=True, cachedir=False, noplaylist=True,
                    playlistend=1, socket_timeout=20, retries=2, hls_prefer_native=True,
                    ffmpeg_location=imageio_ffmpeg.get_ffmpeg_exe(), merge_output_format="mp4",
                    format=f"bestvideo{cap}+bestaudio/best{cap}/bestvideo{cap}",
                    progress_hooks=[hook], skip_unavailable_fragments=False)
        if cfg.network.proxy and (meta.platform != "bilibili" or not cfg.network.proxy_bypass_bilibili):
            opts["proxy"] = cfg.network.proxy
        if cfg.network.cookies_file and Path(cfg.network.cookies_file).is_file():
            opts["cookiefile"] = cfg.network.cookies_file
        paths = []
        with yt_dlp.YoutubeDL(opts) as ydl:
            try:
                ydl._request_director = ydl.build_request_director([providers.PublicRH])
            finally:
                ydl.params.pop("cookiefile", None)
            info = ydl.extract_info(providers.validate_public_url(meta.url), download=False)
            if info.get("entries") is not None:
                info = next(entry for entry in info["entries"] if entry)
            # Keep network access with PublicRH and all muxing with audio_asr.
            tracks = info.get("requested_formats") or [info]
            for index, track in enumerate(tracks):
                _check_cancel(cancel_event)
                handler = get_suitable_downloader(track, ydl.params)
                if handler not in (HttpFD, HlsFD, DashSegmentsFD):
                    raise ValueError("不支持的下载协议")
                if handler is HlsFD:
                    # Pin the checked playlist so HlsFD cannot delegate to external FFmpeg.
                    manifest = track.get("hls_media_playlist_data")
                    if not manifest:
                        request = Request(track["url"], headers=track.get("http_headers"))
                        with ydl.urlopen(request) as response:
                            track["url"] = response.url
                            manifest = response.read().decode("utf-8", "ignore")
                    if not manifest or not HlsFD.can_download(manifest, track):
                        raise ValueError("不支持的播放列表")
                    track["hls_media_playlist_data"] = manifest
                path = temp / f"track{index}.bin"
                success, _ = ydl.dl(str(path), track)
                if not success:
                    raise RuntimeError("媒体流下载失败")
                paths.append(path)
        return paths

    paths = await bilibili.worker(download)
    _check_cancel(cancel_event)
    return await _mux(temp, paths, on_progress)


def _now():
    return datetime.now().astimezone().isoformat()


class DownloadManager:
    def __init__(self):
        self.jobs: dict[str, DownloadJobItem] = {}
        self.paths: dict[str, Path] = {}
        self.active: dict[str, asyncio.Task] = {}
        self.cancel_events: dict[str, threading.Event] = {}

    async def start_download(self, req: CreateDownloadRequest) -> DownloadJobItem:
        cfg = config.load_config()
        meta = await providers.fetch_video_meta(req.url, req.page, cfg)
        jid = uuid4().hex[:12]
        now = _now()
        job = DownloadJobItem(id=jid, url=meta.url, title=meta.title, bvid=meta.bvid,
                              platform=meta.platform, platform_name=meta.platform_name,
                              page=meta.page, mode=req.mode, quality=req.quality,
                              audio_format=req.audio_format, created_at=now, updated_at=now)
        self.jobs[jid] = job
        event = self.cancel_events[jid] = threading.Event()
        task = self.active[jid] = asyncio.create_task(self._run(job, meta, cfg, event))

        def cleanup(done):
            if done.cancelled() and job.status == "queued":
                job.status, job.message, job.updated_at = "cancelled", "下载已取消", _now()
            self.active.pop(jid, None)
            self.cancel_events.pop(jid, None)

        task.add_done_callback(cleanup)
        return job

    async def _run(self, job, meta, cfg, cancel_event):
        def progress(value, message):
            if job.status == "running" and value >= job.progress and (value, message) != (job.progress, job.message):
                job.progress, job.message, job.updated_at = value, message, _now()

        job.status = "running"
        try:
            root = downloads_dir()
            root.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=root, ignore_cleanup_errors=True) as folder:
                temp = Path(folder)
                if job.mode == "audio":
                    out = await _audio(meta, temp, cfg, job.audio_format, progress, cancel_event)
                else:
                    progress(5, "正在获取视频流…")
                    args = (meta, temp, cfg, job.quality, progress, cancel_event)
                    if meta.platform == "bilibili":
                        try:
                            out = await _download_bilibili_dash_video(*args)
                        except Exception:
                            _check_cancel(cancel_event)
                            progress(job.progress, "正在切换下载方式…")
                            out = await _download_generic_video(*args)
                    else:
                        out = await _download_generic_video(*args)
                _check_cancel(cancel_event)
                size = out.stat().st_size
                if not size or out.is_symlink() or out.resolve().parent != temp.resolve():
                    raise ValueError("下载文件无效")
                suffix = job.bvid + (f"_p{job.page}" if job.page > 1 else "")
                dest = root / sanitize_filename(job.title, suffix, out.suffix)
                if dest.exists() or dest.is_symlink() or dest in self.paths.values():
                    dest = dest.with_stem(f"{dest.stem}_{job.id}")
                out.replace(dest)
                self.paths[job.id] = dest
                job.filename, job.file_size = dest.name, size
                job.download_url = f"/api/downloads/{job.id}/file"
                progress(100, "下载完成")
                job.status = "completed"
        except asyncio.CancelledError:
            job.status, job.message = "cancelled", "下载已取消"
        except Exception:
            job.status = "failed"
            job.message = job.error = "下载失败，请检查网络、登录状态和所选清晰度"
        finally:
            job.updated_at = _now()
        if job.status == "completed" and cfg.system.desktop_notify:
            with suppress(Exception):
                await asyncio.to_thread(desktop.send_desktop_notification, "下载完成", job.filename)

    def list_jobs(self) -> list[DownloadJobItem]:
        return list(reversed(self.jobs.values()))

    def get_job(self, job_id: str) -> DownloadJobItem:
        if not re.fullmatch("[a-f0-9]{12}", job_id):
            raise KeyError(job_id)
        return self.jobs[job_id]

    def get_safe_file(self, job_id: str) -> tuple[DownloadJobItem, Path]:
        job = self.get_job(job_id)
        path = self.paths.get(job_id)
        if job.status != "completed" or path is None or path != downloads_dir() / job.filename:
            raise FileNotFoundError
        resolved = path.resolve()
        if path.is_symlink() or resolved.parent != downloads_dir().resolve() or not resolved.is_file():
            raise FileNotFoundError
        return job, resolved

    async def cancel_job(self, job_id: str) -> DownloadJobItem:
        job = self.get_job(job_id)
        if job.status in ("queued", "running"):
            task = self.active[job_id]
            event = self.cancel_events[job_id]
            if not event.is_set():
                event.set()
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        return job

    async def delete_job(self, job_id: str):
        job = await self.cancel_job(job_id)
        if job.status == "completed":
            with suppress(FileNotFoundError):
                _, path = self.get_safe_file(job_id)
                path.unlink()
        self.paths.pop(job_id, None)
        self.jobs.pop(job_id, None)

    async def shutdown(self):
        tasks = list(self.active.values())
        for jid, task in list(self.active.items()):
            if not self.cancel_events[jid].is_set():
                self.cancel_events[jid].set()
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
