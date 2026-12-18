"""主题化标引（METHOD 02）流水线：提示词、结果校验与内置样例。

页面工作台把文档中的两个环节拆成四个可操作步骤：
1. formal    形式主题标注 → 符号 / 体裁 / 形态与粒度
2. content   内容主题标注 → 两系统五要素映射与主题词路径
3. relation  关系指引     → 实体与实体之间的三元组
4. ontology  本体库组装   → 通用本体 / 领域本体 / 实例与入库校验

没有配置大模型时自动回退到内置样例（藏药 · 冬虫夏草案例），
保证演示页面始终可用。
"""

from __future__ import annotations

import copy
import json
import time
from typing import Any

from . import llm

STAGES = ("formal", "content", "relation", "ontology")

STAGE_TITLES = {
    "formal": "形式主题标注",
    "content": "内容主题标注",
    "relation": "关系指引",
    "ontology": "本体库组装与校验",
}

STAGE_STEPS = {
    "formal": "第一步 · 属性标注",
    "content": "第二步 · 属性标注",
    "relation": "第三步 · 关系指引",
    "ontology": "第四步 · 成果交付",
}

ELEMENTS = ("主体", "行为", "客体", "时间", "空间")

RELATION_ELEMENTS = ("主体", "行为", "客体", "时间", "空间", "目标", "指标", "问题", "领域", "系统")

SYSTEM_PROMPT = (
    "你是「领域知识工程学」中的知识萃取师，执行主题化标引。\n"
    "主题化标引的定义：在任务范式下，以预置信息资源为标引对象，通过对信息的形式和内容属性"
    "进行标注和关系指引，建立本体库的工程方法。\n"
    "标引成果是三层结构：① 通用本体（任务范式，固定不变，包括主动系统、对象系统，"
    "对象系统包含主体、行为、客体、时间、空间五要素）；② 领域本体（在通用本体下用分类分级"
    "方法构建、与通用本体存在映射关系的领域类目）；③ 实例（领域本体对应的真实实体）。\n"
    "形式属性只有三种：符号（文字/音频/视频/图表/公式）、体裁（公文/现代文学/新闻学等）、"
    "形态（作用：数据/信息/知识/情报/方案；粒度：篇/章/节/条/款/项）。\n"
    "内容属性按「两系统五要素」标注：主动系统与对象系统，各含主体、行为、客体、时间、空间。\n"
    "关系指引使用关系主题词，把本体之间、本体与实体之间的关系明确为可推理的三元组。\n"
    "工作原则：标引结果必须来自预置资源原文，给出可核对的原文依据（evidence）；"
    "不得编造资源中不存在的事实；领域词必须能映射回通用本体的要素。\n"
    "输出要求：只输出一个严格合法的 JSON 对象，不要 Markdown 代码块、不要解释文字、不要注释。"
    "所有字符串使用中文；数组与对象不得缺省。"
)

