"""关联化分析（METHOD 04）流水线：提示词、结果校验与内置样例。

四个环节对应页面的工作台：
1. statistics 实例筛选与统计 → 事件数量 / 事件类型分布 + 分析优先级
2. instance   实例分析        → 现象、根源、症结 + 因果链 + 两系统五要素映射
3. classify   类分析          → 归类依据、类、共性与问题模式
4. model      构建业务模型    → 问题与根源、角色行为场景、解决方案与监测指标

没有配置大模型时自动回退到内置样例，保证演示页面始终可用。
内置样例取自文档中的疫苗监管与鸿茅药酒案例。
"""

from __future__ import annotations

import copy
import time
from typing import Any

from . import llm

STAGES = ("statistics", "instance", "classify", "model")

STAGE_TITLES = {
    "statistics": "实例筛选与统计",
    "instance": "实例分析",
    "classify": "类分析",
    "model": "构建业务模型",
}

SYSTEM_PROMPT = (
    "你是「领域知识工程学」中的关联化分析工程师，角色是工程团队中的知识工程师。\n"
    "关联化分析的定义：在任务范式下，以实例以及实例的类为分析对象，以解决问题、达成目标为出发点，"
    "通过因果分析与相关性分析两种分析方法，系统化、标准化、结构化地细分和解析两系统（主动系统、对象系统）、"
    "五要素（主体、行为、客体、时间、空间）、状态、诉求、问题、目标、方案以及效果等要素，"
    "最终建立满足任务所需的业务模型的工程方法。\n"
    "分析对象：两系统五要素各元素之间的强相关关系、互作用关系。核心是发现领域内元素间的因果关系，"
    "因为只有找到因果关系，才能找到解决问题的具体措施。\n"
    "两种分析：① 因果性分析——依据法律法规等程序性知识，细分和解析出一般性的因果关系；"
    "② 相关性分析——依据科学研究等描述性知识，判识相关性因素以及相关关系的方向与程度；"
    "当无法有效解析因果性关系时，用相关性关系逼近因果性关系。\n"
    "三个环节：实例分析 → 类分析 → 构建业务模型，前后承接、顺序推进。"
    "实例分析之前先做事件数量统计与事件类型统计（安全类死亡、安全类非死亡、非安全类），"
    "据此选择优先分析的实例。\n"
    "输出要求：只输出一个严格合法的 JSON 对象，不要 Markdown 代码块、不要解释文字、不要注释。"
    "所有字符串使用中文；数组与对象不得缺省。分析必须落到具体实例与具体要素上，避免空泛结论。"
)

