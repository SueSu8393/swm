"""可视化呈现（METHOD 08）流水线：提示词、结果校验与内置样例。

四个环节对应页面的工作台：

1. structure  信息要素结构化 → 主题、知识要素、关系、四类信息与变量数量
2. charts     图表选型       → 比较 / 联系 / 分布 / 构成四类信息的图形选择
3. layout     视觉编排       → 视觉捕捉、色彩、版式分区、视觉流程与交互
4. impression 印象留存       → 标识、出现位、验收清单与交付物

方法定义来自《领域知识工程学》第八章：可视化呈现是在任务范式下，以新知识信息为主要
表达内容，以人的视觉感官为主要输出对象，通过视觉传达设计中的视觉捕捉、信息传递、
印象留存等方式，在计算机技术支撑下，将信息以图形的方式进行表达的生产方法。

没有配置大模型时自动回退到内置样例（互联网+藏药发展监管平台），保证演示页面始终可用。
"""

from __future__ import annotations

import copy
import json
import re
import time
from typing import Any

from . import llm

STAGES = ("structure", "charts", "layout", "impression")

STAGE_TITLES = {
    "structure": "信息要素结构化",
    "charts": "图表选型",
    "layout": "视觉编排",
    "impression": "印象留存",
}

INFO_TYPES = ("比较", "联系", "分布", "构成")

SYSTEM_PROMPT = (
    "你是「领域知识工程学」中的可视化呈现工程师，角色是知识产品的视觉设计师兼知识工程师。\n"
    "方法定义：可视化呈现是在任务范式下，以新知识信息为主要表达内容，以人的视觉感官为主要输出对象，"
    "通过视觉传达设计中的视觉捕捉、信息传递、印象留存等方式，在计算机技术支撑下，"
    "将信息以图形的方式进行表达的生产方法。\n"
    "三个方面的主要内容：\n"
    "① 以图形化的方式整体呈现知识或新知识；\n"
    "② 人类视觉在图形上的把握是对知识体系、人类世界一瞬间的整体把握，调动记忆、判断和推理，"
    "驱动认知心理过程直奔最后的主题；\n"
    "③ 图形表达相当于空间艺术（建筑、美术作品），一次性、即时性表达所有元素和元素关系；"
    "非可视化文本如电影是时间艺术，从头到尾进行、需要人回复与抽象才能得到整体把握。"
    "可视化的空间艺术是直接性、整体性地把握信息中的主要内容。\n"
    "成果是各类图像：图像是图形和影像的总称，图形是物体反射或透射光的分布，"
    "影像是人的视觉系统所接受的图在人脑中所形成的印象或认识；照片、绘画、剪贴画、地图、书法、"
    "手写汉字、传真、卫星云图、影视画面、X 光片、脑电图、心电图、图表等都是图像。"
    "图像设计的需求来源于对领域内问题的发现、分析和处理的各个环节，是知识工程的成果之一，"
    "也是知识产品的重要表达形式之一。\n"
    "图表选型依据「比较、联系、分布、构成」四类信息内容与表达的变量数量，可输出约 21 种图形：\n"
    "- 比较：不等宽柱形图、表格、条形图、柱形图、雷达图、曲线图；\n"
    "- 联系：散点图、气泡图；\n"
    "- 分布：直方图、正态分布图、散点图、曲面图；\n"
    "- 构成：堆积百分比柱形图、堆积柱形图、堆积百分比面积图、堆积面积图、饼图、瀑布图、复合堆积百分比柱形图。\n"
    "实现环节：视觉捕捉（色彩渲染、对比、重复等手法与工艺材料，使图像在 10—15 秒内吸引注意；"
    "从知识产品中的角色行为与场景需要设计）、信息传达（按人的视觉习惯编排、组织、处理信息，"
    "用导航文字、面包线等贯穿视觉流程的标识，按由小到大、由主及次、由远到近等逻辑方向；"
    "交互设计增加传达效率；「聚焦—展开—抉择」是信息传递的逻辑顺序）、"
    "印象留存（把产品名称或公司 logo 作为特定标识，在适当位置给予相应视觉效果，不突出却能加深印象）。"
    "三个环节前后承继，并为结构化表达模板与产品原型设计提供支撑。\n"
    "核心优势：使人在最短时间内整体性把握客观世界的知识，催化人的灵感与动作，促进认知飞跃；"
    "以图形方式把元素、关系、结构一次性整体呈现出来，甚至不需要推理就能完整表达内部关系。\n"
    "输出要求：只输出一个严格合法的 JSON 对象，不要 Markdown 代码块、不要解释文字、不要注释。"
    "所有字符串使用中文；数组与对象不得缺省。内容必须落到具体图形、具体版式、具体色彩与具体场景，"
    "避免空泛结论；数值不得编造，与给定素材保持一致。"
)

