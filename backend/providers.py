"""Video routing and generic single-video extraction."""
import hashlib
import html
import io
import ipaddress
import json
import re
import socket
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode, urlsplit
from urllib.request import BaseHandler

import httpx
import imageio_ffmpeg
import yt_dlp
from yt_dlp.networking._urllib import UrllibRH
from yt_dlp.networking.common import Response
from yt_dlp.networking.exceptions import HTTPError, RequestError
from yt_dlp.utils.networking import select_proxy

from . import bilibili
from .models import TranscriptSegment, VideoMeta

INVALID_URL = "请输入有效的公开视频网页链接"
PLATFORMS = {
    "bilibili": ("B站", "bilibili.com b23.tv bili2233.cn"),
    "youtube": ("YouTube", "youtube.com youtu.be youtube-nocookie.com"),
    "douyin": ("抖音", "douyin.com iesdouyin.com"),
    "tiktok": ("TikTok", "tiktok.com"),
    "xiaohongshu": ("小红书", "xiaohongshu.com xhslink.com"),
    "xigua": ("西瓜视频", "ixigua.com xigua.com"),
    "weibo": ("微博", "weibo.com weibo.cn"),
    "zhihu": ("知乎", "zhihu.com"),
    "vimeo": ("Vimeo", "vimeo.com"),
    "twitch": ("Twitch", "twitch.tv"),
    "twitter": ("X/Twitter", "x.com twitter.com t.co"),
    "ted": ("TED", "ted.com"),
    "coursera": ("Coursera", "coursera.org"),
    "iqiyi": ("爱奇艺", "iqiyi.com iq.com"),
    "youku": ("优酷", "youku.com"),
    "tencent": ("腾讯视频", "v.qq.com video.qq.com"),
}
COVERS = """hdslb.com ytimg.com ggpht.com googleusercontent.com douyinpic.com byteimg.com
ibytedtos.com pstatp.com tiktokcdn.com tiktokcdn-us.com xhscdn.com vimeocdn.com jtvnw.net
twimg.com sinaimg.cn zhimg.com tedcdn.com qpic.cn iqiyipic.com ykimg.com cloudfront.net
akamaized.net""".split()


def _matches(host, domains):
    return any(host == d or host.endswith("." + d) for d in domains)


def is_allowed_cover_host(hostname: str) -> bool:
    host = hostname.lower()
    return bool(re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*", host) and _matches(host, COVERS))


def _public(ip):
    return (ip.is_global and not ip.is_multicast and not ip.is_reserved
            and not ip.is_loopback and not ip.is_link_local and not ip.is_private
            and not ip.is_unspecified)


def validate_public_url(url: str) -> str:
    url = url.strip()
    if re.fullmatch(bilibili.BV, url):
        return bilibili.ROOT + "video/" + url
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
        url = "https://" + url
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").removesuffix(".")
        if (parts.scheme not in ("http", "https") or parts.username is not None
                or not host or parts.port == 0 or "%" in host
                or re.search(r"[\s\\\x00-\x1f\x7f]", url)):
            raise ValueError
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            host = host.encode("idna").decode().lower()
            if (not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z][a-z0-9-]*", host)
                    or _matches(host, ("local", "localhost", "internal"))
                    or re.fullmatch(r"(?:0x[a-f0-9]+|\d+)(?:\.(?:0x[a-f0-9]+|\d+))*", host)):
                raise ValueError
        else:
            if not _public(ip):
                raise ValueError
        return url
    except ValueError:
        raise ValueError(INVALID_URL) from None


def is_bilibili_url(url: str) -> bool:
    try:
        host = urlsplit(validate_public_url(url)).hostname
        return _matches(host.rstrip("."), PLATFORMS["bilibili"][1].split())
    except ValueError:
        return False


def detect_platform(url: str, extractor_key: str = "") -> tuple[str, str]:
    host = urlsplit(validate_public_url(url)).hostname.rstrip(".")
    for slug, (name, domains) in PLATFORMS.items():
        if _matches(host, domains.split()):
            return slug, name
    key = extractor_key.lower().split(":")[0]
    key = {"twitchvod": "twitch", "vqq": "tencent", "x": "twitter"}.get(key, key)
    # Never route a generic result into a session carrying Bilibili credentials.
    if key in PLATFORMS and key != "bilibili":
        return key, PLATFORMS[key][0]
    label = extractor_key if key not in ("", "generic", "bilibili") else host
    slug = re.sub("[^a-z0-9]+", "_", label.lower()).strip("_") or "video"
    return ("video" if slug == "bilibili" else slug), label


def build_jump_url(meta: VideoMeta, seconds: float) -> str:
    if meta.platform == "bilibili":
        return bilibili.build_jump_url(meta.bvid, meta.page, seconds)
    t = max(0, int(seconds))
    parts = urlsplit(meta.url)
    if meta.platform == "vimeo":
        return parts._replace(fragment=f"t={t}s").geturl()
    if meta.platform in ("youtube", "twitch"):
        query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != "t"]
        stamp = f"{t}s" if meta.platform == "youtube" else f"{t//3600}h{t//60%60}m{t%60}s"
        return parts._replace(query=urlencode(query + [("t", stamp)]), fragment="").geturl()
    return meta.url


