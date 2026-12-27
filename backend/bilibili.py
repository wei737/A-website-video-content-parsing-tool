import asyncio
import hashlib
from http.cookiejar import Cookie
import re
import time
from pathlib import Path
from urllib.parse import parse_qs, quote, urlencode, urlsplit

import httpx
import imageio_ffmpeg
import yt_dlp

from .models import TranscriptSegment, VideoMeta, VideoPageItem

ROOT = "https://www.bilibili.com/"
API = "https://api.bilibili.com/x/"
HEADERS = {"Referer": ROOT, "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36"}
INVALID = "请输入有效的 B 站视频链接，如 bilibili.com/video/BV... 或 b23.tv 短链"
BV = r"BV[0-9A-Za-z]{10}"
SHORT = {"b23.tv", "bili2233.cn", "www.b23.tv", "www.bili2233.cn"}


def build_jump_url(bvid, page, seconds):
    prefix = f"p={page}&" if page > 1 else ""
    return f"{ROOT}video/{bvid}?{prefix}t={max(0, int(seconds))}"


def time_str(seconds):
    minutes, seconds = divmod(max(0, int(seconds)), 60)
    return f"{minutes:02}:{seconds:02}"


def validate_url(url):
    parts = urlsplit(url)
    host = parts.hostname or ""
    if (parts.scheme not in ("http", "https") or parts.username is not None
            or not re.fullmatch(r"[a-z0-9.-]+", host) or "\\" in url
            or parts.port not in (None, 80, 443)
            or not (host in SHORT or host == "bilibili.com" or host.endswith(".bilibili.com"))):
        raise ValueError(INVALID)
    return parts


async def parse_bilibili_url(url: str, proxy=None) -> tuple[str | None, int | None, int]:
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    parts = validate_url(url)
    if parts.hostname in SHORT:
        async def guard(request):
            validate_url(str(request.url))

        async with httpx.AsyncClient(proxy=proxy, follow_redirects=True, max_redirects=6,
                                     event_hooks={"request": [guard]}, headers=HEADERS) as client:
            async with client.stream("GET", url) as response:
                response.raise_for_status()
                final = validate_url(str(response.url))
                if "p" not in parse_qs(final.query) and "p" in parse_qs(parts.query):
                    final = final._replace(query=parts.query)
                parts = final
    match = re.fullmatch(rf"/video/(?:({BV})|av([0-9]{{1,18}}))/?", parts.path)
    page = parse_qs(parts.query).get("p", ["1"])[0]
    if not match or parts.hostname in SHORT or not re.fullmatch("[1-9][0-9]{0,4}", page):
        raise ValueError(INVALID)
    return match[1], int(match[2]) if match[2] else None, int(page)


def client(sessdata, proxy=None):
    session = httpx.AsyncClient(proxy=proxy, headers=HEADERS, timeout=15)
    if sessdata:
        session.cookies.set("SESSDATA", sessdata, domain=".bilibili.com")
    return session


async def fetch(session, path, **params):
    response = await session.get(API + path, params=params)
    response.raise_for_status()
    return response.json()["data"]


async def worker(func, *args):
    # Wait briefly on cancellation so cooperative threads unwind cleanly without deadlocking cancel APIs.
    task = asyncio.create_task(asyncio.to_thread(func, *args))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=2.0)
        except (TimeoutError, Exception):
            pass
        raise


def _extract(url, sessdata, dest=None, fmt=None, subs=False, proxy=None):
    opts = dict(quiet=True, no_warnings=True, cachedir=False, noplaylist=True,
                socket_timeout=20, retries=2, http_headers=HEADERS.copy(),
                ffmpeg_location=imageio_ffmpeg.get_ffmpeg_exe(), writesubtitles=subs)
    if proxy:
        opts["proxy"] = proxy
    if dest:
        opts.update(format=fmt, outtmpl=str(dest) + ".%(ext)s")
    with yt_dlp.YoutubeDL(opts) as ydl:
        if sessdata:
            ydl.cookiejar.set_cookie(Cookie(
                0, "SESSDATA", sessdata, None, False, ".bilibili.com", True, True,
                "/", True, True, None, True, None, None, {}))
        info = ydl.extract_info(url, download=bool(dest))
        if dest:
            return Path(ydl.prepare_filename(info))
        return info