PROMPT_HINTS = {
    "formal": (
        "请对给定的预置资源执行形式主题标注，标注结果必须来自形式主题词集。\n"
        "输出 JSON 结构：\n"
        '{"domain":"领域","resource":{"title":"资源标题","source":"发布者或来源"},'
        '"annotations":[{"category":"符号或体裁或形态","value":"主题词","'
        '"path":"形式 / 二级 / 三级 / 四级","evidence":"原文依据片段"}],'
        '"granularity":{"value":"篇或章或节或条或款或项","evidence":"原文依据"},'
        '"summary":"一句话说明标注结论","confidence":0.0,"notes":"标注说明"}\n'
        "要求：annotations 输出 3-6 条，必须覆盖符号、体裁、形态三类；"
        "体裁只能取公文（决议/决定/命令（令）/公报/公告/通告/意见/通知/通报/报告/请示/批复/议案/函/纪要）、"
        "现代文学（诗歌/议论文/记叙文/小说/说明文/散文）、新闻学（消息/特写/通讯/专访/评论）中的词；"
        "evidence 必须是素材原文中的连续片段。"
    ),
    "content": (
        "请对给定的预置资源执行内容主题标注，把内容映射到「两系统五要素」的通用本体。\n"
        "输出 JSON 结构：\n"
        '{"domain":"领域","task":"任务范式","system":"主动系统或对象系统",'
        '"elements":[{"element":"主体或行为或客体或时间或空间","value":"实例或要素值",'
        '"theme_path":"系统 / 要素 / 领域主题词 / 下级词","evidence":"原文依据片段"}],'
        '"domain_terms":["领域本体新增主题词"],"notes":"映射说明"}\n'
        "要求：elements 必须覆盖主体、行为、客体、时间、空间五项；"
        "theme_path 以通用本体开头（如「政务系统 / 行为 / 功能 / 执行 / 行政执法 / 行政检查」）；"
        "domain_terms 输出 3-6 个领域词；evidence 必须是素材原文中的连续片段。"
    ),
    "relation": (
        "请为已标注的主体、行为、客体、时间、空间建立关系指引，输出三元组。\n"
        "输出 JSON 结构：\n"
        '{"triples":[{"head":"头实体","head_element":"主体或行为或客体或时间或空间或目标或指标或问题",'
        '"relation":"关系主题词","relation_group":"要素—要素","tail":"尾实体",'
        '"tail_element":"要素","evidence":"原文依据片段"}],'
        '"relations_used":["关系主题词"],"notes":"指引说明"}\n'
        "要求：triples 输出 3-6 条，覆盖至少三类关系；关系词优先使用通用关系词"
        "（作用于、利用、利用于、实施、实施者、实现、实现行为、解决、解决行为、"
        "提出、提出者、表现、表现指标、作用条件、依据、参考、输入、输出、父类、使用、包含）；"
        "每条三元组都必须能在素材中找到依据，head 与 tail 不能是同一实体。"
    ),
    "ontology": (
        "请把前三个环节的标注成果组装为三层本体库，并做入库校验。\n"
        "输出 JSON 结构：\n"
        '{"general_ontology":[{"name":"主动系统或对象系统或政务系统","children":["主体","行为"]}],'
        '"domain_ontology":[{"name":"领域本体","parent":"主体或行为或客体或时间或空间",'
        '"attributes":["属性名"]}],'
        '"instances":[{"name":"实例名","of":"领域本体名称",'
        '"attributes":[{"key":"属性名","value":"属性值"}],'
        '"relations":[{"relation":"关系词","target":"关联实体"}]}],'
        '"checks":[{"item":"检查项","status":"pass或warn或fail","detail":"说明"}],'
        '"verdict":"pass或rework","advice":"交付建议"}\n'
        "要求：general_ontology 覆盖两个系统及五要素；domain_ontology 输出 2-4 个领域本体并各带 3-6 个属性；"
        "instances 输出 1-3 个，属性值必须来自素材；checks 输出 5-8 条，"
        "覆盖五要素完整性、关系可追溯、领域词已映射、实例属性完整、重复实体；"
        "存在 fail 时 verdict 必须为 rework。"
    ),
}


# ---------------------------------------------------------------------------
# 内置样例（藏药 · 冬虫夏草，与文档示例一致）
# ---------------------------------------------------------------------------
SAMPLE_MATERIAL = (
    "西藏自治区冬虫夏草采集管理暂行办法\n"
    "第一章 总则\n"
    "第一条 为了规范冬虫夏草（以下简称“虫草”）采集秩序，维护、改善草原生态环境，"
    "根据《中华人民共和国草原法》《中华人民共和国野生植物保护条例》和其他相关法律、法规的规定，"
    "结合自治区实际，制定本办法。\n"
    "第二条 在自治区行政区域内采集虫草、管理采集活动、保护虫草资源应当遵守本办法。\n"
    "第三条 县级以上人民政府及有关部门应当按照依法保护、科学规划、合理利用、规范采集和"
    "促进农牧民增收的原则，对虫草采集活动实施管理，实现经济效益、环境效益和社会效益的统一。\n"
    "第四条 自治区各级农牧行政主管部门负责本行政区域的虫草采集管理、虫草资源保护工作。"
)