PROMPT_HINTS = {
    "structure": (
        "请完成可视化呈现的第一步：信息要素结构化。把结构化表达已经确定的新知识信息，"
        "拆成可被图形表达的主题、要素、关系、四类信息与变量数量。\n"
        "输出 JSON 结构：\n"
        '{"scenario":"场景","task":"任务范式","topic":"核心主题（一句话）",'
        '"summary":"新知识信息摘要，含关键数据",'
        '"elements":[{"name":"知识要素名称","kind":"主体或客体或行为或时间或空间或数量或关系",'
        '"weight":90,"note":"为什么重要"}],'
        '"relations":[{"source":"起点要素","target":"终点要素","relation":"关系名","strength":80}],'
        '"info_types":[{"type":"比较或联系或分布或构成","score":90,"reason":"判断依据"}],'
        '"variables":{"count":3,"dimensions":["维度"],"series":"每个图形建议控制的变量数"},'
        '"audience":"视觉输出的主要对象","medium":"呈现介质，如 Web 首页或监管大屏",'
        '"decision":"一句话呈现判断"}\n'
        "要求：elements 输出 4-8 条，必须覆盖主体、客体、行为、时间、空间、数量、关系中的至少 4 类；"
        "relations 输出 2-5 条，端点必须出现在 elements 中；info_types 固定输出四类（比较/联系/分布/构成），"
        "score 为 0-100 的匹配度，至少两类 score ≥ 70；variables.count 为 1-4 的整数。"
    ),
    "charts": (
        "请完成第二步：图表选型。依据四类信息（比较、联系、分布、构成）与变量数量，"
        "从 21 种图形中选出少量最合适的图形，并说明取舍。\n"
        "输出 JSON 结构：\n"
        '{"focus":"本次呈现要回答的核心问题",'
        '"charts":[{"name":"图形名称","family":"比较或联系或分布或构成","variables":2,'
        '"why":"选择理由，说明它比其他图形好在哪","fields":["字段或维度"],"priority":1}],'
        '"primary":"首选图形（用 + 连接）",'
        '"matrix":[{"info_type":"比较或联系或分布或构成","variable_count":"2","candidate":"候选图形"}],'
        '"avoid":[{"name":"不采用的图形","reason":"不采用的原因"}],'
        '"conclusion":"选型结论"}\n'
        "要求：charts 输出 3-5 条，family 必须覆盖至少 3 类信息；priority 从 1 开始连续编号；"
        "fields 每条 2-4 项；matrix 固定 4 行；avoid 输出 1-3 条，指出类别过多、3D、双轴等常见误用；"
        "图形名称必须来自系统提示中列出的 21 种图形，允许按变体命名（如分组柱形图、矩形树图、桑基图、地图）。"
    ),
    "layout": (
        "请完成第三步：视觉编排，覆盖视觉捕捉与信息传达两个环节。"
        "视觉捕捉强调 10—15 秒内吸引注意，从角色行为与场景出发；"
        "信息传达强调按视觉习惯编排，用贯穿视觉流程的标识与逻辑方向，并设计交互。\n"
        "输出 JSON 结构：\n"
        '{"capture":{"headline":"首屏主张","hero":"主视觉内容","contrast":"对比手法",'
        '"repetition":"重复与统一的手法","material":"工艺与材料感","seconds":"10—15 秒",'
        '"scene":"角色行为与场景设计"},'
        '"palette":[{"name":"色彩名称","hex":"#2f6fb3","usage":"用途","ratio":"38%"}],'
        '"layout":{"structure":"版式结构，如由中心向两侧拓展的总分结构",'
        '"focal":"视觉中心与层级","zones":[{"zone":"分区","ratio":"42%","role":"作用","content":"内容"}],'
        '"rows":"2 排","cols":"8 列"},'
        '"flow":[{"order":"1","path":"中心→两侧","element":"总指标→分项→明细","logic":"由主及次"}],'
        '"interaction":[{"trigger":"触发方式","response":"响应","purpose":"目的"}],'
        '"conclusion":"编排结论"}\n'
        "要求：palette 输出 4-6 条，hex 必须是 6 位十六进制颜色，ratio 合计约 100%；"
        "layout.zones 输出 3-5 条，ratio 合计约 100%；flow 输出 2-4 条，必须体现由主及次、由远到近、"
        "由小到大中的至少两种逻辑方向；interaction 输出 2-4 条。"
    ),
    "impression": (
        "请完成第四步：印象留存。把产品名称或公司标识作为特定标识，在适当位置以不突出的视觉效果"
        "重复出现，加深印象；同时给出可验收的检查清单与交付物。\n"
        "输出 JSON 结构：\n"
        '{"mark":{"name":"标识名称","content":"标识承载的核心理念","position":"出现位置",'
        '"frequency":"出现频次","style":"视觉处理方式"},'
        '"footprint":[{"page":"页面或载体","placement":"落位","note":"说明"}],'
        '"checklist":[{"item":"检查项","standard":"验收标准","pass":true}],'
        '"deliverable":{"name":"交付物名称","format":"组成","audience":"交付对象"},'
        '"conclusion":"结论"}\n'
        "要求：footprint 输出 2-4 条；checklist 输出 4-7 条，必须覆盖 10—15 秒吸引、视觉中心唯一、"
        "色彩语义一致、标识不干扰数据、色觉障碍可读、数据可追溯中的至少 4 项；"
        "pass 为布尔值，允许部分为 false 并应在 conclusion 中说明改进方向。"
    ),
}