def _seconds(value):
    result = 0
    for part in value.split(":"):
        result = result * 60 + float(part)
    return result


def parse_vtt(text: str) -> list[TranscriptSegment]:
    result = []
    previous = []
    stamp = r"((?:\d+:)?\d{2}:\d{2}\.\d+)"
    for block in re.split(r"\n[ \t]*\n", text.replace("\r", "").strip()):
        match = re.search(rf"(?m)^{stamp}[ \t]+-->[ \t]+{stamp}[^\n]*\n", block)
        if not match:
            continue
        start, end = map(_seconds, match.groups())
        words = html.unescape(re.sub("<[^>]*>", "", block[match.end():])).split()
        if not words:
            continue
        overlap = 0
        if result and start <= result[-1].end + .1:
            for size in range(min(len(previous), len(words)), 0, -1):
                if previous[-size:] == words[:size]:
                    overlap = size
                    break
        previous = words
        if overlap < len(words):
            result.append(TranscriptSegment(start=start, end=end, text=" ".join(words[overlap:])))
        else:
            result[-1].end = max(end, result[-1].end)
    return result


def parse_json3(data: dict) -> list[TranscriptSegment]:
    result = []
    for event in data.get("events") or []:
        text = "".join(s.get("utf8") or "" for s in event.get("segs") or []).strip()
        if text:
            start = float(event.get("tStartMs") or 0) / 1000
            end = start + float(event.get("dDurationMs") or 0) / 1000
            result.append(TranscriptSegment(start=start, end=end, text=text))
    return result


def _check_destination(url):
    parts = urlsplit(validate_public_url(url))
    addresses = socket.getaddrinfo(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM)
    if not addresses or any(not _public(ipaddress.ip_address(a[4][0])) for a in addresses):
        raise ValueError(INVALID_URL)


class _PublicRequests(BaseHandler):
    """Check extractor requests and each HTTP redirect before opening it."""
    handler_order = 50

    def http_request(self, request):
        _check_destination(request.full_url)
        return request

    https_request = http_request


class _ProxyStream(io.RawIOBase):
    """Adapt HTTPX streaming responses to yt-dlp's incremental read interface."""
    def __init__(self, client, response):
        self.client, self.response = client, response
        self.chunks = response.iter_bytes()
        self.pending = memoryview(b"")

    def readable(self):
        return True

    def readinto(self, buffer):
        if not self.pending:
            self.pending = memoryview(next(self.chunks, b""))
        size = min(len(buffer), len(self.pending))
        buffer[:size] = self.pending[:size]
        self.pending = self.pending[size:]
        return size

    def close(self):
        if not self.closed:
            self.response.close()
            self.client.close()
            super().close()


class PublicRH(UrllibRH):
    _SUPPORTED_URL_SCHEMES = ("http", "https")
    _SUPPORTED_PROXY_SCHEMES = (*UrllibRH._SUPPORTED_PROXY_SCHEMES, "https")

    def _create_instance(self, *args, **kwargs):
        opener = super()._create_instance(*args, **kwargs)
        opener.add_handler(_PublicRequests())
        return opener

    def _send(self, request):
        proxy = select_proxy(request.url, self._get_proxies(request))
        if not proxy or not proxy.startswith("https://"):
            return super()._send(request)
        # urllib does not support TLS to the proxy itself.
        client = httpx.Client(proxy=proxy, cookies=self._get_cookiejar(request),
                              timeout=self._calculate_timeout(request), follow_redirects=True,
                              event_hooks={"request": [lambda req: _check_destination(str(req.url))]})
        try:
            req = client.build_request(request.method, request.url, headers=self._get_headers(request),
                                       content=request.data)
            upstream = client.send(req, stream=True)
        except (httpx.HTTPError, OSError, ValueError) as exc:
            client.close()
            raise RequestError(cause=exc) from exc
        stream = io.BufferedReader(_ProxyStream(client, upstream))
        response = Response(stream, str(upstream.url), upstream.headers, upstream.status_code)
        if not upstream.is_success:
            raise HTTPError(response)
        return response


LANGS = ("zh-hans", "zh-cn", "zh", "zh-tw", "en", "en-us", "en-orig")
FORMATS = ("json3", "vtt", "srt")


def _captions(ydl, info):
    tracks = []
    for source in ("subtitles", "automatic_captions"):
        for lang, entries in (info.get(source) or {}).items():
            rank = LANGS.index(lang.lower()) if lang.lower() in LANGS else len(LANGS)
            for entry in entries:
                ext = entry.get("ext", "vtt")
                if ext in FORMATS:
                    tracks.append((rank, source == "automatic_captions", FORMATS.index(ext), entry))
    for _, _, index, entry in sorted(tracks, key=lambda item: item[:3]):
        try:
            data = entry.get("data")
            if not data:
                with ydl.urlopen(validate_public_url(entry["url"])) as response:
                    data = response.read().decode("utf-8-sig")
            ext = FORMATS[index]
            if ext == "json3":
                segments = parse_json3(data if isinstance(data, dict) else json.loads(data))
            else:
                segments = (parse_vtt if ext == "vtt" else bilibili.parse_srt)(data)
            if segments:
                return segments
        except (ValueError, TypeError, KeyError, AttributeError, OSError, RequestError):
            continue
    return []