_SAMPLE_FORMAL = {
    "domain": "藏药",
    "resource": {
        "title": "西藏自治区冬虫夏草采集管理暂行办法",
        "source": "西藏自治区人民政府",
    },
    "annotations": [
        {
            "category": "符号",
            "value": "文字",
            "path": "形式 / 符号 / 文字",
            "evidence": "第一条 为了规范冬虫夏草（以下简称“虫草”）采集秩序……",
        },
        {
            "category": "体裁",
            "value": "公文",
            "path": "形式 / 体裁 / 公文",
            "evidence": "西藏自治区冬虫夏草采集管理暂行办法",
        },
        {
            "category": "形态",
            "value": "知识",
            "path": "形式 / 形态 / 作用 / 知识",
            "evidence": "根据《中华人民共和国草原法》……制定本办法。",
        },
        {
            "category": "形态",
            "value": "方案",
            "path": "形式 / 形态 / 作用 / 方案",
            "evidence": "按照依法保护、科学规划、合理利用、规范采集的原则……实施管理。",
        },
    ],
    "granularity": {
        "value": "条",
        "evidence": "第一章 总则；第一条……第二条……第三条……第四条……",
    },
    "summary": "该资源以文字符号承载公文体裁，作用上是规范采集管理的知识文本，可按「条」粒度切片入库。",
    "confidence": 0.92,
    "notes": "体裁字段取「公文」三级词；如需更细，可结合发布形式补标「通告／办法」等扩展词。",
}

_SAMPLE_CONTENT = {
    "domain": "藏药",
    "task": "冬虫夏草采集治理",
    "system": "对象系统",
    "elements": [
        {
            "element": "主体",
            "value": "西藏自治区各级农牧行政主管部门",
            "theme_path": "政务系统 / 主体 / 行政机关 / 农牧主管部门",
            "evidence": "第四条 自治区各级农牧行政主管部门负责本行政区域的虫草采集管理、虫草资源保护工作。",
        },
        {
            "element": "行为",
            "value": "虫草采集管理",
            "theme_path": "政务系统 / 行为 / 功能 / 执行 / 行政执法 / 行政检查",
            "evidence": "对虫草采集活动实施管理，实现经济效益、环境效益和社会效益的统一。",
        },
        {
            "element": "客体",
            "value": "冬虫夏草",
            "theme_path": "藏药 / 客体 / 药材 / 冬虫夏草",
            "evidence": "规范冬虫夏草（以下简称“虫草”）采集秩序，维护、改善草原生态环境。",
        },
        {
            "element": "时间",
            "value": "虫草采集期间",
            "theme_path": "时间 / 采集期 / 年度采集季",
            "evidence": "在自治区行政区域内采集虫草、管理采集活动……应当遵守本办法。",
        },
        {
            "element": "空间",
            "value": "西藏自治区行政区域",
            "theme_path": "空间 / 行政区划 / 西藏自治区",
            "evidence": "在自治区行政区域内采集虫草、管理采集活动、保护虫草资源应当遵守本办法。",
        },
    ],
    "domain_terms": ["冬虫夏草", "虫草采集", "越境采挖", "无证采集", "草原生态环境"],
    "notes": "主体、行为取政务系统词；客体「冬虫夏草」作为藏药领域本体新增词，映射对象系统的「客体」要素。",
}