PROMPT_HINTS = {
    "statistics": (
        "请对给定领域的事件素材做实例筛选与统计，为后续分析排出优先级。\n"
        "输出 JSON 结构：\n"
        '{"domain":"领域","task":"任务范式","total":事件总数,'
        '"distribution":[{"dimension":"统计维度","name":"分类名称","count":数字,'
        '"share":"占比","type":"安全类死亡或安全类非死亡或非安全类","note":"说明"}],'
        '"priorities":[{"event":"优先分析的实例","priority":"高或中或低",'
        '"reason":"为什么优先","basis":"因果性分析或相关性分析"}],'
        '"conclusion":"统计结论"}\n'
        "要求：distribution 输出 4-8 条，覆盖事件数量统计与事件类型统计两个维度；"
        "priorities 输出 2-4 条，按优先级排序；数字与素材一致，不得编造素材之外的统计。"
    ),
    "instance": (
        "请对指定实例做关联化分析中的实例分析：先描述现象，再沿强相关关系追到根源，最后点明症结。\n"
        "输出 JSON 结构：\n"
        '{"instance":"实例名称","analysis_type":"因果性分析或相关性分析",'
        '"phenomenon":["问题现象"],'
        '"root_causes":[{"cause":"根源","evidence":"素材依据","element":"所属系统与要素"}],'
        '"syndrome":["症结"],'
        '"causal_chains":[{"path":"完整因果路径","from":"起点","to":"终点","effect":"后果"}],'
        '"elements":[{"system":"主动系统或对象系统","element":"主体或行为或客体或时间或空间",'
        '"value":"实例中的具体内容"}],'
        '"conclusion":"分析结论"}\n'
        "要求：phenomenon 输出 3-6 条；root_causes 输出 2-5 条；syndrome 输出 2-4 条；"
        "causal_chains 输出 2-4 条；elements 输出 5-10 条并覆盖两个系统；"
        "因果链必须用「→」串联，且每一步都能在素材中找到依据。"
    ),
    "classify": (
        "请在实例分析的基础上做类分析：按指定依据把实例归类，归纳每一类实例的共同特点。\n"
        "输出 JSON 结构：\n"
        '{"dimension":"归类依据","basis":"为什么这样归类",'
        '"classes":[{"name":"类名称","members":["属于该类的实例"],'
        '"common":["该类实例共有特点"],"root":"该类问题的共同根源"}],'
        '"patterns":[{"pattern":"跨类问题模式","evidence":"依据"}],'
        '"conclusion":"类分析结论"}\n'
        "要求：classes 输出 2-4 类，members 每类 1-4 个；common 每类 2-4 条；"
        "patterns 输出 1-3 条；归类依据必须来自任务范式中的元素（如问题环节、事件类型、主体行为）。"
    ),
    "model": (
        "请在类分析的基础上构建业务模型：聚焦一个问题中的一个根源，建立基于特定任务的角色行为场景，"
        "并给出可监测的解决方案。\n"
        "输出 JSON 结构：\n"
        '{"model_name":"业务模型名称","problem":"要解决的问题","root_cause":"聚焦的根源",'
        '"role_scene":{"role":"角色","motivation":"动机","behavior":"行为模式","loophole":"可被利用的漏洞"},'
        '"solution":[{"measure":"解决措施","target":"针对的根源","indicator":"可观测指标"}],'
        '"monitoring":[{"indicator":"监测指标","threshold":"预警阈值","source":"数据来源"}],'
        '"effects":["预期效果"],"conclusion":"落地建议"}\n'
        "要求：solution 输出 2-4 条；monitoring 输出 3-6 条，指标必须可采集、可勾稽；"
        "effects 输出 2-4 条；业务模型要能回答「监管重点放在哪里、如何发现违规」。"
    ),
}


# ---------------------------------------------------------------------------
# 内置样例（与文档案例一致：疫苗监管、鸿茅药酒）
# ---------------------------------------------------------------------------
_SAMPLE_STATISTICS = {
    "domain": "疫苗监管",
    "task": "疫苗生产环节风险监管与业务建模",
    "total": 10,
    "distribution": [
        {
            "dimension": "问题疫苗事件 · 品种",
            "name": "狂犬病疫苗",
            "count": 7,
            "share": "70%",
            "type": "安全类非死亡",
            "note": "10 个典型问题疫苗事件中出现 7 次，明显多于其他疫苗。",
        },
        {
            "dimension": "问题疫苗事件 · 品种",
            "name": "其他疫苗",
            "count": 3,
            "share": "30%",
            "type": "安全类非死亡",
            "note": "涉及百白破、乙肝等品种，单品种出现次数均不超过 1 次。",
        },
        {
            "dimension": "2018 年中检院不予签发 · 品种",
            "name": "狂犬病疫苗",
            "count": 24,
            "share": "",
            "type": "安全类非死亡",
            "note": "4 次公示共 24 个批次、285 万（支、瓶）；冻干人用狂犬病疫苗（Vero 细胞）占比 98%。",
        },
        {
            "dimension": "事件类型",
            "name": "安全类非死亡",
            "count": 10,
            "share": "100%",
            "type": "安全类非死亡",
            "note": "与疫苗有关的问题几乎都是安全性事件，未出现安全类死亡事件。",
        },
        {
            "dimension": "问题环节",
            "name": "生产环节",
            "count": 6,
            "share": "60%",
            "type": "安全类非死亡",
            "note": "原液勾兑、使用过期原液、违规添加核酸物质等均发生在生产环节。",
        },
        {
            "dimension": "问题环节",
            "name": "批签发与飞行检查",
            "count": 4,
            "share": "40%",
            "type": "安全类非死亡",
            "note": "批签发依赖企业提交的资料，飞行检查多为事后发现。",
        },
    ],
    "priorities": [
        {
            "event": "2018 年狂犬病疫苗批签发不合格",
            "priority": "高",
            "reason": "出现次数最多，且 2018 年中检院 4 次公示涉及 24 个批次、285 万支，批次与数量集中。",
            "basis": "相关性分析",
        },
        {
            "event": "2018 年长春长生疫苗事件",
            "priority": "高",
            "reason": "生产环节存在原液勾兑、过期原液与检验记录销毁，因果链完整、可直接建模。",
            "basis": "因果性分析",
        },
        {
            "event": "大连金港疫苗事件",
            "priority": "中",
            "reason": "违规添加核酸物质以提高产量，动机与长春长生一致，可作为类分析的对照实例。",
            "basis": "相关性分析",
        },
    ],
    "conclusion": (
        "10 个典型问题疫苗事件全部属于安全类非死亡事件，狂犬病疫苗在事件次数与不予签发批次上均最集中；"
        "因此优先分析狂犬病疫苗批签发实例与长春长生生产环节实例，再向生产、批签发、飞行检查三类问题扩展。"
    ),
}

