"""站点内容源（Single Source of Truth）。

首页、侧栏、站点地图与页面元信息全部来自这里；
启动时会同步写入 SQLite，模板只读取数据库。
"""

from __future__ import annotations

import math
from datetime import date

# ---------------------------------------------------------------------------
# 分组定义
# ---------------------------------------------------------------------------
GROUPS: list[dict] = [
    {
        "key": "production",
        "name": "产品生产闭环",
        "en_name": "PRODUCT PRODUCTION LOOP",
        "accent": "cyan",
        "description": "从设计到运维的五个环节，构成智能体驱动的产品生产闭环。",
        "sort_order": 10,
    },
    {
        "key": "commerce",
        "name": "产品商务闭环",
        "en_name": "COMMERCE LOOP",
        "accent": "amber",
        "description": "从触达到复购的八个环节，构成可持续增长的商务闭环。",
        "sort_order": 20,
    },
    {
        "key": "methods",
        "name": "领域知识工程八种生产方法",
        "en_name": "DKE · 8 METHODS",
        "accent": "teal",
        "description": "以本体为骨架，把领域知识加工为智能体可直接消费的生产资料。",
        "sort_order": 30,
    },
    {
        "key": "data",
        "name": "信息与数据底座",
        "en_name": "DATA FOUNDATION",
        "accent": "violet",
        "description": "信息本体网、信息实体库与数据资源，是本体建模的原料层。",
        "sort_order": 40,
    },
    {
        "key": "kingsware",
        "name": "金智维",
        "en_name": "KINGSWARE NATIVE",
        "accent": "gold",
        "description": "智能流程自动化与企业级智能体两条既有能力线。",
        "sort_order": 50,
    },
    {
        "key": "foundation",
        "name": "全球 AI 基础设施",
        "en_name": "GLOBAL AI INFRASTRUCTURE",
        "accent": "blue",
        "description": "国内外已发布、可商业化利用的工作智能体及各类大模型。",
        "sort_order": 60,
    },
    {
        "key": "platform",
        "name": "平台与导航",
        "en_name": "PLATFORM",
        "accent": "cyan",
        "description": "平台架构、SWM 本体与本体建模工具等全局入口。",
        "sort_order": 70,
    },
]


