"""本体智能体：以 DeepSeek Harness 为运行时，把一段话或数据结构插入当前本体库。

设计要点：
- 推理运行时是真实的 ``dsh --profile headless``；模型、Base URL 与 API Key
  由本模块的配置决定，通过临时 profile patch 注入，不写入仓库或命令行；
- 智能体只承担「阅读现有词汇 → 输出新增实体 JSON」这一步，不直接接触数据库；
- 返回的 JSON 会在服务端做标识清洗、引用解析、去重与 OWL 规范化，然后才写入 SQLite；
- 关键材料（运行时、Prompt、patch）只含模型名与 Base URL，API Key 仅通过子进程环境变量传递。
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from .. import db
from ..config import BASE_DIR
from . import llm, owl
from . import ontology as ontology_service

SETTING_KEYS = {
    "base_url": "ontology_agent.base_url",
    "model": "ontology_agent.model",
    "api_key": "ontology_agent.api_key",
}

DEFAULT_BASE_URL = "https://api.deepseek.com/v1"
DEFAULT_MODEL = "deepseek-chat"
MAX_INSTRUCTION_CHARS = 12000
DEFAULT_TIMEOUT = 180.0
ENV_API_KEY = "SWM_AGENT_API_KEY"
RUNTIME_LABEL = "DeepSeek Harness"

ENTITY_KEYS = ("classes", "object_properties", "data_properties", "individuals")
TYPE_LABELS = {
    "classes": "概念类",
    "object_properties": "对象属性",
    "data_properties": "数据属性",
    "individuals": "个体",
}
_ALLOWED_CHARACTERISTICS = set(owl.CHARACTERISTIC_URIS)
_ALLOWED_DATATYPES = set(owl.DATATYPES)
_DATATYPE_ALIASES = {
    "string": "xsd:string",
    "text": "xsd:string",
    "文本": "xsd:string",
    "字符串": "xsd:string",
    "int": "xsd:integer",
    "integer": "xsd:integer",
    "long": "xsd:long",
    "整数": "xsd:integer",
    "number": "xsd:decimal",
    "float": "xsd:float",
    "double": "xsd:double",
    "decimal": "xsd:decimal",
    "小数": "xsd:decimal",
    "数值": "xsd:decimal",
    "金额": "xsd:decimal",
    "数量": "xsd:integer",
    "bool": "xsd:boolean",
    "boolean": "xsd:boolean",
    "布尔": "xsd:boolean",
    "date": "xsd:date",
    "日期": "xsd:date",
    "datetime": "xsd:dateTime",
    "dateTime": "xsd:dateTime",
    "时间": "xsd:dateTime",
}

# 这些工具行在 headless 组合中存在；纯抽取任务不需要工具，关闭后既避免副作用也减少上下文。
_DISABLED_TOOL_ROWS = (
    "tool-bash",
    "tool-pwsh",
    "tool-jobs",
    "tool-fs",
    "tool-fs-search",
    "tool-skill",
    "tool-agent-team",
    "tool-subagent-control",
    "tool-subagent",
    "tool-subagent-fork",
    "tool-workflow",
    "tool-todo",
    "tool-goal",
    "tool-web",
)


class OntologyAgentError(RuntimeError):
    """智能体运行、返回解析或写库失败。"""


class OntologyAgentNotConfigured(OntologyAgentError):
    """尚未配置可用的大模型 API Key。"""


# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------
def _mask_key(api_key: str) -> str:
    if not api_key:
        return ""
    if len(api_key) <= 8:
        return "•" * 8
    return f"{api_key[:3]}{'•' * 6}{api_key[-4:]}"


def _default_install_dir() -> str:
    local = os.environ.get("LOCALAPPDATA") or os.environ.get("APPLOCALDATA") or ""
    if local:
        candidate = (
            Path(local)
            / "Programs"
            / "DeepSeek Harness"
            / "resources"
            / "app.asar"
            / "dsh"
            / "node_modules"
            / "@deepseek-ai"
            / "dsh"
        )
        if sys.platform == "win32":
            return str(candidate)
    return ""


def _default_node_executable() -> str:
    local = os.environ.get("LOCALAPPDATA") or os.environ.get("APPLOCALDATA") or ""
    if local and sys.platform == "win32":
        return str(Path(local) / "Programs" / "DeepSeek Harness" / "DeepSeek Harness.exe")
    return ""


def runtime_info() -> dict[str, Any]:
    """返回 DeepSeek Harness 运行时位置与可用性（不启动进程）。"""

    install_dir = (
        os.environ.get("SWM_DSH_INSTALL_DIR")
        or os.environ.get("DSH_INSTALL_DIR")
        or _default_install_dir()
    )
    node_exe = (
        os.environ.get("SWM_DSH_NODE_EXECUTABLE")
        or os.environ.get("DSH_NODE_EXECUTABLE")
        or _default_node_executable()
    )
    home = os.environ.get("SWM_DSH_HOME") or str(BASE_DIR / "data" / "ontology-agent" / "dsh-home")
    bin_path = str(Path(install_dir) / "lib" / "bin.js") if install_dir else ""
    # 打包在 app.asar 里的文件对普通文件 API 不可见，因此以可执行的宿主程序是否存在为准。
    packaged = bool(node_exe and Path(node_exe).is_file() and bin_path)
    plain_dsh = shutil.which("dsh") if not packaged else None
    return {
        "label": RUNTIME_LABEL,
        "available": bool(packaged or plain_dsh),
        "mode": "electron-node" if packaged else ("dsh" if plain_dsh else ""),
        "node_executable": node_exe if packaged else (plain_dsh or ""),
        "install_dir": install_dir,
        "bin_path": bin_path,
        "home": home,
    }


def get_config() -> dict[str, Any]:
    """读取生效配置：本体智能体专用设置优先，缺省时复用平台的大模型配置。"""

    stored = db.get_settings()
    shared = llm.get_config()
    dedicated_key = stored.get(SETTING_KEYS["api_key"], "")
    env_key = (os.environ.get("SWM_ONTOLOGY_AGENT_API_KEY") or "").strip()
    base_url = (stored.get(SETTING_KEYS["base_url"]) or shared["base_url"] or DEFAULT_BASE_URL).rstrip("/")
    model = stored.get(SETTING_KEYS["model"]) or shared["model"] or DEFAULT_MODEL
    if dedicated_key:
        api_key, source = dedicated_key, "dedicated"
    elif env_key:
        api_key, source = env_key, "environment"
    elif shared["api_key"]:
        api_key, source = shared["api_key"], "shared"
    else:
        api_key, source = "", "none"
    return {
        "base_url": base_url,
        "model": model,
        "api_key": api_key,
        "configured": bool(api_key),
        "source": source,
        "runtime": runtime_info(),
    }


def public_config() -> dict[str, Any]:
    cfg = get_config()
    return {
        "base_url": cfg["base_url"],
        "model": cfg["model"],
        "configured": cfg["configured"],
        "has_key": bool(cfg["api_key"]),
        "key_hint": _mask_key(cfg["api_key"]),
        "source": cfg["source"],
        "runtime": {
            "label": cfg["runtime"]["label"],
            "available": cfg["runtime"]["available"],
            "mode": cfg["runtime"]["mode"],
        },
    }


def _validate_base_url(value: str) -> str:
    candidate = (value or "").strip().rstrip("/")
    if not candidate:
        raise ValueError("请填写模型服务的 Base URL")
    if not candidate.lower().startswith(("http://", "https://")):
        raise ValueError("Base URL 必须以 http:// 或 https:// 开头")
    if len(candidate) > 300 or re.search(r"[\s<>\"{}|\\^`]", candidate):
        raise ValueError("Base URL 不合法或过长")
    return candidate


def save_config(payload: dict[str, Any]) -> dict[str, Any]:
    """保存专用配置。``api_key`` 留空表示保留原值；``clear_key`` 清除专用 Key。"""

    values: dict[str, str] = {}
    if payload.get("base_url") is not None:
        values[SETTING_KEYS["base_url"]] = _validate_base_url(str(payload.get("base_url")))
    if payload.get("model") is not None:
        model = str(payload.get("model")).strip()
        if not model:
            raise ValueError("请填写模型名称")
        if len(model) > 120 or re.search(r"[\s<>\"{}|\\^`]", model):
            raise ValueError("模型名称不合法")
        values[SETTING_KEYS["model"]] = model
    if payload.get("api_key") is not None:
        api_key = str(payload.get("api_key")).strip()
        if api_key:
            if len(api_key) > 400 or re.search(r"\s", api_key):
                raise ValueError("API Key 格式不合法")
            values[SETTING_KEYS["api_key"]] = api_key
    if payload.get("clear_key"):
        values[SETTING_KEYS["api_key"]] = ""
    db.set_settings(values)
    return public_config()


# ---------------------------------------------------------------------------
# 样例
# ---------------------------------------------------------------------------
_SAMPLES: list[dict[str, str]] = [
    {
        "id": "hospital-care",
        "kind": "自然语言",
        "title": "智慧医院 · 慢病全程管理",
        "hint": "一段话描述业务场景，智能体抽取概念类、对象属性、数据属性与个体。",
        "content": (
            "某三甲医院开展心血管慢病全程管理。医院设有心内科、全科医学科和药学部，"
            "每个科室拥有多名医生；医生诊治患者，患者可以签约家庭医生团队，家庭医生团队由全科医生和健康管理师组成。"
            "每次就诊会产生门诊记录和处方，处方包含一种或多种药品。患者可能患有高血压、糖尿病等慢病，"
            "家庭医生定期随访并记录血压、血糖等指标。请据此生成本体草案并插入当前本体库。"
        ),
    },
    {
        "id": "ecommerce-order-json",
        "kind": "JSON 结构",
        "title": "电商订单 · 数据结构",
        "hint": "从嵌套 JSON 数据中识别实体、属性、对象关系与示例个体。",
        "content": json.dumps(
            {
                "orderId": "SO-20261220-0001",
                "status": "PAID",
                "createdAt": "2026-12-20T09:30:00+08:00",
                "customer": {
                    "customerId": "C10086",
                    "name": "王芳",
                    "level": "GOLD",
                    "phone": "138****8000",
                },
                "items": [
                    {
                        "skuId": "SKU-1001",
                        "productName": "智能养生壶",
                        "category": "厨房电器",
                        "quantity": 2,
                        "unitPrice": 299.00,
                        "discount": 20.00,
                    },
                    {
                        "skuId": "SKU-2048",
                        "productName": "有机绿茶",
                        "category": "食品饮料",
                        "quantity": 1,
                        "unitPrice": 88.00,
                        "discount": 0,
                    },
                ],
                "payment": {
                    "method": "WECHAT_PAY",
                    "amount": 666.00,
                    "paidAt": "2026-12-20T09:31:12+08:00",
                },
                "shipment": {
                    "warehouse": "华东一号仓",
                    "carrier": "顺丰速运",
                    "trackingNo": "SF1234567890",
                    "deliveredAt": None,
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
    },
    {
        "id": "research-project-csv",
        "kind": "CSV 表格",
        "title": "科研项目 · 二维表",
        "hint": "从表头与记录值推断类、数据属性、类型及代表性个体。",
        "content": (
            "项目编号,项目名称,负责人,依托单位,学科领域,项目类别,经费(万元),开始日期,结题日期,状态\n"
            "NSFC-2026-001,面向慢病管理的知识图谱构建,李敏,华东医科大学,计算机科学,面上项目,58.00,2026-01-01,2029-12-31,在研\n"
            "NSFC-2026-014,基于多模态数据的早期肿瘤筛查研究,周航,华东医科大学,临床医学,面上项目,72.50,2026-03-01,2029-12-31,在研\n"
            "SKL-2026-007,工业机器人柔性装配关键技术,陈涛,江南理工大学,机械工程,重点项目,120.00,2026-06-01,2030-05-31,在研\n"
            "SKL-2025-032,面向老龄社会的社区照护服务模式研究,赵宁,江南理工大学,社会学,青年项目,30.00,2025-09-01,2028-08-31,已结题"
        ),
    },
]

_SAMPLE_NOTE = (
    "请阅读以上样例并生成本体草案，插入当前本体库。"
    "如果样例包含表格或数据结构，请概括出稳定的概念类与关系，不要把每条记录都建成类。"
)


def samples() -> list[dict[str, str]]:
    return [dict(item, content=f"{item['content']}\n\n{_SAMPLE_NOTE}") for item in _SAMPLES]


# ---------------------------------------------------------------------------
# DeepSeek Harness 调用
# ---------------------------------------------------------------------------
def _prepare_dirs() -> dict[str, Path]:
    root = BASE_DIR / "data" / "ontology-agent"
    home = Path(os.environ.get("SWM_DSH_HOME") or (root / "dsh-home"))
    workspace = root / "workspace"
    runs = root / "runs"
    for path in (home, workspace, runs):
        path.mkdir(parents=True, exist_ok=True)
    return {"root": root, "home": home, "workspace": workspace, "runs": runs}


def _patch_entries(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    model = cfg["model"]
    entries: list[dict[str, Any]] = [
        {
            "id": "agent-default-model",
            "config": {"provider": "swm-agent", "model": model},
        },
        {
            "id": "system-prompt",
            "config": {
                "personaPrefix": "你是 DeepSeek Harness 驱动的本体工程智能体，只输出严谨、可校验的本体 JSON。"
            },
        },
        {
            "insert": [
                {
                    "id": "llm-pi-ai-swm-agent",
                    "name": "@deepseek-ai/dsh-llm-pi-ai/provider",
                    "config": {
                        "provider": "swm-agent",
                        "displayName": "SWM 本体智能体",
                        "apiKeyEnv": ENV_API_KEY,
                        "api": "openai-completions",
                        "baseURL": cfg["base_url"],
                        "models": [{"id": model, "name": model}],
                    },
                }
            ]
        },
        {"id": "session-title-llm", "disabled": True},
        {"id": "session-log-deepseek", "disabled": True},
    ]
    entries.extend({"id": tool_id, "disabled": True} for tool_id in _DISABLED_TOOL_ROWS)
    return entries


_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def _clean_output(text: str) -> str:
    return _ANSI_RE.sub("", text or "").strip()


def _concise_error(stderr: str, stdout: str, api_key: str) -> str:
    text = _clean_output(stderr)
    if api_key:
        text = text.replace(api_key, "***")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    preferred = [
        line
        for line in lines
        if line.startswith(("dsh:", "Error:", "error:", "Unhandled", "TypeError", "RangeError"))
        or "MISSING_CREDENTIAL" in line
        or "INVALID_CREDENTIAL" in line
    ]
    if preferred:
        detail = preferred[-1]
    elif lines:
        detail = lines[-1]
    else:
        detail = _clean_output(stdout.splitlines()[-1] if stdout.strip() else "") or "未知错误"
    return detail[:600]


def _run_dsh(task: str, cfg: dict[str, Any], *, timeout: float | None = None) -> str:
    """通过 stdin 把任务交给纯净的 headless DSH 会话，返回最终回复。"""

    runtime = runtime_info()
    if not runtime["available"]:
        raise OntologyAgentError(
            "未找到 DeepSeek Harness 运行时。请确认已安装 DeepSeek Harness，"
            "或通过 SWM_DSH_NODE_EXECUTABLE / SWM_DSH_INSTALL_DIR 指定节点可执行文件与安装目录。"
        )
    dirs = _prepare_dirs()
    patch_path = dirs["runs"] / f"patch-{uuid.uuid4().hex}.json"
    patch_path.write_text(json.dumps(_patch_entries(cfg), ensure_ascii=False, indent=2), encoding="utf-8")

    env = os.environ.copy()
    for key in ("DSH_PROFILE", "DSH_PROFILE_DIR", "DSH_SESSION_ID", "DSH_WEB_URL", "DSH_SHELL"):
        env.pop(key, None)
    env["DSH_HOME"] = str(dirs["home"])
    env[ENV_API_KEY] = cfg["api_key"]
    env["NO_COLOR"] = "1"
    if runtime["mode"] == "electron-node":
        env["ELECTRON_RUN_AS_NODE"] = "1"
        command = [
            runtime["node_executable"],
            runtime["bin_path"],
            "--profile",
            "headless",
            "--patch",
            str(patch_path),
            "--approval-policy",
            "never",
        ]
    else:
        command = [
            runtime["node_executable"],
            "--profile",
            "headless",
            "--patch",
            str(patch_path),
            "--approval-policy",
            "never",
        ]

    effective_timeout = timeout or float(os.environ.get("SWM_ONTOLOGY_AGENT_TIMEOUT", str(DEFAULT_TIMEOUT)))
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    try:
        completed = subprocess.run(
            command,
            input=task,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=effective_timeout,
            cwd=str(dirs["workspace"]),
            env=env,
            creationflags=creationflags,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise OntologyAgentError(f"智能体运行超时（{int(effective_timeout)} 秒），请简化输入或稍后重试。") from exc
    except OSError as exc:
        raise OntologyAgentError(f"无法启动 DeepSeek Harness 运行时：{exc}") from exc
    finally:
        try:
            patch_path.unlink(missing_ok=True)
        except OSError:
            pass

    if completed.returncode != 0:
        detail = _concise_error(completed.stderr or "", completed.stdout or "", cfg["api_key"])
        raise OntologyAgentError(f"DeepSeek Harness 运行失败（退出码 {completed.returncode}）：{detail}")
    output = _clean_output(completed.stdout or "")
    if not output:
        detail = _concise_error(completed.stderr or "", completed.stdout or "", cfg["api_key"])
        raise OntologyAgentError(f"DeepSeek Harness 没有返回内容：{detail}")
    return output


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------
def _compact_catalog(model: dict[str, Any]) -> str:
    def join(items: list[str]) -> str:
        return "；".join(items) if items else "（无）"

    classes = join([f"{item.get('id')}={item.get('label') or item.get('id')}" for item in model.get("classes") or []])
    objects = join(
        [
            f"{item.get('id')}={item.get('label') or item.get('id')}"
            f"（{','.join(item.get('domain') or []) or '?'}→{','.join(item.get('range') or []) or '?'}）"
            for item in model.get("object_properties") or []
        ]
    )
    data = join(
        [
            f"{item.get('id')}={item.get('label') or item.get('id')}"
            f"（{','.join(item.get('domain') or []) or '?'}→{item.get('range') or 'xsd:string'}）"
            for item in model.get("data_properties") or []
        ]
    )
    individuals = join(
        [
            f"{item.get('id')}={item.get('label') or item.get('id')}（{'/'.join(item.get('types') or []) or '?'}）"
            for item in model.get("individuals") or []
        ]
    )
    return (
        f"【已有概念类 {len(model.get('classes') or [])} 个】（id=标签）\n{classes}\n\n"
        f"【已有对象属性 {len(model.get('object_properties') or [])} 个】（id=标签（定义域→值域））\n{objects}\n\n"
        f"【已有数据属性 {len(model.get('data_properties') or [])} 个】（id=标签（定义域→值域））\n{data}\n\n"
        f"【已有个体 {len(model.get('individuals') or [])} 个】（id=标签（类型））\n{individuals}"
    )


_OUTPUT_EXAMPLE = {
    "summary": "一句话说明本次为当前本体库补充了什么",
    "classes": [
        {"id": "Disease", "label": "疾病", "comment": "对疾病这一概念的简要定义。", "parents": []},
        {"id": "ChronicDisease", "label": "慢病", "comment": "病程较长、需要长期管理的疾病。", "parents": ["Disease"]},
    ],
    "object_properties": [
        {
            "id": "diagnosedWith",
            "label": "确诊",
            "comment": "患者被确诊患有某种疾病。",
            "domain": ["Patient"],
            "range": ["Disease"],
        }
    ],
    "data_properties": [
        {
            "id": "hasDiseaseName",
            "label": "疾病名称",
            "comment": "疾病的规范名称。",
            "domain": ["Disease"],
            "range": "xsd:string",
            "functional": True,
        }
    ],
    "individuals": [
        {
            "id": "Hypertension",
            "label": "高血压",
            "comment": "一种常见慢病示例。",
            "types": ["ChronicDisease"],
            "assertions": [{"property": "hasDiseaseName", "value": "高血压"}],
        }
    ],
}


def build_prompt(detail: dict[str, Any], instruction: str) -> str:
    model = detail.get("ontology") or {}
    meta = model.get("meta") or {}
    stats = detail.get("stats") or {}
    catalog = _compact_catalog(model)
    example = json.dumps(_OUTPUT_EXAMPLE, ensure_ascii=False, indent=2)
    return f"""你是一名严谨的本体工程师，运行在 DeepSeek Harness 之上。你的唯一任务是：阅读目标本体库的现有词汇和用户提供的材料，提出可以插入当前本体库的**新增**类、对象属性、数据属性和个体。

