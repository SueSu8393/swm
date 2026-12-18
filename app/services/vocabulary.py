"""社会世界模型词表数据服务。

数据由 ``scripts/import_vocab.py`` 从 Excel 页签 1 解析而来，存放在
``data/vocab/swm_vocab.json``。这里按文件修改时间做进程内缓存，重新导入后
无需重启服务即可读到新数据。
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from ..config import BASE_DIR

DATA_FILE = BASE_DIR / "data" / "vocab" / "swm_vocab.json"


class VocabularyNotReady(RuntimeError):
    """词表 JSON 尚未导入。"""


@lru_cache(maxsize=2)
def _load_cached(mtime_ns: int, size: int) -> dict[str, Any]:
    # mtime / size 仅用于让缓存随文件变化失效
    del mtime_ns, size
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


def load() -> dict[str, Any]:
    """读取完整词表数据（meta + root 树）。"""

    try:
        stat = DATA_FILE.stat()
    except FileNotFoundError as exc:  # pragma: no cover - 取决于部署环境
        raise VocabularyNotReady(
            "词表数据尚未生成，请先运行 python scripts/import_vocab.py"
        ) from exc

    return _load_cached(stat.st_mtime_ns, stat.st_size)


def summary() -> dict[str, Any]:
    """页面首屏使用的统计信息（不含完整树）。"""

    return load()["meta"]
