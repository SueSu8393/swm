"""形式化搜集（METHOD 01）流水线：提示词、结果校验与内置样例。

四个环节对应页面的工作台：
1. requirement 确认搜集需求 → 分级主题词
2. scope       圈选搜集范围 → 渠道清单 + 属性模板
3. template    设计样例模板 → 字段与样例记录
4. execute     任务执行与检验 → 结构化记录 + 抽检日志

没有配置大模型时自动回退到内置样例，保证演示页面始终可用。
"""

from __future__ import annotations

import copy
import time
from typing import Any

from . import llm

STAGES = ("requirement", "scope", "template", "execute")

STAGE_TITLES = {
    "requirement": "确认搜集需求",
    "scope": "圈选搜集范围",
    "template": "设计样例模板",
    "execute": "任务执行与检验",
}

SYSTEM_PROMPT = (
    "你是「领域知识工程学」中的形式化搜集工程师，角色是工程团队中的情报整编师。\n"
    "形式化搜集的定义：在任务范式下，根据特定任务的信息需求确定有限搜集范围后，"
    "以信息的形式为出发点，通过人工搜集与自动搜集两种方式，系统化、标准化、结构化地"
    "搜寻事实信息和知识信息，并集成为预置信息资源库的工程方法。\n"
    "预置信息资源库分为三大类十一小类：\n"
    "- 事实信息资源库：典型事件、司法执法、综合动态；\n"
    "- 知识信息资源库：程序性知识（党的文献、两会文件、专项政策、领导指示、法律法规、标准规范）、"
    "描述性知识（科学研究）；\n"
    "- 国外资源信息资源库：同时包含事实信息与知识信息。\n"
    "工作原则：先任务范式、再有限范围；从信息的形式（体裁、载体、属性、来源）出发，"
    "而不是从信息内容出发；成果必须可映射、可追溯、可复用。\n"
    "输出要求：只输出一个严格合法的 JSON 对象，不要 Markdown 代码块、不要解释文字、不要注释。"
    "所有字符串使用中文；数组与对象不得缺省。"
)

_PRINCIPLE = (
    "参考规范：基础属性包括唯一资源编号、版本文号、标题、版本号、发布者、创建者、发布日期、"
    "归属领域、粒度、体裁、来源、摘要、原始地址；扩展属性按体裁补充，例如法律法规补充"
    "发布机关、施行日期、失效日期、效力，标准规范补充标准号、分类号、标准状态、实施日期、"
    "主管部门、归口单位，公文补充抄送机关、成文日期，领导指示补充领导人、领导人职务、"
    "讲话主题，会议信息补充会议届次、时间、地点、主题。"
)

PROMPT_HINTS = {
    "requirement": (
        "请根据领域、任务范式与信息需求，输出与任务范式对应的分级主题词。\n"
        "输出 JSON 结构：\n"
        '{"domain":"领域","task":"任务范式","keywords":["3-6 个主题词"],'
        '"themes":[{"level1":"一级主题词","level2":"二级主题词","level3":["三级主题词"]}],'
        '"notes":"分级依据说明"}\n'
        "要求：themes 输出 4-8 条；level1 与 level2 简洁；每条 level3 输出 2-6 个；"
        "主题词必须能落到具体的信息搜集对象上，避免空泛口号。"
    ),
    "scope": (
        "请根据领域、任务与主题词表，圈选搜集范围：推荐搜集渠道、基础属性与扩展属性。\n"
        "输出 JSON 结构：\n"
        '{"channels":[{"name":"渠道名称","url":"https://...","section":"栏目","genre":"体裁",'
        '"mode":"人工或自动","note":"说明"}],'
        '"basic_attributes":["基础属性"],'
        '"extended_attributes":[{"genre":"体裁","items":["扩展属性"]}],'
        '"mode_advice":"人工与自动如何配合的建议"}\n'
        "要求：channels 输出 3-5 条，mode 只能是「人工」或「自动」；basic_attributes 8-13 个；"
        "extended_attributes 覆盖 5-8 种体裁。"
    ),
    "template": (
        "请根据领域、主题词、渠道与基础属性，设计形式化搜集样例模板。\n"
        "输出 JSON 结构：\n"
        '{"fields":[{"name":"字段名","type":"文本或长文本或日期或链接或数字或单选",'
        '"required":true,"example":"示例值"}],'
        '"rows":[{"字段名":"值"}]}\n'
        "要求：fields 输出 8-13 个，必须包含归属领域、主题分类、采集地址、数量、体裁、发布者、"
        "来源、更新规则；rows 输出 3-5 条，每行的键名与 fields 的 name 完全一致；"
        "内容需与给定领域和主题词一致。"
    ),
    "execute": (
        "请对给定素材执行结构化采集，并模拟入库抽检。\n"
        "输出 JSON 结构：\n"
        '{"records":[{"资源编号":"","标题":"","体裁":"","发布者":"","发布日期":"YYYY-MM-DD",'
        '"主题分类":"一级/二级","采集地址":"","摘要":""}],'
        '"checks":[{"item":"检查项","status":"pass或warn或fail","detail":"说明"}],'
        '"verdict":"pass或rework","advice":"改进建议"}\n'
        "要求：records 从素材中抽取 1-5 条，不得编造素材之外的事实；checks 输出 5-8 条，"
        "覆盖标题为空、内容为空、体裁合法性、日期格式、主题匹配、重复采集；"
        "存在 fail 时 verdict 必须为 rework。"
    ),
}


