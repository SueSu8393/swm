"""数量化计算（METHOD 05）流水线：提示词、结果校验与内置样例。

四个环节对应页面的工作台：
1. indicators 梳理指标 → 指标群（基础属性 / 领域属性）、五值、指标关系
2. model      构建模型 → 模型类型、假设、变量、方程、数据需求与验证方式
3. algorithm  设计算法 → 数据结构、步骤、伪代码、复杂度、实现与评估
4. solve      求解校验 → 示例算例、敏感性、情景对比与校验结论

其中「梳理指标 → 构建模型 → 设计算法」是文档定义的三个生产环节，
「求解校验」是第三环节的落地步骤，用来展示模型如何被数据求解并接受检验。

没有配置大模型时自动回退到内置样例，保证演示页面始终可用。
内置样例取自文档中的农民工社保参保率案例，与页面上的互动算例保持一致。
"""

from __future__ import annotations

import copy
import time
from typing import Any

from . import llm

STAGES = ("indicators", "model", "algorithm", "solve")

STAGE_TITLES = {
    "indicators": "梳理指标",
    "model": "构建模型",
    "algorithm": "设计算法",
    "solve": "求解与校验",
}

SYSTEM_PROMPT = (
    "你是「领域知识工程学」中的数量化计算工程师，角色是工程团队中的数学建模工程师。\n"
    "数量化计算的定义：在任务范式下，以特定领域、特定任务的业务模型为基础，通过梳理指标、搭建模型和设计算法等环节，"
    "组建任务所需的数学模型和数学算法的生产方法。\n"
    "数量化计算必须基于任务范式下的数量和关系计算：既包括常见的数量运算（算术、代数、统计），"
    "也包括数理逻辑与集合论构成的纯关系运算（与、或、蕴含、集合、映射），"
    "以及对元素形态、形态变化的因果关系或相关关系、指标间相互作用的动态计算。\n"
    "三个生产环节：① 梳理指标——依据主动系统与对象系统五要素的属性归纳指标群，每个指标可带现状值、理想值、问题值、目标值、对标值；"
    "② 构建模型——在理论知识、业务模型等先验知识或数据探索的基础上建立变量、假设与方程，形成数学模型；"
    "③ 设计算法——为求解模型参数或发现模型结构，确定数据结构与算法、选用语言、调试运行并验证。\n"
    "数学模型的分类：通用模型（与具体领域无关，如优化、仿真、反馈与延迟）、专业模型（领域知识与通用建模理念结合）、"
    "应用模型（针对特定任务解决具体问题）。建模路径：利用数据探索结构，或利用先验知识创建结构。\n"
    "数学算法的五大特征：有穷性、确定性、有零个或多个输入、有一个或多个输出、有效性。\n"
    "输出要求：只输出一个严格合法的 JSON 对象，不要 Markdown 代码块、不要解释文字、不要注释。"
    "所有字符串使用中文；数组与对象不得缺省。公式用纯文本线性写法（如 k=((n-n0)*xi*i+C)/N*100%），"
    "不要使用 LaTeX 命令。所有结论必须落到给定领域与任务上，避免空泛表述。"
)

PROMPT_HINTS = {
    "indicators": (
        "请完成数量化计算的第一环节：梳理指标。依据主动系统、对象系统与五要素，归纳出可计算、可采集的指标群。\n"
        "输出 JSON 结构：\n"
        '{"domain":"领域","task":"任务范式","object_system":"对象系统",'
        '"groups":[{"name":"指标群名称","kind":"基础属性或领域属性","element":"主体或行为或客体或时间或空间",'
        '"description":"该指标群的口径说明",'
        '"indicators":[{"name":"指标名称","symbol":"符号","unit":"单位",'
        '"values":{"current":"现状值","ideal":"理想值","problem":"问题值","target":"目标值","benchmark":"对标值"},'
        '"source":"数据来源或采集方式"}]}],'
        '"relations":[{"from":"指标A","to":"指标B","type":"相关或因果或逻辑与或逻辑蕴含或集合或函数",'
        '"note":"关系说明"}],'
        '"gaps":["指标缺口或口径风险"],"conclusion":"指标群结论"}\n'
        "要求：groups 输出 2-4 组，每组 indicators 输出 2-6 个；relations 输出 3-6 条；"
        "至少一组为基础属性、至少一组为领域属性；指标必须能落到五要素之一，并说明数据来源。"
    ),
    "model": (
        "请完成第二环节：构建模型。在指标群的基础上确定变量、假设与方程，形成可求解的数学模型。\n"
        "输出 JSON 结构：\n"
        '{"model_name":"模型名称","model_type":"通用模型或专业模型或应用模型",'
        '"path":"先验知识或数据探索或混合","problem":"要回答的问题",'
        '"assumptions":["建模假设"],'
        '"variables":[{"name":"变量名称","symbol":"符号","role":"输入或输出或中间或参数",'
        '"unit":"单位","definition":"定义","source":"取值来源"}],'
        '"equations":[{"name":"方程名称","expression":"线性公式","meaning":"方程含义"}],'
        '"data_needs":[{"item":"数据项","source":"来源","frequency":"频率"}],'
        '"validation":[{"method":"验证方法","criterion":"通过标准"}],'
        '"conclusion":"建模结论"}\n'
        "要求：variables 输出 5-12 个并覆盖输入、输出、中间量；equations 输出 2-5 条且变量符号与 variables 一致；"
        "assumptions 输出 2-5 条；validation 输出 2-4 条。模型必须能由上一环节的指标群直接提供输入输出变量。"
    ),
    "algorithm": (
        "请完成第三环节：设计算法。为求解模型或发现模型结构，给出可实现的算法设计。\n"
        "输出 JSON 结构：\n"
        '{"algorithm_name":"算法名称","category":"参数估计或结构发现或优化求解或仿真模拟或综合评价",'
        '"goal":"求解目标",'
        '"features":[{"name":"有穷性","note":"如何满足"},{"name":"确定性","note":"如何满足"},'
        '{"name":"输入","note":"输入是什么"},{"name":"输出","note":"输出是什么"},{"name":"有效性","note":"如何保证"}],'
        '"data_structure":"数据结构与存储方式","scale":"数据规模",'
        '"steps":[{"step":"01","action":"步骤动作","output":"步骤产出","stop":"终止条件"}],'
        '"pseudocode":"伪代码，用换行分隔","complexity_time":"时间复杂度","complexity_space":"空间复杂度",'
        '"convergence":"收敛或终止条件",'
        '"implementation":[{"language":"语言","library":"库或工具","note":"实现建议"}],'
        '"evaluation":[{"metric":"评估指标","target":"目标值","method":"测量方法"}],'
        '"validation":[{"check":"校验项","criterion":"通过标准"}],'
        '"conclusion":"算法结论"}\n'
        "要求：features 必须覆盖有穷性、确定性、输入、输出、有效性五项；steps 输出 4-7 步；"
        "pseudocode 不超过 20 行；implementation 输出 2-4 条；evaluation 与 validation 各输出 2-4 条。"
    ),
    "solve": (
        "请完成求解与校验：用一个可复算的示例算例驱动模型，给出中间计算、结果、敏感性与结论。\n"
        "输出 JSON 结构：\n"
        '{"scenario":"算例情景","inputs":[{"name":"参数名称","symbol":"符号","value":"取值","unit":"单位"}],'
        '"calculations":[{"step":"步骤","formula":"代入公式","result":"计算结果"}],'
        '"outputs":[{"name":"输出指标","value":"结果","unit":"单位","interpretation":"业务解释"}],'
        '"sensitivity":[{"factor":"因子","change":"变动幅度","effect":"对结果的影响","elasticity":"弹性"}],'
        '"scenarios":[{"name":"情景名称","key_value":"关键结果","conclusion":"情景结论"}],'
        '"checks":[{"check":"校验项","result":"校验结果","pass":"pass或fail"}],'
        '"conclusion":"求解结论","recommendations":["行动建议"]}\n'
        "要求：inputs 输出 5-9 个；calculations 输出 3-6 步且逐步可复算；outputs 输出 2-4 个；"
        "sensitivity 输出 3-5 条；scenarios 输出 2-4 个；checks 输出 2-4 条。"
        "数值必须与 inputs 自洽，宁可标注「示例」也不要编造真实统计。"
    ),
}