# ---------------------------------------------------------------------------
# 模块定义
# ---------------------------------------------------------------------------
MODULES: list[dict] = [
    # 产品生产闭环 · 5 个环节 ------------------------------------------------
    {
        "code": "design",
        "group_key": "production",
        "title": "设计",
        "en_title": "DESIGN",
        "subtitle": "需求洞察与产品定义",
        "description": "从目标用户与业务场景出发，完成产品概念、形态与体验设计，把需求沉淀为可复用的设计本体与约束条件。",
        "meta": {"phase": "01", "keywords": ["需求洞察", "产品定义", "体验设计", "本体约束"]},
    },
    {
        "code": "generate",
        "group_key": "production",
        "title": "生成",
        "en_title": "GENERATE",
        "subtitle": "方案、内容与代码生成",
        "description": "以生成式智能体完成方案、内容与代码的快速产出，把设计意图转化为可验证、可迭代的产物。",
        "meta": {"phase": "02", "keywords": ["生成式智能体", "方案生成", "内容生成", "代码生成"]},
    },
    {
        "code": "develop",
        "group_key": "production",
        "title": "开发",
        "en_title": "DEVELOP",
        "subtitle": "智能体协同研发",
        "description": "面向交付目标组织研发过程，由智能体协同完成实现、联调、测试与质量校验，持续收敛产品差距。",
        "meta": {"phase": "03", "keywords": ["智能体协同", "工程实现", "联调测试", "质量校验"]},
    },
    {
        "code": "deliver",
        "group_key": "production",
        "title": "交付",
        "en_title": "DELIVER",
        "subtitle": "按期交付与场景落地",
        "description": "把产品能力按期交付到目标用户与真实场景，完成部署、验收与知识转移，形成可度量的业务闭环起点。",
        "meta": {"phase": "04", "keywords": ["按期交付", "场景落地", "部署验收", "知识转移"]},
    },
    {
        "code": "operate",
        "group_key": "production",
        "title": "运维",
        "en_title": "OPERATE",
        "subtitle": "观测、反馈与持续迭代",
        "description": "持续观测运行状态与用户反馈，把运行数据反哺本体与生产方法，驱动下一轮产品迭代。",
        "meta": {"phase": "05", "keywords": ["运行观测", "用户反馈", "数据反哺", "持续迭代"]},
    },
    # 产品商务闭环 · 8 个环节 ------------------------------------------------
    {
        "code": "reach",
        "group_key": "commerce",
        "title": "触达",
        "en_title": "REACH",
        "subtitle": "多渠道触达目标人群",
        "description": "通过多渠道内容与触点，把品牌与产品信息送达目标人群，建立可持续运营的用户连接。",
        "meta": {"phase": "01", "keywords": ["多渠道触达", "品牌内容", "用户连接"]},
    },
    {
        "code": "traffic",
        "group_key": "commerce",
        "title": "引流",
        "en_title": "TRAFFIC",
        "subtitle": "流量承接与场景引导",
        "description": "承接触达带来的流量，用内容、活动与产品场景把潜在用户引入私域与核心产品体验。",
        "meta": {"phase": "02", "keywords": ["流量承接", "内容运营", "场景引导", "私域"]},
    },
    {
        "code": "acquire",
        "group_key": "commerce",
        "title": "获客",
        "en_title": "ACQUIRE",
        "subtitle": "高价值线索获取与培育",
        "description": "识别高价值潜客，由智能体完成个性化沟通、需求澄清与线索培育，提升有效商机密度。",
        "meta": {"phase": "03", "keywords": ["潜客识别", "智能体沟通", "线索培育", "商机密度"]},
    },
    {
        "code": "convert",
        "group_key": "commerce",
        "title": "转换",
        "en_title": "CONVERT",
        "subtitle": "关键决策节点转化",
        "description": "在关键决策节点提供精准信息、方案与权益，推动用户完成从意向到成交的转化。",
        "meta": {"phase": "04", "keywords": ["决策节点", "精准推荐", "成交转化", "转化率"]},
    },
    {
        "code": "sign",
        "group_key": "commerce",
        "title": "签约",
        "en_title": "SIGN",
        "subtitle": "商务签约与合同归档",
        "description": "以标准化流程与智能审核完成商务签约、风险校验与合同归档，缩短成交流程周期。",
        "meta": {"phase": "05", "keywords": ["商务签约", "智能审核", "风险校验", "合同归档"]},
    },
    {
        "code": "delivery",
        "group_key": "commerce",
        "title": "交付",
        "en_title": "DELIVER",
        "subtitle": "履约交付与客户成功",
        "description": "按约定完成产品与服务交付，形成可追踪的履约链路，并与客户成功动作联动。",
        "meta": {"phase": "06", "keywords": ["履约交付", "客户成功", "交付追踪"]},
    },
    {
        "code": "payback",
        "group_key": "commerce",
        "title": "回款",
        "en_title": "PAYBACK",
        "subtitle": "对账、开票与回款自动化",
        "description": "对账、开票与回款全流程自动化，及时识别逾期风险，缩短现金回笼周期。",
        "meta": {"phase": "07", "keywords": ["自动对账", "智能开票", "回款跟踪", "逾期预警"]},
    },
    {
        "code": "rebuy",
        "group_key": "commerce",
        "title": "复购",
        "en_title": "REBUY",
        "subtitle": "增购、续费与转介绍",
        "description": "以用户行为与本体洞察驱动增购、续费与转介绍，把一次性成交转化为持续复购的闭环增长。",
        "meta": {"phase": "08", "keywords": ["增购续费", "转介绍", "闭环增长", "用户洞察"]},
    },
    # 八种生产方法 ----------------------------------------------------------
    {
        "code": "m01",
        "group_key": "methods",
        "title": "形式化搜集",
        "en_title": "FORMALIZED COLLECTION",
        "subtitle": "把隐性知识变成可计算的知识源",
        "description": "把分散在业务现场、文档与系统中的隐性知识，按统一的形式化规范采集为可计算、可追溯的知识源。",
        "meta": {"phase": "01", "keywords": ["知识采集", "形式化规范", "隐性知识"]},
    },
    {
        "code": "m02",
        "group_key": "methods",
        "title": "主题化标引",
        "en_title": "THEMATIC INDEXING",
        "subtitle": "把预置资源标引为可推理的本体库",
        "description": "在任务范式下标注信息的形式与内容属性，并通过关系指引构建通用本体、领域本体与实例三层本体库。",
        "meta": {"phase": "02", "keywords": ["属性标注", "关系指引", "本体库"]},
    },
    {
        "code": "m03",
        "group_key": "methods",
        "title": "逻辑化存储",
        "en_title": "LOGICAL STORAGE",
        "subtitle": "以本体骨架组织知识关系",
        "description": "以本体为骨架组织知识对象与关系，形成可推理、可追溯、可演化的逻辑存储结构。",
        "meta": {"phase": "03", "keywords": ["本体存储", "关系建模", "可推理"]},
    },
    {
        "code": "m04",
        "group_key": "methods",
        "title": "关联化分析",
        "en_title": "RELATIONAL ANALYSIS",
        "subtitle": "在关系网络中发现问题与机会",
        "description": "在实体与关系网络中识别关键链路、异常模式与业务机会，为决策提供结构化依据。",
        "meta": {"phase": "04", "keywords": ["关系网络", "路径分析", "异常识别"]},
    },
    {
        "code": "m05",
        "group_key": "methods",
        "title": "数量化计算",
        "en_title": "QUANTITATIVE COMPUTING",
        "subtitle": "把业务判断转化为可计算模型",
        "description": "在任务范式下，以业务模型为基础，通过梳理指标、构建模型和设计算法，组建任务所需的数学模型与数学算法。",
        "meta": {"phase": "05", "keywords": ["指标群", "数学模型", "数学算法"]},
    },
    {
        "code": "m06",
        "group_key": "methods",
        "title": "结构化表达",
        "en_title": "STRUCTURED EXPRESSION",
        "subtitle": "把知识输出为人和机都确定的信息",
        "description": "在任务范式下调用模板库与指令库，把本体、实体与业务模型输出为情报、方案与指令等确定性信息，让同一份知识同时抵达人和机。",
        "meta": {"phase": "06", "keywords": ["模板库", "指令库", "确定性信息"]},
    },
    {
        "code": "m07",
        "group_key": "methods",
        "title": "反馈化控制",
        "en_title": "FEEDBACK CONTROL",
        "subtitle": "以运行反馈持续校正系统",
        "description": "以运行反馈校正知识与策略，让系统在闭环中自优化，保持与真实业务世界的一致。",
        "meta": {"phase": "07", "keywords": ["反馈闭环", "策略校正", "自优化"]},
    },
    {
        "code": "m08",
        "group_key": "methods",
        "title": "可视化呈现",
        "en_title": "VISUAL PRESENTATION",
        "subtitle": "让复杂本体与业务态势可读",
        "description": "把复杂本体与业务态势转化为可读的可视化视图，辅助跨角色协同与关键决策。",
        "meta": {"phase": "08", "keywords": ["本体可视化", "态势呈现", "协同决策"]},
    },
    # 信息与数据底座 --------------------------------------------------------
    {
        "code": "info-ontology",
        "group_key": "data",
        "title": "信息本体网",
        "en_title": "INFORMATION ONTOLOGY NETWORK",
        "subtitle": "全域信息本体的关系网络",
        "description": "以本体网络组织企业全域信息，连接对象、关系与规则，为智能体提供统一的信息语义层。",
        "meta": {"chips": ["对象", "关系", "规则", "语义网络"]},
    },
    {
        "code": "info-entity",
        "group_key": "data",
        "title": "信息实体库",
        "en_title": "ENTITY REPOSITORY",
        "subtitle": "可复用信息实体与实例的沉淀库",
        "description": "沉淀可复用的信息实体、属性与实例，形成企业级实体资产，支撑跨场景复用与治理。",
        "meta": {"chips": ["实体", "属性", "实例", "治理"]},
    },
    {
        "code": "data-asset",
        "group_key": "data",
        "title": "数据",
        "en_title": "DATA ASSETS",
        "subtitle": "结构化与非结构化数据资源池",
        "description": "汇聚结构化与非结构化数据资源，完成清洗、标注与治理，为知识生产提供原料。",
        "meta": {"chips": ["数据接入", "清洗标注", "数据治理"]},
    },
    # 金智维原有的 ----------------------------------------------------------
    {
        "code": "kapa",
        "group_key": "kingsware",
        "title": "K-APA 智能流程自动化平台",
        "en_title": "K-APA AUTOMATION PLATFORM",
        "subtitle": "智能流程自动化",
        "description": "面向企业流程的智能自动化平台，把规则、Agent 与人工协同编排为端到端的自动化流程。",
        "meta": {"category": "智能流程自动化", "short_title": "K-APA", "chips": ["流程编排", "智能自动化", "人机协同"]},
    },
    {
        "code": "rpa",
        "group_key": "kingsware",
        "title": "RPA 技术",
        "en_title": "RPA TECHNOLOGY",
        "subtitle": "智能流程自动化",
        "description": "以 RPA 连接存量系统与界面操作，为智能体提供稳定、可审计的执行通道。",
        "meta": {"category": "智能流程自动化", "short_title": "RPA", "chips": ["界面自动化", "连接存量系统", "可审计"]},
    },
    {
        "code": "ki-agent",
        "group_key": "kingsware",
        "title": "Ki-Agent 企业级智能体平台（AI Agent）",
        "en_title": "KI-AGENT ENTERPRISE AGENT PLATFORM",
        "subtitle": "企业级智能体",
        "description": "企业级智能体开发与运行平台，提供知识接入、工具编排、权限治理与多智能体协同能力。",
        "meta": {"category": "企业级智能体", "short_title": "KI-AGENT", "chips": ["智能体编排", "知识接入", "权限治理"]},
    },
    {
        "code": "ai-open",
        "group_key": "kingsware",
        "title": "AI 能力开放平台",
        "en_title": "AI OPEN PLATFORM",
        "subtitle": "企业级智能体",
        "description": "统一封装模型、知识、工具与智能体能力，以开放接口向业务系统与生态伙伴输出。",
        "meta": {"category": "企业级智能体", "short_title": "AI 能力开放", "chips": ["能力封装", "开放接口", "生态集成"]},
    },
    # 全球 AI 基础设施 ------------------------------------------------------
    {
        "code": "work-agents",
        "group_key": "foundation",
        "title": "工作智能体",
        "en_title": "WORK AGENTS",
        "subtitle": "可商业化利用的工作智能体",
        "description": "国内外已发布、可商业化利用的工作智能体产品，作为平台可编排的执行与协作单元。",
        "meta": {
            "chips": [
                "ChatGPT Work",
                "Microsoft 365 Copilot Agents",
                "Manus",
                "Claude Code",
                "Salesforce Agentforce",
                "WorkBuddy",
                "豆包工作",
                "千问办公",
                "Coze",
                "文心智能体",
                "TeleAgent",
            ]
        },
    },
    {
        "code": "llms",
        "group_key": "foundation",
        "title": "各类大模型",
        "en_title": "FOUNDATION MODELS",
        "subtitle": "多模型接入与路由",
        "description": "接入国内外主流大模型，以统一路由、评测与治理机制支撑不同任务场景的模型选择。",
        "meta": {
            "chips": [
                "OpenAI GPT 系列",
                "Anthropic Claude 系列",
                "Google Gemini 系列",
                "Meta Llama 系列",
                "DeepSeek 系列",
                "Kimi 系列",
                "Seed 系列",
                "Qwen 系列",
                "GLM 系列",
                "Hunyuan 系列",
                "ERNIE 系列",
            ]
        },
    },
    # 平台与导航 ------------------------------------------------------------
    {
        "code": "platform-architecture",
        "group_key": "platform",
        "title": "平台架构",
        "en_title": "PLATFORM ARCHITECTURE",
        "subtitle": "从数据底座到智能体应用的分层架构",
        "description": "以 SWM 本体为语义核心，贯通数据、知识、方法与智能体应用的分层平台架构。",
        "meta": {},
    },
    {
        "code": "swm-ontology",
        "group_key": "platform",
        "title": "SWM 本体",
        "en_title": "SOCIAL WORLD MODEL ONTOLOGY",
        "subtitle": "社会世界模型的本体建模",
        "description": "以社会世界模型 SWM 描述人、组织、产品与行为之间的关系，构建企业可计算的世界观。",
        "meta": {},
    },
    {
        "code": "ontology-tool",
        "group_key": "platform",
        "title": "本体建模工具",
        "en_title": "ONTOLOGY MODELING STUDIO",
        "subtitle": "可视化构建、治理与演化企业本体",
        "description": "面向业务专家与知识工程师的本体建模工作台，支持概念建模、实例治理、关系校验与版本演化。",
        "meta": {"featured": True, "chips": ["概念建模", "关系校验", "版本演化", "协同治理"]},
    },
    {
        "code": "dke-method",
        "group_key": "platform",
        "title": "DKE 生产法",
        "en_title": "DKE PRODUCTION METHOD",
        "subtitle": "领域知识工程的生产方法体系",
        "description": "DKE（Domain Knowledge Engineering）把领域知识的生产过程工程化，形成可复用的八种生产方法。",
        "meta": {},
    },
    {
        "code": "skills",
        "group_key": "platform",
        "title": "技能管理",
        "en_title": "SKILL MANAGEMENT",
        "subtitle": "可复用的方法与流程",
        "description": "集中管理平台 Skill：查看阶段指令与交付物，新建、编辑、复制、启停与导出。内置「应用智能体产品设计」Skill，把领域选择到当前交付产品设计的六阶段方法变成可执行流程。",
        "meta": {"keywords": ["Skill", "产品设计", "可复用流程", "Agent Skills"]},
    },
    {
        "code": "social-physical-alignment",
        "group_key": "platform",
        "title": "社会物理实体态对齐",
        "en_title": "SOCIAL-PHYSICAL ENTITY ALIGNMENT",
        "subtitle": "八法完成后的智能体生成入口",
        "description": "把社会世界中的用户、组织、产品与物理实体态对齐，形成可计算、可生成智能体的本体约束。八种生产方法完成后，由此进入智能体生成。",
        "meta": {"keywords": ["社会世界", "物理实体", "本体对齐", "智能体生成"]},
    },
]


