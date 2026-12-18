"""结构化表达（METHOD 06）流水线：提示词、结果校验与内置样例。

四个环节对应页面的工作台：

1. requirement 表达需求与资源匹配 → 信息类型、传递对象、形式 / 内容需求、预置资源命中
2. template    模板设计           → 体裁、符号、形态 + 模板大纲与格式规范
3. content     内容与本体赋值     → 实体 → 本体 → 参数赋值 + 确定性正文
4. command     指令设计           → 指令格式、寻址、语言类型、语言功能 + 可执行指令

方法定义来自《领域知识工程学》第六章：结构化表达是在任务范式下，以特定任务场景为导向，
以人和机为信息传递对象，通过设计调用模板库和指令库等预置资源，实现向特定场景下输出
确定性信息的生产方法。两个实现环节分别是「优先调用预置资源」和「其次设计新模板与新指令」。

没有配置大模型时自动回退到内置样例（危化品风险预警简报 + 苯胺企业监测指令），
保证演示页面始终可用。
"""

from __future__ import annotations

import copy
import time
from typing import Any

from . import llm

STAGES = ("requirement", "template", "content", "command")

STAGE_TITLES = {
    "requirement": "表达需求与资源匹配",
    "template": "模板设计",
    "content": "内容与本体赋值",
    "command": "指令设计",
}

SYSTEM_PROMPT = (
    "你是「领域知识工程学」中的结构化表达工程师，角色是工程团队中的领域知识工程师。\n"
    "结构化表达的定义：在任务范式下，以特定任务场景为导向，以人和机为信息传递对象，"
    "通过设计调用模板库和指令库等预置资源，实现向特定场景下输出确定性信息的生产方法。\n"
    "成果：预置资源中的模板库和指令库。模板库是对人输出的各种体裁形式（通知、报告、简报等）"
    "及知识谱系关系的模板库；指令库是计算机在特定任务下所能执行的全部指令的集合"
    "（如红色预警指令、橙色预警指令、黄色预警指令）。\n"
    "两个实现环节：① 优先调用预置资源内模板库和指令库中的已有模板和指令，直接向人和机输出信息；"
    "② 预置资源中没有相应模板时，根据任务需要设计新模板与新指令。"
    "新模板的信息形式设计包括选定体裁、选定符号、选定形态三个步骤；"
    "信息内容设计包括选择实体、替换本体两个步骤。新指令的设计包括指令格式（地址结构、操作码结构）、"
    "指令寻址方式、指令类型与功能，以及编写指令的语言类型（Java / PHP / Python 等）与语言功能。\n"
    "前提：信息属性中的内容和形式都已被形式化搜集、主题化标引、逻辑化存储处理过，"
    "因此本环节的输入是已经确定的本体、实体与业务模型。\n"
    "结构化表达要解决的是情报、方案和指令的『标识』问题：在特定任务场景中，"
    "特定信息与信息组合的内容和形式都是确定的、结构化的。\n"
    "输出要求：只输出一个严格合法的 JSON 对象，不要 Markdown 代码块、不要解释文字、不要注释。"
    "所有字符串使用中文；数组与对象不得缺省。所有内容必须落到具体任务、具体实体与具体格式上，避免空泛结论。"
)

