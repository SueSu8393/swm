"""反馈化控制（METHOD 07）流水线：提示词、结果校验与内置样例。

四个环节对应页面的工作台：

1. deviation  偏离度判断 → 指标群、历史值、偏离度、偏离趋势与判定
2. attribution 偏离归因 → 监测侧核查、对策侧核查、多源比对与根因
3. plan       方案重制与评价 → 候选方案、静态/动态评价、领导决策
4. remonitor  重新监测 → 前后对比、保持/纠正判定与下一轮监测

方法定义来自《领域知识工程学》第七章：反馈化控制是在任务范式下，以指令为基本载体，
基于指标监测方案的执行效果，通过对策调整系统运行状态并不断逼近目标的工程方法。
成果按主动系统的行为模式分为监测与对策两个层次，包含偏离判断、偏离归因、
制定并执行新方案、重新监测四个循环环节，输出偏离度、偏离趋势、偏离原因和新方案。

没有配置大模型时自动回退到内置样例（藏药领域药品抽检合格率），保证演示页面始终可用。
"""

from __future__ import annotations

import copy
import time
from typing import Any

from . import llm

STAGES = ("deviation", "attribution", "plan", "remonitor")

STAGE_TITLES = {
    "deviation": "偏离度判断",
    "attribution": "偏离归因",
    "plan": "方案重制与评价",
    "remonitor": "重新监测",
}

SYSTEM_PROMPT = (
    "你是「领域知识工程学」中的反馈化控制工程师，角色是主动系统中的运行控制工程师。\n"
    "反馈化控制的定义：在任务范式下，以指令为基本载体，基于指标监测方案的执行效果，"
    "通过对策调整系统运行状态并不断逼近目标的工程方法。\n"
    "三个重点内容：\n"
    "① 对监测对策的反馈控制：对主动系统在解决问题、实现目标全过程的信息获取、汇集与交付，"
    "是对监测行为和对策行为数字化水平与能力的反馈，是反馈化控制的核心。\n"
    "② 对对象系统角色行为的反馈：对象系统承接主动系统对策后，状态与诉求变化的信息，"
    "重点是两系统间因果关系或相关关系的指标群之间的量化联动。\n"
    "③ 对人机模式与机机模式的反馈：信息系统等非信息技术体系向人反馈信息的模式，"
    "以及信息系统与物理系统之间相互反馈信息的模式。\n"
    "成果按主动系统行为模式分为监测与对策两个层次，包含四个循环环节：\n"
    "偏离判断（用问题值与目标值的指标计算偏离程度，判断现状与趋势）、"
    "偏离归因（核查监测数据是否正常并多源校验，评估对策方案本身、执行有效性、方案监督）、"
    "制定并执行新方案（部门提出方案，按目标实现最大化、资源使用最小化做静态与动态最优化评价，"
    "领导决定、部门执行）、重新监测（进入新一轮监测，判断对象状态是否改变、目标是否实现）。\n"
    "输出成果包括偏离度、偏离趋势、偏离原因和新方案。核心判据：偏离目标就纠正，接近目标就保持。\n"
    "注意指标群的作用：单个指标不足以判断总体，必须用可计量、可采集的一组指标支撑偏离判断与归因。\n"
    "输出要求：只输出一个严格合法的 JSON 对象，不要 Markdown 代码块、不要解释文字、不要注释。"
    "所有字符串使用中文；数组与对象不得缺省。内容必须落到具体指标、具体数据、具体方案与具体角色，"
    "避免空泛结论；数值不得编造，与给定素材保持一致。"
)