# ---------------------------------------------------------------------------
# 内置样例（组织建设领域，与文档示例一致）
# ---------------------------------------------------------------------------
_SAMPLE_REQUIREMENT = {
    "domain": "组织建设",
    "task": "组织建设领域预置信息资源采集",
    "keywords": ["基层党组织建设", "发展党员", "组织设置", "换届选举", "党员教育管理"],
    "themes": [
        {
            "level1": "基层党组织建设",
            "level2": "组织设置",
            "level3": ["流动党支部", "独立党支部", "联合党支部", "临时党支部", "党总支", "基层党委"],
        },
        {
            "level1": "基层党组织建设",
            "level2": "换届选举",
            "level3": ["党的基层委员会换届选举", "党的总支部委员会换届选举", "党的支部委员会换届选举"],
        },
        {
            "level1": "发展党员",
            "level2": "申请入党",
            "level3": ["申请年龄", "入党申请书", "与入党申请人的谈话"],
        },
        {
            "level1": "发展党员",
            "level2": "入党积极分子的确定和教育培养",
            "level3": ["入党积极分子的确认", "入党积极分子集中培训", "入党积极分子教育考察"],
        },
        {
            "level1": "发展党员",
            "level2": "发展对象的确定和考察",
            "level3": ["发展对象的确定", "发展对象政治审查", "发展对象集中培训", "发展对象教育考察"],
        },
        {
            "level1": "发展党员",
            "level2": "预备党员接收",
            "level3": ["支部委员会审查", "基层党委预审", "入党志愿填写", "上级党委派人谈话"],
        },
        {
            "level1": "发展党员",
            "level2": "预备党员的教育、考察和转正",
            "level3": [
                "预备党员编入党支部情况",
                "预备党员教育",
                "预备党员考察",
                "预备党员入党宣誓",
                "预备党员转正申请",
            ],
        },
        {
            "level1": "发展党员",
            "level2": "发展党员工作的领导和纪律",
            "level3": ["发展党员工作计划", "发展党员工作检查", "发展党员工作指导", "发展党员工作制度"],
        },
    ],
    "notes": (
        "依据《中国共产党章程》、十九大报告《决胜全面建成小康社会 夺取新时代中国特色社会主义伟大胜利》、"
        "《深化党和国家机构改革方案》及组织部三定位文件，组织建设任务可分级为基层党组织建设、发展党员等主题，"
        "每个三级主题词都对应可采集的文件、事项或数据。"
    ),
}