# 首页文案（与 2026 版 PPT 的信息层级保持一致）
HOME_COPY = {
    "eyebrow": "SOCIAL WORLD MODEL · ONTOLOGY-NATIVE PLATFORM",
    "title_a": "以本体为核",
    "title_b": "贯通产品生产与商务双闭环",
    "lead": "基于社会世界模型 SWM 的本体建模，把企业的领域知识、业务流程与用户行为沉淀为可计算、可编排的智能体生产能力。",
    "focus": "数据资源积累 → 深度穿透的知识积累",
    "focus_desc": "企业自身行业的产品创新与组织效率和行为过程知识、产品用户行业的产品创新与组织效率和行为过程知识、产品用户的用户的产品创新与组织效率与行为过程知识。",
    "methods_focus": {
        "title": "聚焦",
        "line1": "目标用户 — 需求",
        "line2": "当期交付 — 产品",
    },
    "ontology_tool": {
        "eyebrow": "CORE ENGINE",
        "title": "本体建模工具",
        "desc": "把信息本体网、信息实体库与领域知识，建模为智能体可消费的 SWM 本体。",
        "cta": "进入建模工具",
    },
    "loop_badge": "持续复购 · 闭环增长",
    "global_note": "国内外已发布、可商业化利用的工作智能体及各类大模型",
}


