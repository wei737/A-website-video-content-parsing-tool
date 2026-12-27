from pathlib import Path
from threading import RLock
from urllib.parse import urlsplit

from .models import AppConfig, ConfigResponse

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
_lock = RLock()


def preset(name, base, model):
    return dict(name=name, base_url=base, model=model)


QWEN = "https://dashscope.aliyuncs.com/compatible-mode/v1"
OPENAI = "https://api.openai.com/v1"
LOCAL = "http://localhost:11434/v1"
SF = "https://api.siliconflow.cn/v1"
MULTI = [
    preset("OpenAI", OPENAI, "gpt-4o-mini"),
    preset("通义千问 DashScope", QWEN, "qwen-vl-max"),
    preset("硅基流动 SiliconFlow", SF, "Qwen/Qwen2.5-VL-72B-Instruct"),
    preset("智谱 GLM", "https://open.bigmodel.cn/api/paas/v4", "glm-4v-plus"),
    preset("Gemini OpenAI 兼容", "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.5-flash"),
    preset("Ollama 本地", LOCAL, "llava"),
]
PRESETS = {
    "llm": [preset("DeepSeek", "https://api.deepseek.com/v1", "deepseek-chat"),
            preset("Qwen", QWEN, "qwen-plus"), *MULTI],
    "vision": MULTI,
    "asr": [preset("SiliconFlow", SF, "FunAudioLLM/SenseVoiceSmall"),
            preset("OpenAI", OPENAI, "whisper-1"),
            preset("Groq Whisper", "https://api.groq.com/openai/v1", "whisper-large-v3")],
}
SECRETS = {"llm": "api_key", "vision": "api_key", "asr": "api_key", "bilibili": "sessdata"}


def mask(value):
    if not value:
        return ""
    return ("sk-" if value.startswith("sk-") else "") + "****" + (value[-4:] if len(value) > 8 else "")


def load_config() -> AppConfig:
    path = DATA_DIR / "config.json"
    with _lock:
        return AppConfig.model_validate_json(path.read_bytes()) if path.exists() else AppConfig()


def masked_proxy(proxy):
    if "@" in proxy:
        return proxy.split("://", 1)[0] + "://****@" + proxy.rsplit("@", 1)[1]
    return proxy


def save_config(incoming: AppConfig) -> AppConfig:
    with _lock:
        old = load_config()
        cfg = incoming.model_copy(deep=True)
        if "network" not in incoming.model_fields_set:
            cfg.network = old.network
        elif cfg.network.proxy == masked_proxy(old.network.proxy):
            cfg.network.proxy = old.network.proxy
        for group, field in SECRETS.items():
            section = getattr(cfg, group)
            value = getattr(section, field)
            previous = getattr(getattr(old, group), field)
            if value == "__KEEP__" or (value and value == mask(previous)):
                setattr(section, field, previous)
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        temp = DATA_DIR / "config.json.tmp"
        temp.write_text(cfg.model_dump_json(indent=2), encoding="utf-8")
        temp.replace(DATA_DIR / "config.json")
        return cfg


def get_masked_config_response() -> ConfigResponse:
    cfg = load_config()
    cfg.network.proxy = masked_proxy(cfg.network.proxy)
    flags = {}
    for group, field in SECRETS.items():
        section = getattr(cfg, group)
        value = getattr(section, field)
        flags["has_sessdata" if group == "bilibili" else f"has_{group}_key"] = bool(value)
        setattr(section, field, mask(value))
    return ConfigResponse(**cfg.model_dump(), **flags, presets=PRESETS)


def credentials(section, main):
    source = main if getattr(section, "use_main_api", False) else section
    return source.base_url.rstrip("/"), source.api_key, section.model or source.model


def resolve_vision_credentials(cfg):
    return credentials(cfg.vision, cfg.llm)


def resolve_asr_credentials(cfg):
    return credentials(cfg.asr, cfg.llm)


def checked(base, key, model):
    parts = urlsplit(base)
    if (parts.scheme not in ("http", "https") or not parts.hostname or not model
            or parts.username is not None or parts.query or parts.fragment):
        raise ValueError("请检查 API 地址和模型名称")
    if not key and parts.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("请配置 API Key")
    return base, key or "local", model