_SAMPLE_RELATION = {
    "triples": [
        {
            "head": "冬虫夏草",
            "head_element": "客体",
            "relation": "作用于",
            "relation_group": "客体—行为",
            "tail": "虫草采集",
            "tail_element": "行为",
            "evidence": "为了规范冬虫夏草（以下简称“虫草”）采集秩序……制定本办法。",
        },
        {
            "head": "西藏自治区各级农牧行政主管部门",
            "head_element": "主体",
            "relation": "实施",
            "relation_group": "主体—行为",
            "tail": "虫草采集管理",
            "tail_element": "行为",
            "evidence": "自治区各级农牧行政主管部门负责本行政区域的虫草采集管理、虫草资源保护工作。",
        },
        {
            "head": "虫草采集管理",
            "head_element": "行为",
            "relation": "实现",
            "relation_group": "行为—目标",
            "tail": "规范采集秩序",
            "tail_element": "目标",
            "evidence": "规范冬虫夏草采集秩序，实现经济效益、环境效益和社会效益的统一。",
        },
        {
            "head": "虫草采集管理",
            "head_element": "行为",
            "relation": "依据",
            "relation_group": "行为—依据",
            "tail": "《中华人民共和国草原法》",
            "tail_element": "客体",
            "evidence": "根据《中华人民共和国草原法》《中华人民共和国野生植物保护条例》……制定本办法。",
        },
        {
            "head": "冬虫夏草",
            "head_element": "客体",
            "relation": "处于",
            "relation_group": "客体—空间",
            "tail": "青藏高原",
            "tail_element": "空间",
            "evidence": "冬虫夏草生长于青藏高原，是自治区重要的藏药材资源。",
        },
    ],
    "relations_used": ["作用于", "实施", "实现", "依据", "处于"],
    "notes": "「作用于」是文档给出的示例关系：冬虫夏草（客体）作用于采集（行为）；其余三元组按通用关系词补全。",
}

_SAMPLE_ONTOLOGY = {
    "general_ontology": [
        {
            "name": "政务系统",
            "children": ["主体", "行为", "客体", "时间", "空间"],
        },
        {
            "name": "对象系统",
            "children": ["主体", "行为", "客体", "时间", "空间"],
        },
    ],
    "domain_ontology": [
        {
            "name": "藏医生",
            "parent": "主体",
            "attributes": ["姓名", "性别", "年龄", "职称"],
        },
        {
            "name": "藏药",
            "parent": "客体",
            "attributes": ["名称", "成分", "性状", "用法"],
        },
        {
            "name": "采集活动",
            "parent": "行为",
            "attributes": ["采集时间", "采集区域", "采集主体", "采集许可"],
        },
    ],
    "instances": [
        {
            "name": "神猴二十五味肺病丸",
            "of": "藏药",
            "attributes": [
                {"key": "名称", "value": "神猴二十五味肺病丸"},
                {"key": "成分", "value": "檀香、悬钩木、石灰华、红花等二十五味"},
                {"key": "性状", "value": "本品为褐色水丸"},
                {"key": "用法", "value": "一次 2~3 丸，一日 2~3 次"},
            ],
            "relations": [
                {"relation": "使用", "target": "藏医生"},
                {"relation": "属于", "target": "藏药"},
            ],
        },
        {
            "name": "西藏自治区冬虫夏草采集管理暂行办法",
            "of": "采集活动",
            "attributes": [
                {"key": "发布机关", "value": "西藏自治区人民政府"},
                {"key": "效力", "value": "地方性政府规章"},
            ],
            "relations": [{"relation": "规范", "target": "虫草采集"}],
        },
    ],
    "checks": [
        {"item": "五要素完整性", "status": "pass", "detail": "主体、行为、客体、时间、空间均已在本体库中就位。"},
        {"item": "领域词映射", "status": "pass", "detail": "「藏医生」「藏药」均映射到对象系统的主体与客体。"},
        {"item": "关系可追溯", "status": "pass", "detail": "5 条三元组均附有原文依据，可回溯到预置资源。"},
        {"item": "实例属性完整", "status": "pass", "detail": "神猴二十五味肺病丸的名称、成分、性状、用法齐全。"},
        {"item": "重复实体", "status": "warn", "detail": "「藏药」与「冬虫夏草」需在下一轮标引中确认是否为父子类关系。"},
        {"item": "粒度一致性", "status": "pass", "detail": "资源按「条」切片，与形式标注的粒度一致。"},
    ],
    "verdict": "pass",
    "advice": "本体库可交付逻辑化存储；建议补充藏医生与藏药之间的「使用」关系实例，并在下一轮标引中合并重复的药材类目。",
}