_SAMPLE_SCOPE = {
    "channels": [
        {
            "name": "共产党员网 · 组工文件",
            "url": "https://www.12371.cn",
            "section": "组工文件",
            "genre": "公文、领导指示",
            "mode": "自动",
            "note": "栏目列表结构稳定、资源类型与数量适合网络爬虫批量获取。",
        },
        {
            "name": "中央纪委国家监委网站",
            "url": "https://www.ccdi.gov.cn",
            "section": "要闻 · 领导讲话",
            "genre": "典型事件、领导指示",
            "mode": "人工",
            "note": "单篇文献独立存在，不符合批量获取要求，需人工单条采集并录入资源库。",
        },
        {
            "name": "中国政府网 · 政策文件库",
            "url": "https://www.gov.cn",
            "section": "政策文件库",
            "genre": "法律法规、专项政策",
            "mode": "自动",
            "note": "支持按决议、决定、命令、公报、公告、通告、意见等公文种类高级检索。",
        },
        {
            "name": "国家法律法规数据库",
            "url": "https://flk.npc.gov.cn",
            "section": "法律法规",
            "genre": "法律法规",
            "mode": "自动",
            "note": "可按效力位阶与公布日期检索，适合按主题批量同步。",
        },
    ],
    "basic_attributes": [
        "唯一资源编号",
        "版本文号",
        "标题",
        "版本号",
        "发布者",
        "创建者",
        "发布日期",
        "归属领域",
        "粒度",
        "体裁",
        "来源",
        "摘要",
        "原始地址",
    ],
    "extended_attributes": [
        {"genre": "法律法规", "items": ["发布机关", "施行日期", "失效日期", "效力"]},
        {
            "genre": "标准规范",
            "items": ["标准号", "中国标准分类号", "国际标准分类号", "标准状态", "实施日期", "主管部门", "归口单位"],
        },
        {"genre": "公文", "items": ["抄送机关", "成文日期"]},
        {"genre": "领导指示", "items": ["领导人", "领导人职务", "讲话主题"]},
        {"genre": "会议信息", "items": ["会议届次", "会议时间", "会议地点", "会议主题"]},
        {"genre": "提案", "items": ["案号", "案由", "提案人", "提案形式", "承办单位", "主办单位"]},
        {"genre": "论文", "items": ["作者", "作者单位", "基金", "关键词", "分类号", "期刊号", "导师"]},
        {
            "genre": "中标公告",
            "items": ["项目编号", "项目名称", "采购人名称", "中标供应商名称", "中标金额", "评审日期", "采购方式"],
        },
    ],
    "mode_advice": (
        "以自动搜集为主、人工搜集补全：栏目列表型渠道交给爬虫按 URL 队列批量获取；"
        "单篇独立、非结构化的文献由人工采集，并按样例模板补齐基础属性与扩展属性。"
    ),
}

_TEMPLATE_FIELDS = [
    {"name": "唯一资源编号", "type": "文本", "required": True, "example": "ORG-2024-0001"},
    {"name": "归属领域", "type": "文本", "required": True, "example": "组织建设"},
    {"name": "主题分类", "type": "文本", "required": True, "example": "基层党组织建设/组织设置"},
    {"name": "标题", "type": "文本", "required": True, "example": "关于加强新时代基层党组织建设的实施意见"},
    {"name": "体裁", "type": "单选", "required": True, "example": "公文"},
    {"name": "版本文号", "type": "文本", "required": False, "example": "中组发〔2024〕3号"},
    {"name": "发布者", "type": "文本", "required": True, "example": "中共中央组织部"},
    {"name": "发布日期", "type": "日期", "required": True, "example": "2024-03-12"},
    {"name": "采集地址", "type": "链接", "required": True, "example": "https://www.12371.cn/..."},
    {"name": "原始地址", "type": "链接", "required": False, "example": "https://www.12371.cn/..."},
    {"name": "数量", "type": "数字", "required": True, "example": "1"},
    {"name": "来源", "type": "文本", "required": True, "example": "共产党员网"},
    {"name": "更新规则", "type": "文本", "required": True, "example": "栏目更新后 24 小时内增量采集"},
    {"name": "摘要", "type": "长文本", "required": False, "example": "围绕组织设置、换届选举提出规范要求。"},
]

