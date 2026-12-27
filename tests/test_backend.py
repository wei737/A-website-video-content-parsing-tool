import asyncio
import io
import json
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from backend import bilibili as bili, config, desktop, providers, storage, vision
from backend.audio_asr import ffmpeg, transcribe_audio
from backend import downloader
from backend.main import app, events, manager
from backend.models import ASRConfig, CreateTaskRequest, LLMConfig, VideoMeta, VisionConfig
from backend.summarizer import parse_summary

BV = "BV1xx411c7mD"
URL = f"https://www.bilibili.com/video/{BV}?p=2"
META = VideoMeta(bvid=BV, page=2, url=URL, title="测试", cid=22, duration=4)
REQ = CreateTaskRequest(url=URL, enable_vision=False)
RAW = '```json-meta\n{"tldr":"总结","keywords":["A"],"chapters":[{"time_sec":2,"title":"标题"}]}\n```\n# 正文'


class Downloads(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent))
        self.root = Path(tmp)
        self.enterContext(patch.object(config, "DATA_DIR", self.root))
        self.manager = downloader.DownloadManager()
        self.enterContext(patch("backend.main.download_manager", self.manager))
        self.notify = self.enterContext(patch.object(desktop, "send_desktop_notification"))
        self.client = self.enterContext(TestClient(app))

    def start(self, **options):
        with patch.object(providers, "fetch_video_meta", return_value=META):
            response = self.client.post("/api/downloads", json={"url": URL, **options})
        self.assertEqual(response.status_code, 200)
        return "/api/downloads/" + response.json()["id"]

    def finish(self, route):
        for _ in range(500):
            job = self.client.get(route).json()
            if job["status"] == "completed":
                self.assertEqual(job["progress"], 100)
                return job
            self.assertIn(job["status"], ("queued", "running"), job)
            time.sleep(.01)
        self.fail("下载超时")

    def tone(self):
        path = self.root / "tone.m4a"
        asyncio.run(ffmpeg("-f", "lavfi", "-i", "sine=duration=0.3", path))
        return path

    def test_filename(self):
        clean = downloader.sanitize_filename
        self.assertEqual(clean('..测:*试   标题. ', '../BV1_p2', '.mp4'), "测试 标题_BV1_p2.mp4")
        self.assertEqual(clean("字" * 90, "id", "mp3"), "字" * 64 + "_id.mp3")
        self.assertEqual(clean("...\x00", "", "m4a"), "视频_media.m4a")

    def test_download_rejects_private(self):
        for url in ("http://127.0.0.1", "http://[::1]", "http://169.254.169.254"):
            self.assertEqual(self.client.post("/api/downloads", json={"url": url}).status_code, 400)
        self.assertEqual(self.client.get("/api/downloads").json(), [])
        self.assertEqual(self.client.get("/api/downloads/bad/file").status_code, 404)

    def test_audio_files(self):
        with patch.object(providers, "download_audio", return_value=self.tone()):
            for fmt, mime in (("mp3", "audio/mpeg"), ("m4a", "audio/mp4")):
                route = self.start(mode="audio", audio_format=fmt)
                job = self.finish(route)
                path = self.manager.paths[job["id"]]
                self.assertEqual(path.name, f"测试_{BV}_p2.{fmt}")
                result = self.client.get(job["download_url"])
                self.assertEqual(result.headers["content-type"], mime)
                self.assertIn("filename*=UTF-8''%E6%B5%8B%E8%AF%95", result.headers["content-disposition"])
                self.assertIn('attachment; filename="', result.headers["content-disposition"])
                self.assertEqual(len(result.content), job["file_size"])
                self.assertEqual(result.content, path.read_bytes())
                log = asyncio.run(ffmpeg("-i", path, "-f", "null", "-"))
                self.assertIn("Audio: " + ("aac" if fmt == "m4a" else "mp3"), log)
                with patch("backend.main.os", name="nt") as system, patch("backend.main.subprocess.Popen") as popen:
                    system.name = "nt"
                    self.assertEqual(self.client.post(route + "/reveal").status_code, 200)
                    popen.assert_called_once_with(["explorer", f"/select,{path}"])
                self.assertEqual(self.client.delete(route).status_code, 200)
                self.assertFalse(path.exists())
                self.assertEqual(self.client.get(route).status_code, 404)
        self.assertEqual(self.notify.call_count, 2)

    def test_m4a_fallback_and_collision(self):
        async def convert(*args):
            if "copy" in args:
                raise RuntimeError
            return await ffmpeg(*args)

        with patch.object(providers, "download_audio", return_value=self.tone()), \
             patch("backend.audio_asr.ffmpeg", side_effect=convert) as mock:
            jobs = [self.finish(self.start(mode="audio", audio_format="m4a")) for _ in range(2)]
        self.assertEqual(mock.await_count, 4)
        self.assertIn("192k", mock.await_args.args)
        self.assertNotEqual(jobs[0]["filename"], jobs[1]["filename"])
        self.assertEqual(self.client.get("/api/downloads").json(), jobs[::-1])

    def test_cancel_and_delete_active(self):
        async def stalled(*args):
            await asyncio.Event().wait()

        with patch.object(providers, "download_audio", side_effect=stalled):
            route = self.start(mode="audio")
            self.assertEqual(self.client.get(route + "/file").status_code, 404)
            self.assertEqual(self.client.post(route + "/cancel").json()["status"], "cancelled")
            self.assertEqual(self.client.delete(self.start(mode="audio")).status_code, 200)
            self.assertFalse(self.manager.active)
            self.assertFalse(list(downloader.downloads_dir().iterdir()))

    def test_unsupported_hls_fails_safely(self):
        info = {"url": "https://example.com/live.m3u8?token=secret",
                "protocol": "m3u8_native", "is_live": True,
                "hls_media_playlist_data": "#EXTM3U"}
        with patch.object(downloader, "_download_bilibili_dash_video", side_effect=ValueError), \
             patch.object(downloader.yt_dlp.YoutubeDL, "extract_info", return_value=info), \
             patch.object(downloader.yt_dlp.YoutubeDL, "dl") as dl:
            route = self.start()
            for _ in range(300):
                job = self.client.get(route).json()
                if job["status"] == "failed":
                    break
                time.sleep(.01)
            self.assertEqual(job["status"], "failed")
            self.assertIn("下载失败", job["error"])
            self.assertNotIn("secret", job["error"])
            dl.assert_not_called()
            self.assertFalse(list(downloader.downloads_dir().iterdir()))
            self.notify.assert_not_called()

    def test_dash(self):
        video = self.root / "tiny.mp4"
        asyncio.run(ffmpeg("-f", "lavfi", "-i", "color=size=64x64:duration=0.3", video))
        media = {"/720": video.read_bytes(), "/audio": self.tone().read_bytes()}
        seen = []

        def handler(request):
            seen.append(request.url.path)
            return httpx.Response(200, content=media[request.url.path])

        def track(name, height=0):
            return dict(baseUrl=f"https://cdn.example.com/{name}", height=height)

        dash = dict(video=[track(h, h) for h in (480, 720, 1080)], audio=[track("audio")])
        replies = [{"wbi_img": {"img_url": "a"*32, "sub_url": "b"*32}}, {"dash": dash}]
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch.object(bili, "client", return_value=httpx.AsyncClient()), \
             patch.object(bili, "fetch", side_effect=replies) as fetch, \
             patch.object(providers, "_check_destination"), \
             patch.object(httpx, "AsyncClient", return_value=client), \
             patch.object(downloader, "_download_generic_video", side_effect=AssertionError):
            route = self.start(quality="720p")
            job = self.finish(route)
        self.assertEqual(fetch.await_args.kwargs["qn"], 64)
        self.assertEqual(fetch.await_args.kwargs["fnval"], 16)
        self.assertEqual(seen, ["/720", "/audio"])
        self.assertEqual(self.client.get(route + "/file").headers["content-type"], "video/mp4")
        log = asyncio.run(ffmpeg("-i", self.manager.paths[job["id"]], "-f", "null", "-"))
        self.assertIn("Video:", log)
        self.assertIn("Audio:", log)
        self.manager.paths[job["id"]] = video
        self.assertEqual(self.client.get(route + "/file").status_code, 404)
        self.assertEqual(self.client.post(route + "/reveal").status_code, 404)
        self.client.delete(route)
        self.assertTrue(video.exists())

    def test_generic_fallback(self):
        video = self.root / "tiny.mp4"
        asyncio.run(ffmpeg("-f", "lavfi", "-i", "color=size=64x64:duration=0.3", video))
        audio = self.tone()
        seen = []

        def extract(ydl, url, download):
            seen.append(ydl.params["format"])
            return {"requested_formats": [{"url": f"https://example.com/{x}"} for x in ("v", "a")]}

        def dl(ydl, name, info):
            ydl.params["progress_hooks"][0]({"total_bytes": 2, "downloaded_bytes": 1})
            Path(name).write_bytes((video if info["url"].endswith("v") else audio).read_bytes())
            return True, True

        with patch.object(downloader, "_download_bilibili_dash_video", side_effect=ValueError), \
             patch.object(downloader.yt_dlp.YoutubeDL, "extract_info", extract), \
             patch.object(downloader.yt_dlp.YoutubeDL, "dl", dl):
            self.finish(self.start(quality="480p"))
        self.assertIn("height<=480", seen[0])