# ---------------------------------------------------------------------------
# 内置样例（文档案例：农民工社保参保率）
# ---------------------------------------------------------------------------
_SAMPLE_INDICATORS = {
    "domain": "社会保障",
    "task": "提高农民工社保参保率",
    "object_system": "适龄农民（≥16 岁）",
    "groups": [
        {
            "name": "基础属性 · 适龄农民",
            "kind": "基础属性",
            "element": "主体",
            "description": "来自身份证与人口登记，用于确定分析对象边界。",
            "indicators": [
                {
                    "name": "年龄",
                    "symbol": "age",
                    "unit": "岁",
                    "values": {
                        "current": "16–59 岁 / 60 岁以上分段",
                        "ideal": "按政策口径完整分段",
                        "problem": "分段边界不清",
                        "target": "16–59 岁、60 岁以上两段齐全",
                        "benchmark": "人口普查年龄分组",
                    },
                    "source": "公安人口库 / 统计年鉴",
                },
                {
                    "name": "劳动能力",
                    "symbol": "labor",
                    "unit": "类别",
                    "values": {
                        "current": "有劳动能力 / 丧失劳动能力",
                        "ideal": "医学与政策双口径认定",
                        "problem": "认定标准不统一",
                        "target": "统一到劳动能力鉴定口径",
                        "benchmark": "人社部门劳动能力鉴定",
                    },
                    "source": "劳动能力鉴定 / 残联数据",
                },
                {
                    "name": "职业",
                    "symbol": "job",
                    "unit": "类别",
                    "values": {
                        "current": "工人、农民、商人、学生、军人",
                        "ideal": "与参保政策身份一一对应",
                        "problem": "灵活就业身份缺失",
                        "target": "补充灵活就业类别",
                        "benchmark": "就业统计分类",
                    },
                    "source": "农民工监测调查",
                },
            ],
        },
        {
            "name": "领域属性 · 参保状态",
            "kind": "领域属性",
            "element": "主体",
            "description": "人社与医保部门职责口径下的参保数量指标，是模型的结果变量来源。",
            "indicators": [
                {
                    "name": "参保率",
                    "symbol": "k",
                    "unit": "%",
                    "values": {
                        "current": "不足 20%（2019 年披露）",
                        "ideal": "应保尽保",
                        "problem": "< 20%",
                        "target": "≥ 30%（示例目标）",
                        "benchmark": "城镇职工参保水平",
                    },
                    "source": "人社统计 / 医保结算",
                },
                {
                    "name": "适龄农民总数",
                    "symbol": "N",
                    "unit": "万人",
                    "values": {
                        "current": "全国农民工约 2.8 亿人（2019）",
                        "ideal": "与人口库对齐",
                        "problem": "流动人口重复统计",
                        "target": "一地一口径",
                        "benchmark": "农民工监测调查报告",
                    },
                    "source": "国家统计局农民工监测调查",
                },
                {
                    "name": "自费参保人数",
                    "symbol": "n",
                    "unit": "万人",
                    "values": {
                        "current": "待按省汇总",
                        "ideal": "按参保地归集",
                        "problem": "跨省重复参保",
                        "target": "全国去重",
                        "benchmark": "社保关系转移数据",
                    },
                    "source": "社保参保登记库",
                },
                {
                    "name": "无参保能力人数",
                    "symbol": "n0",
                    "unit": "万人",
                    "values": {
                        "current": "口径缺失",
                        "ideal": "民政、残联联合认定",
                        "problem": "无数据",
                        "target": "建立年度台账",
                        "benchmark": "低保与残疾人台账",
                    },
                    "source": "民政 / 残联 / 乡村振兴",
                },
                {
                    "name": "政府代缴人数",
                    "symbol": "C",
                    "unit": "万人",
                    "values": {
                        "current": "按地方政策归集",
                        "ideal": "应代尽代",
                        "problem": "代缴范围不清",
                        "target": "困难群体全覆盖",
                        "benchmark": "城乡居民养老保险代缴政策",
                    },
                    "source": "财政代缴台账",
                },
            ],
        },
        {
            "name": "意愿与信息 · 对象系统",
            "kind": "领域属性",
            "element": "行为",
            "description": "决定参保行为发生的两个可干预过程指标：是否划算、是否方便、是否知道。",
            "indicators": [
                {
                    "name": "参保意愿",
                    "symbol": "ξ",
                    "unit": "无量纲",
                    "values": {
                        "current": "待问卷基线",
                        "ideal": "1",
                        "problem": "接近 0",
                        "target": "≥ 0.6",
                        "benchmark": "同地区城乡居民参保意愿",
                    },
                    "source": "入户问卷抽样",
                },
                {
                    "name": "信息传导率",
                    "symbol": "i",
                    "unit": "%",
                    "values": {
                        "current": "待省级抽样",
                        "ideal": "100%",
                        "problem": "< 50%",
                        "target": "≥ 80%",
                        "benchmark": "政策知晓率调查",
                    },
                    "source": "政策宣传触达记录",
                },
                {
                    "name": "替代率",
                    "symbol": "η",
                    "unit": "%",
                    "values": {
                        "current": "按缴费档次测算",
                        "ideal": "不低于城镇职工替代率下限",
                        "problem": "< 临界值 eta*",
                        "target": "≥ 35%",
                        "benchmark": "城镇职工养老金替代率",
                    },
                    "source": "养老金待遇测算",
                },
                {
                    "name": "方便程度",
                    "symbol": "b",
                    "unit": "分",
                    "values": {
                        "current": "待用户体验测评",
                        "ideal": "100",
                        "problem": "< 40",
                        "target": "≥ 70",
                        "benchmark": "政务服务好差评",
                    },
                    "source": "线上缴费与经办体验测评",
                },
            ],
        },
    ],
    "relations": [
        {
            "from": "参保意愿 ξ",
            "to": "参保率 k",
            "type": "因果",
            "note": "意愿决定有参保能力人员是否实际参保，是最直接的可干预因子。",
        },
        {
            "from": "信息传导率 i",
            "to": "参保率 k",
            "type": "因果",
            "note": "不知道新农保政策就不会参保，信息传导率是意愿转化为行为的必要条件。",
        },
        {
            "from": "无参保能力人数 n0",
            "to": "参保率 k",
            "type": "因果",
            "note": "负向作用：n0 越大，可自主参保的基数越小。",
        },
        {
            "from": "政府代缴人数 C",
            "to": "参保率 k",
            "type": "因果",
            "note": "正向托底：困难群体由政府代缴，直接计入已参保人数。",
        },
        {
            "from": "替代率 η",
            "to": "参保意愿 ξ",
            "type": "函数",
            "note": "分段函数：η 低于临界值 η* 时意愿几乎为 0。",
        },
        {
            "from": "方便程度 b",
            "to": "参保意愿 ξ",
            "type": "函数",
            "note": "在划算的前提下，方便程度线性提升效用。",
        },
    ],
    "gaps": [
        "无参保能力人数 n0 缺少民政、残联与乡村振兴的联合口径。",
        "信息传导率 i 缺少省级抽样，现有数据只能反映宣传触达。",
        "参保意愿 ξ 缺少入户问卷基线，难以校准分段函数的临界值。",
    ],
    "conclusion": (
        "指标群覆盖基础属性、参保状态与意愿信息三类共 12 个指标。参保率 k 是结果指标，"
        "参保意愿 ξ、信息传导率 i、无参保能力人数 n0、政府代缴人数 C 是可直接干预的过程指标；"
        "其中 ξ 又由替代率 η 与方便程度 b 通过分段函数决定，因此可以作为政策杠杆进入模型。"
    ),
}