def _extract(url, cfg, mode="meta", dest=None):
    opts = dict(quiet=True, no_warnings=True, cachedir=False, noplaylist=True,
                playlistend=1, socket_timeout=20, retries=2,
                ffmpeg_location=imageio_ffmpeg.get_ffmpeg_exe())
    if cfg.network.proxy:
        opts["proxy"] = cfg.network.proxy
    if cfg.network.cookies_file and Path(cfg.network.cookies_file).is_file():
        opts["cookiefile"] = cfg.network.cookies_file
    if dest:
        fmt = "bestaudio/best" if mode == "audio" else "bestvideo[height<=480]/best[height<=480]"
        opts.update(format=fmt, outtmpl=str(dest / mode) + ".%(ext)s", hls_prefer_native=True)
    with yt_dlp.YoutubeDL(opts) as ydl:
        # Building the director loads the cookie jar. Do not write it back on close.
        try:
            ydl._request_director = ydl.build_request_director([PublicRH])
        finally:
            if "cookiefile" in opts:
                ydl.params.pop("cookiefile", None)
        info = ydl.extract_info(validate_public_url(url), download=bool(dest))
        if info.get("entries") is not None:
            info = next((item for item in info["entries"] if item), None)
            if not info:
                raise ValueError(INVALID_URL)
        if dest:
            path = Path(ydl.prepare_filename(info))
            return path, info.get("vcodec")
        if mode == "subs":
            return _captions(ydl, info)
        return info


def _bili_options(cfg):
    if cfg.network.proxy and not cfg.network.proxy_bypass_bilibili:
        return {"proxy": cfg.network.proxy}
    return {}


def _video_key(platform, info, url):
    raw = str(info.get("id") or "")
    prefix = "yt" if platform == "youtube" else platform[:24]
    safe = re.sub("[^0-9A-Za-z_-]+", "_", raw)
    key = f"{prefix}_{safe}"
    if not raw or raw != safe or len(key) > 48 or len(platform) > 24 or info.get("extractor_key") == "Generic":
        digest = hashlib.sha256(f"{platform}:{raw}:{url}".encode()).hexdigest()[:16]
        key = key[:31] + "_" + digest
    return key


async def fetch_video_meta(url, page_override, cfg):
    url = validate_public_url(url)
    if is_bilibili_url(url):
        return await bilibili.fetch_video_meta(url, page_override, cfg.bilibili.sessdata, **_bili_options(cfg))
    info = await bilibili.worker(_extract, url, cfg)
    canonical = validate_public_url(info.get("webpage_url") or url)
    if is_bilibili_url(canonical):
        return await bilibili.fetch_video_meta(canonical, page_override, cfg.bilibili.sessdata, **_bili_options(cfg))
    platform, name = detect_platform(canonical, info.get("extractor_key") or info.get("extractor") or "")
    cover = info.get("thumbnail") or ""
    proxy = ""
    try:
        if cover and is_allowed_cover_host(urlsplit(validate_public_url(cover)).hostname):
            proxy = "/api/proxy/image?url=" + quote(cover, safe="")
    except ValueError:
        cover = ""
    return VideoMeta(platform=platform, platform_name=name, bvid=_video_key(platform, info, canonical),
                     url=canonical, title=info.get("title") or canonical, description=info.get("description") or "",
                     uploader=info.get("uploader") or info.get("channel") or info.get("creator") or "",
                     duration=int(info.get("duration") or 0), tags=info.get("tags") or [],
                     cover_url=cover, cover_proxy_url=proxy)


async def fetch_subtitles(meta, cfg):
    if meta.platform == "bilibili":
        return await bilibili.fetch_subtitles(meta, cfg.bilibili.sessdata, **_bili_options(cfg))
    try:
        return await bilibili.worker(_extract, meta.url, cfg, "subs")
    except (yt_dlp.utils.DownloadError, ValueError, OSError):
        return []


async def download_audio(meta, dest_dir, cfg):
    if meta.platform == "bilibili":
        return await bilibili.download_audio(meta, dest_dir, cfg.bilibili.sessdata, **_bili_options(cfg))
    path, codec = await bilibili.worker(_extract, meta.url, cfg, "audio", dest_dir)
    if codec and codec != "none":
        # Some sites only offer muxed streams.
        from .audio_asr import ffmpeg
        audio = dest_dir / "audio_only.mka"
        await ffmpeg("-i", path, "-vn", "-c:a", "copy", audio)
        return audio
    return path


async def download_video_for_frames(meta, dest_dir, cfg):
    if meta.platform == "bilibili":
        return await bilibili.download_video_for_frames(meta, dest_dir, cfg.bilibili.sessdata, **_bili_options(cfg))
    path, _ = await bilibili.worker(_extract, meta.url, cfg, "video", dest_dir)
    return path