_SAMPLE_TEMPLATE = {
    "fields": _TEMPLATE_FIELDS,
    "rows": [
        {
            "唯一资源编号": "ORG-2024-0001",
            "归属领域": "组织建设",
            "主题分类": "基层党组织建设/组织设置",
            "标题": "关于加强新时代基层党组织建设的实施意见",
            "体裁": "公文",
            "版本文号": "中组发〔2024〕3号",
            "发布者": "中共中央组织部",
            "发布日期": "2024-03-12",
            "采集地址": "https://www.12371.cn/2024/03/12/ARTI0000000001.shtml",
            "原始地址": "https://www.12371.cn/2024/03/12/ARTI0000000001.shtml",
            "数量": "1",
            "来源": "共产党员网",
            "更新规则": "栏目更新后 24 小时内增量采集",
            "摘要": "围绕组织设置、换届选举和党员教育管理提出规范化要求。",
        },
        {
            "唯一资源编号": "ORG-2018-0002",
            "归属领域": "组织建设",
            "主题分类": "基层党组织建设/组织设置",
            "标题": "中国共产党支部工作条例（试行）",
            "体裁": "法律法规",
            "版本文号": "中发〔2018〕34号",
            "发布者": "中共中央",
            "发布日期": "2018-10-28",
            "采集地址": "https://www.gov.cn/zhengce/2018-11/25/content_5343182.htm",
            "原始地址": "https://www.gov.cn/zhengce/2018-11/25/content_5343182.htm",
            "数量": "1",
            "来源": "中国政府网",
            "更新规则": "法律法规库按周同步，失效或修订时更新版本号",
            "摘要": "规范党支部的组织设置、基本任务、工作机制与组织生活。",
        },
        {
            "唯一资源编号": "ORG-2023-0003",
            "归属领域": "组织建设",
            "主题分类": "发展党员/预备党员的教育、考察和转正",
            "标题": "流动党员管理服务工作指引",
            "体裁": "公文",
            "版本文号": "",
            "发布者": "中共中央组织部",
            "发布日期": "2023-06-01",
            "采集地址": "https://www.12371.cn/2023/06/01/ARTI0000000003.shtml",
            "原始地址": "https://www.12371.cn/2023/06/01/ARTI0000000003.shtml",
            "数量": "1",
            "来源": "共产党员网",
            "更新规则": "栏目更新后 24 小时内增量采集",
            "摘要": "明确流动党员组织关系转接、教育管理与服务保障要求。",
        },
    ],
}

_SAMPLE_EXECUTE = {
    "records": [
        {
            "资源编号": "ORG-2021-0007",
            "标题": "中国共产党领导优势和组织特征",
            "体裁": "领导指示",
            "发布者": "中央纪委国家监委网站",
            "发布日期": "2021-06-28",
            "主题分类": "基层党组织建设/组织设置",
            "采集地址": "https://www.ccdi.gov.cn/yaowen/202106/t20210628_0007.html",
            "摘要": "阐释党的严密组织体系与民主集中制优势，强调完善组织设置、加强基层党组织建设。",
        },
        {
            "资源编号": "ORG-2021-0008",
            "标题": "严密组织体系是党的优势所在、力量所在",
            "体裁": "领导指示",
            "发布者": "中央纪委国家监委网站",
            "发布日期": "2021-06-28",
            "主题分类": "基层党组织建设/组织设置",
            "采集地址": "https://www.ccdi.gov.cn/yaowen/202106/t20210628_0008.html",
            "摘要": "强调坚持民主集中制、健全组织体系，把党的组织优势转化为治理效能。",
        },
    ],
    "checks": [
        {"item": "标题非空", "status": "pass", "detail": "2 条记录的标题均已成功解析。"},
        {"item": "内容非空", "status": "pass", "detail": "正文与摘要均已入库。"},
        {"item": "体裁合法性", "status": "pass", "detail": "体裁「领导指示」属于预置资源库分类。"},
        {"item": "发布日期格式", "status": "warn", "detail": "发布日期已统一为 YYYY-MM-DD，建议与原页面发布时间再次核对。"},
        {"item": "主题匹配", "status": "pass", "detail": "两条记录均可映射到「基层党组织建设/组织设置」。"},
        {"item": "重复采集", "status": "pass", "detail": "资源编号在库内唯一，未发现重复。"},
        {"item": "原始地址可用", "status": "warn", "detail": "采集地址为示例地址，正式入库前需替换为真实链接。"},
    ],
    "verdict": "pass",
    "advice": "2 条记录通过抽检，可以交付入库；建议为单篇文献补充版本文号，并在下周增量采集中复核原始地址。",
}

_SAMPLES: dict[str, dict[str, Any]] = {
    "requirement": _SAMPLE_REQUIREMENT,
    "scope": _SAMPLE_SCOPE,
    "template": _SAMPLE_TEMPLATE,
    "execute": _SAMPLE_EXECUTE,
}