class Routes(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent))
        self.enterContext(patch.object(config, "DATA_DIR", Path(tmp)))
        self.client = self.enterContext(TestClient(app))

    def test_migration(self):
        tid = storage.create_task(META, REQ).id
        with storage.connection() as db:
            db.execute("ALTER TABLE tasks DROP COLUMN platform")
            db.execute("UPDATE tasks SET meta_json=json_remove(meta_json,'$.platform','$.platform_name'), status='completed'")
        storage.init_db()
        storage.init_db()
        self.assertEqual(storage.get_task(tid).meta.platform, "bilibili")
        self.assertEqual(storage.list_tasks()[0].platform, "bilibili")
        with storage.connection() as db:
            db.execute("UPDATE tasks SET platform=NULL")
        self.assertEqual(storage.get_task(tid).platform, "bilibili")
        self.assertEqual(storage.list_tasks()[0].platform, "bilibili")

    def test_cover_cdn(self):
        def image(request):
            self.assertEqual(request.url.host, "i.ytimg.com")
            return httpx.Response(200, content=b"image", headers={"content-type": "image/jpeg"})
        client = httpx.AsyncClient(transport=httpx.MockTransport(image))
        with patch.object(httpx, "AsyncClient", return_value=client):
            for host in ("ytimg.com.evil.org", "127.0.0.1"):
                self.assertEqual(self.client.get("/api/proxy/image", params={"url":"https://"+host}).status_code, 400)
            self.assertEqual(self.client.get("/api/proxy/image", params={"url":"https://i.ytimg.com/a"}).content, b"image")

    def test_proxy_config(self):
        for bad in ("ftp://proxy", "http://host name"):
            self.assertEqual(self.client.put("/api/config", json={"network":{"proxy":bad}}).status_code, 422)
        proxy = "socks5h://user:secret@localhost:1080"
        masked = self.client.put("/api/config", json={"network":{"proxy":proxy}}).json()
        self.assertNotIn("secret", masked["network"]["proxy"])
        self.client.put("/api/config", json=masked)
        self.assertEqual(config.load_config().network.proxy, proxy)

    def test_config(self):
        invalid = self.client.put("/api/config", json={"bilibili":{"sessdata":"hidden;cookie"}})
        self.assertEqual(invalid.status_code, 422)
        self.assertNotIn("hidden", invalid.text)
        cfg = self.client.get("/api/config").json()
        self.assertFalse(cfg["has_llm_key"])
        cfg["llm"]["api_key"] = "sk-1234567890"
        cfg["vision"]["api_key"] = "tiny"
        cfg["bilibili"]["sessdata"] = "cookie-value"
        masked = self.client.put("/api/config", json=cfg).json()
        self.assertTrue(masked["has_sessdata"])
        self.assertEqual(masked["llm"]["api_key"], "sk-****7890")
        self.assertNotIn("tiny", json.dumps(masked))
        masked["bilibili"]["sessdata"] = "__KEEP__"
        masked["vision"]["api_key"] = ""
        self.client.put("/api/config", json=masked)
        saved = config.load_config()
        self.assertEqual(saved.llm.api_key, "sk-1234567890")
        self.assertEqual(saved.bilibili.sessdata, "cookie-value")
        self.assertEqual(saved.vision.api_key, "")
        secrets = self.client.get("/api/config/secrets").json()
        self.assertEqual(secrets["llm_api_key"], "sk-1234567890")
        self.assertEqual(secrets["vision_api_key"], "")
        self.assertEqual(secrets["bilibili_sessdata"], "cookie-value")
        self.assertEqual(config.resolve_vision_credentials(saved)[1], saved.llm.api_key)
        result = self.client.post("/api/config/test", json={"target":"llm","base_url":"https://other.invalid"})
        self.assertFalse(result.json()["ok"])
        with patch.object(desktop, "get_autostart_enabled", return_value=False), \
             patch.object(desktop, "set_autostart_enabled", return_value=True) as set_auto, \
             patch.object(desktop, "send_desktop_notification", return_value=True) as send_notif:
            st = self.client.get("/api/system/status").json()
            self.assertFalse(st["autostart"])
            self.assertTrue(st["desktop_notify"])
            res = self.client.put("/api/system/autostart", json={"enabled": True}).json()
            self.assertTrue(res["autostart"])
            set_auto.assert_called_once_with(True)
            nt = self.client.post("/api/system/notify-test").json()
            self.assertTrue(nt["ok"])
            send_notif.assert_called_once()

    def test_crud_and_cache(self):
        task = storage.create_task(META, REQ)
        self.assertIsNone(storage.find_cached_task(BV, 2, "standard", False))
        storage.append_log(task.id, "completed", 100, "完成", status="completed")
        self.assertEqual(storage.find_cached_task(BV, 2, "standard", False).id, task.id)
        self.assertIsNone(storage.find_cached_task(BV, 2, "standard", True))
        self.assertEqual(self.client.get("/api/tasks").json()[0]["progress"], 100)
        url = "/api/tasks/" + task.id
        self.assertEqual(self.client.get(url).json()["logs"][0]["message"], "完成")
        self.assertTrue(self.client.delete(url).json()["ok"])
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_frames_proxy_export(self):
        tid = storage.create_task(META, REQ).id
        frames = storage.get_frames_dir(tid)
        frames.mkdir(parents=True)
        name = "frame_01_0002s.jpg"
        (frames / name).write_bytes(b"jpg")
        root = f"/api/tasks/{tid}"
        prefix = root + "/frames/"
        self.assertEqual(self.client.get(prefix + name).content, b"jpg")
        for bad in ("%2e%2e%2fconfig.json", "..%5C" + name, "other.jpg", "frame_foo.jpg%00"):
            self.assertEqual(self.client.get(prefix + bad).status_code, 404)
        for bad in ("https://hdslb.com.evil.org", "https://nothdslb.com", "http://127.0.0.1",
                    "file://hdslb.com/a", "https://hdslb.com@localhost", "http://evil.org\\@hdslb.com"):
            self.assertEqual(self.client.get("/api/proxy/image", params={"url": bad}).status_code, 400)
        md = f"![图]({prefix}{name})"
        storage.update_task(tid, status="completed", summary_md=md)
        self.assertEqual(self.client.get(root+"/export").text, md)
        with zipfile.ZipFile(io.BytesIO(self.client.get(root+"/export?format=zip").content)) as archive:
            self.assertEqual(archive.read("summary.md").decode(), f"![图](./frames/{name})")
            self.assertEqual(archive.read("frames/"+name), b"jpg")

    def test_pipeline(self):
        self.assertEqual(self.client.post("/api/tasks", json={"url":"bad"}).status_code, 400)
        with patch.object(bili, "fetch_video_meta", return_value=META), \
             patch.object(bili, "fetch_subtitles", return_value=[]), \
             patch.object(desktop, "notify_task_finished") as notify_mock, \
             patch("backend.summarizer.AsyncOpenAI") as sdk:
            message = SimpleNamespace(content=RAW)
            sdk.return_value.__aenter__.return_value.chat.completions.create = AsyncMock(
                return_value=SimpleNamespace(choices=[SimpleNamespace(message=message)]))
            cfg = config.load_config()
            cfg.llm.api_key = "test"
            config.save_config(cfg)
            payload = dict(url=URL, enable_audio=False, enable_vision=False)
            self.assertEqual(self.client.post("/api/video/preview", json=payload).json()["cid"], 22)
            tid = self.client.post("/api/tasks", json=payload).json()["task_id"]
            stream = self.client.get(f"/api/tasks/{tid}/events")
            events = [json.loads(line[6:]) for line in stream.text.splitlines() if line]
            self.assertEqual(events[0]["type"], "snapshot")
            self.assertEqual(events[-1]["status"], "completed")
            self.assertTrue(self.client.post("/api/tasks", json=payload).json()["cached"])

    def test_cancel(self):
        async def slow(*args):
            await asyncio.sleep(30)
        with patch.object(bili, "fetch_video_meta", return_value=META), \
             patch.object(bili, "fetch_subtitles", side_effect=slow):
            tid = self.client.post("/api/tasks", json=REQ.model_dump()).json()["task_id"]
            result = self.client.post(f"/api/tasks/{tid}/cancel")
            self.assertEqual(result.json()["status"], "cancelled")

    def test_summary(self):
        md, tldr, keys, chapters = parse_summary(RAW, META)
        self.assertNotIn("json-meta", md)
        self.assertEqual((tldr, keys), ("总结", ["A"]))
        self.assertEqual(chapters[0].jump_url, URL + "&t=2")
        self.assertIn("# 正文", parse_summary("# 正文", META)[0])