_SAMPLE_INSTANCE = {
    "instance": "2018 年长春长生疫苗事件 · 生产环节",
    "analysis_type": "因果性分析",
    "phenomenon": [
        "将抗原含量低（小于工艺标准）的不合格原液二次浓缩后再次使用。",
        "多批次原液勾兑配置，使用过期原液。",
        "销毁原始检验记录，并编造新的检验记录。",
        "效价不合格的产品仍进入批签发流程。",
    ],
    "root_causes": [
        {
            "cause": "以节约成本、增加利润为动机，压低合规生产的投入。",
            "evidence": "2017 年 2 月至 3 月，将抗原含量低的不合格原液经二次浓缩并检测达到配置标准后再次使用。",
            "element": "主动系统 · 行为",
        },
        {
            "cause": "批签发审核依赖企业提交的生产及检验记录，资料可被修改。",
            "evidence": "2014 年 8 月至 2017 年 7 月，所有涉案产品均销毁了原始检验记录。",
            "element": "对象系统 · 客体",
        },
        {
            "cause": "监管缺少对真实生产过程的持续观测，只看结果资料。",
            "evidence": "生产过程中的原辅料投入、产出数量与检验原始数据未纳入监测。",
            "element": "对象系统 · 行为",
        },
    ],
    "syndrome": [
        "真实生产情况与企业自报资料脱节。",
        "记录造假成为掩盖成本违规的手段，形成闭环。",
        "监管重点停留在批签发环节，问题发现滞后。",
    ],
    "causal_chains": [
        {
            "path": "成本压力 → 不合格原液二次加工 → 检验记录成为漏洞 → 销毁并编造记录 → 批签发通过",
            "from": "节约成本、增加利润",
            "to": "不合格疫苗流入市场",
            "effect": "质量风险外溢，企业违规成本低于收益。",
        },
        {
            "path": "原液勾兑 → 抗原含量波动 → 效价不合格 → 不予签发或召回",
            "from": "多批次原液勾兑",
            "to": "产品效价不达标",
            "effect": "同一批次内质量不一致，追溯困难。",
        },
        {
            "path": "原始记录销毁 → 生产过程不可追溯 → 监管只能事后处置",
            "from": "销毁原始检验记录",
            "to": "过程监管失效",
            "effect": "违规行为难以在发生环节被及时发现。",
        },
    ],
    "elements": [
        {"system": "主动系统", "element": "主体", "value": "长春长生生物科技股份有限公司"},
        {"system": "主动系统", "element": "行为", "value": "原液勾兑、使用过期原液、销毁并编造检验记录"},
        {"system": "主动系统", "element": "客体", "value": "疫苗原液、批签发资料与检验记录"},
        {"system": "主动系统", "element": "时间", "value": "2014 年 8 月至 2017 年 7 月"},
        {"system": "主动系统", "element": "空间", "value": "疫苗生产车间与质量检验室"},
        {"system": "对象系统", "element": "主体", "value": "国家药品监督管理局、中检院"},
        {"system": "对象系统", "element": "行为", "value": "批签发审核、飞行检查"},
        {"system": "对象系统", "element": "客体", "value": "批签发资料、生产及检验记录"},
        {"system": "对象系统", "element": "时间", "value": "批签发与公示时点"},
        {"system": "对象系统", "element": "空间", "value": "批签发审核与监管平台"},
    ],
    "conclusion": (
        "长春长生事件是一条完整的因果链：成本压力驱动原液违规使用，检验记录随之成为漏洞，"
        "企业通过销毁与编造记录让批签发「看起来合规」。因此监管重点必须前移到生产过程，"
        "用原辅料与产出的数量勾稽、生产过程数据直采来穿透企业自报资料。"
    ),
}