PROMPT_HINTS = {
    "requirement": (
        "请完成结构化表达的第一步：在任务范式下分析表达需求，并判断能否命中预置资源。\n"
        "输出 JSON 结构：\n"
        '{"scenario":"任务场景","task":"任务范式",'
        '"information_types":[{"type":"情报或方案或指令","purpose":"要解决什么问题","example":"具体产物"}],'
        '"audiences":[{"target":"人或机","role":"接收角色","channel":"传递通道"}],'
        '"needs":[{"dimension":"形式或内容或时效或权限","need":"具体要求"}],'
        '"resource_match":[{"resource":"模板库或指令库","name":"预置资源名称","hit":true或false,'
        '"note":"命中情况与缺口"}],'
        '"decision":"调用预置资源或设计新模板与新指令","conclusion":"结论"}\n'
        "要求：information_types 输出 1-4 条；audiences 输出 2-4 条且必须同时覆盖人与机；"
        "needs 输出 3-6 条；resource_match 输出 2-5 条，明确指出命中项与缺口。"
    ),
    "template": (
        "请设计一个对人输出的信息模板：先定形式（体裁、符号、形态），再给出模板大纲与格式规范。\n"
        "输出 JSON 结构：\n"
        '{"template_name":"模板名称","genre":"体裁",'
        '"symbols":[{"kind":"文字或图表或图像或视频或音频","usage":"在模板中如何使用"}],'
        '"form":{"role":"模板作用，如情报或方案或指令","granularity":"粒度，如条或篇或章或节",'
        '"format":"版式与字体字号行距等格式规范"},'
        '"outline":[{"section":"章节或部位","purpose":"这一部分承担什么作用","binding":"需要赋值的内容"}],'
        '"conclusion":"设计说明"}\n'
        "要求：symbols 输出 1-4 条；outline 输出 5-9 条，必须覆盖抬头、正文分段、附件与落款；"
        "format 必须给出可执行的版式参数。若已有预置模板，请说明在其基础上做了哪些改写。"
    ),
    "content": (
        "请完成信息内容设计：先选择实体，再把实体替换为本体并赋值，最后输出确定性的正文。\n"
        "输出 JSON 结构：\n"
        '{"document_title":"成品标题","recipient":"主送机关或接收方",'
        '"entities":[{"placeholder":"模板中的占位","value":"赋值结果","ontology":"对应本体",'
        '"source":"取值来源"}],'
        '"paragraphs":[{"heading":"段落标题","text":"赋值后的确定性正文"}],'
        '"footer":{"issuer":"落款单位","date":"落款日期"},'
        '"conclusion":"内容设计说明"}\n'
        "要求：entities 输出 5-12 条，覆盖时间、地点、主体、数量与指标；"
        "paragraphs 输出 2-5 段，正文中不得保留未赋值的占位符；"
        "所有数值必须与素材一致，不得编造。"
    ),
    "command": (
        "请设计一条可执行的指令，让机器按确定性结构接收并处理信息。\n"
        "输出 JSON 结构：\n"
        '{"command_name":"指令名称","level":"红色或橙色或黄色或普通",'
        '"language":"Python或Java或JavaScript或伪代码",'
        '"format":{"opcode":"操作码","addressing":"寻址方式","operands":["操作数"]},'
        '"function":"指令功能","code":"完整可运行的示例代码",'
        '"io":[{"name":"字段名","type":"类型","direction":"输入或输出"}],'
        '"tests":[{"case":"测试场景","expect":"预期结果"}],'
        '"conclusion":"指令设计说明"}\n'
        "要求：code 使用给定语言的真实语法，包含异常处理与幂等判断；io 输出 3-8 条；"
        "tests 输出 2-4 条，覆盖触发、边界与不触发三种情况；操作码与寻址方式要写清楚。"
    ),
}