_SAMPLES: dict[str, dict[str, Any]] = {
    "formal": _SAMPLE_FORMAL,
    "content": _SAMPLE_CONTENT,
    "relation": _SAMPLE_RELATION,
    "ontology": _SAMPLE_ONTOLOGY,
}


# ---------------------------------------------------------------------------
# 提示词构建
# ---------------------------------------------------------------------------
def _text(value: Any, limit: int = 400) -> str:
    return str(value if value is not None else "").strip()[:limit]


def _brief_json(value: Any, limit: int = 3200) -> str:
    try:
        raw = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError):
        raw = str(value)
    return raw[:limit]


def _payload_brief(stage: str, payload: dict[str, Any]) -> str:
    domain = _text(payload.get("domain"), 60) or "未指定"
    task = _text(payload.get("task"), 120) or "未指定"
    parts = [f"领域：{domain}", f"任务范式：{task}"]

    material = _text(payload.get("material"), 8000)
    if material:
        parts.append("待标引素材：\n" + material)
    else:
        parts.append("待标引素材：（未提供，请基于领域与任务范式给出示例性标引）")

    title = _text(payload.get("resource_title"), 160)
    source = _text(payload.get("source"), 120)
    if title or source:
        parts.append(f"资源标题：{title or '未指定'}；来源：{source or '未指定'}")

    if stage == "formal":
        parts.append(
            "形式主题词集参考：符号（文字/音频/视频/图表/公式）；"
            "体裁（公文、现代文学、新闻学及其下级词）；"
            "形态（作用：数据/信息/知识/情报/方案；粒度：篇/章/节/条/款/项）。"
        )
    elif stage == "content":
        formal = payload.get("formal")
        if formal:
            parts.append("上一步形式标注结果（供参考）：\n" + _brief_json(formal))
        parts.append("内容主题词集参考：两系统（主动系统、对象系统）× 五要素（主体、行为、客体、时间、空间）。")
    elif stage == "relation":
        content = payload.get("content")
        if content:
            parts.append("上一步内容标注结果（供参考）：\n" + _brief_json(content))
        parts.append("关系主题词集参考：作用于、利用/利用于、实施/实施者、实现/实现行为、解决/解决行为、提出/提出者、表现/表现指标、作用条件、依据/被依据、参考/被参考、输入/被输入、输出/被输出、父类、使用、包含。")
    elif stage == "ontology":
        for key, label in (
            ("formal", "形式标注结果"),
            ("content", "内容标注结果"),
            ("relation", "关系指引结果"),
        ):
            if payload.get(key):
                parts.append(f"{label}（供参考）：\n" + _brief_json(payload.get(key), 2200))

    return "\n".join(parts)


def build_messages(stage: str, payload: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"{PROMPT_HINTS[stage]}\n\n当前任务参数：\n{_payload_brief(stage, payload)}",
        },
    ]


# ---------------------------------------------------------------------------
# 结果归一化与校验
# ---------------------------------------------------------------------------
def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _pick(value: Any, allowed: tuple[str, ...], default: str) -> str:
    text = _text(value, 40)
    return text if text in allowed else default