PROMPT_HINTS = {
    "deviation": (
        "请完成反馈化控制的第一步：偏离度判断。用问题值与目标值的指标计算偏离程度，"
        "判断对象系统的现状与未来发展趋势。\n"
        "输出 JSON 结构：\n"
        '{"scenario":"任务场景","task":"任务范式",'
        '"indicator":{"name":"主指标名称","symbol":"符号","unit":"单位",'
        '"formula":"计算口径","target":"目标值","problem":"问题值或合理区间","source":"目标出处"},'
        '"measurements":[{"period":"年份或期次","value":"监测值","target":"目标值",'
        '"deviation":"偏离度，如 -4 个百分点","trend":"低于目标或接近目标或高于目标"}],'
        '"summary":{"value":"累计或当期值","target":"目标值","deviation":"偏离度",'
        '"relative":"相对偏离","severity":"轻度或中度或重度","verdict":"一句话判定"},'
        '"forecast":{"period":"预测期","value":"预测值","target":"目标值","deviation":"预测偏离",'
        '"method":"预测方法","note":"趋势说明"},'
        '"judgement":{"state":"偏离或接近或达标","direction":"低于目标或高于目标或目标区间内",'
        '"severity":"轻度或中度或重度","basis":"判定依据，写明用了哪些指标"},'
        '"conclusion":"结论"}\n'
        "要求：measurements 输出 3-8 条，覆盖素材中的全部期次；"
        "deviation 必须给出方向与量化值；basis 必须点名指标群中至少 2 个指标；"
        "预测不得改变素材中的历史数据。"
    ),
    "attribution": (
        "请完成第二步：偏离归因。在确认存在偏离的前提下寻找原因，分监测侧与对策侧两条路径，"
        "并做多源数据校验。\n"
        "输出 JSON 结构：\n"
        '{"monitor":{"verdict":"监测数据是否可信的结论",'
        '"checks":[{"item":"核查项","found":"核查发现","judgement":"通过或存疑或异常"}]},'
        '"policy":{"verdict":"对策侧结论",'
        '"causes":[{"cause":"原因","evidence":"证据","level":"高或中或低"}]},'
        '"sources":[{"source":"监测系统或部门上报或企业上报或互联网","value":"数值",'
        '"match":true或false,"note":"比对说明"}],'
        '"root_causes":[{"cause":"根因","side":"监测侧或对策侧","evidence":"证据",'
        '"responsibility":"责任角色"}],'
        '"roles":[{"role":"领导或部门或企业","action":"应当采取的动作"}],'
        '"conclusion":"归因结论"}\n'
        "要求：checks 输出 3-6 条；causes 输出 2-5 条；sources 输出 2-4 条且至少覆盖监测系统与一种外部来源；"
        "root_causes 输出 2-4 条，必须区分监测侧与对策侧；roles 输出 2-4 条。"
    ),
    "plan": (
        "请完成第三步：重新制定、评价和执行方案。由部门提出新方案，按目标实现最大化与"
        "资源使用最小化做静态与动态最优化评价，再由领导决定执行。\n"
        "输出 JSON 结构：\n"
        '{"problem":"要解决的问题",'
        '"solutions":[{"name":"方案名称","owner":"提出与执行部门","measures":["措施"],'
        '"resources":"所需资源","risk":"主要风险"}],'
        '"criteria":[{"name":"评价准则","weight":0.4,"dimension":"静态或动态","basis":"评价依据"}],'
        '"matrix":[{"solution":"方案名称","static":85,"dynamic":88,"goal":90,"resource":78,"total":86}],'
        '"selected":"选中的方案名称","reason":"选中理由",'
        '"decision":{"leader":"决策领导角色","executor":"执行部门",'
        '"supervision":"监督方式","timeline":"时间安排"},'
        '"conclusion":"结论"}\n'
        "要求：solutions 输出 2-4 条，每条 measures 2-4 项；criteria 输出 3-5 条且权重合计约等于 1；"
        "matrix 必须与 solutions 一一对应，total 用权重加权计算；"
        "静态评价针对任务范式要素与可行性，动态评价针对实践效果与可持续性；"
        "reason 必须说明目标实现与资源使用的权衡。"
    ),
    "remonitor": (
        "请完成第四步：重新监测。进入新一轮监测，判断对象系统状态是否改变、目标是否实现，"
        "并给出「保持」或「纠正」的对策。\n"
        "输出 JSON 结构：\n"
        '{"round":"第几轮监测与时间",'
        '"comparison":[{"indicator":"指标","before":"上轮值","after":"本轮值","target":"目标值",'
        '"change":"变化量","status":"达标或未达标或接近"}],'
        '"status":{"verdict":"状态判定","deviation":"当前偏离","decision":"保持或纠正",'
        '"basis":"判定依据"},'
        '"signals":[{"signal":"新出现的信号或风险","handling":"处置方式"}],'
        '"loop":{"keep":"保持时的动作","correct":"纠正时的动作","next_round":"下一轮监测安排"},'
        '"conclusion":"结论"}\n'
        "要求：comparison 输出 2-5 条，覆盖主指标与至少一个对策过程指标；"
        "decision 必须与 deviation 的方向逻辑一致；signals 输出 1-3 条；"
        "loop 必须体现「接近目标则保持、偏离目标则纠正」的闭环原则。"
    ),
}