# ---------------------------------------------------------------------------
# 内置样例（危化品风险预警简报 + 苯胺精馏单元监测指令）
# ---------------------------------------------------------------------------
_SAMPLE_REQUIREMENT = {
    "scenario": "危险化学品安全监督管理 · 风险预警",
    "task": "危险化学品重大风险监测预警与情报报送",
    "information_types": [
        {
            "type": "情报",
            "purpose": "向监管部门领导报送全国苯胺生产企业精馏单元的风险预警整体情况。",
            "example": "《关于 2019 年 8 月全国苯胺生产企业风险预警情况的报告》简报",
        },
        {
            "type": "指令",
            "purpose": "向风险企业与属地监管部门推送分级预警，触发核查与处置流程。",
            "example": "红色 / 橙色 / 黄色风险预警指令",
        },
    ],
    "audiences": [
        {"target": "人", "role": "应急管理部领导、危险化学品安全监督管理司负责人", "channel": "公文简报（红头文件）"},
        {"target": "人", "role": "风险企业负责人、属地应急管理部门", "channel": "预警短信 / 预警语音 / 预警公文"},
        {"target": "机", "role": "第三方监管平台、企业生产管理系统", "channel": "结构化预警指令"},
    ],
    "needs": [
        {
            "dimension": "形式",
            "need": "体裁固定为简报；符号以文字为主，辅以区域分布表与附件名单表；形态为情报，精确到条，按公文格式排版。",
        },
        {
            "dimension": "内容",
            "need": "需要赋值的是企业名称、省份、预警次数、占比与时间点，全部来自实体库与本体库。",
        },
        {
            "dimension": "时效",
            "need": "按月监测，次月 1 日前完成简报报送，预警指令需在监测到异常后即时下发。",
        },
        {
            "dimension": "权限",
            "need": "向领导报送的简报对企业名称脱敏为「XXXXX 企业」；向企业推送的指令保留全称与处置要求。",
        },
    ],
    "resource_match": [
        {
            "resource": "模板库",
            "name": "风险预警简报模板",
            "hit": True,
            "note": "通用简报模板已存在，红头、主送机关、三级标题与落款结构可直接复用。",
        },
        {
            "resource": "模板库",
            "name": "附件企业名单表格模板",
            "hit": True,
            "note": "附件 1 的表格结构（序号 / 单位名称 / 预警次数 / 省份）与模板一致。",
        },
        {
            "resource": "指令库",
            "name": "红色 / 橙色 / 黄色预警指令",
            "hit": True,
            "note": "分级预警指令已存在，等级阈值由数量化计算的指标给出。",
        },
        {
            "resource": "指令库",
            "name": "苯胺精馏单元监测指令",
            "hit": False,
            "note": "领域监测指令缺失，需要按新指令设计流程补充并入库。",
        },
    ],
    "decision": "优先调用预置资源中的简报模板与分级预警指令，仅新增「苯胺精馏单元」领域监测指令。",
    "conclusion": (
        "本任务的信息类型是情报与指令的组合，传递对象同时覆盖人与机。"
        "简报模板和分级预警指令均已命中预置资源，可直接调用；唯一的缺口是苯胺精馏单元的领域监测指令，"
        "需要按新指令设计流程补充。"
    ),
}

_SAMPLE_TEMPLATE = {
    "template_name": "危险化学品安全监督管理 · 风险预警简报模板",
    "genre": "简报",
    "symbols": [
        {"kind": "文字", "usage": "红头、发文字号、主送机关、三级标题、正文与落款，全部使用固定位置与字体。"},
        {"kind": "图表", "usage": "正文中用区域分布表呈现省份与企业数；附件用名单表列出逐家企业。"},
    ],
    "form": {
        "role": "情报",
        "granularity": "条",
        "format": (
            "标题小标宋二号居中；正文仿宋三号；行距固定值 28 磅；红头 + 发文字号 + 主送机关 + 正文 + 落款；"
            "附件另起一页，表格线为单线。"
        ),
    },
    "outline": [
        {"section": "红头与发文字号", "purpose": "标识发文机关与文号", "binding": "风险监测和综合减灾司〔2019〕XX 号"},
        {"section": "主送机关", "purpose": "明确情报送达对象", "binding": "应急管理部领导"},
        {"section": "标题", "purpose": "概括时间、对象与事项", "binding": "关于 2019 年 8 月全国苯胺生产企业风险预警情况的报告"},
        {
            "section": "一、整体情况",
            "purpose": "给出监测总量、风险企业数与占比",
            "binding": "58 家 / 10 家 / 17.2% / 8 类风险",
        },
        {
            "section": "二、风险企业分布情况",
            "purpose": "按区域、类型、主要问题与预警次数四个角度细分",
            "binding": "XX 省（3 家）、XX 省（3 家）、XX 省（2 家）",
        },
        {
            "section": "三、风险预警处置情况",
            "purpose": "说明核查与处置进度",
            "binding": "核查比例 100%；处置比例 100%",
        },
        {"section": "附件", "purpose": "提供可核查的企业名单与区域分布", "binding": "附件 1 企业名单；附件 2 区域分布"},
        {"section": "落款", "purpose": "标明发文单位与日期", "binding": "风险监测和综合减灾司 / 危险化学品安全监督管理司 · 2019 年 9 月 1 日"},
    ],
    "conclusion": (
        "模板沿用通用简报的体裁与版式，只替换内容层的实体与本体；"
        "「条」粒度要求每一段都有固定句式与固定字段，模型或程序只需填入参数即可。"
    ),
}