# ---------------------------------------------------------------------------
# 内置样例：互联网+藏药发展监管平台（2019 年态势）
# ---------------------------------------------------------------------------
_SAMPLE_STRUCTURE = {
    "scenario": "藏药领域 · 互联网+藏药发展监管平台 · 服务界面首页",
    "task": "把《2019 年藏药发展监管年度态势报告》的新知识信息，转化为服务界面首页与监管大屏的可视化呈现方案。",
    "topic": "藏药发展态势与合规监管的双系统格局",
    "summary": (
        "2019 年全区藏药生产企业 38 家、备案品种 296 个、抽检 1516 批次、合格率 86%；"
        "道地药材产区集中在 4 个市（地），产业与监管构成同一张图上的两类主体。"
    ),
    "elements": [
        {"name": "38 家藏药生产企业", "kind": "主体", "weight": 92, "note": "发展类信息的主角，决定产业体量"},
        {"name": "296 个备案品种", "kind": "客体", "weight": 84, "note": "品种结构决定构成类图形的层级"},
        {"name": "1516 批次抽检 / 86% 合格率", "kind": "数量", "weight": 96, "note": "监管类信息的核心指标"},
        {"name": "4 个道地药材产区", "kind": "空间", "weight": 78, "note": "适合地图与区域分布表达"},
        {"name": "2016—2019 年度趋势", "kind": "时间", "weight": 72, "note": "适合曲线与堆积面积表达"},
        {"name": "企业—品种—批次关系", "kind": "关系", "weight": 88, "note": "适合关系图与桑基图表达"},
        {"name": "不合格处置闭环", "kind": "行为", "weight": 66, "note": "适合流程与状态条表达"},
    ],
    "relations": [
        {"source": "生产企业", "target": "备案品种", "relation": "持有", "strength": 90},
        {"source": "备案品种", "target": "抽检批次", "relation": "被抽检", "strength": 86},
        {"source": "道地产区", "target": "生产企业", "relation": "供给原料", "strength": 74},
        {"source": "不合格批次", "target": "处置闭环", "relation": "触发", "strength": 68},
    ],
    "info_types": [
        {"type": "构成", "score": 92, "reason": "品种结构、企业类型占比是首页首屏要回答的第一个问题"},
        {"type": "分布", "score": 84, "reason": "产区与监管力量在空间上分布不均，需要地图表达"},
        {"type": "比较", "score": 78, "reason": "七个市（地）抽检量与合格率需要横向比较"},
        {"type": "联系", "score": 71, "reason": "企业—品种—批次的关系需要在监管视角下被看见"},
    ],
    "variables": {
        "count": 3,
        "dimensions": ["时间（2016—2019）", "空间（7 个市地）", "类别（品种 / 企业类型）"],
        "series": "每个图形控制在 3 个变量以内，避免视觉过载",
    },
    "audience": "进入平台的公众、企业与监管人员（三类角色共用首页）",
    "medium": "Web 服务界面首页 + 监管大屏",
    "decision": "以「构成 + 分布」为主、「比较 + 联系」为辅；首页用左右对立的两栏结构承载发展与监管两类内容。",
}