# 目标本体库
名称：{meta.get('name') or '未命名本体库'}
前缀：{meta.get('prefix') or 'onto'}
命名空间：{meta.get('iri') or ''}
当前规模：概念类 {stats.get('classes', 0)}，对象属性 {stats.get('object_properties', 0)}，数据属性 {stats.get('data_properties', 0)}，个体 {stats.get('individuals', 0)}

{catalog}

# 用户材料（自然语言、JSON、CSV 或其他数据结构）
<<<MATERIAL
{instruction}
MATERIAL>>>

# 输出要求（必须严格遵守）
1. 只输出一个合法的 JSON 对象，不要输出 Markdown 代码围栏、解释、前后缀或任何额外文本。
2. JSON 顶层只能包含：summary、classes、object_properties、data_properties、individuals。四个实体数组都可以为空数组，但不能省略。
3. 只提出**新增**实体：id 不得与上面任何已有标识重复；不要重新定义已有类或属性，不要输出修改、删除或改名操作。
4. id 必须是稳定的英文标识：概念类用 UpperCamelCase，对象属性和数据属性用 lowerCamelCase；只允许字母、数字和下划线，且以字母或下划线开头。label 用简洁中文。
5. 每个新实体的 comment 用一句中文给出定义。父类、定义域、值域、个体类型必须引用「已有清单」或本次新增的合法 id；不确定时宁可为空，不要编造不存在的引用。
6. 对象属性表达类与类之间的关系，必须尽量给出 domain 和 range（概念类 id 数组）。数据属性表达类上的字面量字段，domain 是概念类 id 数组，range 只能是：xsd:string、xsd:boolean、xsd:integer、xsd:int、xsd:decimal、xsd:double、xsd:float、xsd:date、xsd:dateTime、xsd:time、xsd:anyURI、xsd:nonNegativeInteger、xsd:positiveInteger、xsd:long、rdf:langString 之一。functional 为布尔值。
7. 个体的 types 是概念类 id 数组；assertions 是可选数组，元素形如 {{"property":"数据或对象属性id","value":"字面量或个体id"}}。只从材料中明确出现的对象抽取个体。
8. 控制规模、保持简洁：概念类优先覆盖核心业务对象，建议不超过 12 个；对象属性不超过 10 个；数据属性不超过 15 个；个体不超过 8 个。材料信息不足时只输出有把握的部分。
9. 如果材料是嵌套 JSON、CSV 表格或数据库字段，请先抽象出实体类型及其关系，再为相应实体补充数据属性，不要把每条记录都建类，也不要把外键字段误当数据属性。
10. 如果材料与本体建模无关或无法抽取，返回空数组，并在 summary 中说明原因。summary 用一句中文概括本次新增内容。
11. 不要调用任何工具，不要访问文件、网络或执行命令；全部推理只基于本消息。