_SAMPLE_CONTENT = {
    "document_title": "关于 2019 年 8 月全国苯胺生产企业风险预警情况的报告",
    "recipient": "应急管理部领导",
    "entities": [
        {"placeholder": "20XX", "value": "2019", "ontology": "年份", "source": "时间本体"},
        {"placeholder": "XX 月", "value": "8 月", "ontology": "月份", "source": "时间本体"},
        {"placeholder": "XX 省", "value": "浙江省", "ontology": "省份", "source": "行政区划本体"},
        {"placeholder": "XX 省（第二处）", "value": "江苏省", "ontology": "省份", "source": "行政区划本体"},
        {"placeholder": "XX 省（第三处）", "value": "山东省", "ontology": "省份", "source": "行政区划本体"},
        {"placeholder": "XX 家（监测总量）", "value": "58 家", "ontology": "企业数量", "source": "企业实体库统计"},
        {"placeholder": "XX 家（风险企业）", "value": "10 家", "ontology": "风险企业数量", "source": "企业实体库统计"},
        {"placeholder": "XX%", "value": "17.2%", "ontology": "占比", "source": "指标本体"},
        {"placeholder": "XXXXX 企业", "value": "某苯胺生产企业", "ontology": "企业", "source": "企业实体库（脱敏）"},
        {"placeholder": "8 月 31 日", "value": "2019 年 8 月 31 日", "ontology": "时间点", "source": "时间本体"},
    ],
    "paragraphs": [
        {
            "heading": "一、整体情况",
            "text": (
                "2019 年 8 月，根据对全国 58 家苯胺生产企业精馏单元情况的监测，共发现 10 家企业存在风险，"
                "占全国苯胺生产企业总量的比重为 17.2%；存在的风险类型共 8 类。"
            ),
        },
        {
            "heading": "二、风险企业分布情况",
            "text": (
                "从风险企业的数量来看，2019 年 8 月精馏单元存在风险的苯胺生产企业主要分布在："
                "浙江省（3 家）、江苏省（3 家）、山东省（2 家）。从风险企业占比来看，"
                "浙江省（30%）、江苏省（30%）、山东省（20%）风险企业占比较高。"
            ),
        },
        {
            "heading": "三、风险预警处置情况",
            "text": (
                "截至 2019 年 8 月 31 日，针对风险预警的 10 家企业，已完成其中 10 家企业的风险核查，"
                "核查比例 100%；对其中 10 家企业进行了处置，处置比例 100%。以上报告，请审阅。"
            ),
        },
    ],
    "footer": {"issuer": "风险监测和综合减灾司 / 危险化学品安全监督管理司", "date": "2019 年 9 月 1 日"},
    "conclusion": (
        "正文中的每个占位都已被本体赋值：时间落到时间点，地点落到省份，数量落到企业数量与占比，"
        "企业名称按权限脱敏。成品不再包含任何未赋值占位符，可直接进入签发流程。"
    ),
}

_COMMAND_CODE = """from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class RiskLevel(Enum):
    RED = "红色"
    ORANGE = "橙色"
    YELLOW = "黄色"


@dataclass(frozen=True)
class AlertCommand:
    enterprise_id: str
    level: RiskLevel
    metric: str
    measured: float
    threshold: float
    measured_at: datetime


CHANNELS = {
    RiskLevel.RED: ("短信+语音+公文", "1 小时内现场核查"),
    RiskLevel.ORANGE: ("短信+公文", "24 小时内核查"),
    RiskLevel.YELLOW: ("短信", "3 个工作日内核查"),
}


def dispatch(command: AlertCommand, sent: set[tuple[str, str]]) -> dict:
    \"\"\"红色预警指令：校验参数、判重后向企业与属地监管部门推送。\"\"\"
    if command.level is not RiskLevel.RED:
        return {"sent": False, "reason": "非红色预警，转由低等级指令处理"}
    if command.measured < command.threshold:
        return {"sent": False, "reason": "实测值未达红色阈值"}
    dedup_key = (command.enterprise_id, command.measured_at.strftime("%Y%m%d%H"))
    if dedup_key in sent:
        return {"sent": False, "reason": "同一企业同一小时已推送，忽略重复预警"}

    channels, deadline = CHANNELS[command.level]
    sent.add(dedup_key)
    return {
        "sent": True,
        "alert_id": f"RED-{command.enterprise_id}-{command.measured_at:%Y%m%d%H%M}",
        "channels": channels.split("+"),
        "message": (
            f"【危险化学品红色预警】{command.enterprise_id} 的 {command.metric} "
            f"实测 {command.measured}，超过阈值 {command.threshold}，请{deadline}。"
        ),
        "deadline": deadline,
    }
"""

