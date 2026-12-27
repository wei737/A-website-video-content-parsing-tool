import asyncio
import csv
import ctypes
import os
import subprocess
import sys
import threading
from pathlib import Path

import httpx
import imageio_ffmpeg

from .bilibili import worker
from .config import DATA_DIR, credentials, checked
from .models import TranscriptSegment

_MODEL_LOCK = threading.Lock()
_LOCAL_MODELS: dict[tuple[str, str, str], object] = {}
_CUDA_FAILED = False
_LOCAL_ASR_SEMAPHORE: asyncio.Semaphore | None = None
_DLL_HANDLES: list[object] = []
_DLL_REGISTERED = False


def _get_local_semaphore() -> asyncio.Semaphore:
    global _LOCAL_ASR_SEMAPHORE
    if _LOCAL_ASR_SEMAPHORE is None:
        _LOCAL_ASR_SEMAPHORE = asyncio.Semaphore(1)
    return _LOCAL_ASR_SEMAPHORE


def _find_nvidia_bin_dirs() -> list[Path]:
    candidates = [
        Path(sys.prefix) / "Lib" / "site-packages" / "nvidia",
        Path(__file__).resolve().parent.parent / ".venv" / "Lib" / "site-packages" / "nvidia",
    ]
    dirs: list[Path] = []
    seen: set[Path] = set()
    for root in candidates:
        if not root.is_dir():
            continue
        for bin_dir in sorted(root.glob("*/bin")):
            if bin_dir.is_dir():
                resolved = bin_dir.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    dirs.append(resolved)
    return dirs


def _register_venv_cuda_dlls() -> None:
    global _DLL_REGISTERED
    if _DLL_REGISTERED or os.name != "nt":
        return
    _DLL_REGISTERED = True
    bin_dirs = _find_nvidia_bin_dirs()
    for bin_dir in bin_dirs:
        if hasattr(os, "add_dll_directory"):
            try:
                _DLL_HANDLES.append(os.add_dll_directory(str(bin_dir)))
            except OSError:
                pass
    # Preload core cuBLAS/cuDNN DLLs by exact full path so CTranslate2 finds them in-process
    # without modifying Windows system or user environment variables.
    preload_order = (
        "nvrtc64_120_0.dll",
        "cublasLt64_12.dll",
        "cublas64_12.dll",
        "cudnn_ops64_9.dll",
        "cudnn_cnn64_9.dll",
        "cudnn64_9.dll",
    )
    for dll_name in preload_order:
        for bin_dir in bin_dirs:
            dll_path = bin_dir / dll_name
            if dll_path.is_file():
                try:
                    _DLL_HANDLES.append(ctypes.WinDLL(str(dll_path)))
                except OSError:
                    pass
                break


def _cuda_runtime_ready() -> bool:
    global _CUDA_FAILED
    if _CUDA_FAILED:
        return False
    _register_venv_cuda_dlls()
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() <= 0:
            return False
    except Exception:
        return False
    if os.name == "nt":
        bin_dirs = _find_nvidia_bin_dirs()
        for dll in ("cublas64_12.dll", "cudnn_ops64_9.dll"):
            loaded = False
            for bin_dir in bin_dirs:
                dll_path = bin_dir / dll
                if dll_path.is_file():
                    try:
                        ctypes.WinDLL(str(dll_path))
                        loaded = True
                        break
                    except OSError:
                        pass
            if not loaded:
                try:
                    ctypes.WinDLL(dll)
                    loaded = True
                except OSError:
                    pass
            if not loaded:
                _CUDA_FAILED = True
                return False
    return True


_SUBPROC_KWARGS = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)} if os.name == "nt" else {}


async def ffmpeg(*args):
    process = await asyncio.create_subprocess_exec(
        imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", "-y", *map(str, args),
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE, **_SUBPROC_KWARGS)
    try:
        _, err = await process.communicate()
    except asyncio.CancelledError:
        if process.returncode is None:
            process.kill()
        await process.communicate()
        raise
    log = err.decode(errors="replace")
    if process.returncode:
        raise RuntimeError("FFmpeg 转码失败 " + log[-500:])
    return log