# 输出格式示例（仅示意结构，不要照抄内容）
{example}
"""


# ---------------------------------------------------------------------------
# 结构化结果清洗、引用解析与合并
# ---------------------------------------------------------------------------
def _text(value: Any, limit: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    return value.strip()[:limit]


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _norm(value: Any) -> str:
    return str(value or "").strip().lower()


def _label_map(entities: list[dict[str, Any]]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for entity in entities:
        for candidate in (entity.get("label"), entity.get("id")):
            key = _norm(candidate)
            if key:
                mapping.setdefault(key, str(entity.get("id")))
    return mapping


def _clean_id(value: Any, prefix: str) -> str:
    text = _text(value, 180)
    if not text:
        return ""
    text = text.strip("<>")
    if ":" in text and not text.startswith(("http://", "https://")):
        text = text.rsplit(":", 1)[-1]
    text = text.lstrip("#")
    text = re.sub(r"[^\w\u4e00-\u9fff.\-]", "_", text, flags=re.UNICODE)
    text = text.rstrip(".")
    if not text:
        return ""
    if not re.match(r"^[A-Za-z_\u4e00-\u9fff]", text):
        text = f"{prefix}_{text}"
    if len(text) > 160:
        text = text[:160].rstrip(".")
    if not re.match(r"^[A-Za-z_\u4e00-\u9fff][\w\u4e00-\u9fff.\-]*$", text):
        return ""
    return text


def _candidate_names(value: Any) -> list[str]:
    raw = _text(value, 200)
    if not raw:
        return []
    names = [raw]
    if ":" in raw and not raw.startswith(("http://", "https://")):
        names.append(raw.rsplit(":", 1)[-1])
    if "#" in raw:
        names.append(raw.rsplit("#", 1)[-1])
    names.append(raw.lstrip("#:"))
    return [name for name in dict.fromkeys(names) if name]


def _resolve_ref(value: Any, ids: set[str], labels: dict[str, str]) -> str:
    for name in _candidate_names(value):
        if name in ids:
            return name
        mapped = labels.get(_norm(name))
        if mapped and mapped in ids:
            return mapped
    return ""


def _resolve_many(value: Any, ids: set[str], labels: dict[str, str], *, exclude: str = "") -> list[str]:
    result: list[str] = []
    for item in _as_list(value):
        if not isinstance(item, (str, int)):
            continue
        resolved = _resolve_ref(item, ids, labels)
        if resolved and resolved != exclude and resolved not in result:
            result.append(resolved)
    return result


def _normalize_datatype(value: Any) -> str:
    raw = _text(value, 120)
    if raw in _ALLOWED_DATATYPES:
        return raw
    if raw.startswith(("xsd:", "rdf:")):
        return raw if raw in _ALLOWED_DATATYPES else "xsd:string"
    return _DATATYPE_ALIASES.get(raw.lower() if raw.isascii() else raw, _DATATYPE_ALIASES.get(raw, "xsd:string"))


def merge_proposal(
    model: dict[str, Any], proposal: dict[str, Any]
) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, str]], str]:
    """把模型草案清洗为合法的新增实体，返回 ``(新增实体, 跳过项, 摘要)``。

    该函数不修改 ``model``，也不写库，便于单独测试。
    """

    summary = _text(proposal.get("summary"), 500)
    skipped: list[dict[str, str]] = []

    def skip(type_key: str, raw_id: Any, reason: str) -> None:
        skipped.append(
            {
                "type": TYPE_LABELS[type_key],
                "id": _text(raw_id, 160),
                "reason": reason,
            }
        )

    base_classes = list(model.get("classes") or [])
    base_objects = list(model.get("object_properties") or [])
    base_data = list(model.get("data_properties") or [])
    base_individuals = list(model.get("individuals") or [])
    reserved: set[str] = {
        str(entity.get("id"))
        for group in (base_classes, base_objects, base_data, base_individuals)
        for entity in group
        if isinstance(entity, dict) and entity.get("id")
    }
    base_class_ids = {str(item.get("id")) for item in base_classes if item.get("id")}
    base_object_ids = {str(item.get("id")) for item in base_objects if item.get("id")}
    base_data_ids = {str(item.get("id")) for item in base_data if item.get("id")}

    new_classes: list[dict[str, Any]] = []
    class_raw: dict[str, dict[str, Any]] = {}
    for item in _as_list(proposal.get("classes")):
        if not isinstance(item, dict):
            skip("classes", "", "不是 JSON 对象")
            continue
        ident = _clean_id(item.get("id") or item.get("label"), "C")
        if not ident:
            skip("classes", item.get("id"), "缺少标识")
            continue
        if ident in reserved:
            skip("classes", ident, "标识已存在")
            continue
        label = _text(item.get("label") or item.get("name"), 120) or ident
        record = {
            "id": ident,
            "label": label,
            "comment": _text(item.get("comment") or item.get("description"), 4000),
            "parents": [],
            "equivalents": [],
            "disjoints": [],
            "restrictions": [],
            "annotations": [],
        }
        new_classes.append(record)
        class_raw[ident] = item
        reserved.add(ident)

    class_ids_all = base_class_ids | {item["id"] for item in new_classes}
    class_labels = _label_map(base_classes + new_classes)

    new_objects: list[dict[str, Any]] = []
    object_raw: dict[str, dict[str, Any]] = {}
    for item in _as_list(proposal.get("object_properties")):
        if not isinstance(item, dict):
            skip("object_properties", "", "不是 JSON 对象")
            continue
        ident = _clean_id(item.get("id") or item.get("label"), "op")
        if not ident:
            skip("object_properties", item.get("id"), "缺少标识")
            continue
        if ident in reserved:
            skip("object_properties", ident, "标识已存在")
            continue
        record = {
            "id": ident,
            "label": _text(item.get("label") or item.get("name"), 120) or ident,
            "comment": _text(item.get("comment") or item.get("description"), 4000),
            "parents": [],
            "domain": [],
            "range": [],
            "inverse": "",
            "characteristics": [],
            "annotations": [],
        }
        new_objects.append(record)
        object_raw[ident] = item
        reserved.add(ident)

    object_ids_all = base_object_ids | {item["id"] for item in new_objects}
    object_labels = _label_map(base_objects + new_objects)

    new_data: list[dict[str, Any]] = []
    data_raw: dict[str, dict[str, Any]] = {}
    for item in _as_list(proposal.get("data_properties")):
        if not isinstance(item, dict):
            skip("data_properties", "", "不是 JSON 对象")
            continue
        ident = _clean_id(item.get("id") or item.get("label"), "dp")
        if not ident:
            skip("data_properties", item.get("id"), "缺少标识")
            continue
        if ident in reserved:
            skip("data_properties", ident, "标识已存在")
            continue
        record = {
            "id": ident,
            "label": _text(item.get("label") or item.get("name"), 120) or ident,
            "comment": _text(item.get("comment") or item.get("description"), 4000),
            "parents": [],
            "domain": [],
            "range": "xsd:string",
            "functional": bool(item.get("functional", False)),
            "annotations": [],
        }
        new_data.append(record)
        data_raw[ident] = item
        reserved.add(ident)

    data_ids_all = base_data_ids | {item["id"] for item in new_data}
    data_labels = _label_map(base_data + new_data)

    # 概念类：父类 / 等价类 / 不相交类
    for record in new_classes:
        raw = class_raw[record["id"]]
        record["parents"] = _resolve_many(raw.get("parents") or raw.get("superclasses"), class_ids_all, class_labels, exclude=record["id"])
        record["equivalents"] = _resolve_many(raw.get("equivalents"), class_ids_all, class_labels, exclude=record["id"])
        record["disjoints"] = _resolve_many(raw.get("disjoints") or raw.get("disjointWith"), class_ids_all, class_labels, exclude=record["id"])
        # OWL 限制（可选）
        for restriction in _as_list(raw.get("restrictions")):
            if not isinstance(restriction, dict):
                continue
            prop = _resolve_ref(restriction.get("on_property") or restriction.get("property"), object_ids_all, object_labels)
            if not prop:
                continue
            kind = _text(restriction.get("kind"), 20) or "some"
            if kind not in owl.RESTRICTION_QUALIFIERS:
                kind = "some"
            filler_raw = restriction.get("filler")
            filler = _resolve_ref(filler_raw, class_ids_all, class_labels) or _text(filler_raw, 200)
            cardinality = restriction.get("cardinality")
            if kind in ("min", "max", "exactly"):
                try:
                    cardinality = max(0, int(cardinality)) if cardinality not in (None, "") else 1
                except (TypeError, ValueError):
                    cardinality = 1
            else:
                cardinality = None
            record["restrictions"].append(
                {"on_property": prop, "kind": kind, "filler": filler, "cardinality": cardinality}
            )
        for annotation in _as_list(raw.get("annotations")):
            if not isinstance(annotation, dict):
                continue
            prop = _text(annotation.get("property"), 120)
            value = _text(annotation.get("value"), 2000)
            if prop and value:
                record["annotations"].append({"property": prop, "value": value, "lang": _text(annotation.get("lang"), 16)})

    # 对象属性
    for record in new_objects:
        raw = object_raw[record["id"]]
        record["domain"] = _resolve_many(raw.get("domain"), class_ids_all, class_labels)
        record["range"] = _resolve_many(raw.get("range"), class_ids_all, class_labels)
        record["parents"] = _resolve_many(raw.get("parents") or raw.get("superproperties"), object_ids_all, object_labels, exclude=record["id"])
        inverse = _resolve_ref(raw.get("inverse"), object_ids_all, object_labels)
        record["inverse"] = inverse if inverse != record["id"] else ""
        for characteristic in _as_list(raw.get("characteristics")):
            value = _text(characteristic, 60)
            if value in _ALLOWED_CHARACTERISTICS and value not in record["characteristics"]:
                record["characteristics"].append(value)

    # 数据属性
    for record in new_data:
        raw = data_raw[record["id"]]
        record["domain"] = _resolve_many(raw.get("domain"), class_ids_all, class_labels)
        record["parents"] = _resolve_many(raw.get("parents") or raw.get("superproperties"), data_ids_all, data_labels, exclude=record["id"])
        record["range"] = _normalize_datatype(raw.get("range") or raw.get("datatype"))

    # 个体
    new_individuals: list[dict[str, Any]] = []
    for item in _as_list(proposal.get("individuals")):
        if not isinstance(item, dict):
            skip("individuals", "", "不是 JSON 对象")
            continue
        ident = _clean_id(item.get("id") or item.get("label"), "Individual")
        if not ident:
            skip("individuals", item.get("id"), "缺少标识")
            continue
        if ident in reserved:
            skip("individuals", ident, "标识已存在")
            continue
        assertions: list[dict[str, Any]] = []
        for raw_assertion in _as_list(item.get("assertions")):
            if not isinstance(raw_assertion, dict):
                continue
            prop_raw = raw_assertion.get("property")
            value = _text(raw_assertion.get("value"), 2000)
            if not value:
                continue
            obj_prop = _resolve_ref(prop_raw, object_ids_all, object_labels)
            data_prop = "" if obj_prop else _resolve_ref(prop_raw, data_ids_all, data_labels)
            if not obj_prop and not data_prop:
                continue
            assertions.append(
                {
                    "property": obj_prop or data_prop,
                    "value": value,
                    "value_type": "iri" if obj_prop else "literal",
                    "datatype": "" if obj_prop else _text(raw_assertion.get("datatype"), 120),
                    "lang": "" if obj_prop else _text(raw_assertion.get("lang"), 16),
                }
            )
        record = {
            "id": ident,
            "label": _text(item.get("label") or item.get("name"), 120) or ident,
            "comment": _text(item.get("comment") or item.get("description"), 4000),
            "types": _resolve_many(item.get("types"), class_ids_all, class_labels),
            "assertions": assertions,
            "annotations": [],
        }
        new_individuals.append(record)
        reserved.add(ident)

    added = {
        "classes": new_classes,
        "object_properties": new_objects,
        "data_properties": new_data,
        "individuals": new_individuals,
    }
    return added, skipped, summary


def _added_view(added: dict[str, list[dict[str, Any]]]) -> dict[str, list[dict[str, str]]]:
    return {
        key: [{"id": item["id"], "label": item["label"]} for item in items]
        for key, items in added.items()
    }


def _counts(added: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    counts = {key: len(items) for key, items in added.items()}
    counts["total"] = sum(counts[key] for key in ENTITY_KEYS)
    return counts


# ---------------------------------------------------------------------------
# 对外：插入当前本体库 / 连通性测试
# ---------------------------------------------------------------------------
def insert_from_instruction(ontology_id: str, instruction: str) -> dict[str, Any]:
    text = (instruction or "").strip()
    if not text:
        raise ValueError("请输入要插入本体的内容：一段话、JSON、CSV 或其他数据结构。")
    if len(text) > MAX_INSTRUCTION_CHARS:
        raise ValueError(f"输入内容过长（{len(text)} 字符），请控制在 {MAX_INSTRUCTION_CHARS} 字符以内。")
    detail = ontology_service.get_ontology(ontology_id)
    if not detail:
        raise KeyError(ontology_id)
    cfg = get_config()
    if not cfg["configured"]:
        raise OntologyAgentNotConfigured("尚未配置大模型 API Key。请展开「模型设置」填写并保存 API Key。")
    runtime = cfg["runtime"]
    if not runtime["available"]:
        raise OntologyAgentError("DeepSeek Harness 运行时不可用，无法运行本体智能体。")

    prompt = build_prompt(detail, text)
    started = time.perf_counter()
    raw_output = _run_dsh(prompt, cfg)
    try:
        proposal = llm.extract_json(raw_output)
    except llm.LLMError as exc:
        raise OntologyAgentError(f"智能体返回的内容不是合法的本体 JSON：{exc}") from exc
    if not isinstance(proposal, dict) or not any(key in proposal for key in ENTITY_KEYS):
        raise OntologyAgentError("智能体返回的 JSON 不包含 classes / object_properties / data_properties / individuals。")

    added, skipped, summary = merge_proposal(detail["ontology"], proposal)
    counts = _counts(added)
    stats = detail.get("stats") or {}
    updated_at = detail.get("updated_at") or ""
    if counts["total"] > 0:
        merged = copy.deepcopy(detail["ontology"])
        for key in ENTITY_KEYS:
            merged.setdefault(key, []).extend(added[key])
        saved = ontology_service.save_ontology(ontology_id, merged)
        stats = saved.get("stats") or stats
        updated_at = saved.get("updated_at") or updated_at
    if not summary:
        summary = "已根据输入生成并写入新的本体实体。" if counts["total"] else "没有找到可以新增的本体实体。"
    return {
        "ok": True,
        "summary": summary,
        "added": _added_view(added),
        "counts": counts,
        "skipped": skipped,
        "stats": stats,
        "updated_at": updated_at,
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "model": cfg["model"],
        "runtime": runtime["label"],
        "ontology_id": ontology_id,
    }


def test_connection() -> dict[str, Any]:
    cfg = get_config()
    if not cfg["configured"]:
        raise OntologyAgentNotConfigured("尚未配置大模型 API Key，无法测试连接。")
    started = time.perf_counter()
    reply = _run_dsh(
        "这是一次连通性测试。不要调用任何工具，不要解释，只输出两个大写字母：OK",
        cfg,
        timeout=60.0,
    )
    return {
        "ok": "OK" in reply.upper(),
        "reply": reply[:120],
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "model": cfg["model"],
        "runtime": cfg["runtime"]["label"],
    }
