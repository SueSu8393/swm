"""读取由 ``scripts/build_swm_ontology.py`` 生成的本体产物与挂载清单。

页面默认本体、OWL 预览与「OWL 已挂载」面板都从这里取数：

* ``data/ontology/swm-social-world.json`` —— 工作台默认本体的种子数据；
* ``data/ontology/*.owl`` / ``*.ttl`` —— 由 ``/ontology`` 静态挂载的 OWL 文件；
* ``data/ontology/manifest.json`` —— 生成时间、源文件、统计与文件清单。

所有读取按文件修改时间缓存，重新生成后无需重启服务即可生效。
"""

from __future__ import annotations

import json
from typing import Any

from ..config import ONTOLOGY_DIR

CORE_FILE = ONTOLOGY_DIR / "swm-social-world.json"
MANIFEST_FILE = ONTOLOGY_DIR / "manifest.json"

_SIGNATURE_PROPERTY = "dcterms:identifier"

_core_cache: tuple[tuple[int, int], dict[str, Any]] | None = None
_manifest_cache: tuple[tuple[int, int], dict[str, Any]] | None = None


def _stamp(path) -> tuple[int, int] | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    return stat.st_mtime_ns, stat.st_size


def _read_json(path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def default_model() -> dict[str, Any] | None:
    """生成后的核心本体模型；文件缺失或损坏时返回 ``None``（由调用方回退）。"""

    global _core_cache
    stamp = _stamp(CORE_FILE)
    if stamp is None:
        return None
    if _core_cache and _core_cache[0] == stamp:
        return _core_cache[1]
    payload = _read_json(CORE_FILE)
    if not isinstance(payload, dict) or not isinstance(payload.get("classes"), list):
        return None
    _core_cache = (stamp, payload)
    return payload


def signature(payload: dict[str, Any] | None) -> str:
    """本体签名：生成脚本写入 ``dcterms:identifier``，用于判断是否需要重建内置本体。"""

    if not payload:
        return ""
    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    for annotation in meta.get("annotations") or []:
        if annotation.get("property") == _SIGNATURE_PROPERTY:
            return str(annotation.get("value") or "")
    return ""


def manifest() -> dict[str, Any] | None:
    global _manifest_cache
    stamp = _stamp(MANIFEST_FILE)
    if stamp is None:
        return None
    if _manifest_cache and _manifest_cache[0] == stamp:
        return _manifest_cache[1]
    payload = _read_json(MANIFEST_FILE)
    if not isinstance(payload, dict):
        return None
    _manifest_cache = (stamp, payload)
    return payload


def page_context() -> dict[str, Any]:
    """模板「OWL 已挂载」面板所需的数据。"""

    data = manifest() or {}
    files = [item for item in data.get("files") or [] if isinstance(item, dict) and item.get("url")]
    stats = data.get("stats") if isinstance(data.get("stats"), dict) else {}
    core_stats = stats.get("core") if isinstance(stats.get("core"), dict) else {}
    vocab_stats = stats.get("vocabulary") if isinstance(stats.get("vocabulary"), dict) else {}
    source = data.get("source") if isinstance(data.get("source"), dict) else {}

    return {
        "available": bool(files),
        "generated_at": data.get("generated_at", ""),
        "signature": data.get("signature", ""),
        "namespace": data.get("namespace", ""),
        "ontology_iri": data.get("ontology_iri", ""),
        "prefix": data.get("prefix", ""),
        "source": source,
        "core": core_stats,
        "vocabulary": vocab_stats,
        "files": files,
        "owl": next((item for item in files if item.get("key") == "core-owl"), None),
        "vocabulary_file": next((item for item in files if item.get("key") == "vocab-owl"), None),
    }
