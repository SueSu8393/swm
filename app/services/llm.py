"""可配置大模型客户端（OpenAI 兼容协议）。

设计目标：
- 不新增第三方依赖，使用标准库 urllib 调用 /chat/completions；
- 配置优先级：SQLite app_settings > 环境变量 > 内置缺省值；
- API Key 只写不读，接口返回时仅给出掩码提示；
- 同时兼容 DeepSeek / 通义千问 / Moonshot / 智谱 / OpenAI / Ollama 等
  OpenAI 兼容服务。
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import Any

from .. import db

# provider id -> 预设（前端也使用该列表）
PRESETS: dict[str, dict[str, Any]] = {
    "deepseek": {
        "label": "DeepSeek",
        "short_label": "DeepSeek",
        "tag": "深度求索",
        "mark": "DS",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "models": ["deepseek-chat", "deepseek-reasoner"],
    },
    "dashscope": {
        "label": "通义千问 · DashScope",
        "short_label": "通义千问",
        "tag": "阿里云百炼",
        "mark": "Qw",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "models": ["qwen-plus", "qwen-max", "qwen-turbo", "qwen-long"],
    },
    "moonshot": {
        "label": "Moonshot",
        "short_label": "Moonshot",
        "tag": "月之暗面 Kimi",
        "mark": "KM",
        "base_url": "https://api.moonshot.cn/v1",
        "model": "moonshot-v1-8k",
        "models": ["moonshot-v1-8k", "moonshot-v1-32k", "moonshot-v1-128k"],
    },
    "zhipu": {
        "label": "智谱 GLM",
        "short_label": "智谱 GLM",
        "tag": "智谱 AI",
        "mark": "GLM",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-4-flash",
        "models": ["glm-4-flash", "glm-4-plus", "glm-4-air"],
    },
    "openai": {
        "label": "OpenAI",
        "short_label": "OpenAI",
        "tag": "GPT 系列模型",
        "mark": "OA",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "models": ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini"],
    },
    "ollama": {
        "label": "Ollama · 本地",
        "short_label": "Ollama 本地",
        "tag": "本地推理 · 可免 Key",
        "mark": "OL",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen2.5:7b",
        "models": ["qwen2.5:7b", "llama3.1:8b", "deepseek-r1:7b"],
    },
    "custom": {
        "label": "自定义 · OpenAI 兼容",
        "short_label": "自定义",
        "tag": "任意兼容端点",
        "mark": "+",
        "base_url": "",
        "model": "",
        "models": [],
    },
}

SETTING_KEYS = {
    "provider": "llm.provider",
    "base_url": "llm.base_url",
    "model": "llm.model",
    "api_key": "llm.api_key",
    "temperature": "llm.temperature",
    "max_tokens": "llm.max_tokens",
}

ENV_KEYS = {
    "provider": "SWM_LLM_PROVIDER",
    "base_url": "SWM_LLM_BASE_URL",
    "model": "SWM_LLM_MODEL",
    "api_key": "SWM_LLM_API_KEY",
    "temperature": "SWM_LLM_TEMPERATURE",
    "max_tokens": "SWM_LLM_MAX_TOKENS",
}

DEFAULT_TEMPERATURE = 0.3
DEFAULT_MAX_TOKENS = 3072
MAX_PROMPT_CHARS = 24000


class LLMError(RuntimeError):
    """大模型调用失败（网络、鉴权、返回格式等）。"""


class LLMNotConfigured(LLMError):
    """尚未配置可用的模型服务。"""


def _env(name: str) -> str:
    return (os.getenv(name) or "").strip()


def _is_local(base_url: str) -> bool:
    lowered = (base_url or "").lower()
    return any(token in lowered for token in ("127.0.0.1", "localhost", "0.0.0.0", "::1"))


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _to_float(raw: Any, default: float) -> float:
    try:
        return _clamp(float(raw), 0.0, 2.0)
    except (TypeError, ValueError):
        return default


def _to_int(raw: Any, default: int) -> int:
    try:
        return int(max(16, min(32000, int(raw))))
    except (TypeError, ValueError):
        return default


def get_config() -> dict[str, Any]:
    """读取当前生效的大模型配置（含明文 Key，仅供服务端使用）。"""

    stored = db.get_settings()

    provider = stored.get(SETTING_KEYS["provider"]) or _env(ENV_KEYS["provider"]) or "deepseek"
    if provider not in PRESETS:
        provider = "custom"
    preset = PRESETS[provider]

    base_url = (
        stored.get(SETTING_KEYS["base_url"])
        or _env(ENV_KEYS["base_url"])
        or preset["base_url"]
    ).rstrip("/")
    model = stored.get(SETTING_KEYS["model"]) or _env(ENV_KEYS["model"]) or preset["model"]
    api_key = stored.get(SETTING_KEYS["api_key"]) or _env(ENV_KEYS["api_key"])
    temperature = _to_float(
        stored.get(SETTING_KEYS["temperature"]) or _env(ENV_KEYS["temperature"]),
        DEFAULT_TEMPERATURE,
    )
    max_tokens = _to_int(
        stored.get(SETTING_KEYS["max_tokens"]) or _env(ENV_KEYS["max_tokens"]),
        DEFAULT_MAX_TOKENS,
    )

    if stored.get(SETTING_KEYS["api_key"]) or stored.get(SETTING_KEYS["base_url"]):
        source = "database"
    elif _env(ENV_KEYS["api_key"]) or _env(ENV_KEYS["base_url"]):
        source = "environment"
    else:
        source = "default"

    return {
        "provider": provider,
        "label": preset["label"],
        "base_url": base_url,
        "model": model,
        "api_key": api_key,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "source": source,
        "local": _is_local(base_url),
        "configured": bool(api_key) or _is_local(base_url),
    }


def _mask_key(api_key: str) -> str:
    if not api_key:
        return ""
    if len(api_key) <= 8:
        return "•" * 8
    return f"{api_key[:3]}{'•' * 6}{api_key[-4:]}"


def public_presets() -> list[dict[str, Any]]:
    """服务商预设的公开视图；不包含任何凭据，可供设置页与旧工作台共用。"""

    return [
        {
            "id": key,
            "label": value["label"],
            "short_label": value["short_label"],
            "tag": value["tag"],
            "mark": value["mark"],
            "base_url": value["base_url"],
            "model": value["model"],
            "models": list(value["models"]),
        }
        for key, value in PRESETS.items()
    ]


def public_config() -> dict[str, Any]:
    """可安全返回给浏览器的配置视图。"""

    cfg = get_config()
    return {
        "provider": cfg["provider"],
        "label": cfg["label"],
        "base_url": cfg["base_url"],
        "model": cfg["model"],
        "temperature": cfg["temperature"],
        "max_tokens": cfg["max_tokens"],
        "source": cfg["source"],
        "local": cfg["local"],
        "configured": cfg["configured"],
        "has_key": bool(cfg["api_key"]),
        "key_hint": _mask_key(cfg["api_key"]),
        "presets": public_presets(),
    }


def validate_base_url(base_url: str) -> str:
    candidate = (base_url or "").strip().rstrip("/")
    if not candidate:
        raise ValueError("请填写 Base URL")
    if not candidate.lower().startswith(("http://", "https://")):
        raise ValueError("Base URL 必须以 http:// 或 https:// 开头")
    if len(candidate) > 300 or re.search(r"[\s<>\"{}|\\^`]", candidate):
        raise ValueError("Base URL 不合法或过长")
    return candidate


def validate_model(model: str) -> str:
    candidate = (model or "").strip()
    if not candidate:
        raise ValueError("请填写模型名称")
    if len(candidate) > 120 or re.search(r"[\s<>\"{}|\\^`]", candidate):
        raise ValueError("模型名称不合法或过长")
    return candidate


def validate_api_key(api_key: str) -> str:
    candidate = (api_key or "").strip()
    if candidate and (len(candidate) > 400 or any(char.isspace() for char in candidate)):
        raise ValueError("API Key 格式不合法：不能包含空白字符，且长度不能超过 400")
    return candidate


def save_config(payload: dict[str, Any]) -> dict[str, Any]:
    """保存配置。api_key 为空表示保留原值，clear_key=True 表示清除。"""

    values: dict[str, str] = {}

    provider = str(payload.get("provider") or "").strip()
    if provider:
        if provider not in PRESETS:
            raise ValueError(f"未知的服务商：{provider}")
        values[SETTING_KEYS["provider"]] = provider

    if payload.get("base_url") is not None:
        values[SETTING_KEYS["base_url"]] = validate_base_url(str(payload.get("base_url")))

    if payload.get("model") is not None:
        values[SETTING_KEYS["model"]] = validate_model(str(payload.get("model")))

    if payload.get("api_key") is not None:
        api_key = validate_api_key(str(payload.get("api_key")))
        if api_key:
            values[SETTING_KEYS["api_key"]] = api_key
    if payload.get("clear_key"):
        values[SETTING_KEYS["api_key"]] = ""

    if payload.get("temperature") is not None:
        values[SETTING_KEYS["temperature"]] = str(_to_float(payload["temperature"], DEFAULT_TEMPERATURE))
    if payload.get("max_tokens") is not None:
        values[SETTING_KEYS["max_tokens"]] = str(_to_int(payload["max_tokens"], DEFAULT_MAX_TOKENS))

    # 存一份 provider 预设，兼容后续扩展（当前由 PRESETS 提供缺省值）
    db.set_settings(values)
    return public_config()


def preview_config(payload: dict[str, Any]) -> dict[str, Any]:
    """把表单草稿合并到当前生效配置，仅用于连通性测试，不写入 SQLite。"""

    cfg = dict(get_config())
    provider = str(payload.get("provider") or "").strip()
    if provider:
        if provider not in PRESETS:
            raise ValueError(f"未知的服务商：{provider}")
        cfg["provider"] = provider
        cfg["label"] = PRESETS[provider]["label"]
    if payload.get("base_url") is not None:
        cfg["base_url"] = validate_base_url(str(payload.get("base_url")))
    if payload.get("model") is not None:
        cfg["model"] = validate_model(str(payload.get("model")))
    if payload.get("api_key") is not None:
        api_key = validate_api_key(str(payload.get("api_key")))
        if api_key:
            cfg["api_key"] = api_key
    if payload.get("clear_key"):
        cfg["api_key"] = ""
    if payload.get("temperature") is not None:
        cfg["temperature"] = _to_float(payload["temperature"], cfg["temperature"])
    if payload.get("max_tokens") is not None:
        cfg["max_tokens"] = _to_int(payload["max_tokens"], cfg["max_tokens"])
    cfg["local"] = _is_local(cfg["base_url"])
    cfg["configured"] = bool(cfg["api_key"]) or cfg["local"]
    cfg["source"] = "draft"
    return cfg


def _extract_error(raw: bytes) -> str:
    text = raw.decode("utf-8", errors="replace").strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return text[:500] or "未知错误"
    error = data.get("error") if isinstance(data, dict) else None
    if isinstance(error, dict):
        return str(error.get("message") or error.get("type") or error)[:500]
    if isinstance(error, str):
        return error[:500]
    return text[:500]


def _request_chat(
    cfg: dict[str, Any],
    messages: list[dict[str, str]],
    *,
    temperature: float | None,
    max_tokens: int | None,
    timeout: float,
) -> str:
    joined = "\n".join(message.get("content", "") for message in messages)
    if len(joined) > MAX_PROMPT_CHARS:
        raise LLMError("输入内容过长，请精简后再试（上限约 24000 字符）。")

    url = cfg["base_url"].rstrip("/")
    if not url.endswith("/chat/completions"):
        url = f"{url}/chat/completions"
    body = {
        "model": cfg["model"],
        "messages": messages,
        "temperature": cfg["temperature"] if temperature is None else _clamp(temperature, 0.0, 2.0),
        "max_tokens": cfg["max_tokens"] if max_tokens is None else _to_int(max_tokens, cfg["max_tokens"]),
        "stream": False,
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "swm-m01/1.0",
        },
    )
    if cfg["api_key"]:
        request.add_header("Authorization", f"Bearer {cfg['api_key']}")

    raw = b""
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        detail = _extract_error(exc.read())
        raise LLMError(f"模型服务返回 {exc.code}：{detail}") from exc
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, TimeoutError):
            raise LLMError("模型服务超时，请检查网络或稍后重试。") from exc
        raise LLMError(f"无法连接模型服务：{reason}") from exc
    except TimeoutError as exc:
        raise LLMError("模型服务超时，请检查网络或稍后重试。") from exc

    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LLMError("模型返回内容无法解析为 JSON。") from exc

    choices = data.get("choices") or []
    if not choices:
        raise LLMError("模型未返回 choices，请检查模型名称与接口地址。")

    message = choices[0].get("message") or {}
    content = message.get("content")
    if isinstance(content, list):  # 兼容多段 content
        content = "".join(
            part.get("text", "") if isinstance(part, dict) else str(part) for part in content
        )
    content = (content or "").strip()
    if not content:
        finish = choices[0].get("finish_reason")
        raise LLMError(f"模型返回空内容（finish_reason={finish}）。")
    return content


def chat(
    messages: list[dict[str, str]],
    *,
    temperature: float | None = None,
    max_tokens: int | None = None,
    timeout: float = 90.0,
) -> str:
    """调用 OpenAI 兼容的 chat/completions，返回文本内容。"""

    cfg = get_config()
    if not cfg["configured"]:
        raise LLMNotConfigured("尚未配置大模型 API Key，可在「配置大模型」中填写。")
    return _request_chat(
        cfg,
        messages,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
    )


def test_connection(draft: dict[str, Any] | None = None) -> dict[str, Any]:
    """最小成本连通性测试。

    ``draft`` 是设置页尚未保存的表单内容：只用于本次测试，不会写入数据库。
    不传时测试当前已保存并生效的配置（旧工作台保持原有行为）。
    """

    cfg = preview_config(draft) if draft is not None else get_config()
    if not cfg["configured"]:
        raise LLMNotConfigured("尚未配置 API Key，无法测试连接。")

    started = time.perf_counter()
    reply = _request_chat(
        cfg,
        [
            {"role": "system", "content": "你是连通性测试助手，只回复 OK。"},
            {"role": "user", "content": "ping"},
        ],
        temperature=0,
        max_tokens=16,
        timeout=30.0,
    )
    return {
        "ok": True,
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "model": cfg["model"],
        "base_url": cfg["base_url"],
        "provider": cfg["provider"],
        "message": reply[:200],
    }


def extract_json(text: str) -> dict[str, Any]:
    """从模型输出中提取第一个 JSON 对象，容忍代码块与前后说明。"""

    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        first_newline = cleaned.find("\n")
        if first_newline > 0:
            cleaned = cleaned[first_newline + 1 :]
        if cleaned.rstrip().endswith("```"):
            cleaned = cleaned.rstrip()[:-3]
        cleaned = cleaned.strip()

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        raise LLMError("模型没有返回 JSON 对象，请重试或更换模型。")

    candidate = cleaned[start : end + 1]
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise LLMError(f"模型返回的 JSON 不合法：{exc.msg}（位置 {exc.pos}）") from exc
    if not isinstance(data, dict):
        raise LLMError("模型返回的 JSON 不是对象。")
    return data