_SAMPLE_CLASSIFY = {
    "dimension": "问题环节",
    "basis": (
        "以任务范式中的「生产—批签发—监管」环节为归类依据：同一环节上的实例共享行为模式与监管接口，"
        "便于归并同类根源。"
    ),
    "classes": [
        {
            "name": "疫苗生产环节",
            "members": ["长春长生疫苗事件", "大连金港疫苗事件", "原液勾兑与过期原液问题"],
            "common": [
                "动机一致：节约成本、增加利润。",
                "手段一致：原液勾兑、使用过期原液、违规添加核酸物质。",
                "伴随行为：修改或销毁生产检验记录。",
            ],
            "root": "成本压力叠加生产过程不透明，违规收益高于违规成本。",
        },
        {
            "name": "批签发环节",
            "members": ["批签发资料造假", "效价不合格仍申报"],
            "common": [
                "审核依据主要来自企业提交的生产及检验记录。",
                "缺少对原始数据与批记录时间戳的交叉核验。",
            ],
            "root": "资料审核无法穿透真实生产过程。",
        },
        {
            "name": "飞行检查环节",
            "members": ["飞行检查发现问题", "事后召回与处罚"],
            "common": [
                "问题多在事后被发现，处置滞后。",
                "检查结果难以形成持续的监测指标。",
            ],
            "root": "缺少过程性、可连续采集的监测指标。",
        },
    ],
    "patterns": [
        {
            "pattern": "成本动机——记录造假——通过审核，构成一个跨环节的闭环。",
            "evidence": "长春长生销毁原始检验记录后编造新记录；批签发只审核企业提交资料。",
        },
        {
            "pattern": "生产环节的违规会在批签发环节留下数量与时间上的异常。",
            "evidence": "不合格原液二次加工导致原辅料投入与产出数量不匹配。",
        },
    ],
    "conclusion": (
        "三类问题按环节归类后，共同根源指向「生产过程不可见」：企业掌握真实数据，监管掌握的是企业自报资料。"
        "业务模型应聚焦生产环节，并把批签发作为交叉校验点。"
    ),
}