_SAMPLE_MATERIAL = (
    "2021 年 6 月 28 日，中央纪委国家监委网站刊发《中国共产党领导优势和组织特征》一文。"
    "文章指出，中国共产党在百年奋斗中形成了严密的组织体系，坚持民主集中制，"
    "严密的组织体系是党的优势所在、力量所在。文章强调，要不断完善党的组织设置，"
    "加强基层党组织建设，做好发展党员和党员教育管理工作，把党的组织优势转化为治理效能。"
)


# ---------------------------------------------------------------------------
# 提示词构建
# ---------------------------------------------------------------------------
def _text(value: Any, limit: int = 400) -> str:
    return str(value if value is not None else "").strip()[:limit]


def _payload_brief(stage: str, payload: dict[str, Any]) -> str:
    domain = _text(payload.get("domain"), 60) or "未指定"
    task = _text(payload.get("task"), 120) or "未指定"
    parts = [f"领域：{domain}", f"任务范式：{task}"]

    if stage == "requirement":
        needs = _text(payload.get("needs"), 600) or "按任务范式采集领域内的预置信息资源"
        scale = _text(payload.get("scale"), 20) or "标准"
        parts += [f"信息需求：{needs}", f"主题词规模：{scale}"]
    elif stage == "scope":
        themes = payload.get("themes") or []
        if isinstance(themes, list):
            lines = []
            for theme in themes[:10]:
                if not isinstance(theme, dict):
                    continue
                level3 = theme.get("level3") or []
                level3_text = "、".join(_text(item, 40) for item in level3[:8])
                lines.append(
                    f"- {_text(theme.get('level1'), 40)} / {_text(theme.get('level2'), 60)}"
                    + (f"：{level3_text}" if level3_text else "")
                )
            if lines:
                parts.append("主题词表：\n" + "\n".join(lines))
        hints = _text(payload.get("channel_hints"), 500)
        if hints:
            parts.append(f"渠道线索：{hints}")
        mode = _text(payload.get("mode"), 20)
        if mode:
            parts.append(f"采集方式偏好：{mode}")
        parts.append(_PRINCIPLE)
    elif stage == "template":
        channels = payload.get("channels") or []
        if isinstance(channels, list):
            lines = [
                f"- {_text(item.get('name'), 60)}（{_text(item.get('genre'), 60)}，{_text(item.get('mode'), 10)}）"
                for item in channels[:8]
                if isinstance(item, dict)
            ]
            if lines:
                parts.append("搜集渠道：\n" + "\n".join(lines))
        attrs = payload.get("basic_attributes") or []
        if isinstance(attrs, list) and attrs:
            parts.append("基础属性：" + "、".join(_text(item, 30) for item in attrs[:20]))
        size = payload.get("sample_size")
        if size:
            parts.append(f"样例记录数：{size}")
        themes = payload.get("themes") or []
        if isinstance(themes, list) and themes:
            names = []
            for theme in themes[:8]:
                if isinstance(theme, dict):
                    names.append(_text(theme.get("level2"), 40))
            parts.append("主题范围：" + "、".join(item for item in names if item))
    elif stage == "execute":
        material = _text(payload.get("material"), 8000)
        parts.append("待采集素材：\n" + (material or "（未提供素材）"))
        parts.append("请按预置信息资源库的分类与样例模板，抽取资源记录并给出入库抽检结果。")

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