# ---------------------------------------------------------------------------
# 项目运营指标（首页底部看板）
# ---------------------------------------------------------------------------
PROJECT = {
    "name": "SWM 原生平台 · 一期交付",
    "status": "进行中",
    "start_date": "2026-09-01",
    "end_date": "2026-12-31",
    "team_size": 18,
    "labor_cost": 1_286_000,
    "labor_monthly": 218_000,
    "labor_delta": 4.2,
    "hardware_cost": 862_400,
    "hardware_delta": -2.1,
    "budget_total": 2_970_000,
    "budget_used": 2_150_000,
    "progress": 68,
    "milestones_done": 12,
    "milestones_total": 18,
    # 单位：千元，用于近 6 个月成本走势
    "cost_trend": {
        "labels": ["07", "08", "09", "10", "11", "12"],
        "labor": [980, 1040, 1120, 1180, 1240, 1286],
        "hardware": [715, 742, 768, 795, 820, 862],
    },
}


def project_snapshot(today: date | None = None) -> dict:
    """计算首页项目指标看板所需的派生数据。"""

    current = today or date.today()
    start = date.fromisoformat(PROJECT["start_date"])
    end = date.fromisoformat(PROJECT["end_date"])
    total_days = max((end - start).days, 1)
    elapsed_days = max(0, min(total_days, (current - start).days))
    days_left = (end - current).days
    budget_used = PROJECT["budget_used"]
    budget_total = PROJECT["budget_total"]

    trend = PROJECT["cost_trend"]
    scale = 1400  # 千元，柱状图纵轴上限
    chart = [
        {
            "label": f"{label} 月",
            "labor": trend["labor"][index],
            "hardware": trend["hardware"][index],
            "labor_h": round(trend["labor"][index] / scale * 100, 1),
            "hardware_h": round(trend["hardware"][index] / scale * 100, 1),
        }
        for index, label in enumerate(trend["labels"])
    ]

    return {
        **PROJECT,
        "today": current.isoformat(),
        "start_display": start.strftime("%Y.%m.%d"),
        "end_display": end.strftime("%Y.%m.%d"),
        "days_remaining": days_left,
        "deadline_label": f"剩余 {days_left} 天" if days_left >= 0 else f"已超期 {abs(days_left)} 天",
        "labor_display": f"¥{PROJECT['labor_cost']:,}",
        "labor_monthly_display": f"¥{PROJECT['labor_monthly']:,}",
        "hardware_display": f"¥{PROJECT['hardware_cost']:,}",
        "budget_total_display": f"¥{budget_total:,}",
        "budget_used_display": f"¥{budget_used:,}",
        "budget_remaining_display": f"¥{max(budget_total - budget_used, 0):,}",
        "budget_pct": round(budget_used / budget_total * 100, 1),
        "labor_share": round(PROJECT["labor_cost"] / budget_used * 100, 1),
        "hardware_share": round(PROJECT["hardware_cost"] / budget_used * 100, 1),
        "schedule_pct": round(elapsed_days / total_days * 100, 1),
        "chart": chart,
        "chart_scale": scale,
    }