_SAMPLE_MODEL = {
    "model_name": "疫苗生产过程风险监管业务模型",
    "problem": "生产环节违规成本低、过程不透明，不合格疫苗仍可进入批签发，质量风险外溢。",
    "root_cause": "成本压力下的原液勾兑与记录造假形成闭环，监管只掌握企业自报资料，缺少对真实生产过程的观测。",
    "role_scene": {
        "role": "疫苗生产企业（生产与质量负责人）",
        "motivation": "节约成本、增加利润、确保通过批签发",
        "behavior": "不合格原液二次加工、多批次勾兑、使用过期原液、销毁并编造检验记录",
        "loophole": "批签发只审核企业提交的记录，原辅料投入与产出数量之间没有强制勾稽。",
    },
    "solution": [
        {
            "measure": "原辅料—产出数量勾稽",
            "target": "原液超量使用、勾兑与过期原液",
            "indicator": "原辅料采购量、出库量、投产批次、产出量、损耗率",
        },
        {
            "measure": "生产过程数据直采",
            "target": "企业自报资料失真",
            "indicator": "批记录时间戳、设备运行数据、检验原始数据",
        },
        {
            "measure": "记录完整性校验",
            "target": "检验记录销毁与编造",
            "indicator": "检验记录连续性、版本一致性、异常补录率",
        },
        {
            "measure": "批签发交叉核验",
            "target": "带病申报与审核穿透不足",
            "indicator": "申报资料与直采数据的一致率、异常批次拦截率",
        },
    ],
    "monitoring": [
        {
            "indicator": "原辅料采购数量与产出数量的偏差",
            "threshold": "单批次偏差超过 5% 触发预警",
            "source": "企业生产经营系统",
        },
        {
            "indicator": "检验记录版本与补录次数",
            "threshold": "同一批次补录超过 1 次或版本不一致即预警",
            "source": "质量检验系统",
        },
        {
            "indicator": "批记录时间戳连续性",
            "threshold": "出现时间断档或跨批次复用即预警",
            "source": "生产设备与批记录系统",
        },
        {
            "indicator": "批签发申报与直采数据一致率",
            "threshold": "一致率低于 95% 进入人工复核",
            "source": "批签发平台 + 直采数据",
        },
    ],
    "effects": [
        "把监管重点从批签发前移到疫苗生产过程，问题在生产环节即可被发现。",
        "用数量勾稽与数据直采穿透企业自报资料，让记录造假在数据异常中暴露。",
        "业务模型可复用到其他生物制品生产领域，形成可配置的监管规则。",
    ],
    "conclusion": (
        "以生产环节为监管重点，建立「数量勾稽 + 数据直采 + 记录校验 + 批签发交叉核验」的业务模型，"
        "当企业为节约成本进行不合格原液二次加工时，数量与记录上的异常会先于产品流出被发现。"
    ),
}

_SAMPLES: dict[str, dict[str, Any]] = {
    "statistics": _SAMPLE_STATISTICS,
    "instance": _SAMPLE_INSTANCE,
    "classify": _SAMPLE_CLASSIFY,
    "model": _SAMPLE_MODEL,
}

_SAMPLE_EVENT_MATERIAL = (
    "领域：疫苗监管。统计对象：10 个典型问题疫苗事件与 2018 年中检院不予签发公示。\n"
    "1. 2018 年以来中检院分别于 3 月 6 日、10 月 17 日、11 月 13 日、11 月 20 日公示不予签发信息；"
    "狂犬病疫苗涉及 24 个批次、285 万（支、瓶），主要为冻干人用狂犬病疫苗（Vero 细胞）与人用狂犬病疫苗（Vero 细胞），"
    "其中冻干剂型占比 98%。\n"
    "2. 10 个典型问题疫苗事件中，狂犬病疫苗出现 7 次，明显多于其他疫苗。\n"
    "3. 2018 年长春长生疫苗事件：2017 年 2 月至 3 月将抗原含量低（小于工艺标准）的不合格原液，"
    "经二次浓缩并检测达到配置标准后再次使用；2014 年 8 月至 2017 年 7 月，所有涉案产品均销毁了原始检验记录。\n"
    "4. 大连金港疫苗事件：违规添加核酸物质，目的是增加疫苗产量、获取更高利润。\n"
    "5. 从事件类型看，几乎与疫苗有关的问题都是安全性事件，未出现安全类死亡事件。"
)