class Providers(unittest.IsolatedAsyncioTestCase):
    def test_https_proxy_stream(self):
        original = httpx.Client
        proxy = "https://proxy.example:443"
        def make_client(**kwargs):
            self.assertEqual(kwargs.pop("proxy"), proxy)
            transport = httpx.MockTransport(lambda req: httpx.Response(200, content=b"abcd"))
            return original(transport=transport, **kwargs)
        with providers.yt_dlp.YoutubeDL({"cachedir": False, "proxy": proxy}) as ydl:
            ydl._request_director = ydl.build_request_director([providers.PublicRH])
            with patch.object(httpx, "Client", side_effect=make_client), patch.object(providers, "_check_destination") as check:
                with ydl.urlopen("https://video.example/watch") as response:
                    self.assertEqual(response.read(2), b"ab")
                    self.assertEqual(response.read(), b"cd")
                check.assert_called_once_with("https://video.example/watch")

    def test_extractor_blocks_private_dns(self):
        with providers.yt_dlp.YoutubeDL({"cachedir": False}) as ydl:
            ydl._request_director = ydl.build_request_director([providers.PublicRH])
            with patch("socket.getaddrinfo", return_value=[(0, 0, 0, "", ("127.0.0.1", 443))]) as dns:
                with self.assertRaises(providers.yt_dlp.networking.exceptions.RequestError):
                    ydl.urlopen("https://video.example/watch")
                dns.assert_called_once()

    def test_platforms(self):
        for host, slug in (("youtu.be","youtube"), ("www.douyin.com","douyin"), ("vimeo.com","vimeo"),
                           ("x.com","twitter"), ("xhslink.com","xiaohongshu"), ("m.tiktok.com","tiktok")):
            self.assertEqual(providers.detect_platform(host + "/abc")[0], slug)
        for url in (BV, URL, "b23.tv/a", "bili2233.cn/a"):
            self.assertTrue(providers.is_bilibili_url(url))
        self.assertFalse(providers.is_bilibili_url("evilbilibili.com"))
        for url in ("localhost","127.0.0.1","192.168.1.1","file:///tmp/x","http://me:pw@example.com",
                    "http://[::1]", "http://127.1", "https://x.local", "x.internal", "https://169.254.1.1",
                    "https://example.com\\bad", "https://example.com/\nx", "http://224.0.0.1"):
            with self.assertRaises(ValueError, msg=url):
                providers.validate_public_url(url)

    def test_jumps(self):
        self.assertEqual(providers.build_jump_url(META, 2), URL+"&t=2")
        for platform, path, expected in (
            ("youtube","youtube.com/watch?v=abc&t=9","youtube.com/watch?v=abc&t=3723s"),
            ("youtube","youtu.be/abc","youtu.be/abc?t=3723s"),
            ("vimeo","vimeo.com/1","vimeo.com/1#t=3723s"),
            ("twitch","twitch.tv/videos/1","twitch.tv/videos/1?t=1h2m3s"),
            ("douyin","douyin.com/a","douyin.com/a")):
            meta = META.model_copy(update=dict(platform=platform, url="https://"+path))
            self.assertEqual(providers.build_jump_url(meta, 3723.7), "https://"+expected)

    def test_parsers(self):
        cues = providers.parse_vtt("WEBVTT\n\n00:00.000 --> 00:01.000\nA <c>B</c>\n\n"
                                   "00:01.000 --> 00:02.000 align:start\nB\n<00:01.200>C &amp; D\n\n"
                                   "00:02.000 --> 00:03.000\nC &amp; D")
        self.assertEqual([c.text for c in cues], ["A B", "C & D"])
        seg = providers.parse_json3({"events":[{"tStartMs":500,"dDurationMs":1200,
                                    "segs":[{"utf8":"Hi "},{"utf8":"there"}]}]})[0]
        self.assertEqual((seg.start, seg.end, seg.text), (.5, 1.7, "Hi there"))

    async def test_generic(self):
        cfg = config.AppConfig()
        cfg.network.proxy = "http://localhost:8080"
        url = "https://youtu.be/abc"
        info = dict(id="abc", title="Title", thumbnail="https://i.ytimg.com/a", duration=5,
                    subtitles={"en":[dict(ext="srt", data="1\n00:00:01,000 --> 00:00:02,000\nHi")]},
                    automatic_captions={"zh-Hans":[dict(ext="json3", data='{"events":[{"segs":[{"utf8":"ZH"}]}]}')]})
        with patch.object(providers.yt_dlp, "YoutubeDL") as factory:
            ydl = factory.return_value.__enter__.return_value
            ydl.extract_info.return_value = info
            meta = await providers.fetch_video_meta(url, None, cfg)
            self.assertEqual(factory.call_args.args[0]["proxy"], cfg.network.proxy)
            self.assertEqual((meta.bvid, meta.platform, meta.title), ("yt_abc", "youtube", "Title"))
            self.assertTrue(meta.cover_proxy_url.startswith("/api/proxy/image?"))
            self.assertEqual((await providers.fetch_subtitles(meta, cfg))[0].text, "ZH")
            info["automatic_captions"] = {}
            self.assertEqual((await providers.fetch_subtitles(meta, cfg))[0].text, "Hi")
            info.update(thumbnail="https://unknown.example/a", id="../bad"*20)
            other = await providers.fetch_video_meta(url, None, cfg)
            self.assertEqual(other.cover_proxy_url, "")
            self.assertRegex(other.bvid, r"^[\w-]{1,48}$")
            await providers.download_video_for_frames(meta, Path(__file__).parent, cfg)
            self.assertTrue(all("height<=480" in fmt for fmt in factory.call_args.args[0]["format"].split("/")))
        with patch.object(bili, "fetch_video_meta", return_value=META) as fetch:
            await providers.fetch_video_meta(BV, None, cfg)
            fetch.assert_awaited_with(bili.ROOT+"video/"+BV, None, "")
            cfg.network.proxy_bypass_bilibili = False
            await providers.fetch_video_meta(BV, None, cfg)
            self.assertEqual(fetch.call_args.kwargs["proxy"], cfg.network.proxy)