_SAMPLE_MODEL = {
    "model_name": "农民工参保率—参保意愿分段模型",
    "model_type": "专业模型",
    "path": "先验知识",
    "problem": "在给定人口结构与政策条件下，测算参保率，并判断提高参保率的主要杠杆。",
    "assumptions": [
        "适龄农民总数 N 在测算期内稳定，忽略人口自然增减与跨省流动。",
        "参保决策按「是否划算 → 是否方便」排序：先看替代率，再考虑方便程度。",
        "信息到达是参保的必要条件，未获知政策的人员不参保。",
        "政府代缴人员视为已参保，不进入意愿决定环节。",
    ],
    "variables": [
        {"name": "参保率", "symbol": "k", "role": "输出", "unit": "%", "definition": "已参保人数占适龄农民总数的比例", "source": "结果指标"},
        {"name": "适龄农民总数", "symbol": "N", "role": "输入", "unit": "万人", "definition": "16 岁以上农民总数", "source": "农民工监测调查"},
        {"name": "自费参保人数", "symbol": "n", "role": "输入", "unit": "万人", "definition": "有劳动能力、靠自己负担保费的适龄农民", "source": "社保参保登记库"},
        {"name": "无参保能力人数", "symbol": "n0", "role": "输入", "unit": "万人", "definition": "有劳动能力但无缴费能力的人员", "source": "民政 / 残联台账"},
        {"name": "参保意愿", "symbol": "ξ", "role": "中间", "unit": "无量纲", "definition": "有参保能力人员实际参保的概率，取值 0–1", "source": "由 η 与 b 计算"},
        {"name": "信息传导率", "symbol": "i", "role": "输入", "unit": "%", "definition": "新农保政策信息到达目标人群的比例", "source": "政策触达记录 / 问卷"},
        {"name": "政府代缴人数", "symbol": "C", "role": "输入", "unit": "万人", "definition": "由政府代缴保费、视为已参保的人员", "source": "财政代缴台账"},
        {"name": "替代率", "symbol": "η", "role": "输入", "unit": "%", "definition": "养老金待遇与在岗职工平均工资之比", "source": "待遇测算"},
        {"name": "方便程度", "symbol": "b", "role": "输入", "unit": "分", "definition": "参保缴费与经办服务的便利程度评分", "source": "体验测评"},
        {"name": "意愿临界值", "symbol": "η*", "role": "参数", "unit": "%", "definition": "参保意愿由 0 转为正的替代率临界值", "source": "专家设定 / 问卷标定"},
        {"name": "方便程度满分", "symbol": "b_max", "role": "参数", "unit": "分", "definition": "方便程度评分的上限，用于归一化", "source": "量表设定"},
    ],
    "equations": [
        {
            "name": "参保率方程 ①",
            "expression": "k=((n−n₀)·ξ·i+C)/N×100%",
            "meaning": "有参保能力人员中，意愿与信息共同决定实际参保，再加政府代缴人员，除以适龄总数。",
        },
        {
            "name": "参保意愿分段函数 ②",
            "expression": "ξ=0（η<η*）；ξ=(η+b/100)/(1+b_max/100)×100%（η≥η*）",
            "meaning": "替代率低于临界值时意愿为 0；达到临界值后，由替代率与方便程度共同决定意愿。",
        },
        {
            "name": "替代率定义 ③",
            "expression": "η=养老金待遇/在岗职工平均工资×100%",
            "meaning": "把不同缴费档次的待遇折算为统一口径的替代率。",
        },
        {
            "name": "因子弹性 ④",
            "expression": "E(x)=(Δk/k)/(Δx/x)",
            "meaning": "衡量单个因子变动 1% 时参保率变动的百分比，用于排序政策杠杆。",
        },
    ],
    "data_needs": [
        {"item": "分年龄段参保人数", "source": "人社 / 医保参保库", "frequency": "月度"},
        {"item": "农民工总量与结构", "source": "国家统计局农民工监测调查", "frequency": "年度"},
        {"item": "政策知晓率与参保意愿", "source": "入户问卷抽样", "frequency": "年度"},
        {"item": "缴费档次与待遇水平", "source": "城乡居民养老保险政策文件", "frequency": "政策调整时"},
    ],
    "validation": [
        {
            "method": "基准对齐",
            "criterion": "基线情景测算结果与 2019 年「不足 20%」的披露口径一致。",
        },
        {
            "method": "边界测试",
            "criterion": "当 n0=n 时，k=C/N；当 i=0 时，k=C/N；结果不越界。",
        },
        {
            "method": "外部复核",
            "criterion": "用某省真实参保数据回测，误差控制在 1 个百分点以内。",
        },
    ],
    "conclusion": (
        "模型以参保率为输出、以意愿和信息传导为中间变量，把「是否划算、是否方便、是否知道」三个业务判断，"
        "压缩为两个可干预的过程指标。模型属于专业模型，结构来自社会保障理论与政策先验知识，"
        "参数需要由真实参保数据标定后再用于政策测算。"
    ),
}