_SAMPLE_CHARTS = {
    "focus": "首屏回答「产业有多大、监管到不到位」",
    "charts": [
        {
            "name": "矩形树图",
            "family": "构成",
            "variables": 3,
            "why": "用面积表达 296 个品种的结构，比饼图容纳更多层级，且面积比较比角度比较更准。",
            "fields": ["品种类别", "品种数", "占比"],
            "priority": 1,
        },
        {
            "name": "地图",
            "family": "分布",
            "variables": 2,
            "why": "道地药材产区与监管机构的空间分布一眼可见，适合承载区域下钻。",
            "fields": ["市（地）", "抽检批次", "合格率"],
            "priority": 2,
        },
        {
            "name": "分组柱形图",
            "family": "比较",
            "variables": 2,
            "why": "七个市（地）的抽检量与合格率可并排比较，量纲差异用双图分列避免双轴误导。",
            "fields": ["市（地）", "抽检批次", "合格率"],
            "priority": 3,
        },
        {
            "name": "桑基图",
            "family": "联系",
            "variables": 3,
            "why": "呈现企业→品种→批次的流向与数量，把构成问题自然转成联系问题。",
            "fields": ["企业", "品种", "批次"],
            "priority": 4,
        },
    ],
    "primary": "矩形树图 + 地图",
    "matrix": [
        {"info_type": "构成", "variable_count": "3", "candidate": "矩形树图 / 堆积百分比柱形图"},
        {"info_type": "分布", "variable_count": "2", "candidate": "地图 / 直方图"},
        {"info_type": "比较", "variable_count": "2", "candidate": "分组柱形图 / 条形图"},
        {"info_type": "联系", "variable_count": "3", "candidate": "桑基图 / 气泡图"},
    ],
    "avoid": [
        {"name": "饼图（9 类以上）", "reason": "类别过多时扇形夹角难以比较，改用矩形树图或条形图。"},
        {"name": "3D 柱形图", "reason": "透视会扭曲面积判断，且与监管语义的严肃性冲突。"},
    ],
    "conclusion": "首屏以「构成 + 分布」两张主图定调，比较与联系作为第二屏的下钻入口。",
}

_SAMPLE_LAYOUT = {
    "capture": {
        "headline": "一片高原，两套系统：发展在左，监管在右",
        "hero": "导航栏 + 精准推荐 + 自证合规 + 用户入口四版块，取消查询式与全铺式设计。",
        "contrast": "精准推荐（发展类）与自证合规（监管类）左右等宽，版式统一而语义对立。",
        "repetition": "四版块的标题栏、边框与图标采用同一套视觉语法，形成重复记忆。",
        "material": "唐卡回纹以 6% 透明度作低频底纹，不干扰数据。",
        "seconds": "10—15 秒",
        "scene": "公众与企业进入首页时，先看产业机会，再看合规底线；两类角色在同一屏内各取所需。",
    },
    "palette": [
        {"name": "高原蓝", "hex": "#2f6fb3", "usage": "发展与产业类主色", "ratio": "38%"},
        {"name": "藏红", "hex": "#c0392b", "usage": "监管与警示强调", "ratio": "22%"},
        {"name": "雪山白", "hex": "#f4f8fb", "usage": "底色与留白", "ratio": "28%"},
        {"name": "监管青", "hex": "#1f9e8f", "usage": "合规通过状态", "ratio": "8%"},
        {"name": "警示金", "hex": "#e0a52e", "usage": "风险与待处置", "ratio": "4%"},
    ],
    "layout": {
        "structure": "首页采用左右对立的二分结构；监管大屏采用由中心向两侧拓展的总分结构。",
        "focal": "16K 大屏中央 2 列承载总指标，次中心承载分市（地）指标，次次中心承载明细。",
        "zones": [
            {"zone": "导航栏", "ratio": "8%", "role": "全局定位", "content": "首页 / 发展·项目推进 / 监管·自证合规 / 珍品营销 / 政民互动"},
            {"zone": "精准推荐", "ratio": "42%", "role": "发展类主区", "content": "产业机会、品种推荐、产区动态"},
            {"zone": "自证合规", "ratio": "42%", "role": "监管类主区", "content": "抽检结果、处置进度、合规自证"},
            {"zone": "用户入口", "ratio": "8%", "role": "角色分流", "content": "公众 / 企业 / 监管三类入口"},
        ],
        "rows": "2 排",
        "cols": "8 列",
    },
    "flow": [
        {"order": "1", "path": "中心 → 两侧", "element": "总指标 → 分市（地） → 明细", "logic": "由主及次"},
        {"order": "2", "path": "左 → 右", "element": "发展 → 监管", "logic": "由远及近：先看机会，再看底线"},
        {"order": "3", "path": "上 → 下", "element": "标题 → 图形 → 注释", "logic": "由小到大：字号与信息密度递增"},
    ],
    "interaction": [
        {"trigger": "悬停市（地）", "response": "高亮该区域并显示抽检批次与合格率", "purpose": "不跳页完成一次下钻"},
        {"trigger": "点击品种", "response": "展开企业—批次关系链", "purpose": "把构成问题转为联系问题"},
        {"trigger": "切换自证 / 监管视角", "response": "同一地图换一套图层与配色", "purpose": "一套底图服务两类角色"},
    ],
    "conclusion": "视觉捕捉决定「看不看」，信息传达决定「看得懂」，交互决定「愿不愿意继续看」。",
}

