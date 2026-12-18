"""全局配置与站点常量。

所有可变配置均支持通过环境变量覆盖，方便本地开发与后续部署。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
APP_DIR = BASE_DIR / "app"
TEMPLATES_DIR = APP_DIR / "templates"
STATIC_DIR = APP_DIR / "static"
INFO_ENTITY_DB = APP_DIR / "data" / "info_entity.db"
# 由 scripts/build_swm_ontology.py 生成：默认本体种子、OWL 文件与挂载清单
ONTOLOGY_DIR = Path(os.getenv("SWM_ONTOLOGY_DIR", str(BASE_DIR / "data" / "ontology")))


def _csv_env(name: str, default: str) -> tuple[str, ...]:
    raw = os.getenv(name, default)
    return tuple(item.strip() for item in raw.split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    """运行期配置。"""

    name: str = "金智维应用智能体原生平台"
    brand_name: str = os.getenv("SWM_BRAND_NAME", "魔方幻影")
    short_name: str = "SWM 原生平台"
    subtitle: str = "基于社会世界模型 SWM（Social World Model）的本体建模"
    english_name: str = "KINGSWARE AGENT-NATIVE PLATFORM"
    company: str = "金智维人工智能股份有限公司"
    version: str = "0.1.0"

    db_path: Path = Path(os.getenv("SWM_DB_PATH", str(BASE_DIR / "data" / "swm.db")))
    debug: bool = os.getenv("SWM_DEBUG", "1").lower() in {"1", "true", "yes", "on"}
    host: str = os.getenv("SWM_HOST", "127.0.0.1")
    port: int = int(os.getenv("SWM_PORT", "8000"))
    cors_origins: tuple[str, ...] = _csv_env(
        "SWM_CORS_ORIGINS", "http://127.0.0.1:8000,http://localhost:8000"
    )

    # 首页信息面板默认展示的统计口径
    method_total: int = 8
    production_total: int = 5
    commerce_total: int = 8

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.db_path}"


settings = Settings()

SITE = {
    "name": settings.name,
    "brand_name": settings.brand_name,
    "short_name": settings.short_name,
    "subtitle": settings.subtitle,
    "english_name": settings.english_name,
    "company": settings.company,
    "version": settings.version,
}