async def ffmpeg_stdout(*args) -> bytes:
    process = await asyncio.create_subprocess_exec(
        imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error", *map(str, args),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, **_SUBPROC_KWARGS)
    try:
        out, err = await process.communicate()
    except asyncio.CancelledError:
        if process.returncode is None:
            process.kill()
        await process.communicate()
        raise
    if process.returncode:
        raise RuntimeError("FFmpeg 解码失败 " + err.decode(errors="replace")[-500:])
    return out


async def decode_audio_pcm(audio_path: Path):
    import numpy as np

    raw = await ffmpeg_stdout(
        "-i", audio_path,
        "-vn", "-ac", "1", "-ar", "16000",
        "-f", "f32le", "-acodec", "pcm_f32le", "pipe:1",
    )
    if not raw:
        raise RuntimeError("音频解码结果为空")
    return np.frombuffer(raw, dtype=np.float32).copy()


async def prepare_audio_chunks(audio_path: Path, work_dir: Path, chunk_seconds: int = 540):
    work_dir.mkdir(parents=True, exist_ok=True)
    manifest = work_dir / "chunks.csv"
    await ffmpeg("-loglevel", "error", "-i", audio_path, "-vn", "-ar", 16000, "-ac", 1,
                 "-b:a", "64k", "-f", "segment", "-segment_time", chunk_seconds,
                 "-segment_list", manifest, "-reset_timestamps", 1, work_dir / "chunk_%03d.mp3")
    return [(work_dir / Path(name).name, float(start)) for name, start, _ in manifest_rows(work_dir)]


def manifest_rows(work_dir):
    with (work_dir / "chunks.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


def _resolve_local_model_spec(raw_model: str) -> tuple[str, str, bool]:
    name = (raw_model or "small").strip()
    if not name or "/" in name or name in ("whisper-1", "whisper-large-v3"):
        name = "small"
    local_dir = DATA_DIR / "models" / f"faster-whisper-{name}"
    if (local_dir / "model.bin").is_file():
        return str(local_dir), name, True
    direct_dir = Path(name)
    if direct_dir.is_dir() and (direct_dir / "model.bin").is_file():
        return str(direct_dir), direct_dir.name, True
    return name, name, False


def _load_whisper_model(raw_model: str, force_cpu: bool = False):
    global _CUDA_FAILED
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError("请切换到 API 模式或安装 faster-whisper") from exc

    model_ref, label, is_local_dir = _resolve_local_model_spec(raw_model)
    use_cuda = (not force_cpu) and _cuda_runtime_ready()
    candidates = [("cuda", "float16"), ("cpu", "int8")] if use_cuda else [("cpu", "int8")]
    last_err = None
    with _MODEL_LOCK:
        for device, compute_type in candidates:
            cache_key = (model_ref, device, compute_type)
            if cache_key in _LOCAL_MODELS:
                return _LOCAL_MODELS[cache_key], label, device, compute_type
            try:
                model = WhisperModel(
                    model_ref,
                    device=device,
                    compute_type=compute_type,
                    download_root=str(DATA_DIR / "models"),
                    local_files_only=is_local_dir,
                )
                _LOCAL_MODELS[cache_key] = model
                return model, label, device, compute_type
            except Exception as exc:
                last_err = exc
                if device == "cuda":
                    _CUDA_FAILED = True
    raise RuntimeError(f"加载本地 faster-whisper 模型失败：{last_err}") from last_err


def _evict_cuda_model(raw_model: str) -> None:
    global _CUDA_FAILED
    _CUDA_FAILED = True
    model_ref, _, _ = _resolve_local_model_spec(raw_model)
    with _MODEL_LOCK:
        _LOCAL_MODELS.pop((model_ref, "cuda", "float16"), None)


def check_local_asr(raw_model: str) -> str:
    import numpy as np

    model, label, device, compute_type = _load_whisper_model(raw_model)
    try:
        segs, _ = model.transcribe(np.zeros(8000, dtype=np.float32), language="zh", vad_filter=False, beam_size=1)
        list(segs)
    except Exception:
        if device == "cuda":
            _evict_cuda_model(raw_model)
            model, label, device, compute_type = _load_whisper_model(raw_model, force_cpu=True)
            segs, _ = model.transcribe(np.zeros(8000, dtype=np.float32), language="zh", vad_filter=False, beam_size=1)
            list(segs)
        else:
            raise
    return f"本地 faster-whisper 就绪（模型：{label}，设备：{device}/{compute_type}）"


def local_transcribe(audio_array, cfg, on_segment=None, cancel_event: threading.Event | None = None):
    model, _, device, _ = _load_whisper_model(cfg.model)

    def _run(mdl):
        if cancel_event and cancel_event.is_set():
            raise asyncio.CancelledError()
        lang = (cfg.language or "").strip() or None
        prompt = "以下是普通话的句子，请使用简体中文和标点符号。" if lang and lang.lower().startswith("zh") else None
        beam = 5 if device == "cuda" else 2
        segments, info = mdl.transcribe(
            audio_array,
            language=lang,
            initial_prompt=prompt,
            vad_filter=True,
            beam_size=beam,
        )
        total = max(float(getattr(info, "duration", 0.0) or 0.0), len(audio_array) / 16000.0, 1.0)
        out = []
        last_pct = 0
        for s in segments:
            if cancel_event and cancel_event.is_set():
                raise asyncio.CancelledError()
            text = (s.text or "").strip()
            if text:
                out.append(TranscriptSegment(start=float(s.start), end=float(s.end), text=text))
            if on_segment:
                pct = min(99, max(1, int(float(s.end) * 100 / total)))
                if pct - last_pct >= 4:
                    last_pct = pct
                    on_segment(pct, 100)
        return out

    try:
        return _run(model)
    except asyncio.CancelledError:
        raise
    except Exception:
        if device != "cuda":
            raise
        _evict_cuda_model(cfg.model)
        model, _, _, _ = _load_whisper_model(cfg.model, force_cpu=True)
        return _run(model)


async def recognize(client, base, key, model, language, filename, audio):
    data = {"model": model}
    if language:
        data["language"] = language
    for fmt in ("verbose_json", "json"):
        response = await client.post(base + "/audio/transcriptions",
            headers={"Authorization": f"Bearer {key}"}, files={"file": (filename, audio)},
            data={**data, "response_format": fmt})
        if fmt == "verbose_json" and response.status_code in (400, 422):
            continue
        response.raise_for_status()
        return response.json()


async def transcribe_audio(audio_path, work_dir, asr_cfg, llm_cfg, on_progress=None, cancel_event=None, on_status=None):
    if asr_cfg.mode == "local":
        if cancel_event and cancel_event.is_set():
            raise asyncio.CancelledError()
        if on_status:
            await on_status("音频已下载，正在解码为 16kHz 语音流...")
        audio_array = await decode_audio_pcm(Path(audio_path))
        sem = _get_local_semaphore()
        if sem.locked() and on_status:
            await on_status("另一个视频正在本地识别中，当前任务排队等待...")
        async with sem:
            if cancel_event and cancel_event.is_set():
                raise asyncio.CancelledError()
            if on_status:
                await on_status("开始本地 faster-whisper 语音识别...")
            loop = asyncio.get_running_loop()

            def _notify(cur, total):
                if on_progress and not (cancel_event and cancel_event.is_set()):
                    asyncio.run_coroutine_threadsafe(on_progress(cur, total), loop)

            result = await worker(local_transcribe, audio_array, asr_cfg, _notify if on_progress else None, cancel_event)
            if on_progress and not (cancel_event and cancel_event.is_set()):
                await on_progress(100, 100)
            return result
    base, key, model = checked(*credentials(asr_cfg, llm_cfg))
    chunks = await prepare_audio_chunks(audio_path, work_dir)
    ends = [float(row[2]) for row in manifest_rows(work_dir)]
    result = []
    async with httpx.AsyncClient(timeout=180) as client:
        for i, (path, offset) in enumerate(chunks):
            data = await recognize(client, base, key, model, asr_cfg.language,
                                   path.name, path.read_bytes())
            if data.get("segments"):
                for s in data["segments"]:
                    result.append(TranscriptSegment(start=offset + float(s["start"]),
                        end=offset + float(s["end"]), text=s["text"]))
            elif data.get("text"):
                result.append(TranscriptSegment(start=offset, end=ends[i], text=data["text"]))
            if on_progress:
                await on_progress(i + 1, len(chunks))
    return result