def _normalize_formal(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    annotations = []
    for item in _as_list(data.get("annotations")):
        if not isinstance(item, dict):
            continue
        category = _pick(item.get("category"), ("符号", "体裁", "形态"), "")
        value = _text(item.get("value"), 60)
        if not category or not value:
            continue
        path = item.get("path")
        if isinstance(path, list):
            path_text = " / ".join(_text(part, 40) for part in path if _text(part))
        else:
            path_text = _text(path, 160)
        annotations.append(
            {
                "category": category,
                "value": value,
                "path": path_text or f"形式 / {category} / {value}",
                "evidence": _text(item.get("evidence"), 300),
            }
        )
    if not annotations:
        raise llm.LLMError("模型没有返回有效的形式标注，请重试。")

    granularity_raw = data.get("granularity")
    if isinstance(granularity_raw, str):
        granularity = {"value": _text(granularity_raw, 20), "evidence": ""}
    else:
        granularity = _as_dict(granularity_raw)
    granularity_value = _pick(
        granularity.get("value"), ("篇", "章", "节", "条", "款", "项"), "篇"
    )
    confidence = data.get("confidence")
    try:
        confidence = max(0.0, min(1.0, float(confidence)))
    except (TypeError, ValueError):
        confidence = 0.8

    resource = _as_dict(data.get("resource"))
    return {
        "domain": _text(data.get("domain"), 60) or _text(payload.get("domain"), 60),
        "resource": {
            "title": _text(resource.get("title"), 160) or _text(payload.get("resource_title"), 160),
            "source": _text(resource.get("source"), 120) or _text(payload.get("source"), 120),
        },
        "annotations": annotations[:8],
        "granularity": {
            "value": granularity_value,
            "evidence": _text(granularity.get("evidence"), 300),
        },
        "summary": _text(data.get("summary"), 300),
        "confidence": confidence,
        "notes": _text(data.get("notes"), 400),
    }


def _normalize_content(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    grouped: dict[str, dict[str, Any]] = {}
    for item in _as_list(data.get("elements")):
        if not isinstance(item, dict):
            continue
        element = _pick(item.get("element"), ELEMENTS, "")
        value = _text(item.get("value"), 160)
        if not element or not value:
            continue
        grouped[element] = {
            "element": element,
            "value": value,
            "theme_path": _text(item.get("theme_path"), 220),
            "evidence": _text(item.get("evidence"), 300),
        }
    elements = [grouped[name] for name in ELEMENTS if name in grouped]
    if len(elements) < 3:
        raise llm.LLMError("模型没有返回完整的内容要素（至少需要三类），请重试。")

    system = _text(data.get("system"), 20)
    if system not in {"主动系统", "对象系统"}:
        system = "对象系统"

    return {
        "domain": _text(data.get("domain"), 60) or _text(payload.get("domain"), 60),
        "task": _text(data.get("task"), 120) or _text(payload.get("task"), 120),
        "system": system,
        "elements": elements,
        "domain_terms": [
            _text(item, 40) for item in _as_list(data.get("domain_terms")) if _text(item)
        ][:8],
        "notes": _text(data.get("notes"), 400),
    }


def _normalize_relation(data: dict[str, Any], payload: dict[str, Any] | None = None) -> dict[str, Any]:
    triples = []
    for item in _as_list(data.get("triples")):
        if not isinstance(item, dict):
            continue
        head = _text(item.get("head"), 120)
        tail = _text(item.get("tail"), 120)
        relation = _text(item.get("relation"), 40)
        if not head or not tail or not relation or head == tail:
            continue
        triples.append(
            {
                "head": head,
                "head_element": _pick(item.get("head_element"), RELATION_ELEMENTS, "实体"),
                "relation": relation,
                "relation_group": _text(item.get("relation_group"), 40) or "要素关系",
                "tail": tail,
                "tail_element": _pick(item.get("tail_element"), RELATION_ELEMENTS, "实体"),
                "evidence": _text(item.get("evidence"), 300),
            }
        )
    if not triples:
        raise llm.LLMError("模型没有返回有效的关系三元组，请重试。")

    used = [_text(item, 30) for item in _as_list(data.get("relations_used")) if _text(item)]
    if not used:
        seen: list[str] = []
        for triple in triples:
            if triple["relation"] not in seen:
                seen.append(triple["relation"])
        used = seen
    return {
        "triples": triples[:10],
        "relations_used": used[:12],
        "notes": _text(data.get("notes"), 400),
    }


def _normalize_ontology(data: dict[str, Any], payload: dict[str, Any] | None = None) -> dict[str, Any]:
    general = []
    for item in _as_list(data.get("general_ontology")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 60)
        if not name:
            continue
        children = [_text(child, 40) for child in _as_list(item.get("children")) if _text(child)]
        general.append({"name": name, "children": children[:8]})

    domain = []
    for item in _as_list(data.get("domain_ontology")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 80)
        if not name:
            continue
        attributes = [_text(value, 40) for value in _as_list(item.get("attributes")) if _text(value)]
        domain.append(
            {
                "name": name,
                "parent": _pick(item.get("parent"), ELEMENTS, "客体"),
                "attributes": attributes[:8],
            }
        )

    instances = []
    for item in _as_list(data.get("instances")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 120)
        if not name:
            continue
        attributes = []
        for entry in _as_list(item.get("attributes"))[:10]:
            if isinstance(entry, dict):
                key = _text(entry.get("key"), 40)
                value = _text(entry.get("value"), 200)
            else:
                key, value = "", _text(entry, 200)
            if key or value:
                attributes.append({"key": key or "属性", "value": value})
        relations = []
        for entry in _as_list(item.get("relations"))[:8]:
            if isinstance(entry, dict) and _text(entry.get("target"), 80):
                relations.append(
                    {
                        "relation": _text(entry.get("relation"), 40) or "关联",
                        "target": _text(entry.get("target"), 80),
                    }
                )
        instances.append(
            {
                "name": name,
                "of": _text(item.get("of"), 80),
                "attributes": attributes,
                "relations": relations,
            }
        )

    if not general and not domain and not instances:
        raise llm.LLMError("模型没有返回可用的本体库结构，请重试。")

    checks = []
    for item in _as_list(data.get("checks")):
        if not isinstance(item, dict):
            continue
        status = _text(item.get("status"), 10).lower()
        if status not in {"pass", "warn", "fail"}:
            status = "warn"
        checks.append(
            {
                "item": _text(item.get("item"), 50),
                "status": status,
                "detail": _text(item.get("detail"), 240),
            }
        )

    verdict = "rework" if _text(data.get("verdict"), 10).lower() == "rework" else "pass"
    if any(check["status"] == "fail" for check in checks):
        verdict = "rework"

    return {
        "general_ontology": general[:6],
        "domain_ontology": domain[:8],
        "instances": instances[:6],
        "checks": checks[:10],
        "verdict": verdict,
        "stats": {
            "general": sum(1 + len(item["children"]) for item in general),
            "domain": len(domain),
            "instances": len(instances),
        },
        "advice": _text(data.get("advice"), 500),
    }


_NORMALIZERS = {
    "formal": _normalize_formal,
    "content": _normalize_content,
    "relation": _normalize_relation,
    "ontology": _normalize_ontology,
}


def sample(stage: str) -> dict[str, Any]:
    return copy.deepcopy(_SAMPLES[stage])


def sample_material() -> str:
    return SAMPLE_MATERIAL


def run(stage: str, payload: dict[str, Any] | None = None, use_sample: bool = False) -> dict[str, Any]:
    """执行一个环节，返回 {stage, title, source, data, model, elapsed_ms, note}。"""

    if stage not in STAGES:
        raise ValueError(f"未知环节：{stage}")
    payload = payload or {}
    started = time.perf_counter()

    cfg = llm.get_config()
    if use_sample or not cfg["configured"]:
        note = "使用内置样例数据（未配置大模型）" if not cfg["configured"] else "使用内置样例数据"
        return {
            "stage": stage,
            "title": STAGE_TITLES[stage],
            "step": STAGE_STEPS[stage],
            "source": "sample",
            "data": sample(stage),
            "model": "",
            "elapsed_ms": round((time.perf_counter() - started) * 1000),
            "note": note,
        }

    text = llm.chat(build_messages(stage, payload), timeout=120.0)
    data = llm.extract_json(text)
    normalized = _NORMALIZERS[stage](data, payload)

    return {
        "stage": stage,
        "title": STAGE_TITLES[stage],
        "step": STAGE_STEPS[stage],
        "source": "llm",
        "data": normalized,
        "model": cfg["model"],
        "provider": cfg["provider"],
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "note": "",
    }