# ---------------------------------------------------------------------------
# 内置样例：藏药领域药品质量抽检合格率（2016—2020E）
# ---------------------------------------------------------------------------
_SAMPLE_DEVIATION = {
    "scenario": "藏药领域 · 药品质量监督管理",
    "task": "依据「十三五」规划中的药品质量抽检合格率目标，评估 2016—2019 年抽检执行效果并预测 2020 年趋势。",
    "indicator": {
        "name": "药品质量抽检合格率",
        "symbol": "R",
        "unit": "%",
        "formula": "合格数量 ÷ 抽检数量 × 100%",
        "target": "90%（《西藏自治区「十三五」食品药品安全监管规划》）",
        "problem": "低于 85% 视为显著偏离，85%—90% 为轻度偏离",
        "source": "自治区「十三五」食品药品安全监管规划",
    },
    "measurements": [
        {"period": "2016 年", "value": "87%", "target": "90%", "deviation": "-3 个百分点", "trend": "低于目标"},
        {"period": "2017 年", "value": "77%", "target": "90%", "deviation": "-13 个百分点", "trend": "低于目标"},
        {"period": "2018 年", "value": "89%", "target": "90%", "deviation": "-1 个百分点", "trend": "接近目标"},
        {"period": "2019 年", "value": "92%", "target": "90%", "deviation": "+2 个百分点", "trend": "高于目标"},
    ],
    "summary": {
        "value": "86%",
        "target": "90%",
        "deviation": "-4 个百分点",
        "relative": "-4.4%",
        "severity": "中度",
        "verdict": "4 年累计合格率 86%，低于 90% 的规划目标 4 个百分点，整体处于偏离状态。",
    },
    "forecast": {
        "period": "2020 年（预测）",
        "value": "86%",
        "target": "90%",
        "deviation": "-4 个百分点",
        "method": "四年加权均值 + 线性趋势平移",
        "note": "2019 年单年已回到 92%，但年度波动大；若维持现有抽检覆盖与处置力度，2020 年合格率预计仍在 86% 附近，偏离趋势未收敛。",
    },
    "judgement": {
        "state": "偏离",
        "direction": "低于目标",
        "severity": "中度",
        "basis": "以合格率为主指标，结合抽检数量、合格数量与不合格处置率构成指标群：累计合格率 86% 低于目标 90%，2017 年下探 77%，2019 年回升 92%，趋势未稳定。",
    },
    "conclusion": (
        "2016—2019 年累计抽检 1516 批次、合格 1307 批次，合格率 86%，与 90% 目标相差 4 个百分点；"
        "年度合格率在 77%—92% 之间大幅波动，2019 年单年达标但不足以证明趋势已经稳定。"
        "综合判断为偏离，需要进入偏离归因环节。"
    ),
}

_SAMPLE_ATTRIBUTION = {
    "monitor": {
        "verdict": "监测数据基本可信，口径一致；2017 年的异常波动有统计口径调整因素，但不改变总体结论。",
        "checks": [
            {"item": "抽检计划与实际抽检量一致性", "found": "四年计划抽检 1500 批次，实际 1516 批次，偏差 1.1%", "judgement": "通过"},
            {"item": "合格判定标准", "found": "全部按《中国药典》与藏药地方标准判定，未发现标准混用", "judgement": "通过"},
            {"item": "数据上报完整性", "found": "7 个市（地）全部上报，缺报批次已由监测系统补录", "judgement": "通过"},
            {"item": "多源数据交叉比对", "found": "部门上报 86.2%、企业自报 87.1%、互联网公开 85.6%，与监测系统 86% 基本一致", "judgement": "通过"},
            {"item": "2017 年异常值复核", "found": "当年新增藏药饮片专项抽检，抽样结构偏向小作坊，拉低合格率", "judgement": "存疑"},
        ],
    },
    "policy": {
        "verdict": "偏离主要来自对策侧：抽检覆盖不足、处置闭环不严、部门协同与考核缺位。",
        "causes": [
            {"cause": "抽检覆盖不足", "evidence": "偏远县区抽检批次占比不足 30%，基层药检机构编制与设备不足", "level": "高"},
            {"cause": "不合格处置闭环不严", "evidence": "不合格药品召回率与立案处罚率未纳入考核，处置台账不完整", "level": "高"},
            {"cause": "企业主体责任落实不到位", "evidence": "部分藏药饮片加工点未建立进货查验与批批检验制度", "level": "中"},
            {"cause": "部门协同不足", "evidence": "市场监管、卫健、公安在案件移送与联合执法上缺少固定机制", "level": "中"},
        ],
    },
    "sources": [
        {"source": "监测系统", "value": "86.0%", "match": True, "note": "抽检直报数据，作为基准"},
        {"source": "部门上报", "value": "86.2%", "match": True, "note": "各市（地）市场监管局汇总"},
        {"source": "企业上报", "value": "87.1%", "match": True, "note": "企业自检数据，偏高 1.1 个百分点，在合理区间"},
        {"source": "互联网公开", "value": "85.6%", "match": True, "note": "公开抽检公告与媒体报道汇总"},
    ],
    "root_causes": [
        {"cause": "抽检计划对偏远县区覆盖不足", "side": "对策侧", "evidence": "偏远县区抽检批次占比不足 30%", "responsibility": "药品监管处"},
        {"cause": "处置结果未纳入考核，召回与处罚脱节", "side": "对策侧", "evidence": "召回率、立案率未纳入年度考核", "responsibility": "分管领导与考核部门"},
        {"cause": "2017 年专项抽检抽样结构偏移", "side": "监测侧", "evidence": "饮片专项抽检偏向小作坊", "responsibility": "监测机构"},
    ],
    "roles": [
        {"role": "领导", "action": "协调编制、经费与跨部门机制，把处置率纳入考核"},
        {"role": "部门", "action": "扩大偏远县区抽检覆盖，建立不合格处置台账并逐批销号"},
        {"role": "企业", "action": "落实进货查验与批批检验，主动召回不合格产品"},
    ],
    "conclusion": (
        "多源核查表明 86% 的合格率可信，偏离并非监测数据造成，而是对策侧问题："
        "抽检覆盖不足使风险批次未被发现，处置闭环不严使不合格产品仍可能回流。"
        "因此下一步应重制对策方案，而不是调整目标值或修改统计口径。"
    ),
}

