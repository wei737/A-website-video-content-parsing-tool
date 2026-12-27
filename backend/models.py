from typing import Literal

from pydantic import BaseModel, Field


class LLMConfig(BaseModel):
    provider: str = "deepseek"
    base_url: str = "https://api.deepseek.com/v1"
    api_key: str = ""
    model: str = "deepseek-chat"


class VisionConfig(BaseModel):
    enabled: bool = True
    use_main_api: bool = True
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    max_frames: int = Field(8, ge=2, le=20)
    scene_threshold: float = Field(.28, ge=.05, le=.9)


class ASRConfig(BaseModel):
    enabled: bool = True
    mode: Literal["api", "local"] = "api"
    use_main_api: bool = False
    base_url: str = "https://api.siliconflow.cn/v1"
    api_key: str = ""
    model: str = "FunAudioLLM/SenseVoiceSmall"
    language: str = "zh"


class BilibiliConfig(BaseModel):
    sessdata: str = Field("", pattern=r"^[^;\s]*$")


class SystemConfig(BaseModel):
    desktop_notify: bool = True
    browser_notify: bool = False


class NetworkConfig(BaseModel):
    proxy: str = Field("", pattern=r"^(?:(?:https?|socks5h?)://\S+)?$")
    proxy_bypass_bilibili: bool = True
    cookies_file: str = ""


class AppConfig(BaseModel):
    network: NetworkConfig = Field(default_factory=NetworkConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    vision: VisionConfig = Field(default_factory=VisionConfig)
    asr: ASRConfig = Field(default_factory=ASRConfig)
    bilibili: BilibiliConfig = Field(default_factory=BilibiliConfig)
    system: SystemConfig = Field(default_factory=SystemConfig)


class AutostartRequest(BaseModel):
    enabled: bool


class ConfigResponse(AppConfig):
    has_llm_key: bool
    has_vision_key: bool
    has_asr_key: bool
    has_sessdata: bool
    presets: dict


class ConfigTestRequest(BaseModel):
    target: Literal["llm", "vision", "asr"]
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    use_main_api: bool | None = None
    mode: Literal["api", "local"] | None = None


class VideoPreviewRequest(BaseModel):
    url: str = Field(min_length=1, max_length=4096)


DownloadMode = Literal["video", "audio"]
VideoQuality = Literal["best", "1080p", "720p", "480p"]
AudioFormat = Literal["mp3", "m4a"]


class CreateDownloadRequest(VideoPreviewRequest):
    page: int | None = Field(None, ge=1, le=100000)
    mode: DownloadMode = "video"
    quality: VideoQuality = "1080p"
    audio_format: AudioFormat = "mp3"


class DownloadJobItem(BaseModel):
    id: str
    url: str
    platform: str = "bilibili"
    platform_name: str = "B站"
    bvid: str = ""
    page: int = 1
    title: str = ""
    mode: DownloadMode
    quality: VideoQuality = "1080p"
    audio_format: AudioFormat = "mp3"
    status: Literal["queued", "running", "completed", "failed", "cancelled"] = "queued"
    progress: int = Field(0, ge=0, le=100)
    message: str = ""
    filename: str = ""
    file_size: int = 0
    download_url: str = ""
    error: str = ""
    created_at: str
    updated_at: str


class VideoPageItem(BaseModel):
    page: int
    cid: int
    part: str
    duration: int


class VideoMeta(BaseModel):
    platform: str = "bilibili"
    platform_name: str = "B站"
    bvid: str
    aid: int | None = None
    cid: int | None = None
    page: int = 1
    url: str
    title: str
    description: str = ""
    uploader: str = ""
    duration: int = 0
    cover_url: str = ""
    cover_proxy_url: str = ""
    tags: list[str] = []
    pages: list[VideoPageItem] = []


class TranscriptSegment(BaseModel):
    start: float
    end: float
    text: str


class KeyframeItem(BaseModel):
    index: int
    timestamp: float
    time_str: str
    filename: str
    url: str
    jump_url: str
    title: str = ""
    description: str = ""
    extracted_text: str = ""
    is_important: bool = True


class ChapterItem(BaseModel):
    time_sec: int
    time_str: str
    title: str
    summary: str
    jump_url: str


Detail = Literal["brief", "standard", "deep"]


class CreateTaskRequest(VideoPreviewRequest):
    page: int | None = Field(None, ge=1, le=100000)
    detail_level: Detail = "standard"
    enable_audio: bool = True
    enable_vision: bool = True
    force_asr: bool = False
    max_frames: int | None = Field(None, ge=2, le=20)
    force_refresh: bool = False


class TaskLogItem(BaseModel):
    stage: str
    progress: int
    message: str
    level: Literal["info", "warn", "error", "done"] = "info"
    timestamp: str


class TaskSummaryItem(BaseModel):
    platform: str = "bilibili"
    id: str
    bvid: str
    page: int
    url: str
    title: str
    uploader: str
    duration: int
    cover_proxy_url: str
    status: Literal["queued", "running", "completed", "failed", "cancelled"] = "queued"
    progress: int = Field(0, ge=0, le=100)
    stage: str = "parsing"
    tldr: str = ""
    detail_level: Detail = "standard"
    has_vision: bool = False
    transcript_source: Literal["", "subtitle", "asr", "none"] = ""
    created_at: str
    updated_at: str


class TaskDetail(TaskSummaryItem):
    error: str = ""
    meta: VideoMeta
    options: CreateTaskRequest
    logs: list[TaskLogItem] = []
    transcript: list[TranscriptSegment] = []
    keyframes: list[KeyframeItem] = []
    chapters: list[ChapterItem] = []
    keywords: list[str] = []
    summary_md: str = ""