_SAMPLE_ALGORITHM = {
    "algorithm_name": "参保率情景模拟与单因素敏感性算法",
    "category": "仿真模拟",
    "goal": "求解不同政策情景下的参保率，并对 ξ、i、C、n0、η 五个因子做敏感性排序。",
    "features": [
        {"name": "有穷性", "note": "参数网格有限（5 个因子 × 3 档情景），必在有限步内结束。"},
        {"name": "确定性", "note": "给定同一组参数，分段函数与参保率方程输出唯一结果。"},
        {"name": "输入", "note": "N、n、n0、i、C、η、b、η*、b_max 九个参数。"},
        {"name": "输出", "note": "基线参保率 k、五个因子的弹性、三类情景对比。"},
        {"name": "有效性", "note": "每一步都是四则运算与条件判断，可手工复算、可用 Excel 对拍。"},
    ],
    "data_structure": "参数表（二维表）+ 情景列表；字段为参数名、符号、基线值、变动幅度、结果。",
    "scale": "9 个参数 × 3 档情景 × 5 个敏感性因子，共约 24 次计算，单机毫秒级。",
    "steps": [
        {"step": "01", "action": "读取基线参数，校验 n0≤n≤N、0≤ξ≤1、0≤i≤1。", "output": "合法参数集", "stop": "校验失败则终止并返回字段错误"},
        {"step": "02", "action": "按 ② 式判断 η 是否达到 η*，计算参保意愿 ξ。", "output": "ξ 取值", "stop": "η 与 b 均有值时继续"},
        {"step": "03", "action": "按 ① 式计算可动员人数与参保率 k。", "output": "基线 k", "stop": "k 落在 0–100%"},
        {"step": "04", "action": "对五个因子逐一做 ±10% 单因素扰动，重算 k。", "output": "因子影响表", "stop": "五个因子全部完成"},
        {"step": "05", "action": "用 ④ 式计算弹性并按绝对值排序。", "output": "杠杆排序", "stop": "排序完成"},
        {"step": "06", "action": "组合信息触达、意愿提升、代缴扩面三类情景，输出对比。", "output": "情景对比表", "stop": "三类情景均完成"},
        {"step": "07", "action": "执行边界测试与百分比校验，输出结论。", "output": "校验结论", "stop": "全部校验项有明确 pass / fail"},
    ],
    "pseudocode": (
        "def participation(N, n, n0, xi, i, C):\n"
        "    assert 0 <= n0 <= n <= N\n"
        "    mobilized = (n - n0) * xi * i\n"
        "    return (mobilized + C) / N * 100\n"
        "\n"
        "def willingness(eta, b, eta_star=0.35, easy_max=100):\n"
        "    if eta < eta_star:\n"
        "        return 0.0\n"
        "    return (eta + b / 100) / (1 + easy_max / 100)\n"
        "\n"
        "base = participation(N, n, n0, willingness(eta, b), i, C)\n"
        "for factor in [xi, i, C, n0, eta]:\n"
        "    delta = participation_with(factor, +10%) - base\n"
        "    elasticity = (delta / base) / 0.10"
    ),
    "complexity_time": "O(m·p)，m 为敏感性因子数（5），p 为每因子扰动档数（2），可视为常数。",
    "complexity_space": "O(m·p)，只保存结果表，不随人口规模增长。",
    "convergence": "无迭代过程，按参数网格一次性计算；若扩展为多目标优化，则以相邻两轮目标值差小于 1e-6 为收敛。",
    "implementation": [
        {"language": "Python", "library": "pandas + numpy", "note": "参数表与情景表用 DataFrame 组织，便于批量扫描与导出 CSV。"},
        {"language": "Excel", "library": "公式 / 数据表", "note": "把 ① ② 两式写成单元格公式，便于业务人员复核与对拍。"},
        {"language": "R", "library": "stats / sgd", "note": "需要统计检验或参数估计时，用 R 做回归与置信区间。"},
    ],
    "evaluation": [
        {"metric": "可复算性", "target": "100% 中间结果可手工复算", "method": "抽样人工复算 3 组参数"},
        {"metric": "基线偏差", "target": "≤ 1 个百分点", "method": "与真实参保数据回测"},
        {"metric": "弹性排序稳定性", "target": "±10% 扰动下排序不变", "method": "重复扰动实验"},
    ],
    "validation": [
        {"check": "边界 n0=n", "criterion": "k=C/N"},
        {"check": "信息阻断 i=0", "criterion": "k=C/N"},
        {"check": "结果范围", "criterion": "0 ≤ k ≤ 100%"},
    ],
    "conclusion": (
        "算法把模型求解压缩为一次参数扫描：先算意愿，再算参保率，最后用单因素扰动得到弹性排序。"
        "它不追求复杂优化，而是优先保证可复算、可对拍、可解释，适合政策情景推演。"
    ),
}