_SAMPLE_PLAN = {
    "problem": "合格率距 90% 目标差 4 个百分点，且年度波动大，现有抽检与处置对策未形成闭环。",
    "solutions": [
        {
            "name": "方案 A · 扩大抽检覆盖面",
            "owner": "药品监管处 + 各市（地）市场监管局",
            "measures": [
                "抽检批次总量提高 20%，新增批次向偏远县区倾斜",
                "配置移动检测车，缩短基层送样周期",
            ],
            "resources": "新增专项经费约 800 万元、移动检测车 3 台、检测人员 12 名",
            "risk": "短期财政与人力压力大，检测能力爬坡期内结果产出滞后",
        },
        {
            "name": "方案 B · 分级分类监管 + 处置闭环",
            "owner": "药品监管处 + 执法稽查部门",
            "measures": [
                "按企业信用与风险等级确定抽检频次，高风险企业批批抽检",
                "不合格产品 48 小时内启动召回，处置率纳入年度考核",
                "建立部门联合执法与案件移送固定机制",
            ],
            "resources": "信息化台账与考核系统改造，年度经费约 300 万元",
            "risk": "考核触动既有利益，需要领导推动与持续督办",
        },
        {
            "name": "方案 C · 企业自检 + 第三方复核",
            "owner": "企业 + 第三方检测机构",
            "measures": [
                "要求企业批批自检并上传数据",
                "监管部门按 10% 比例抽重复核",
            ],
            "resources": "企业自检成本上升，监管侧复核经费约 150 万元",
            "risk": "企业执行意愿与数据真实性难以保证",
        },
    ],
    "criteria": [
        {"name": "目标实现程度", "weight": 0.4, "dimension": "静态", "basis": "对 90% 合格率目标的贡献"},
        {"name": "资源使用效率", "weight": 0.25, "dimension": "静态", "basis": "经费、人力与时间的投入产出"},
        {"name": "方案可行性", "weight": 0.2, "dimension": "静态", "basis": "任务范式要素、领域评价体系与执行条件"},
        {"name": "可持续性", "weight": 0.15, "dimension": "动态", "basis": "实践效果、可复制性与长期运行成本"},
    ],
    "matrix": [
        {"solution": "方案 A · 扩大抽检覆盖面", "static": 72, "dynamic": 70, "goal": 80, "resource": 60, "total": 72},
        {"solution": "方案 B · 分级分类监管 + 处置闭环", "static": 86, "dynamic": 88, "goal": 90, "resource": 78, "total": 86},
        {"solution": "方案 C · 企业自检 + 第三方复核", "static": 78, "dynamic": 80, "goal": 84, "resource": 70, "total": 79},
    ],
    "selected": "方案 B · 分级分类监管 + 处置闭环",
    "reason": (
        "方案 B 的目标实现程度最高（90），资源使用效率（78）明显优于方案 A（60），"
        "且处置闭环可以沉淀为下一轮监测的过程指标，静态评价 86、动态评价 88，加权总分 86 分，综合最优。"
        "方案 A 见效快但成本高、周期长；方案 C 依赖企业自觉，短期难以验证。"
    ),
    "decision": {
        "leader": "分管药品监管的副职领导",
        "executor": "药品监管处牵头，执法稽查部门与各市（地）市场监管局配合",
        "supervision": "每季度通报抽检覆盖、召回与立案处置率，纳入年度考核",
        "timeline": "2020 年第一季度试点 2 个市（地），第二季度全面执行，第四季度评估",
    },
    "conclusion": (
        "方案 B 以分级分类确定抽检频次，把召回、处罚、考核串成处置闭环，"
        "在目标实现与资源使用之间取得平衡；经领导决策后由部门执行，并立即进入新一轮监测。"
    ),
}