async def fetch_video_meta(url, page_override=None, sessdata="", proxy=None) -> VideoMeta:
    bv, aid, page = await parse_bilibili_url(url, proxy)
    page = page_override or page
    info = {}
    async with client(sessdata, proxy) as session:
        try:
            data = await fetch(session, "web-interface/view", **({"bvid": bv} if bv else {"aid": aid}))
            pages = [VideoPageItem(**p) for p in data["pages"]]
            if not pages or not re.fullmatch(BV, data["bvid"]):
                raise ValueError("缺少分 P")
            bv = data["bvid"]
            aid = data["aid"]
            title, desc = data["title"], data.get("desc") or ""
            owner, cover = data["owner"]["name"], data.get("pic") or ""
            tags = []
        except (httpx.HTTPError, KeyError, TypeError, ValueError):
            info = await worker(_extract, f"{ROOT}video/{bv or f'av{aid}'}?p={page}", sessdata, None, None, False, proxy)
            match = re.search(BV, str(info.get("id")) + " " + str(info.get("webpage_url")))
            bv = match[0] if match else bv
            if not bv:
                raise ValueError("无法获取视频 BV 号")
            pages = []
            title, desc = info["title"], info.get("description") or ""
            owner, cover = info.get("uploader") or "", info.get("thumbnail") or ""
            tags = info.get("tags") or []
        selected = next((p for p in pages if p.page == page), None)
        if pages and not selected:
            raise ValueError("分 P 不存在")
        try:
            tags = [item["tag_name"] for item in await fetch(session, "tag/archive/tags", bvid=bv)] or tags
        except (httpx.HTTPError, KeyError, TypeError, ValueError):
            pass
    return VideoMeta(bvid=bv, aid=aid, cid=selected.cid if selected else info.get("cid"),
                     page=page, url=f"{ROOT}video/{bv}" + (f"?p={page}" if page > 1 else ""),
                     title=title, description=desc, uploader=owner, tags=tags, pages=pages,
                     duration=selected.duration if selected else int(info.get("duration") or 0),
                     cover_url=cover, cover_proxy_url="/api/proxy/image?url=" + quote(cover, safe="") if cover else "")


MIXIN = (46,47,18,2,53,8,23,32,15,50,10,31,58,3,45,35,
         27,43,5,49,33,9,42,19,29,28,14,39,12,38,41,13)


def signed_params(images, **raw_params):
    raw = "".join(Path(urlsplit(images[k]).path).stem for k in ("img_url", "sub_url"))
    key = "".join(raw[i] for i in MIXIN)
    params = dict(sorted({**raw_params, "wts": int(time.time())}.items()))
    params["w_rid"] = hashlib.md5((urlencode(params) + key).encode()).hexdigest()
    return params


def signed(images, meta):
    return signed_params(images, bvid=meta.bvid, cid=meta.cid)


def preference(lang):
    return {"zh-CN": 0, "ai-zh": 1, "zh-Hans": 2, "zh": 3}.get(lang, 4)


def parse_srt(data):
    def seconds(value):
        h, m, s = value.replace(",", ".").split(":")
        return int(h)*3600 + int(m)*60 + float(s)

    pattern = r"(?m)^([\d:,\.]+) --> ([\d:,\.]+)\n([\s\S]+?)(?=\n\n|\Z)"
    return [TranscriptSegment(start=seconds(a), end=seconds(b), text=t.strip())
            for a, b, t in re.findall(pattern, data.replace("\r", ""))]