_SAMPLE_SOLVE = {
    "scenario": "基线情景 · 以 100 万适龄农民为测算基数（示例口径）",
    "inputs": [
        {"name": "适龄农民总数", "symbol": "N", "value": "100", "unit": "万人"},
        {"name": "自费参保人数", "symbol": "n", "value": "70", "unit": "万人"},
        {"name": "无参保能力人数", "symbol": "n0", "value": "20", "unit": "万人"},
        {"name": "替代率", "symbol": "η", "value": "42", "unit": "%"},
        {"name": "方便程度", "symbol": "b", "value": "60", "unit": "分"},
        {"name": "信息传导率", "symbol": "i", "value": "45", "unit": "%"},
        {"name": "政府代缴人数", "symbol": "C", "value": "5", "unit": "万人"},
        {"name": "意愿临界值", "symbol": "η*", "value": "35", "unit": "%"},
    ],
    "calculations": [
        {
            "step": "01 参保意愿",
            "formula": "ξ=(0.42+60/100)/(1+100/100)=0.51",
            "result": "ξ=51%",
        },
        {
            "step": "02 可动员人数",
            "formula": "(n−n₀)·ξ·i=(70−20)×0.51×0.45",
            "result": "11.475 万人",
        },
        {
            "step": "03 已参保人数",
            "formula": "11.475+C=11.475+5",
            "result": "16.475 万人",
        },
        {
            "step": "04 参保率",
            "formula": "k=16.475/100×100%",
            "result": "16.5%",
        },
    ],
    "outputs": [
        {"name": "基线参保率", "value": "16.5", "unit": "%", "interpretation": "与 2019 年「不足 20%」的披露方向一致，可作为政策测算起点。"},
        {"name": "可动员参保人数", "value": "11.475", "unit": "万人", "interpretation": "意愿与信息共同作用下，可由自主缴费转化的人数。"},
        {"name": "意愿缺口", "value": "49", "unit": "%", "interpretation": "在能达到条件的人员中，仍有近一半未转化为参保行为。"},
    ],
    "sensitivity": [
        {"factor": "信息传导率 i", "change": "+10%", "effect": "16.5% → 17.6%（+1.15 个百分点）", "elasticity": "0.70"},
        {"factor": "参保意愿 ξ", "change": "+10%", "effect": "16.5% → 17.6%（+1.15 个百分点）", "elasticity": "0.70"},
        {"factor": "政府代缴人数 C", "change": "+10%", "effect": "16.5% → 17.0%（+0.50 个百分点）", "elasticity": "0.30"},
        {"factor": "替代率 η", "change": "+10%", "effect": "16.5% → 17.0%（+0.47 个百分点）", "elasticity": "0.29"},
        {"factor": "无参保能力人数 n0", "change": "−10%", "effect": "16.5% → 16.9%（+0.46 个百分点）", "elasticity": "0.28"},
    ],
    "scenarios": [
        {"name": "基线", "key_value": "16.5%", "conclusion": "现状水平。"},
        {"name": "信息触达（i 45%→60%）", "key_value": "20.3%", "conclusion": "仅提升政策知晓率，即可越过 20%。"},
        {"name": "意愿提升（η 42%→50%）", "key_value": "17.4%", "conclusion": "替代率提高对意愿的传导较弱，需要与信息触达组合。"},
        {"name": "代缴扩面 + 信息触达（C 8 万、i 60%）", "key_value": "19.5%", "conclusion": "托底政策有效，但单靠代缴难以持续提升。"},
        {"name": "组合情景（ξ 55%、i 60%、C 8 万）", "key_value": "24.5%", "conclusion": "三类杠杆叠加，参保率提升约 8 个百分点。"},
    ],
    "checks": [
        {"check": "边界 n0=n", "result": "k=C/N=5%", "pass": "pass"},
        {"check": "结果范围", "result": "0 ≤ 16.5% ≤ 100%", "pass": "pass"},
        {"check": "与披露口径一致", "result": "16.5% < 20%", "pass": "pass"},
        {"check": "百分比单位", "result": "输出与输入单位一致", "pass": "pass"},
    ],
    "conclusion": (
        "在示例口径下，基线参保率为 16.5%，与披露的「不足 20%」方向一致。敏感性排序显示，"
        "信息传导率与参保意愿的弹性最高（0.70），政府代缴的弹性为 0.30。因此，"
        "提高替代率收益感知、扩大政策信息触达应作为主对策，代缴扩面用于困难群体托底。"
    ),
    "recommendations": [
        "先把信息传导率作为年度考核指标，建立政策触达与知晓率抽样。",
        "用缴费档次与待遇测算替代率，向目标人群直观展示「划不划算」。",
        "补齐 n0 的民政、残联联合口径，避免把无缴费能力人员计入意愿缺口。",
        "将本模型固化为季度情景推演工具，参数随政策调整滚动更新。",
    ],
}