_SAMPLE_REMONITOR = {
    "round": "第二轮监测 · 2020 年度（方案 B 执行一年后）",
    "comparison": [
        {"indicator": "药品质量抽检合格率", "before": "86%", "after": "91%", "target": "90%", "change": "+5 个百分点", "status": "达标"},
        {"indicator": "偏远县区抽检覆盖率", "before": "78%", "after": "92%", "target": "90%", "change": "+14 个百分点", "status": "达标"},
        {"indicator": "不合格产品处置率", "before": "71%", "after": "96%", "target": "95%", "change": "+25 个百分点", "status": "达标"},
        {"indicator": "年度合格率波动幅度", "before": "15 个百分点", "after": "6 个百分点", "target": "≤8 个百分点", "change": "-9 个百分点", "status": "达标"},
    ],
    "status": {
        "verdict": "对象系统状态已改变，合格率回到目标区间且连续两个季度稳定在 90% 以上。",
        "deviation": "+1 个百分点",
        "decision": "保持",
        "basis": "主指标达标，过程指标同步改善，波动幅度收敛到 6 个百分点以内。",
    },
    "signals": [
        {"signal": "个别县区抽检量仍低于计划，覆盖率靠移动检测车支撑", "handling": "把移动检测车排班纳入下轮监测台账，避免设备闲置"},
        {"signal": "2020 年疫情使上半年抽检节奏前移，季度分布不均", "handling": "在趋势判断中按季度校正，不直接与上年同期对比"},
    ],
    "loop": {
        "keep": "保持分级分类抽检频次与处置闭环，按季度监测合格率与处置率",
        "correct": "若任一季度合格率跌破 90%，立即启动方案 A 的扩大抽检措施作为纠正对策",
        "next_round": "2021 年第一季度进入第三轮监测，重点观察偏远县区与藏药饮片小作坊",
    },
    "conclusion": (
        "第二轮监测显示合格率由 86% 升至 91%，偏离由 -4 个百分点转为 +1 个百分点，"
        "系统已接近目标，按「接近目标则保持」的原则维持现有对策；同时保留纠正预案，"
        "一旦重新出现偏离即启动新一轮归因与方案重制，闭环持续运转。"
    ),
}

_SAMPLES: dict[str, dict[str, Any]] = {
    "deviation": _SAMPLE_DEVIATION,
    "attribution": _SAMPLE_ATTRIBUTION,
    "plan": _SAMPLE_PLAN,
    "remonitor": _SAMPLE_REMONITOR,
}

_SAMPLE_MATERIAL = (
    "领域：藏药领域药品质量监督管理。任务：依据《西藏自治区「十三五」食品药品安全监管规划》"
    "中的药品质量抽检合格率目标（90%），评估 2016—2019 年抽检执行效果并预测 2020 年趋势。\n"
    "主指标：药品质量抽检合格率 = 合格数量 ÷ 抽检数量 × 100%。\n"
    "监测数据：2016 年抽检 300 批次、合格 260 批次、合格率 87%；"
    "2017 年抽检 310 批次、合格 240 批次、合格率 77%；"
    "2018 年抽检 305 批次、合格 271 批次、合格率 89%；"
    "2019 年抽检 301 批次、合格 277 批次、合格率 92%；"
    "2020 年预测抽检 300 批次、合格 259 批次、合格率 86%。\n"
    "四年合计抽检 1516 批次、合格 1307 批次、累计合格率 86%，与 90% 目标相差 4 个百分点。"
)

_ATTRIBUTION_MATERIAL = (
    "多源线索：监测系统直报 86.0%；各市（地）市场监管局上报 86.2%；企业自检上报 87.1%；"
    "互联网公开抽检公告与媒体报道汇总 85.6%。基层反映偏远县区抽检批次占比不足 30%，"
    "药检机构编制与设备紧张；不合格产品召回合账不完整，召回率与立案率未纳入年度考核；"
    "部分藏药饮片加工点未建立进货查验与批批检验制度；市场监管、卫健、公安的案件移送缺少固定机制。"
)

_PLAN_MATERIAL = (
    "可选对策方向：① 扩大抽检覆盖面，抽检批次提高 20% 并向偏远县区倾斜；"
    "② 分级分类监管，高风险企业批批抽检，不合格产品 48 小时内召回，处置率纳入考核；"
    "③ 企业自检 + 第三方按 10% 比例复核。评价准则：目标实现程度 0.4、资源使用效率 0.25、"
    "方案可行性 0.2、可持续性 0.15；静态评价看任务要素与可行性，动态评价看实践效果与可持续性。"
)