# ---------------------------------------------------------------------------
# 环形布局计算（八种生产方法）
# ---------------------------------------------------------------------------
RING = {
    "width": 760,
    "height": 500,
    "cx": 380,
    "cy": 250,
    "rx": 275,
    "ry": 158,
    "angles": [-90, -45, 0, 45, 90, 135, 180, 225],
}


def build_ring(method_modules: list[dict]) -> dict:
    """计算八方法环形布局的节点坐标与箭头方向。"""

    angle_list = RING["angles"]
    # 环形舞台按 8 个方法设计；超出时截断，避免坐标越界。
    method_modules = method_modules[: len(angle_list)]
    nodes = []
    for index, module in enumerate(method_modules):
        theta = math.radians(angle_list[index])
        x = RING["cx"] + RING["rx"] * math.cos(theta)
        y = RING["cy"] + RING["ry"] * math.sin(theta)
        nodes.append(
            {
                **module,
                "index": index + 1,
                "angle": angle_list[index],
                "x": x,
                "y": y,
                "left": round(x / RING["width"] * 100, 2),
                "top": round(y / RING["height"] * 100, 2),
            }
        )

    arrows = []
    segments = []
    for index in range(len(angle_list)):
        start = angle_list[index]
        end = angle_list[(index + 1) % len(angle_list)]
        mid = start + ((end - start + 360) % 360) / 2
        theta = math.radians(mid)
        x = RING["cx"] + RING["rx"] * math.cos(theta)
        y = RING["cy"] + RING["ry"] * math.sin(theta)
        rotation = math.degrees(math.atan2(RING["ry"] * math.cos(theta), -RING["rx"] * math.sin(theta)))
        arrows.append(
            {
                "x": round(x, 1),
                "y": round(y, 1),
                "rotation": round(rotation, 1),
                "index": index + 1,
            }
        )

        a1 = math.radians(start)
        a2 = math.radians(end)
        x1 = RING["cx"] + RING["rx"] * math.cos(a1)
        y1 = RING["cy"] + RING["ry"] * math.sin(a1)
        x2 = RING["cx"] + RING["rx"] * math.cos(a2)
        y2 = RING["cy"] + RING["ry"] * math.sin(a2)
        segments.append(
            {
                "index": index + 1,
                "d": f"M {x1:.2f} {y1:.2f} A {RING['rx']} {RING['ry']} 0 0 1 {x2:.2f} {y2:.2f}",
            }
        )

    return {"nodes": nodes, "arrows": arrows, "segments": segments, **RING}


def find_module(code: str) -> dict | None:
    """按编码查找内容源中的模块。"""

    return next((module for module in MODULES if module["code"] == code), None)