_SAMPLE_INSTANCE_MATERIAL = (
    "2018 年长春长生疫苗事件。2017 年 2 月至 3 月，长春长生将抗原含量低（小于工艺标准）的不合格原液，"
    "经二次浓缩并检测达到配置标准后再次使用；2014 年 8 月至 2017 年 7 月，所有涉案产品均销毁了原始检验记录。"
    "企业生产最终需要经过批签发才可上市销售，而批签发审核的一项重要资料就是生产及检验记录。"
    "当企业为了节约成本将不合格原液进行二次加工时，第一次的检验记录就会成为漏洞；为遮掩这一事实，"
    "企业会去销毁原液的检验记录，并编造新的检验记录。"
)


# ---------------------------------------------------------------------------
# 提示词构建
# ---------------------------------------------------------------------------
def _text(value: Any, limit: int = 400) -> str:
    return str(value if value is not None else "").strip()[:limit]


def _list_text(value: Any, limit: int = 160) -> str:
    if not isinstance(value, list):
        return ""
    return "、".join(_text(item, limit) for item in value if _text(item))


def _distribution_brief(items: Any, limit: int = 8) -> str:
    lines = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        lines.append(
            f"- {_text(item.get('dimension'), 40)} / {_text(item.get('name'), 60)}："
            f"{_text(item.get('count'), 10)} 件（{_text(item.get('share'), 10)}）"
            f"｜{_text(item.get('type'), 20)}"
        )
    return "\n".join(lines[:limit])


def _payload_brief(stage: str, payload: dict[str, Any]) -> str:
    domain = _text(payload.get("domain"), 60) or "未指定"
    task = _text(payload.get("task"), 160) or "未指定"
    parts = [f"领域：{domain}", f"任务范式：{task}"]

    if stage == "statistics":
        material = _text(payload.get("event_material"), 8000)
        dimension = _text(payload.get("dimension"), 40) or "问题类型"
        parts += [
            f"事件素材：\n{material or '（未提供事件素材）'}",
            f"统计维度偏好：{dimension}",
            "请统计事件数量与事件类型（安全类死亡 / 安全类非死亡 / 非安全类），并给出优先分析实例。",
        ]
    elif stage == "instance":
        instance = _text(payload.get("instance"), 160) or "（未指定实例）"
        material = _text(payload.get("instance_material"), 8000)
        mode = _text(payload.get("analysis_mode"), 20)
        parts += [
            f"待分析实例：{instance}",
            f"实例素材：\n{material or '（未提供实例素材）'}",
            f"分析方式偏好：{mode or '自动判断'}",
        ]
        previous = payload.get("statistics")
        if isinstance(previous, dict):
            priorities = previous.get("priorities") or []
            if isinstance(priorities, list) and priorities:
                lines = [
                    f"- {_text(item.get('event'), 80)}（{_text(item.get('priority'), 10)}）"
                    for item in priorities[:6]
                    if isinstance(item, dict)
                ]
                parts.append("已排定的分析优先级：\n" + "\n".join(lines))
    elif stage == "classify":
        basis = _text(payload.get("classify_basis"), 200)
        dimension = _text(payload.get("classify_dimension"), 60) or "问题环节"
        parts += [f"归类依据偏好：{dimension}", f"补充说明：{basis or '（无）'}"]
        instance = payload.get("instance_result")
        if isinstance(instance, dict):
            parts.append(
                "实例分析结果：\n"
                f"- 实例：{_text(instance.get('instance'), 120)}\n"
                f"- 现象：{_list_text(instance.get('phenomenon'), 100)}\n"
                f"- 症结：{_list_text(instance.get('syndrome'), 100)}"
            )
            causes = instance.get("root_causes") or []
            if isinstance(causes, list):
                lines = [f"- {_text(item.get('cause'), 120)}" for item in causes[:6] if isinstance(item, dict)]
                if lines:
                    parts.append("已识别根源：\n" + "\n".join(lines))
    elif stage == "model":
        focus = _text(payload.get("model_focus"), 200)
        role = _text(payload.get("role"), 80) or "监管对象企业"
        goal = _text(payload.get("model_goal"), 800)
        parts += [
            f"聚焦的问题：{focus or '（由类分析结果自动选择）'}",
            f"角色：{role}",
            f"建模目标：{goal or '建立可监测、可落地的业务模型'}",
        ]
        classify = payload.get("classify_result")
        if isinstance(classify, dict):
            classes = classify.get("classes") or []
            if isinstance(classes, list):
                lines = [
                    f"- {_text(item.get('name'), 60)}：{_list_text(item.get('common'), 80)}"
                    for item in classes[:5]
                    if isinstance(item, dict)
                ]
                if lines:
                    parts.append("类分析结果：\n" + "\n".join(lines))
        instance = payload.get("instance_result")
        if isinstance(instance, dict):
            causes = instance.get("root_causes") or []
            if isinstance(causes, list):
                lines = [f"- {_text(item.get('cause'), 120)}" for item in causes[:6] if isinstance(item, dict)]
                if lines:
                    parts.append("实例根源：\n" + "\n".join(lines))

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


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return max(0, int(float(value)))
    except (TypeError, ValueError):
        return default