_MONITOR_MATERIAL = (
    "方案 B 执行一年后的监测数据：2020 年药品抽检合格率 91%，偏远县区抽检覆盖率 92%，"
    "不合格产品处置率 96%，年度合格率波动幅度收窄至 6 个百分点；"
    "个别县区抽检量仍低于计划，移动检测车排班不均；疫情导致上半年抽检节奏前移。"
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
    task = _text(payload.get("task"), 200) or "未指定"
    parts = [f"领域：{domain}", f"任务范式：{task}"]

    if stage == "deviation":
        indicator = _text(payload.get("indicator"), 80) or "未指定"
        target = _text(payload.get("target"), 80) or "未指定"
        material = _text(payload.get("material"), 8000)
        parts += [
            f"主指标：{indicator}",
            f"目标值：{target}",
            f"监测素材：\n{material or '（未提供监测素材）'}",
            "请计算偏离度、判断偏离趋势，并给出预测。",
        ]
    elif stage == "attribution":
        material = _text(payload.get("material"), 8000)
        focus = _text(payload.get("focus"), 40) or "监测侧 + 对策侧"
        parts += [
            f"归因重点：{focus}",
            f"线索与多源数据：\n{material or '（未提供线索）'}",
        ]
        previous = payload.get("deviation_result")
        if isinstance(previous, dict):
            summary = previous.get("summary") or {}
            judgement = previous.get("judgement") or {}
            parts.append(
                "已确认的偏离判断：\n"
                f"- 指标：{_text((previous.get('indicator') or {}).get('name'), 80)}\n"
                f"- 累计值 / 目标：{_text(summary.get('value'), 30)} / {_text(summary.get('target'), 30)}\n"
                f"- 偏离度：{_text(summary.get('deviation'), 40)}\n"
                f"- 判定：{_text(judgement.get('state'), 20)}（{_text(judgement.get('severity'), 20)}）"
            )
            measurements = previous.get("measurements") or []
            if isinstance(measurements, list) and measurements:
                lines = [
                    f"- {_text(item.get('period'), 20)}：{_text(item.get('value'), 20)}"
                    for item in measurements[:8]
                    if isinstance(item, dict)
                ]
                parts.append("历史监测值：\n" + "\n".join(lines))
    elif stage == "plan":
        goal = _text(payload.get("plan_goal"), 800)
        constraints = _text(payload.get("constraints"), 400)
        material = _text(payload.get("plan_material"), 6000)
        focus = _text(payload.get("criteria_focus"), 80)
        parts += [
            f"方案目标：{goal or '在约束条件下把主指标拉回目标区间'}",
            f"资源与约束：{constraints or '（未提供）'}",
            f"评价侧重：{focus or '目标实现 + 资源使用 + 可行性 + 可持续性'}",
            f"候选方向与素材：\n{material or '（未提供候选方向）'}",
        ]
        previous = payload.get("attribution_result")
        if isinstance(previous, dict):
            monitor = previous.get("monitor") or {}
            policy = previous.get("policy") or {}
            parts.append(
                "归因结论：\n"
                f"- 监测侧：{_text(monitor.get('verdict'), 200)}\n"
                f"- 对策侧：{_text(policy.get('verdict'), 200)}"
            )
            causes = previous.get("root_causes") or []
            if isinstance(causes, list):
                lines = [
                    f"- [{_text(item.get('side'), 10)}] {_text(item.get('cause'), 100)}"
                    for item in causes[:5]
                    if isinstance(item, dict)
                ]
                if lines:
                    parts.append("根因清单：\n" + "\n".join(lines))
            roles = previous.get("roles") or []
            if isinstance(roles, list):
                lines = [
                    f"- {_text(item.get('role'), 20)}：{_text(item.get('action'), 120)}"
                    for item in roles[:5]
                    if isinstance(item, dict)
                ]
                if lines:
                    parts.append("角色分工建议：\n" + "\n".join(lines))
    elif stage == "remonitor":
        plan_text = _text(payload.get("monitor_plan"), 800)
        interval = _text(payload.get("interval"), 40) or "下一监测周期"
        parts += [
            f"执行情况与新监测数据：\n{plan_text or '（未提供新监测数据）'}",
            f"监测周期：{interval}",
        ]
        previous = payload.get("plan_result")
        if isinstance(previous, dict):
            parts.append(
                "已执行的新方案：\n"
                f"- 选中方案：{_text(previous.get('selected'), 120)}\n"
                f"- 决策：{_text((previous.get('decision') or {}).get('timeline'), 200)}"
            )
            matrix = previous.get("matrix") or []
            selected = _text(previous.get("selected"), 120)
            for item in matrix if isinstance(matrix, list) else []:
                if isinstance(item, dict) and _text(item.get("solution"), 120) == selected:
                    parts.append(
                        f"- 评价：静态 {_text(item.get('static'), 10)} / 动态 {_text(item.get('dynamic'), 10)}"
                        f" / 总分 {_text(item.get('total'), 10)}"
                    )
                    break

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


def _normalize_deviation(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    indicator_raw = data.get("indicator")
    indicator = indicator_raw if isinstance(indicator_raw, dict) else {}

    measurements = []
    for item in _as_list(data.get("measurements")):
        if not isinstance(item, dict):
            continue
        period = _text(item.get("period"), 40)
        value = _text(item.get("value"), 40)
        if not period and not value:
            continue
        measurements.append(
            {
                "period": period,
                "value": value,
                "target": _text(item.get("target"), 40),
                "deviation": _text(item.get("deviation"), 60),
                "trend": _text(item.get("trend"), 40),
            }
        )

    summary_raw = data.get("summary")
    summary = summary_raw if isinstance(summary_raw, dict) else {}
    forecast_raw = data.get("forecast")
    forecast = forecast_raw if isinstance(forecast_raw, dict) else {}
    judgement_raw = data.get("judgement")
    judgement = judgement_raw if isinstance(judgement_raw, dict) else {}

    state = _text(judgement.get("state"), 10)
    if state not in {"偏离", "接近", "达标"}:
        state = "偏离" if "偏离" in summary.get("verdict", "") or "-" in str(summary.get("deviation", "")) else "接近"
    severity = _text(judgement.get("severity"), 10)
    if severity not in {"轻度", "中度", "重度"}:
        severity = "中度"
    direction = _text(judgement.get("direction"), 20)
    if direction not in {"低于目标", "高于目标", "目标区间内"}:
        direction = "低于目标"

    if not measurements and not summary:
        raise llm.LLMError("模型没有返回有效的偏离判断（监测值与汇总均缺失），请重试。")

    return {
        "scenario": _text(data.get("scenario"), 120) or _text(payload.get("domain"), 60),
        "task": _text(data.get("task"), 240) or _text(payload.get("task"), 200),
        "indicator": {
            "name": _text(indicator.get("name"), 80) or _text(payload.get("indicator"), 80),
            "symbol": _text(indicator.get("symbol"), 20),
            "unit": _text(indicator.get("unit"), 20),
            "formula": _text(indicator.get("formula"), 200),
            "target": _text(indicator.get("target"), 120) or _text(payload.get("target"), 80),
            "problem": _text(indicator.get("problem"), 200),
            "source": _text(indicator.get("source"), 200),
        },
        "measurements": measurements[:10],
        "summary": {
            "value": _text(summary.get("value"), 40),
            "target": _text(summary.get("target"), 40) or _text(payload.get("target"), 80),
            "deviation": _text(summary.get("deviation"), 60),
            "relative": _text(summary.get("relative"), 40),
            "severity": severity,
            "verdict": _text(summary.get("verdict"), 400),
        },
        "forecast": {
            "period": _text(forecast.get("period"), 40),
            "value": _text(forecast.get("value"), 40),
            "target": _text(forecast.get("target"), 40),
            "deviation": _text(forecast.get("deviation"), 60),
            "method": _text(forecast.get("method"), 120),
            "note": _text(forecast.get("note"), 400),
        },
        "judgement": {
            "state": state,
            "direction": direction,
            "severity": severity,
            "basis": _text(judgement.get("basis"), 600),
        },
        "conclusion": _text(data.get("conclusion"), 800),
    }


def _normalize_attribution(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    monitor_raw = data.get("monitor")
    monitor = monitor_raw if isinstance(monitor_raw, dict) else {}
    policy_raw = data.get("policy")
    policy = policy_raw if isinstance(policy_raw, dict) else {}

    checks = []
    for item in _as_list(monitor.get("checks")):
        if not isinstance(item, dict):
            continue
        item_name = _text(item.get("item"), 80)
        if not item_name:
            continue
        judgement = _text(item.get("judgement"), 10)
        if judgement not in {"通过", "存疑", "异常"}:
            judgement = "通过"
        checks.append({"item": item_name, "found": _text(item.get("found"), 300), "judgement": judgement})

    causes = []
    for item in _as_list(policy.get("causes")):
        if not isinstance(item, dict):
            continue
        cause = _text(item.get("cause"), 120)
        if not cause:
            continue
        level = _text(item.get("level"), 10)
        if level not in {"高", "中", "低"}:
            level = "中"
        causes.append({"cause": cause, "evidence": _text(item.get("evidence"), 300), "level": level})

    sources = []
    for item in _as_list(data.get("sources")):
        if not isinstance(item, dict):
            continue
        source = _text(item.get("source"), 40)
        if not source:
            continue
        sources.append(
            {
                "source": source,
                "value": _text(item.get("value"), 40),
                "match": bool(item.get("match")),
                "note": _text(item.get("note"), 200),
            }
        )

    root_causes = []
    for item in _as_list(data.get("root_causes")):
        if not isinstance(item, dict):
            continue
        cause = _text(item.get("cause"), 120)
        if not cause:
            continue
        side = _text(item.get("side"), 10)
        if side not in {"监测侧", "对策侧"}:
            side = "对策侧"
        root_causes.append(
            {
                "cause": cause,
                "side": side,
                "evidence": _text(item.get("evidence"), 300),
                "responsibility": _text(item.get("responsibility"), 80),
            }
        )

    roles = []
    for item in _as_list(data.get("roles")):
        if not isinstance(item, dict):
            continue
        role = _text(item.get("role"), 20)
        action = _text(item.get("action"), 300)
        if not role and not action:
            continue
        roles.append({"role": role or "部门", "action": action})

    if not checks and not causes and not root_causes:
        raise llm.LLMError("模型没有返回有效的归因内容（核查项与原因均缺失），请重试。")

    return {
        "monitor": {
            "verdict": _text(monitor.get("verdict"), 400),
            "checks": checks[:8],
        },
        "policy": {
            "verdict": _text(policy.get("verdict"), 400),
            "causes": causes[:8],
        },
        "sources": sources[:6],
        "root_causes": root_causes[:6],
        "roles": roles[:6],
        "conclusion": _text(data.get("conclusion"), 800),
    }


def _normalize_plan(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    solutions = []
    for item in _as_list(data.get("solutions")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 120)
        if not name:
            continue
        measures = [_text(measure, 200) for measure in _as_list(item.get("measures")) if _text(measure)]
        solutions.append(
            {
                "name": name,
                "owner": _text(item.get("owner"), 120),
                "measures": measures[:6],
                "resources": _text(item.get("resources"), 200),
                "risk": _text(item.get("risk"), 200),
            }
        )

    criteria = []
    for item in _as_list(data.get("criteria")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 60)
        if not name:
            continue
        try:
            weight = round(float(item.get("weight", 0)), 3)
        except (TypeError, ValueError):
            weight = 0.0
        weight = max(0.0, min(1.0, weight))
        dimension = _text(item.get("dimension"), 10)
        if dimension not in {"静态", "动态"}:
            dimension = "静态"
        criteria.append(
            {"name": name, "weight": weight, "dimension": dimension, "basis": _text(item.get("basis"), 200)}
        )

    matrix = []
    for item in _as_list(data.get("matrix")):
        if not isinstance(item, dict):
            continue
        solution = _text(item.get("solution"), 120)
        if not solution:
            continue
        row = {"solution": solution}
        for key in ("static", "dynamic", "goal", "resource", "total"):
            try:
                row[key] = round(float(item.get(key, 0)), 1)
            except (TypeError, ValueError):
                row[key] = 0.0
        matrix.append(row)

    decision_raw = data.get("decision")
    decision = decision_raw if isinstance(decision_raw, dict) else {}

    selected = _text(data.get("selected"), 120)
    names = [item["name"] for item in solutions]
    if selected and names and selected not in names:
        selected = next((name for name in names if selected in name or name in selected), names[0])
    if not selected and names:
        selected = names[0]
    if not solutions and not matrix:
        raise llm.LLMError("模型没有返回有效的方案（候选方案与评价矩阵均缺失），请重试。")

    return {
        "problem": _text(data.get("problem"), 400),
        "solutions": solutions[:5],
        "criteria": criteria[:6],
        "matrix": matrix[:6],
        "selected": selected,
        "reason": _text(data.get("reason"), 800),
        "decision": {
            "leader": _text(decision.get("leader"), 80),
            "executor": _text(decision.get("executor"), 120),
            "supervision": _text(decision.get("supervision"), 200),
            "timeline": _text(decision.get("timeline"), 200),
        },
        "conclusion": _text(data.get("conclusion"), 800),
    }


def _normalize_remonitor(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    comparison = []
    for item in _as_list(data.get("comparison")):
        if not isinstance(item, dict):
            continue
        indicator = _text(item.get("indicator"), 80)
        if not indicator:
            continue
        status = _text(item.get("status"), 10)
        if status not in {"达标", "未达标", "接近"}:
            status = "达标"
        comparison.append(
            {
                "indicator": indicator,
                "before": _text(item.get("before"), 40),
                "after": _text(item.get("after"), 40),
                "target": _text(item.get("target"), 40),
                "change": _text(item.get("change"), 60),
                "status": status,
            }
        )

    status_raw = data.get("status")
    status = status_raw if isinstance(status_raw, dict) else {}
    loop_raw = data.get("loop")
    loop = loop_raw if isinstance(loop_raw, dict) else {}

    signals = []
    for item in _as_list(data.get("signals")):
        if not isinstance(item, dict):
            continue
        signal = _text(item.get("signal"), 200)
        if not signal:
            continue
        signals.append({"signal": signal, "handling": _text(item.get("handling"), 300)})

    decision = _text(status.get("decision"), 10)
    if decision not in {"保持", "纠正"}:
        verdict = status.get("verdict", "")
        decision = "纠正" if "偏离" in str(verdict) else "保持"

    if not comparison and not status:
        raise llm.LLMError("模型没有返回有效的重新监测结果（对比与判定均缺失），请重试。")

    return {
        "round": _text(data.get("round"), 120) or _text(payload.get("interval"), 40),
        "comparison": comparison[:8],
        "status": {
            "verdict": _text(status.get("verdict"), 400),
            "deviation": _text(status.get("deviation"), 60),
            "decision": decision,
            "basis": _text(status.get("basis"), 400),
        },
        "signals": signals[:5],
        "loop": {
            "keep": _text(loop.get("keep"), 400),
            "correct": _text(loop.get("correct"), 400),
            "next_round": _text(loop.get("next_round"), 200),
        },
        "conclusion": _text(data.get("conclusion"), 800),
    }


_NORMALIZERS = {
    "deviation": _normalize_deviation,
    "attribution": _normalize_attribution,
    "plan": _normalize_plan,
    "remonitor": _normalize_remonitor,
}


def sample(stage: str) -> dict[str, Any]:
    return copy.deepcopy(_SAMPLES[stage])


def sample_materials() -> dict[str, str]:
    return {
        "material": _SAMPLE_MATERIAL,
        "attribution_material": _ATTRIBUTION_MATERIAL,
        "plan_material": _PLAN_MATERIAL,
        "monitor_material": _MONITOR_MATERIAL,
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