_SAMPLE_IMPRESSION = {
    "mark": {
        "name": "珍品与珍品",
        "content": "以「珍品与珍品」作为平台标识：既指藏药珍品，也指数据与知识的珍品。",
        "position": "每页右上角固定位，页脚重复一次。",
        "frequency": "每个页面出现 2 次（导航区 + 页脚）",
        "style": "单色描边字标 + 极细唐卡回纹底，不抢主视觉。",
    },
    "footprint": [
        {"page": "服务界面首页", "placement": "导航栏右侧", "note": "与登录 / 注册同层级，形成第一印象。"},
        {"page": "监管大屏", "placement": "右下角水印位", "note": "低频存在，不干扰数据。"},
        {"page": "报告与导出物", "placement": "页眉 + 页脚", "note": "线下场景延续同一标识。"},
    ],
    "checklist": [
        {"item": "3 秒内可说出首屏主题", "standard": "标题与两张主图构成完整判断", "pass": True},
        {"item": "10—15 秒内形成视觉吸引", "standard": "左右对立版式与色彩对比达到瞩目", "pass": True},
        {"item": "视觉中心唯一", "standard": "全屏只有一个最高对比区", "pass": True},
        {"item": "色彩语义一致", "standard": "发展=蓝、监管=红、通过=青、警示=金", "pass": True},
        {"item": "标识不干扰数据", "standard": "标识对比度低于主图，出现频次 ≤ 2 次/页", "pass": True},
        {"item": "色觉障碍可读", "standard": "关键差异同时用形状与文字编码", "pass": False},
        {"item": "数据可追溯", "standard": "每个图形标注来源、口径与更新时间", "pass": True},
    ],
    "deliverable": {
        "name": "藏药发展监管平台 · 可视化呈现规范",
        "format": "设计令牌 + 图形选型表 + 版式栅格 + 验收清单",
        "audience": "产品经理、视觉设计师、前端工程师、监管业务方",
    },
    "conclusion": (
        "印象留存不是加一个 logo，而是让同一个语义在每一页以同一套视觉语法重复出现；标识可以低调，但必须一致。"
        "「色觉障碍可读」一项未通过：下一版需把合格 / 不合格的关键差异由纯颜色改为「颜色 + 形状 + 文字」三重编码。"
    ),
}

_SAMPLE_MATERIAL = (
    "领域：藏药领域 · 互联网+藏药发展监管平台。\n"
    "新知识信息（来自 2019 年年度态势报告）：全区藏药生产企业 38 家（其中 GMP 认证 31 家），"
    "备案品种 296 个，覆盖丸剂、散剂、胶囊、饮片四类；2016—2019 年抽检批次分别为 352、371、386、407，"
    "合计 1516 批次，合格率 87%、77%、89%、92%，累计 86%；不合格处置率 78%，召回率 61%。\n"
    "空间：道地药材产区集中在 4 个市（地），抽检批次最多的市（地）为 402 批次、最少的 96 批次；"
    "监管机构 7 个，基层检测人员 46 人。\n"
    "关系：38 家企业中有 12 家同时持有 10 个以上品种；296 个品种中 41 个三年内未被抽检。\n"
    "角色与场景：公众看产业机会与产品真伪，企业看合规要求与办事入口，监管人员看抽检与处置进度。"
)

_CHART_MATERIAL = (
    "数据特征与统计口径：品种类别 9 类（丸剂 96、散剂 74、胶囊 58、饮片 41、其他 27），"
    "市（地）7 个，年度 4 年；单条主要记录字段为「企业、品种、批次、抽检结果、处置状态」。\n"
    "呈现重点：首屏先回答产业有多大、监管到不到位；第二屏支持下钻到企业与批次。\n"
    "约束：同一屏不超过 2 张主图；量纲不同的指标不得共用一根 Y 轴；类别超过 7 类不使用饼图。"
)