def _normalize_requirement(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    themes = []
    for theme in _as_list(data.get("themes")):
        if not isinstance(theme, dict):
            continue
        level1 = _text(theme.get("level1"), 60)
        level2 = _text(theme.get("level2"), 80)
        level3 = [_text(item, 80) for item in _as_list(theme.get("level3")) if _text(item)]
        if not level1 or not level2:
            continue
        themes.append({"level1": level1, "level2": level2, "level3": level3[:8]})
    if not themes:
        raise llm.LLMError("模型没有返回有效的主题词分级，请重试。")
    return {
        "domain": _text(data.get("domain"), 60) or _text(payload.get("domain"), 60),
        "task": _text(data.get("task"), 120) or _text(payload.get("task"), 120),
        "keywords": [_text(item, 40) for item in _as_list(data.get("keywords")) if _text(item)][:8],
        "themes": themes[:10],
        "notes": _text(data.get("notes"), 600),
    }


def _normalize_scope(data: dict[str, Any], payload: dict[str, Any] | None = None) -> dict[str, Any]:
    channels = []
    for channel in _as_list(data.get("channels")):
        if not isinstance(channel, dict):
            continue
        name = _text(channel.get("name"), 80)
        if not name:
            continue
        mode = _text(channel.get("mode"), 10)
        channels.append(
            {
                "name": name,
                "url": _text(channel.get("url"), 200),
                "section": _text(channel.get("section"), 60),
                "genre": _text(channel.get("genre"), 80),
                "mode": "人工" if mode.startswith("人") else "自动",
                "note": _text(channel.get("note"), 240),
            }
        )
    extended = []
    for item in _as_list(data.get("extended_attributes")):
        if not isinstance(item, dict):
            continue
        genre = _text(item.get("genre"), 40)
        items = [_text(value, 40) for value in _as_list(item.get("items")) if _text(value)]
        if genre and items:
            extended.append({"genre": genre, "items": items[:10]})
    if not channels:
        raise llm.LLMError("模型没有返回有效的搜集渠道，请重试。")
    return {
        "channels": channels[:8],
        "basic_attributes": [
            _text(item, 40) for item in _as_list(data.get("basic_attributes")) if _text(item)
        ][:20],
        "extended_attributes": extended[:10],
        "mode_advice": _text(data.get("mode_advice"), 500),
    }


def _normalize_template(data: dict[str, Any], payload: dict[str, Any] | None = None) -> dict[str, Any]:
    fields = []
    for field in _as_list(data.get("fields")):
        if not isinstance(field, dict):
            continue
        name = _text(field.get("name"), 40)
        if not name:
            continue
        field_type = _text(field.get("type"), 10) or "文本"
        if field_type not in {"文本", "长文本", "日期", "链接", "数字", "单选"}:
            field_type = "文本"
        fields.append(
            {
                "name": name,
                "type": field_type,
                "required": bool(field.get("required")),
                "example": _text(field.get("example"), 120),
            }
        )
    if not fields:
        raise llm.LLMError("模型没有返回有效的模板字段，请重试。")

    names = [field["name"] for field in fields]
    rows = []
    for row in _as_list(data.get("rows"))[:8]:
        if not isinstance(row, dict):
            continue
        rows.append({name: _text(row.get(name), 400) for name in names})
    return {"fields": fields[:16], "rows": rows}


def _normalize_execute(data: dict[str, Any], payload: dict[str, Any] | None = None) -> dict[str, Any]:
    records = []
    for record in _as_list(data.get("records")):
        if not isinstance(record, dict):
            continue
        title = _text(record.get("标题"), 160)
        if not title:
            continue
        records.append(
            {
                "资源编号": _text(record.get("资源编号"), 60),
                "标题": title,
                "体裁": _text(record.get("体裁"), 40),
                "发布者": _text(record.get("发布者"), 80),
                "发布日期": _text(record.get("发布日期"), 40),
                "主题分类": _text(record.get("主题分类"), 80),
                "采集地址": _text(record.get("采集地址"), 240),
                "摘要": _text(record.get("摘要"), 500),
            }
        )
    checks = []
    for check in _as_list(data.get("checks")):
        if not isinstance(check, dict):
            continue
        status = _text(check.get("status"), 10).lower()
        if status not in {"pass", "warn", "fail"}:
            status = "warn"
        checks.append(
            {
                "item": _text(check.get("item"), 40),
                "status": status,
                "detail": _text(check.get("detail"), 240),
            }
        )
    if not records:
        raise llm.LLMError("模型没有从素材中抽取到有效记录，请补充素材后重试。")
    return {
        "records": records[:10],
        "checks": checks[:12],
        "verdict": "rework" if _text(data.get("verdict"), 10).lower() == "rework" else "pass",
        "advice": _text(data.get("advice"), 500),
    }


_NORMALIZERS = {
    "requirement": _normalize_requirement,
    "scope": _normalize_scope,
    "template": _normalize_template,
    "execute": _normalize_execute,
}


def sample(stage: str) -> dict[str, Any]:
    return copy.deepcopy(_SAMPLES[stage])


def sample_material() -> str:
    return _SAMPLE_MATERIAL


def run(stage: str, payload: dict[str, Any] | None = None, use_sample: bool = False) -> dict[str, Any]:
    """执行一个环节，返回 {stage, source, data, model, elapsed_ms, note}。"""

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
        "source": "llm",
        "data": normalized,
        "model": cfg["model"],
        "provider": cfg["provider"],
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "note": "",
    }