_SAMPLE_COMMAND = {
    "command_name": "危险化学品风险红色预警指令",
    "level": "红色",
    "language": "Python",
    "format": {
        "opcode": "0x31（预警类指令）",
        "addressing": "寄存器间接寻址定位企业标识，立即数给出风险等级与阈值",
        "operands": ["企业标识", "风险等级", "监测指标", "实测值", "阈值", "采集时间"],
    },
    "function": "风险预警",
    "code": _COMMAND_CODE,
    "io": [
        {"name": "enterprise_id", "type": "string", "direction": "输入"},
        {"name": "level", "type": "RiskLevel", "direction": "输入"},
        {"name": "metric / measured / threshold", "type": "string / float / float", "direction": "输入"},
        {"name": "measured_at", "type": "datetime", "direction": "输入"},
        {"name": "alert_id", "type": "string", "direction": "输出"},
        {"name": "channels", "type": "list[string]", "direction": "输出"},
        {"name": "sent", "type": "bool", "direction": "输出"},
    ],
    "tests": [
        {
            "case": "某企业苯胺精馏塔温度 152℃、阈值 150℃，等级为红色",
            "expect": "sent = True，生成 alert_id，同时推送短信、语音与公文",
        },
        {
            "case": "同一企业同一小时内重复上报相同预警",
            "expect": "sent = False，reason 为「已推送，忽略重复预警」，保证指令幂等",
        },
        {
            "case": "实测值 148℃ 未达红色阈值",
            "expect": "sent = False，reason 为「实测值未达红色阈值」，交由橙色或黄色指令处理",
        },
    ],
    "conclusion": (
        "指令把「推送什么、推给谁、多久内处置」固化下来：操作码标识预警类别，"
        "企业标识用寄存器间接寻址，等级阈值作为立即数，重复上报由幂等判断拦截。"
        "指令与简报共用同一份本体与实体，人的情报与机的指令因此保持内容一致。"
    ),
}

_SAMPLES: dict[str, dict[str, Any]] = {
    "requirement": _SAMPLE_REQUIREMENT,
    "template": _SAMPLE_TEMPLATE,
    "content": _SAMPLE_CONTENT,
    "command": _SAMPLE_COMMAND,
}

_SAMPLE_MATERIAL = (
    "领域：危险化学品安全监督管理。任务：对全国苯胺生产企业精馏单元做月度风险监测，"
    "向应急管理部领导报送风险预警简报，并向风险企业推送分级预警指令。\n"
    "1. 2019 年 8 月，根据对全国 58 家苯胺生产企业精馏单元情况的监测，共发现 10 家企业存在风险，"
    "占全国苯胺生产企业总量的比重为 17.2%；存在的风险类型共 8 类。\n"
    "2. 风险企业主要分布在浙江省（3 家）、江苏省（3 家）、山东省（2 家）；"
    "风险企业占比分别为浙江省 30%、江苏省 30%、山东省 20%。\n"
    "3. 风险类型中较突出的三类是：未按操作规程进行生产（4 家）；进行生产时未使用自动化控制设备（3 家）；"
    "生产时巡检工作不合规（2 家）。\n"
    "4. 风险预警次数排名前三的企业各被预警 3 次、2 次和 2 次，分别属于浙江省、江苏省、山东省。\n"
    "5. 截至 8 月 31 日，10 家风险企业已完成核查，核查比例 100%；对其中 10 家进行了处置，处置比例 100%。"
)