_SCENE_MATERIAL = (
    "介质与场地：服务界面首页 1920×1080，监管大屏 16K（水平 11200 像素 × 垂直 2100 像素），"
    "纵向 2 排、横向 8 列，共 16 块 67 英寸（1400×1050）拼接屏；观众从右侧进入大厅，"
    "观看距离约 6 米，有效视野约 8 列、较舒适视野约 4 列。\n"
    "角色行为：公众与企业在家中浏览首页，停留 10—15 秒即形成第一判断；"
    "监管人员在指挥大厅内需要由总到分快速定位异常市（地）。"
)

_MARK_MATERIAL = (
    "标识候选：「珍品与珍品」；备选「藏药珍品 · 数据珍品」。\n"
    "覆盖范围：服务界面首页、监管大屏、年度报告与导出 PDF。\n"
    "要求：标识不得遮挡数据；单页出现不超过 2 次；与主视觉保持同一套回纹语言；"
    "需给出可验收的检查清单，覆盖 10—15 秒吸引、视觉中心、色彩语义、标识干扰、色觉可读、数据追溯。"
)

_SAMPLES = {
    "structure": _SAMPLE_STRUCTURE,
    "charts": _SAMPLE_CHARTS,
    "layout": _SAMPLE_LAYOUT,
    "impression": _SAMPLE_IMPRESSION,
}


def _text(value: Any, limit: int = 400) -> str:
    text = str(value or "").strip()
    return text[:limit]