def _normalize_statistics(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    distribution = []
    for item in _as_list(data.get("distribution")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 80)
        if not name:
            continue
        event_type = _text(item.get("type"), 20)
        if event_type not in {"安全类死亡", "安全类非死亡", "非安全类"}:
            event_type = "非安全类"
        distribution.append(
            {
                "dimension": _text(item.get("dimension"), 40),
                "name": name,
                "count": _as_int(item.get("count")),
                "share": _text(item.get("share"), 20),
                "type": event_type,
                "note": _text(item.get("note"), 240),
            }
        )
    if not distribution:
        raise llm.LLMError("模型没有返回有效的事件统计，请重试。")

    priorities = []
    for item in _as_list(data.get("priorities")):
        if not isinstance(item, dict):
            continue
        event = _text(item.get("event"), 160)
        if not event:
            continue
        priority = _text(item.get("priority"), 10)
        if priority not in {"高", "中", "低"}:
            priority = "中"
        basis = _text(item.get("basis"), 20)
        if basis not in {"因果性分析", "相关性分析"}:
            basis = "相关性分析"
        priorities.append(
            {
                "event": event,
                "priority": priority,
                "reason": _text(item.get("reason"), 300),
                "basis": basis,
            }
        )

    total = _as_int(data.get("total"))
    if not total:
        total = max((item["count"] for item in distribution), default=0)
    return {
        "domain": _text(data.get("domain"), 60) or _text(payload.get("domain"), 60),
        "task": _text(data.get("task"), 160) or _text(payload.get("task"), 160),
        "total": total,
        "distribution": distribution[:10],
        "priorities": priorities[:6],
        "conclusion": _text(data.get("conclusion"), 600),
    }


def _normalize_instance(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    phenomenon = [_text(item, 200) for item in _as_list(data.get("phenomenon")) if _text(item)]
    syndrome = [_text(item, 200) for item in _as_list(data.get("syndrome")) if _text(item)]

    root_causes = []
    for item in _as_list(data.get("root_causes")):
        if not isinstance(item, dict):
            continue
        cause = _text(item.get("cause"), 200)
        if not cause:
            continue
        root_causes.append(
            {
                "cause": cause,
                "evidence": _text(item.get("evidence"), 300),
                "element": _text(item.get("element"), 60),
            }
        )

    chains = []
    for item in _as_list(data.get("causal_chains")):
        if not isinstance(item, dict):
            continue
        path = _text(item.get("path"), 400)
        if not path:
            continue
        chains.append(
            {
                "path": path,
                "from": _text(item.get("from"), 100),
                "to": _text(item.get("to"), 100),
                "effect": _text(item.get("effect"), 200),
            }
        )

    elements = []
    for item in _as_list(data.get("elements")):
        if not isinstance(item, dict):
            continue
        system = _text(item.get("system"), 20)
        if system not in {"主动系统", "对象系统"}:
            system = "对象系统"
        element = _text(item.get("element"), 20)
        if element not in {"主体", "行为", "客体", "时间", "空间"}:
            element = "主体"
        value = _text(item.get("value"), 160)
        if value:
            elements.append({"system": system, "element": element, "value": value})

    if not phenomenon and not root_causes:
        raise llm.LLMError("模型没有返回有效的实例分析（现象与根源均缺失），请重试。")

    analysis_type = _text(data.get("analysis_type"), 20)
    if analysis_type not in {"因果性分析", "相关性分析"}:
        analysis_type = "因果性分析"

    return {
        "instance": _text(data.get("instance"), 160) or _text(payload.get("instance"), 160),
        "analysis_type": analysis_type,
        "phenomenon": phenomenon[:8],
        "root_causes": root_causes[:8],
        "syndrome": syndrome[:6],
        "causal_chains": chains[:6],
        "elements": elements[:14],
        "conclusion": _text(data.get("conclusion"), 600),
    }


def _normalize_classify(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    classes = []
    for item in _as_list(data.get("classes")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 80)
        if not name:
            continue
        classes.append(
            {
                "name": name,
                "members": [_text(value, 120) for value in _as_list(item.get("members")) if _text(value)][:8],
                "common": [_text(value, 200) for value in _as_list(item.get("common")) if _text(value)][:6],
                "root": _text(item.get("root"), 240),
            }
        )
    if not classes:
        raise llm.LLMError("模型没有返回有效的分类结果，请重试。")

    patterns = []
    for item in _as_list(data.get("patterns")):
        if not isinstance(item, dict):
            continue
        pattern = _text(item.get("pattern"), 240)
        if pattern:
            patterns.append({"pattern": pattern, "evidence": _text(item.get("evidence"), 300)})

    return {
        "dimension": _text(data.get("dimension"), 40) or _text(payload.get("classify_dimension"), 40),
        "basis": _text(data.get("basis"), 400),
        "classes": classes[:6],
        "patterns": patterns[:5],
        "conclusion": _text(data.get("conclusion"), 600),
    }


def _normalize_model(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    scene = data.get("role_scene")
    if not isinstance(scene, dict):
        scene = {}
    role_scene = {
        "role": _text(scene.get("role"), 120),
        "motivation": _text(scene.get("motivation"), 240),
        "behavior": _text(scene.get("behavior"), 300),
        "loophole": _text(scene.get("loophole"), 300),
    }

    solution = []
    for item in _as_list(data.get("solution")):
        if not isinstance(item, dict):
            continue
        measure = _text(item.get("measure"), 160)
        if not measure:
            continue
        solution.append(
            {
                "measure": measure,
                "target": _text(item.get("target"), 200),
                "indicator": _text(item.get("indicator"), 240),
            }
        )

    monitoring = []
    for item in _as_list(data.get("monitoring")):
        if not isinstance(item, dict):
            continue
        indicator = _text(item.get("indicator"), 160)
        if not indicator:
            continue
        monitoring.append(
            {
                "indicator": indicator,
                "threshold": _text(item.get("threshold"), 160),
                "source": _text(item.get("source"), 160),
            }
        )

    model_name = _text(data.get("model_name"), 120)
    if not model_name and not solution:
        raise llm.LLMError("模型没有返回有效的业务模型（名称与方案均缺失），请重试。")

    return {
        "model_name": model_name or "业务模型",
        "problem": _text(data.get("problem"), 400),
        "root_cause": _text(data.get("root_cause"), 400),
        "role_scene": role_scene,
        "solution": solution[:8],
        "monitoring": monitoring[:10],
        "effects": [_text(value, 240) for value in _as_list(data.get("effects")) if _text(value)][:6],
        "conclusion": _text(data.get("conclusion"), 800),
    }


_NORMALIZERS = {
    "statistics": _normalize_statistics,
    "instance": _normalize_instance,
    "classify": _normalize_classify,
    "model": _normalize_model,
}


def sample(stage: str) -> dict[str, Any]:
    return copy.deepcopy(_SAMPLES[stage])


def sample_materials() -> dict[str, str]:
    return {
        "event_material": _SAMPLE_EVENT_MATERIAL,
        "instance_material": _SAMPLE_INSTANCE_MATERIAL,
    }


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