_SAMPLE_ENTITY_MATERIAL = (
    "可赋值实体：年份（2019）、月份（8 月）、省份（浙江省 / 江苏省 / 山东省）、"
    "企业数量（监测 58 家 / 风险 10 家）、占比（17.2% / 30% / 20%）、"
    "时间点（2019 年 8 月 31 日）、风险类型（未按操作规程生产 / 未使用自动化控制设备 / 巡检不合规）、"
    "预警次数（3 次 / 2 次 / 2 次）、企业名称（脱敏为 XXXXX 企业，向企业推送时保留全称）。"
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


def _payload_brief(stage: str, payload: dict[str, Any]) -> str:
    domain = _text(payload.get("domain"), 60) or "未指定"
    task = _text(payload.get("task"), 160) or "未指定"
    parts = [f"领域：{domain}", f"任务范式：{task}"]

    if stage == "requirement":
        material = _text(payload.get("material"), 8000)
        info_type = _text(payload.get("info_type"), 40) or "情报 + 指令"
        audience = _text(payload.get("audience"), 40) or "人和机"
        parts += [
            f"信息类型偏好：{info_type}",
            f"传递对象偏好：{audience}",
            f"任务素材：\n{material or '（未提供任务素材）'}",
            "请判断能否命中预置资源，并给出调用或新设计的结论。",
        ]
    elif stage == "template":
        genre = _text(payload.get("genre"), 40) or "简报"
        symbols = _text(payload.get("symbols"), 80) or "文字 + 图表"
        role = _text(payload.get("form_role"), 40) or "情报"
        granularity = _text(payload.get("granularity"), 20) or "条"
        format_note = _text(payload.get("format_note"), 400)
        hint = _text(payload.get("template_hint"), 800)
        parts += [
            f"体裁：{genre}",
            f"符号：{symbols}",
            f"形态：作用={role}，粒度={granularity}",
            f"格式要求：{format_note or '按标准公文格式'}",
            f"补充要求：{hint or '（无）'}",
        ]
        previous = payload.get("requirement_result")
        if isinstance(previous, dict):
            types = previous.get("information_types") or []
            if isinstance(types, list):
                lines = [
                    f"- {_text(item.get('type'), 20)}：{_text(item.get('purpose'), 120)}"
                    for item in types[:5]
                    if isinstance(item, dict)
                ]
                if lines:
                    parts.append("已确认的信息类型：\n" + "\n".join(lines))
            matches = previous.get("resource_match") or []
            if isinstance(matches, list) and matches:
                lines = [
                    f"- {_text(item.get('name'), 80)}：{'命中' if item.get('hit') else '缺口'}"
                    for item in matches[:6]
                    if isinstance(item, dict)
                ]
                parts.append("预置资源命中情况：\n" + "\n".join(lines))
    elif stage == "content":
        entity_material = _text(payload.get("entity_material"), 8000)
        title = _text(payload.get("document_title"), 200)
        binding_note = _text(payload.get("binding_note"), 400)
        parts += [
            f"成品标题偏好：{title or '（按模板自动生成）'}",
            f"实体与素材：\n{entity_material or '（未提供实体素材）'}",
            f"赋值规则：{binding_note or '占位符全部替换为本体赋值，不保留未赋值项'}",
        ]
        template = payload.get("template_result")
        if isinstance(template, dict):
            form = template.get("form") or {}
            parts.append(
                "模板设计结果：\n"
                f"- 模板：{_text(template.get('template_name'), 120)}\n"
                f"- 体裁：{_text(template.get('genre'), 40)}\n"
                f"- 形态：{_text(form.get('role'), 40)} / {_text(form.get('granularity'), 20)}\n"
                f"- 格式：{_text(form.get('format'), 300)}"
            )
            outline = template.get("outline") or []
            if isinstance(outline, list):
                lines = [
                    f"- {_text(item.get('section'), 50)}：{_text(item.get('binding'), 120)}"
                    for item in outline[:9]
                    if isinstance(item, dict)
                ]
                if lines:
                    parts.append("模板大纲：\n" + "\n".join(lines))
    elif stage == "command":
        level = _text(payload.get("command_level"), 20) or "红色"
        language = _text(payload.get("language"), 30) or "Python"
        goal = _text(payload.get("command_goal"), 800)
        parts += [
            f"指令等级：{level}",
            f"指令语言：{language}",
            f"指令功能目标：{goal or '向企业与属地监管部门推送预警并跟踪处置'}",
        ]
        content = payload.get("content_result")
        if isinstance(content, dict):
            parts.append(
                "已确定的成品信息：\n"
                f"- 标题：{_text(content.get('document_title'), 160)}\n"
                f"- 收件方：{_text(content.get('recipient'), 80)}\n"
                f"- 段落：{_list_text([item.get('heading') for item in (content.get('paragraphs') or []) if isinstance(item, dict)], 40)}"
            )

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


def _strip_fence(text: str) -> str:
    """去掉模型偶尔包裹在代码块标记里的围栏，保留代码本体。"""

    cleaned = (text or "").strip()
    if not cleaned.startswith("```"):
        return cleaned
    first_newline = cleaned.find("\n")
    if first_newline < 0:
        return cleaned.strip("`").strip()
    cleaned = cleaned[first_newline + 1 :]
    if cleaned.rstrip().endswith("```"):
        cleaned = cleaned.rstrip()[:-3]
    return cleaned.strip("\n")


def _normalize_requirement(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    information_types = []
    for item in _as_list(data.get("information_types")):
        if not isinstance(item, dict):
            continue
        info_type = _text(item.get("type"), 20)
        if not info_type:
            continue
        information_types.append(
            {
                "type": info_type,
                "purpose": _text(item.get("purpose"), 240),
                "example": _text(item.get("example"), 240),
            }
        )

    audiences = []
    for item in _as_list(data.get("audiences")):
        if not isinstance(item, dict):
            continue
        target = _text(item.get("target"), 10)
        if target not in {"人", "机"}:
            target = "人"
        role = _text(item.get("role"), 120)
        if not role:
            continue
        audiences.append(
            {
                "target": target,
                "role": role,
                "channel": _text(item.get("channel"), 120),
            }
        )

    needs = []
    for item in _as_list(data.get("needs")):
        if not isinstance(item, dict):
            continue
        dimension = _text(item.get("dimension"), 20)
        need = _text(item.get("need"), 400)
        if not need:
            continue
        needs.append({"dimension": dimension, "need": need})

    matches = []
    for item in _as_list(data.get("resource_match")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 120)
        if not name:
            continue
        resource = _text(item.get("resource"), 20)
        if resource not in {"模板库", "指令库"}:
            resource = "模板库"
        matches.append(
            {
                "resource": resource,
                "name": name,
                "hit": bool(item.get("hit")),
                "note": _text(item.get("note"), 300),
            }
        )

    if not information_types and not needs:
        raise llm.LLMError("模型没有返回有效的表达需求（信息类型与需求均缺失），请重试。")

    decision = _text(data.get("decision"), 200)
    if not decision:
        decision = "调用预置资源" if any(item["hit"] for item in matches) else "设计新模板与新指令"

    return {
        "scenario": _text(data.get("scenario"), 120) or _text(payload.get("domain"), 60),
        "task": _text(data.get("task"), 200) or _text(payload.get("task"), 160),
        "information_types": information_types[:6],
        "audiences": audiences[:6],
        "needs": needs[:8],
        "resource_match": matches[:8],
        "decision": decision,
        "conclusion": _text(data.get("conclusion"), 800),
    }


def _normalize_template(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    symbols = []
    for item in _as_list(data.get("symbols")):
        if not isinstance(item, dict):
            continue
        kind = _text(item.get("kind"), 10)
        if kind not in {"文字", "图表", "图像", "视频", "音频"}:
            kind = "文字"
        usage = _text(item.get("usage"), 300)
        if usage:
            symbols.append({"kind": kind, "usage": usage})

    form_raw = data.get("form")
    form = form_raw if isinstance(form_raw, dict) else {}

    outline = []
    for item in _as_list(data.get("outline")):
        if not isinstance(item, dict):
            continue
        section = _text(item.get("section"), 80)
        if not section:
            continue
        outline.append(
            {
                "section": section,
                "purpose": _text(item.get("purpose"), 240),
                "binding": _text(item.get("binding"), 300),
            }
        )

    genre = _text(data.get("genre"), 40) or _text(payload.get("genre"), 40)
    if not genre and not outline:
        raise llm.LLMError("模型没有返回有效的模板设计（体裁与大纲均缺失），请重试。")

    return {
        "template_name": _text(data.get("template_name"), 120)
        or f"{genre or '信息'}模板",
        "genre": genre,
        "symbols": symbols[:6],
        "form": {
            "role": _text(form.get("role"), 40) or _text(payload.get("form_role"), 40),
            "granularity": _text(form.get("granularity"), 20)
            or _text(payload.get("granularity"), 20),
            "format": _text(form.get("format"), 600),
        },
        "outline": outline[:12],
        "conclusion": _text(data.get("conclusion"), 800),
    }


def _normalize_content(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    entities = []
    for item in _as_list(data.get("entities")):
        if not isinstance(item, dict):
            continue
        value = _text(item.get("value"), 160)
        if not value:
            continue
        entities.append(
            {
                "placeholder": _text(item.get("placeholder"), 80),
                "value": value,
                "ontology": _text(item.get("ontology"), 60),
                "source": _text(item.get("source"), 120),
            }
        )

    paragraphs = []
    for item in _as_list(data.get("paragraphs")):
        if not isinstance(item, dict):
            continue
        text = _text(item.get("text"), 2000)
        if not text:
            continue
        paragraphs.append({"heading": _text(item.get("heading"), 80), "text": text})

    footer_raw = data.get("footer")
    footer = footer_raw if isinstance(footer_raw, dict) else {}

    document_title = _text(data.get("document_title"), 200)
    if not document_title and not paragraphs:
        raise llm.LLMError("模型没有返回有效的成品内容（标题与正文均缺失），请重试。")

    return {
        "document_title": document_title
        or _text(payload.get("document_title"), 200)
        or "确定性信息成品",
        "recipient": _text(data.get("recipient"), 120),
        "entities": entities[:16],
        "paragraphs": paragraphs[:8],
        "footer": {
            "issuer": _text(footer.get("issuer"), 120),
            "date": _text(footer.get("date"), 60),
        },
        "conclusion": _text(data.get("conclusion"), 800),
    }


def _normalize_command(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    format_raw = data.get("format")
    format_data = format_raw if isinstance(format_raw, dict) else {}

    io = []
    for item in _as_list(data.get("io")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 80)
        if not name:
            continue
        direction = _text(item.get("direction"), 10)
        if direction not in {"输入", "输出"}:
            direction = "输入"
        io.append({"name": name, "type": _text(item.get("type"), 60), "direction": direction})

    tests = []
    for item in _as_list(data.get("tests")):
        if not isinstance(item, dict):
            continue
        case = _text(item.get("case"), 300)
        if not case:
            continue
        tests.append({"case": case, "expect": _text(item.get("expect"), 300)})

    operands = [_text(item, 60) for item in _as_list(format_data.get("operands")) if _text(item)]

    command_name = _text(data.get("command_name"), 120)
    code = _strip_fence(_text(data.get("code"), 8000))
    if not command_name and not code:
        raise llm.LLMError("模型没有返回有效的指令设计（名称与代码均缺失），请重试。")

    level = _text(data.get("level"), 10)
    if level not in {"红色", "橙色", "黄色", "普通"}:
        level = _text(payload.get("command_level"), 10) or "普通"
    if level not in {"红色", "橙色", "黄色", "普通"}:
        level = "普通"

    return {
        "command_name": command_name or "预警指令",
        "level": level,
        "language": _text(data.get("language"), 30) or _text(payload.get("language"), 30) or "Python",
        "format": {
            "opcode": _text(format_data.get("opcode"), 120),
            "addressing": _text(format_data.get("addressing"), 200),
            "operands": operands[:8],
        },
        "function": _text(data.get("function"), 120),
        "code": code,
        "io": io[:10],
        "tests": tests[:6],
        "conclusion": _text(data.get("conclusion"), 800),
    }


_NORMALIZERS = {
    "requirement": _normalize_requirement,
    "template": _normalize_template,
    "content": _normalize_content,
    "command": _normalize_command,
}


def sample(stage: str) -> dict[str, Any]:
    return copy.deepcopy(_SAMPLES[stage])


def sample_materials() -> dict[str, str]:
    return {
        "material": _SAMPLE_MATERIAL,
        "entity_material": _SAMPLE_ENTITY_MATERIAL,
    }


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