def _list_text(value: Any, limit: int = 160) -> str:
    if isinstance(value, (list, tuple)):
        parts = [_text(item, limit) for item in value]
        return "；".join(part for part in parts if part)[: limit * 2]
    return _text(value, limit)


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _number(value: Any, default: float = 0.0, low: float = 0.0, high: float = 100.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if number != number:  # NaN
        return default
    return max(low, min(high, number))


def _int(value: Any, default: int = 0, low: int = 0, high: int = 100) -> int:
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def _json(value: Any, limit: int = 6000) -> str:
    try:
        text = json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        text = str(value)
    return text[:limit]


def _payload_brief(stage: str, payload: dict[str, Any]) -> str:
    """把表单与上游结果压成提示词里的「输入素材」。"""

    lines = []
    labels = (
        ("domain", "领域"),
        ("task", "任务范式"),
        ("audience", "呈现对象"),
        ("medium", "呈现介质"),
        ("material", "新知识信息 / 素材"),
        ("focus", "呈现重点"),
        ("chart_material", "数据特征"),
        ("scene", "场景与场地"),
        ("layout_material", "版面约束"),
        ("mark_hint", "标识候选"),
        ("scope", "覆盖范围"),
        ("impression_material", "验收要求"),
    )
    for key, label in labels:
        value = _text(payload.get(key), 1600)
        if value:
            lines.append(f"{label}：{value}")

    order = STAGES.index(stage)
    for index in range(order):
        previous = payload.get(f"{STAGES[index]}_result")
        if isinstance(previous, dict) and previous:
            lines.append(f"上游环节 {STAGES[index]} 结果（JSON）：{_json(previous, 5200)}")

    return "\n".join(lines) or "（未提供额外素材，请按任务范式合理假设并在结果中说明）"


def build_messages(stage: str, payload: dict[str, Any]) -> list[dict[str, str]]:
    hint = PROMPT_HINTS[stage]
    brief = _payload_brief(stage, payload)
    user = f"【任务】{STAGE_TITLES[stage]}\n【输入素材】\n{brief}\n\n【输出要求】\n{hint}"
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


# ---------------------------------------------------------------------------
# 结果归一化：容忍模型少字段、类型漂移与颜色格式错误
# ---------------------------------------------------------------------------
_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_DEFAULT_PALETTE = [
    {"name": "主色", "hex": "#22d3ee", "usage": "主视觉与强调", "ratio": "40%"},
    {"name": "辅色", "hex": "#a78bfa", "usage": "次级信息", "ratio": "24%"},
    {"name": "底色", "hex": "#0b1a2f", "usage": "背景与留白", "ratio": "26%"},
    {"name": "警示色", "hex": "#fbbf24", "usage": "风险与提示", "ratio": "10%"},
]


def _normalize_structure(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    elements = []
    for item in _as_list(data.get("elements")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 120)
        if not name:
            continue
        elements.append(
            {
                "name": name,
                "kind": _text(item.get("kind"), 20) or "客体",
                "weight": _int(item.get("weight"), 60, 0, 100),
                "note": _text(item.get("note"), 200),
            }
        )

    relations = []
    for item in _as_list(data.get("relations")):
        if not isinstance(item, dict):
            continue
        source = _text(item.get("source"), 80)
        target = _text(item.get("target"), 80)
        if not source or not target:
            continue
        relations.append(
            {
                "source": source,
                "target": target,
                "relation": _text(item.get("relation"), 40) or "关联",
                "strength": _int(item.get("strength"), 60, 0, 100),
            }
        )

    info_types = []
    for item in _as_list(data.get("info_types")):
        if not isinstance(item, dict):
            continue
        info_type = _text(item.get("type"), 10)
        if info_type not in INFO_TYPES:
            continue
        info_types.append(
            {
                "type": info_type,
                "score": _int(item.get("score"), 50, 0, 100),
                "reason": _text(item.get("reason"), 200),
            }
        )
    if len(info_types) < 2:
        info_types = copy.deepcopy(_SAMPLE_STRUCTURE["info_types"])

    variables_raw = data.get("variables")
    variables = variables_raw if isinstance(variables_raw, dict) else {}
    dimensions = [_text(item, 60) for item in _as_list(variables.get("dimensions")) if _text(item, 60)]

    if not elements:
        raise llm.LLMError("模型没有返回有效的知识要素，请重试。")

    return {
        "scenario": _text(data.get("scenario"), 160) or _text(payload.get("domain"), 80),
        "task": _text(data.get("task"), 400) or _text(payload.get("task"), 400),
        "topic": _text(data.get("topic"), 120) or _SAMPLE_STRUCTURE["topic"],
        "summary": _text(data.get("summary"), 600),
        "elements": elements[:10],
        "relations": relations[:8],
        "info_types": info_types[:4],
        "variables": {
            "count": _int(variables.get("count"), 3, 1, 6),
            "dimensions": dimensions[:5],
            "series": _text(variables.get("series"), 200),
        },
        "audience": _text(data.get("audience"), 200) or _text(payload.get("audience"), 120),
        "medium": _text(data.get("medium"), 120) or _text(payload.get("medium"), 80),
        "decision": _text(data.get("decision"), 400),
    }


def _normalize_charts(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    charts = []
    for item in _as_list(data.get("charts")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 40)
        if not name:
            continue
        family = _text(item.get("family"), 10)
        if family not in INFO_TYPES:
            family = "构成"
        fields = [_text(field, 40) for field in _as_list(item.get("fields")) if _text(field, 40)]
        charts.append(
            {
                "name": name,
                "family": family,
                "variables": _int(item.get("variables"), 2, 1, 6),
                "why": _text(item.get("why"), 400),
                "fields": fields[:5],
                "priority": _int(item.get("priority"), len(charts) + 1, 1, 20),
            }
        )
    charts.sort(key=lambda row: row["priority"])
    for index, chart in enumerate(charts):
        chart["priority"] = index + 1

    matrix = []
    for item in _as_list(data.get("matrix")):
        if not isinstance(item, dict):
            continue
        info_type = _text(item.get("info_type"), 10)
        if info_type not in INFO_TYPES:
            continue
        matrix.append(
            {
                "info_type": info_type,
                "variable_count": _text(item.get("variable_count"), 10),
                "candidate": _text(item.get("candidate"), 120),
            }
        )
    if len(matrix) < 4:
        matrix = copy.deepcopy(_SAMPLE_CHARTS["matrix"])

    avoid = []
    for item in _as_list(data.get("avoid")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 60)
        if not name:
            continue
        avoid.append({"name": name, "reason": _text(item.get("reason"), 300)})

    if not charts:
        raise llm.LLMError("模型没有返回有效的图表选型，请重试。")

    names = [chart["name"] for chart in charts]
    primary = _text(data.get("primary"), 120)
    if primary and not any(name in primary for name in names):
        primary = " + ".join(names[:2])
    if not primary:
        primary = " + ".join(names[:2])

    return {
        "focus": _text(data.get("focus"), 300) or _text(payload.get("focus"), 200),
        "charts": charts[:6],
        "primary": primary,
        "matrix": matrix[:4],
        "avoid": avoid[:4],
        "conclusion": _text(data.get("conclusion"), 600),
    }


def _normalize_layout(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    capture_raw = data.get("capture")
    capture = capture_raw if isinstance(capture_raw, dict) else {}

    palette = []
    for item in _as_list(data.get("palette")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 30)
        hex_value = _text(item.get("hex"), 9)
        if not name or not _HEX_RE.match(hex_value):
            continue
        palette.append(
            {
                "name": name,
                "hex": hex_value.lower(),
                "usage": _text(item.get("usage"), 120),
                "ratio": _text(item.get("ratio"), 10),
            }
        )
    if len(palette) < 3:
        palette = copy.deepcopy(_DEFAULT_PALETTE)

    layout_raw = data.get("layout")
    layout = layout_raw if isinstance(layout_raw, dict) else {}
    zones = []
    for item in _as_list(layout.get("zones")):
        if not isinstance(item, dict):
            continue
        zone = _text(item.get("zone"), 40)
        if not zone:
            continue
        zones.append(
            {
                "zone": zone,
                "ratio": _text(item.get("ratio"), 10),
                "role": _text(item.get("role"), 80),
                "content": _text(item.get("content"), 300),
            }
        )
    if len(zones) < 3:
        zones = copy.deepcopy(_SAMPLE_LAYOUT["layout"]["zones"])

    flow = []
    for item in _as_list(data.get("flow")):
        if not isinstance(item, dict):
            continue
        element = _text(item.get("element"), 160)
        if not element:
            continue
        flow.append(
            {
                "order": _text(item.get("order"), 6) or str(len(flow) + 1),
                "path": _text(item.get("path"), 80),
                "element": element,
                "logic": _text(item.get("logic"), 80),
            }
        )

    interaction = []
    for item in _as_list(data.get("interaction")):
        if not isinstance(item, dict):
            continue
        trigger = _text(item.get("trigger"), 80)
        if not trigger:
            continue
        interaction.append(
            {
                "trigger": trigger,
                "response": _text(item.get("response"), 300),
                "purpose": _text(item.get("purpose"), 200),
            }
        )

    if not capture and not palette and not zones:
        raise llm.LLMError("模型没有返回有效的视觉编排结果，请重试。")

    return {
        "capture": {
            "headline": _text(capture.get("headline"), 160),
            "hero": _text(capture.get("hero"), 400),
            "contrast": _text(capture.get("contrast"), 300),
            "repetition": _text(capture.get("repetition"), 300),
            "material": _text(capture.get("material"), 300),
            "seconds": _text(capture.get("seconds"), 30) or "10—15 秒",
            "scene": _text(capture.get("scene"), 400),
        },
        "palette": palette[:6],
        "layout": {
            "structure": _text(layout.get("structure"), 300),
            "focal": _text(layout.get("focal"), 300),
            "zones": zones[:6],
            "rows": _text(layout.get("rows"), 20) or "2 排",
            "cols": _text(layout.get("cols"), 20) or "8 列",
        },
        "flow": flow[:5],
        "interaction": interaction[:5],
        "conclusion": _text(data.get("conclusion"), 600),
    }


def _normalize_impression(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    mark_raw = data.get("mark")
    mark = mark_raw if isinstance(mark_raw, dict) else {}

    footprint = []
    for item in _as_list(data.get("footprint")):
        if not isinstance(item, dict):
            continue
        page = _text(item.get("page"), 80)
        if not page:
            continue
        footprint.append(
            {
                "page": page,
                "placement": _text(item.get("placement"), 80),
                "note": _text(item.get("note"), 200),
            }
        )

    checklist = []
    for item in _as_list(data.get("checklist")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("item"), 80)
        if not name:
            continue
        checklist.append(
            {
                "item": name,
                "standard": _text(item.get("standard"), 200),
                "pass": bool(item.get("pass")),
            }
        )

    deliverable_raw = data.get("deliverable")
    deliverable = deliverable_raw if isinstance(deliverable_raw, dict) else {}

    if not checklist and not footprint and not mark:
        raise llm.LLMError("模型没有返回有效的印象留存结果，请重试。")

    return {
        "mark": {
            "name": _text(mark.get("name"), 60) or _SAMPLE_IMPRESSION["mark"]["name"],
            "content": _text(mark.get("content"), 300),
            "position": _text(mark.get("position"), 120),
            "frequency": _text(mark.get("frequency"), 80),
            "style": _text(mark.get("style"), 200),
        },
        "footprint": footprint[:5],
        "checklist": checklist[:8],
        "deliverable": {
            "name": _text(deliverable.get("name"), 120),
            "format": _text(deliverable.get("format"), 200),
            "audience": _text(deliverable.get("audience"), 160),
        },
        "conclusion": _text(data.get("conclusion"), 800),
    }


_NORMALIZERS = {
    "structure": _normalize_structure,
    "charts": _normalize_charts,
    "layout": _normalize_layout,
    "impression": _normalize_impression,
}


def sample(stage: str) -> dict[str, Any]:
    return copy.deepcopy(_SAMPLES[stage])


def sample_materials() -> dict[str, str]:
    return {
        "material": _SAMPLE_MATERIAL,
        "chart_material": _CHART_MATERIAL,
        "scene": _SCENE_MATERIAL,
        "impression_material": _MARK_MATERIAL,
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
