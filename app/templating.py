"""Jinja2 环境（供页面路由与异常页共享）。"""

from __future__ import annotations

from datetime import datetime

from fastapi.templating import Jinja2Templates

from .config import SITE, TEMPLATES_DIR

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
templates.env.globals["site"] = SITE


def current_year() -> int:
    return datetime.now().year


def format_int(value: object) -> str:
    """把整数格式化为带千分位的字符串，用于统计数字。"""

    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return str(value)


templates.env.globals["current_year"] = current_year
templates.env.filters["num"] = format_int