class Media(unittest.IsolatedAsyncioTestCase):
    async def test_live_stream(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent))
        self.enterContext(patch.object(config, "DATA_DIR", Path(tmp)))
        storage.init_db()
        tid = storage.create_task(META, REQ).id
        body = (await events(tid)).body_iterator
        self.assertEqual(json.loads((await anext(body))[6:])["status"], "queued")
        manager.log(tid, "subtitle", 12, "字幕", status="running")
        manager.log(tid, "failed", 12, "错误", "error", status="failed", error="错误")
        self.assertEqual(json.loads((await anext(body))[6:])["message"], "字幕")
        self.assertEqual(json.loads((await anext(body))[6:])["status"], "failed")
        with self.assertRaises(StopAsyncIteration):
            await anext(body)
        self.assertNotIn(tid, manager.subscribers)

    async def test_redirects(self):
        original = httpx.AsyncClient
        def redirect(req):
            if req.url.host == "b23.tv":
                dest = URL if req.url.path == "/ok" else "http://127.0.0.1/"
                return httpx.Response(302, headers={"Location":dest})
            self.assertEqual(req.url.host, "www.bilibili.com")
            return httpx.Response(200)
        def create(**kwargs):
            return original(transport=httpx.MockTransport(redirect), **kwargs)
        with patch.object(httpx, "AsyncClient", side_effect=create):
            self.assertEqual(await bili.parse_bilibili_url("b23.tv/ok"), (BV, None, 2))
            with self.assertRaises(ValueError):
                await bili.parse_bilibili_url("b23.tv/bad")

    async def test_meta(self):
        def view(req):
            self.assertEqual(req.headers["cookie"], "SESSDATA=test")
            if req.url.path.endswith("tags"):
                return httpx.Response(200, json={"data":[{"tag_name":"Python"}]})
            self.assertEqual(req.url.params["aid"], "123")
            return httpx.Response(200, json={"data":dict(
                bvid=BV, aid=123, owner={"name":"Up"}, pic="https://i.hdslb.com/a.jpg",
                title="测试", pages=[dict(page=i, cid=11*i, duration=2*i, part=str(i)) for i in (1,2)])})
        session = bili.client("test")
        await session.aclose()
        mock = httpx.AsyncClient(transport=httpx.MockTransport(view), cookies=session.cookies)
        with patch.object(bili, "client", return_value=mock):
            meta = await bili.fetch_video_meta("bilibili.com/video/av123", 2, "test")
        self.assertEqual((meta.cid, meta.duration, meta.tags), (22, 4, ["Python"]))
        self.assertTrue(meta.cover_proxy_url.endswith("https%3A%2F%2Fi.hdslb.com%2Fa.jpg"))

    async def test_url(self):
        self.assertEqual(await bili.parse_bilibili_url(URL), (BV, None, 2))
        self.assertEqual(await bili.parse_bilibili_url("bilibili.com/video/av123/"), (None, 123, 1))
        for bad in ("https://evilbilibili.com/video/"+BV, URL+"foo", "xyz"):
            with self.assertRaises(ValueError):
                await bili.parse_bilibili_url(bad)

    async def test_subtitles(self):
        images = {k: "https://i.hdslb.com/" + "a"*32 + ".png" for k in ("img_url","sub_url")}
        subs = [{"lan":"en","subtitle_url":"//i.hdslb.com/en"},{"lan":"zh","subtitle_url":"//i.hdslb.com/zh"}]
        async def request(req):
            if req.url.path.endswith("nav"):
                return httpx.Response(200, json={"data":{"wbi_img":images}})
            if req.url.path.endswith("v2"):
                self.assertEqual(len(req.url.params["w_rid"]), 32)
                return httpx.Response(200, json={"data":{"subtitle":{"subtitles":subs}}})
            self.assertEqual(req.url.path, "/zh")
            return httpx.Response(200, json={"body":[{"from":1,"to":2,"content":"你好"}]})
        with patch.object(bili, "client", return_value=httpx.AsyncClient(transport=httpx.MockTransport(request))):
            self.assertEqual((await bili.fetch_subtitles(META))[0].text, "你好")
        self.assertEqual(bili.parse_srt("1\n00:00:01,000 --> 00:00:02,000\nHi\n")[0].start, 1)

    async def test_audio(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            folder = Path(tmp)
            audio = folder / "tone.wav"
            await ffmpeg("-f", "lavfi", "-i", "sine=frequency=400:duration=1", audio)
            replies = [httpx.Response(422), httpx.Response(200,json={"text":"测试"})]
            async def handler(req):
                self.assertIn(b"verbose_json" if len(replies)==2 else b"\r\njson\r\n", req.content)
                return replies.pop(0)
            client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
            with patch("backend.audio_asr.httpx.AsyncClient", return_value=client):
                segments = await transcribe_audio(audio, folder, ASRConfig(api_key="test"), LLMConfig())
            self.assertAlmostEqual(segments[0].end, 1, delta=.15)
            self.assertFalse(replies)

    async def test_frames(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            folder = Path(tmp)
            for i, x in enumerate([10, 10, 100, 10]):
                im = Image.new("RGB", (160, 90))
                ImageDraw.Draw(im).rectangle((x, 10, x+40, 80), fill="white")
                im.save(folder / f"{i}.png")
            video = folder / "sample.mp4"
            await ffmpeg("-framerate", 1, "-i", folder / "%d.png", "-r", 10, "-pix_fmt", "yuv420p", video)
            frames = await vision.extract_keyframes(video, folder, "123456789abc", META, 4, .05)
            self.assertEqual(len(frames), 2)
            self.assertTrue(all((folder / f.filename).is_file() for f in frames))
            with patch.object(vision, "AsyncOpenAI", side_effect=RuntimeError("unsupported")):
                result, warnings = await vision.analyze_keyframes(frames, folder, META, [],
                                                                  VisionConfig(), LLMConfig(api_key="test"))
            self.assertTrue(warnings and result[0].title)