_SAMPLES = {
    "indicators": _SAMPLE_INDICATORS,
    "model": _SAMPLE_MODEL,
    "algorithm": _SAMPLE_ALGORITHM,
    "solve": _SAMPLE_SOLVE,
}

_SAMPLE_MATERIAL = (
    "我国农民工现在有 2.8 亿人，由于工作不稳定、流动性大，社保参保率非常低。"
    "有数据显示，农民工五险一金的参保率不足 20%。参保率不足 20% 是问题的现象，"
    "导致该现象发生包括参保人的参保意愿低、支付能力弱等多个根源。若以提高参保意愿为主要对策，"
    "需要建立参保意愿与参保率之间的数学模型：一是以参保率为出发点，建立参保率方程式，"
    "归纳参保率与参保意愿之间的关系；二是在参保率基础上建立参保意愿方程式。"
    "参保率 k 指一个地区适龄农民（≥16 岁）中已参保人数与总人数的百分比。"
    "有参保能力且靠自己负担保费的人员为 n，其中无参保能力的人员为 n0；"
    "有参保能力人员的参保行为取决于参保意愿 ξ 与新农保信息传导率 i；"
    "政府代缴、学生与军人等视为已参保人员 C。"
)

_SAMPLE_BRIEF = {
    "material": _SAMPLE_MATERIAL,
    "domain": "社会保障",
    "task": "提高农民工社保参保率",
    "model_goal": "建立参保率与参保意愿之间的数学模型，识别提高参保率的主要政策杠杆。",
    "solve_focus": "在 100 万适龄农民的示例口径下，测算基线参保率，并对意愿、信息、代缴等因子做敏感性排序。",
    "data_condition": "9 个参数，单机可算；需要支持参数扫描与单因素敏感性分析，结果要能导出并与 Excel 对拍。",
    "parameters": "N=100 万人，n=70 万人，n0=20 万人，eta=42%，b=60 分，i=45%，C=5 万人，eta*=35%，b_max=100 分。",
}


# ---------------------------------------------------------------------------
# 提示词组装
# ---------------------------------------------------------------------------
def _text(value: Any, limit: int = 300) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return ""
    return str(value).strip()[:limit]


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return max(0, int(float(value)))
    except (TypeError, ValueError):
        return default


def _list_text(value: Any, limit: int = 80) -> str:
    if not isinstance(value, list):
        return ""
    return "、".join(_text(item, limit) for item in value if _text(item))


def _group_brief(groups: Any, limit: int = 5) -> str:
    lines = []
    for group in groups if isinstance(groups, list) else []:
        if not isinstance(group, dict):
            continue
        names = [
            _text(item.get("name"), 40)
            for item in _as_list(group.get("indicators"))
            if isinstance(item, dict) and _text(item.get("name"))
        ]
        lines.append(
            f"- {_text(group.get('name'), 60)}（{_text(group.get('kind'), 20)} / "
            f"{_text(group.get('element'), 10)}）：{'、'.join(names[:8])}"
        )
    return "\n".join(lines[:limit])