async def fetch_subtitles(meta, sessdata="", proxy=None):
    async with client(sessdata, proxy) as session:
        if meta.cid:
            try:
                images = (await fetch(session, "web-interface/nav"))["wbi_img"]
                data = await fetch(session, "player/wbi/v2", **signed(images, meta))
                for sub in sorted(data["subtitle"]["subtitles"], key=lambda s: preference(s["lan"])):
                    url = sub.get("subtitle_url") or ""
                    if not url:
                        continue
                    response = await session.get("https:" + url if url.startswith("//") else url)
                    response.raise_for_status()
                    segments = [TranscriptSegment(start=x["from"], end=x["to"], text=x["content"])
                                for x in response.json()["body"] if x.get("content")]
                    if segments:
                        return segments
            except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError):
                pass
        try:
            info = await worker(_extract, meta.url, sessdata, None, None, True, proxy)
            subs = info.get("subtitles") or {}
            for lang in sorted(subs, key=preference):
                if lang == "danmaku":
                    continue
                for entry in subs[lang]:
                    data = entry.get("data") or (await session.get(entry["url"])).text
                    if segments := parse_srt(data):
                        return segments
        except Exception:
            pass
    return []


async def _download_dash_stream(meta, dest_file: Path, sessdata: str, stream_type: str, proxy=None) -> Path | None:
    if not meta.cid:
        return None
    async with client(sessdata, proxy) as session:
        images = (await fetch(session, "web-interface/nav"))["wbi_img"]
        params = signed_params(images, bvid=meta.bvid, cid=meta.cid, fnval=16, qn=32)
        data = await fetch(session, "player/wbi/playurl", **params)
        dash = data.get("dash") or {}
        if stream_type == "audio":
            tracks = dash.get("audio") or []
            if not tracks:
                return None
            # Prefer moderate/high quality audio track for clear speech recognition.
            chosen = max(tracks, key=lambda t: int(t.get("bandwidth") or 0))
        else:
            tracks = dash.get("video") or []
            if not tracks:
                return None
            low = [t for t in tracks if int(t.get("height") or 9999) <= 480]
            pool = low or tracks
            # Prefer AVC (codecs starting with avc) at <=480p for fast FFmpeg decoding.
            avc = [t for t in pool if str(t.get("codecs") or "").startswith("avc")]
            chosen = min(avc or pool, key=lambda t: int(t.get("bandwidth") or 0))

        urls = []
        for k in ("baseUrl", "base_url"):
            if chosen.get(k):
                urls.append(chosen[k])
        for k in ("backupUrl", "backup_url"):
            if isinstance(chosen.get(k), list):
                urls.extend(u for u in chosen[k] if u)
        urls = list(dict.fromkeys(urls))

        for stream_url in urls:
            try:
                async with httpx.AsyncClient(proxy=proxy, headers=HEADERS, timeout=httpx.Timeout(30.0, read=120.0), follow_redirects=True) as dl:
                    async with dl.stream("GET", stream_url) as resp:
                        resp.raise_for_status()
                        with dest_file.open("wb") as fh:
                            async for chunk in resp.aiter_bytes(131072):
                                fh.write(chunk)
                if dest_file.is_file() and dest_file.stat().st_size > 1024:
                    return dest_file
            except Exception:
                if dest_file.exists():
                    dest_file.unlink(missing_ok=True)
                continue
    return None


async def download_audio(meta, dest_dir, sessdata, proxy=None):
    try:
        direct = await _download_dash_stream(meta, dest_dir / "audio.m4s", sessdata, "audio", proxy)
        if direct:
            return direct
    except Exception:
        pass
    return await worker(_extract, meta.url, sessdata, dest_dir / "audio", "bestaudio/best", False, proxy)


async def download_video_for_frames(meta, dest_dir, sessdata, proxy=None):
    try:
        direct = await _download_dash_stream(meta, dest_dir / "video.m4s", sessdata, "video", proxy)
        if direct:
            return direct
    except Exception:
        pass
    fmt = "bestvideo[height<=480][ext=mp4]/bestvideo[height<=480]/worstvideo[height>=240]/worst[ext=mp4]/worst"
    return await worker(_extract, meta.url, sessdata, dest_dir / "video", fmt, False, proxy)