def _payload_brief(stage: str, payload: dict[str, Any]) -> str:
    domain = _text(payload.get("domain"), 60) or "未指定"
    task = _text(payload.get("task"), 160) or "未指定"
    parts = [f"领域：{domain}", f"任务范式：{task}"]

    if stage == "indicators":
        target = _text(payload.get("object_system"), 160) or "未指定"
        material = _text(payload.get("material"), 8000)
        preference = _text(payload.get("indicator_focus"), 60) or "混合：统计指标 + 逻辑指标"
        parts += [
            f"对象系统：{target}",
            f"指标素材：\n{material or '（未提供素材，请依据领域常识归纳）'}",
            f"指标偏好：{preference}",
            "请按五要素归纳指标群，并为每个指标给出五值与数据来源。",
        ]
    elif stage == "model":
        goal = _text(payload.get("model_goal"), 800) or "（未填写，请依据指标群自动确定）"
        path = _text(payload.get("model_path"), 20) or "自动"
        model_type = _text(payload.get("model_type"), 20) or "自动"
        assumptions = _text(payload.get("assumptions"), 1200)
        parts += [
            f"建模目标：{goal}",
            f"建模路径偏好：{path}",
            f"模型类型偏好：{model_type}",
            f"补充假设：{assumptions or '（无）'}",
        ]
        indicators = payload.get("indicators_result")
        if isinstance(indicators, dict):
            groups = indicators.get("groups")
            if _group_brief(groups):
                parts.append("指标群结果：\n" + _group_brief(groups))
            relations = indicators.get("relations")
            if isinstance(relations, list):
                lines = [
                    f"- {_text(item.get('from'), 60)} → {_text(item.get('to'), 60)}（{_text(item.get('type'), 20)}）"
                    for item in relations[:8]
                    if isinstance(item, dict)
                ]
                if lines:
                    parts.append("已识别关系：\n" + "\n".join(lines))
    elif stage == "algorithm":
        goal = _text(payload.get("solve_goal"), 60) or "自动"
        data = _text(payload.get("data_condition"), 1200)
        preference = _text(payload.get("algorithm_focus"), 60) or "自动"
        parts += [
            f"求解目标偏好：{goal}",
            f"数据条件：{data or '（未填写）'}",
            f"算法偏好：{preference}",
        ]
        model = payload.get("model_result")
        if isinstance(model, dict):
            parts.append(
                "模型结果：\n"
                f"- 模型：{_text(model.get('model_name'), 120)}（{_text(model.get('model_type'), 20)}）\n"
                f"- 变量：{_list_text([item.get('symbol') for item in _as_list(model.get('variables')) if isinstance(item, dict)], 20)}\n"
                f"- 方程：{_list_text([item.get('expression') for item in _as_list(model.get('equations')) if isinstance(item, dict)], 160)}"
            )
    elif stage == "solve":
        scenario = _text(payload.get("scenario"), 240) or "基线情景"
        params = _text(payload.get("parameters"), 2400)
        checks = _text(payload.get("check_focus"), 800)
        parts += [
            f"算例情景：{scenario}",
            f"参数与数据：\n{params or '（未填写，请使用模型变量给出示例取值）'}",
            f"校验重点：{checks or '边界、单位、与已知口径一致性'}",
        ]
        model = payload.get("model_result")
        if isinstance(model, dict):
            equations = [
                f"- {_text(item.get('name'), 60)}：{_text(item.get('expression'), 300)}"
                for item in _as_list(model.get("equations"))
                if isinstance(item, dict)
            ]
            if equations:
                parts.append("模型方程：\n" + "\n".join(equations[:6]))
        algorithm = payload.get("algorithm_result")
        if isinstance(algorithm, dict):
            steps = [
                f"- {_text(item.get('step'), 10)} {_text(item.get('action'), 160)}"
                for item in _as_list(algorithm.get("steps"))
                if isinstance(item, dict)
            ]
            if steps:
                parts.append("算法步骤：\n" + "\n".join(steps[:8]))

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
def _normalize_indicators(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    groups = []
    for group in _as_list(data.get("groups")):
        if not isinstance(group, dict):
            continue
        name = _text(group.get("name"), 80)
        if not name:
            continue
        kind = _text(group.get("kind"), 20)
        if kind not in {"基础属性", "领域属性"}:
            kind = "领域属性"
        element = _text(group.get("element"), 10)
        if element not in {"主体", "行为", "客体", "时间", "空间"}:
            element = "主体"

        indicators = []
        for item in _as_list(group.get("indicators")):
            if not isinstance(item, dict):
                continue
            indicator_name = _text(item.get("name"), 80)
            if not indicator_name:
                continue
            raw_values = item.get("values")
            values = raw_values if isinstance(raw_values, dict) else {}
            indicators.append(
                {
                    "name": indicator_name,
                    "symbol": _text(item.get("symbol"), 24),
                    "unit": _text(item.get("unit"), 20),
                    "values": {
                        "current": _text(values.get("current"), 80),
                        "ideal": _text(values.get("ideal"), 80),
                        "problem": _text(values.get("problem"), 80),
                        "target": _text(values.get("target"), 80),
                        "benchmark": _text(values.get("benchmark"), 80),
                    },
                    "source": _text(item.get("source"), 120),
                }
            )
        if not indicators:
            continue
        groups.append(
            {
                "name": name,
                "kind": kind,
                "element": element,
                "description": _text(group.get("description"), 240),
                "indicators": indicators[:8],
            }
        )
    if not groups:
        raise llm.LLMError("模型没有返回有效的指标群，请重试。")

    relations = []
    for item in _as_list(data.get("relations")):
        if not isinstance(item, dict):
            continue
        source = _text(item.get("from"), 80)
        target = _text(item.get("to"), 80)
        if not source or not target:
            continue
        relation_type = _text(item.get("type"), 20)
        if relation_type not in {"相关", "因果", "逻辑与", "逻辑蕴含", "集合", "函数"}:
            relation_type = "相关"
        relations.append(
            {
                "from": source,
                "to": target,
                "type": relation_type,
                "note": _text(item.get("note"), 240),
            }
        )

    return {
        "domain": _text(data.get("domain"), 60) or _text(payload.get("domain"), 60),
        "task": _text(data.get("task"), 160) or _text(payload.get("task"), 160),
        "object_system": _text(data.get("object_system"), 160)
        or _text(payload.get("object_system"), 160),
        "groups": groups[:6],
        "relations": relations[:10],
        "gaps": [_text(value, 200) for value in _as_list(data.get("gaps")) if _text(value)][:6],
        "conclusion": _text(data.get("conclusion"), 800),
    }


def _normalize_model(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    model_type = _text(data.get("model_type"), 20)
    if model_type not in {"通用模型", "专业模型", "应用模型"}:
        model_type = "专业模型"
    path = _text(data.get("path"), 20)
    if path not in {"先验知识", "数据探索", "混合"}:
        path = "先验知识"

    variables = []
    for item in _as_list(data.get("variables")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 80)
        if not name:
            continue
        role = _text(item.get("role"), 10)
        if role not in {"输入", "输出", "中间", "参数"}:
            role = "输入"
        variables.append(
            {
                "name": name,
                "symbol": _text(item.get("symbol"), 24),
                "role": role,
                "unit": _text(item.get("unit"), 20),
                "definition": _text(item.get("definition"), 200),
                "source": _text(item.get("source"), 120),
            }
        )

    equations = []
    for item in _as_list(data.get("equations")):
        if not isinstance(item, dict):
            continue
        expression = _text(item.get("expression"), 400)
        if not expression:
            continue
        equations.append(
            {
                "name": _text(item.get("name"), 80),
                "expression": expression,
                "meaning": _text(item.get("meaning"), 300),
            }
        )

    model_name = _text(data.get("model_name"), 120)
    if not model_name and not equations:
        raise llm.LLMError("模型没有返回有效的数学模型（名称与方程均缺失），请重试。")

    data_needs = []
    for item in _as_list(data.get("data_needs")):
        if not isinstance(item, dict):
            continue
        need = _text(item.get("item"), 120)
        if need:
            data_needs.append(
                {
                    "item": need,
                    "source": _text(item.get("source"), 120),
                    "frequency": _text(item.get("frequency"), 40),
                }
            )

    validation = []
    for item in _as_list(data.get("validation")):
        if not isinstance(item, dict):
            continue
        method = _text(item.get("method"), 120)
        if method:
            validation.append(
                {"method": method, "criterion": _text(item.get("criterion"), 240)}
            )

    return {
        "model_name": model_name or "数学模型",
        "model_type": model_type,
        "path": path,
        "problem": _text(data.get("problem"), 500),
        "assumptions": [
            _text(value, 240) for value in _as_list(data.get("assumptions")) if _text(value)
        ][:6],
        "variables": variables[:16],
        "equations": equations[:8],
        "data_needs": data_needs[:8],
        "validation": validation[:6],
        "conclusion": _text(data.get("conclusion"), 800),
    }


def _normalize_algorithm(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    category = _text(data.get("category"), 20)
    if category not in {"参数估计", "结构发现", "优化求解", "仿真模拟", "综合评价"}:
        category = "仿真模拟"

    features = []
    seen = set()
    for item in _as_list(data.get("features")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 20)
        if name not in {"有穷性", "确定性", "输入", "输出", "有效性"} or name in seen:
            continue
        seen.add(name)
        features.append({"name": name, "note": _text(item.get("note"), 240)})
    for required in ("有穷性", "确定性", "输入", "输出", "有效性"):
        if required not in seen:
            features.append({"name": required, "note": "模型未单独说明，按算法定义补齐。"})

    steps = []
    for item in _as_list(data.get("steps")):
        if not isinstance(item, dict):
            continue
        action = _text(item.get("action"), 240)
        if not action:
            continue
        steps.append(
            {
                "step": _text(item.get("step"), 10) or f"{len(steps) + 1:02d}",
                "action": action,
                "output": _text(item.get("output"), 120),
                "stop": _text(item.get("stop"), 160),
            }
        )

    implementation = []
    for item in _as_list(data.get("implementation")):
        if not isinstance(item, dict):
            continue
        language = _text(item.get("language"), 40)
        if language:
            implementation.append(
                {
                    "language": language,
                    "library": _text(item.get("library"), 80),
                    "note": _text(item.get("note"), 200),
                }
            )

    evaluation = []
    for item in _as_list(data.get("evaluation")):
        if not isinstance(item, dict):
            continue
        metric = _text(item.get("metric"), 80)
        if metric:
            evaluation.append(
                {
                    "metric": metric,
                    "target": _text(item.get("target"), 100),
                    "method": _text(item.get("method"), 200),
                }
            )

    validation = []
    for item in _as_list(data.get("validation")):
        if not isinstance(item, dict):
            continue
        check = _text(item.get("check"), 160)
        if check:
            validation.append({"check": check, "criterion": _text(item.get("criterion"), 200)})

    algorithm_name = _text(data.get("algorithm_name"), 120)
    if not algorithm_name and not steps:
        raise llm.LLMError("模型没有返回有效的算法设计（名称与步骤均缺失），请重试。")

    return {
        "algorithm_name": algorithm_name or "数学算法",
        "category": category,
        "goal": _text(data.get("goal"), 500),
        "features": features[:5],
        "data_structure": _text(data.get("data_structure"), 300),
        "scale": _text(data.get("scale"), 200),
        "steps": steps[:8],
        "pseudocode": _text(data.get("pseudocode"), 2400),
        "complexity_time": _text(data.get("complexity_time"), 120),
        "complexity_space": _text(data.get("complexity_space"), 120),
        "convergence": _text(data.get("convergence"), 300),
        "implementation": implementation[:6],
        "evaluation": evaluation[:6],
        "validation": validation[:6],
        "conclusion": _text(data.get("conclusion"), 800),
    }


def _normalize_solve(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    inputs = []
    for item in _as_list(data.get("inputs")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 80)
        if not name:
            continue
        inputs.append(
            {
                "name": name,
                "symbol": _text(item.get("symbol"), 24),
                "value": _text(item.get("value"), 80),
                "unit": _text(item.get("unit"), 20),
            }
        )

    calculations = []
    for item in _as_list(data.get("calculations")):
        if not isinstance(item, dict):
            continue
        formula = _text(item.get("formula"), 400)
        if not formula:
            continue
        calculations.append(
            {
                "step": _text(item.get("step"), 40) or f"{len(calculations) + 1:02d}",
                "formula": formula,
                "result": _text(item.get("result"), 160),
            }
        )

    outputs = []
    for item in _as_list(data.get("outputs")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 80)
        if not name:
            continue
        outputs.append(
            {
                "name": name,
                "value": _text(item.get("value"), 60),
                "unit": _text(item.get("unit"), 20),
                "interpretation": _text(item.get("interpretation"), 300),
            }
        )

    sensitivity = []
    for item in _as_list(data.get("sensitivity")):
        if not isinstance(item, dict):
            continue
        factor = _text(item.get("factor"), 80)
        if factor:
            sensitivity.append(
                {
                    "factor": factor,
                    "change": _text(item.get("change"), 40),
                    "effect": _text(item.get("effect"), 200),
                    "elasticity": _text(item.get("elasticity"), 20),
                }
            )

    scenarios = []
    for item in _as_list(data.get("scenarios")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 100)
        if name:
            scenarios.append(
                {
                    "name": name,
                    "key_value": _text(item.get("key_value"), 60),
                    "conclusion": _text(item.get("conclusion"), 240),
                }
            )

    checks = []
    for item in _as_list(data.get("checks")):
        if not isinstance(item, dict):
            continue
        check = _text(item.get("check"), 120)
        if check:
            passed = "pass" if str(item.get("pass")).lower() in {"pass", "true", "1"} else "fail"
            checks.append(
                {"check": check, "result": _text(item.get("result"), 160), "pass": passed}
            )

    if not calculations and not outputs:
        raise llm.LLMError("模型没有返回有效的求解过程（计算步骤与输出均缺失），请重试。")

    return {
        "scenario": _text(data.get("scenario"), 240)
        or _text(payload.get("scenario"), 240),
        "inputs": inputs[:12],
        "calculations": calculations[:8],
        "outputs": outputs[:6],
        "sensitivity": sensitivity[:8],
        "scenarios": scenarios[:6],
        "checks": checks[:6],
        "conclusion": _text(data.get("conclusion"), 1000),
        "recommendations": [
            _text(value, 240) for value in _as_list(data.get("recommendations")) if _text(value)
        ][:6],
    }


_NORMALIZERS = {
    "indicators": _normalize_indicators,
    "model": _normalize_model,
    "algorithm": _normalize_algorithm,
    "solve": _normalize_solve,
}


def sample(stage: str) -> dict[str, Any]:
    return copy.deepcopy(_SAMPLES[stage])


def sample_materials() -> dict[str, str]:
    return copy.deepcopy(_SAMPLE_BRIEF)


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

    text = llm.chat(build_messages(stage, payload), timeout=150.0)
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
