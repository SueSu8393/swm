"""逻辑化存储（METHOD 03）流水线：提示词、结果校验与内置样例。

四个环节对应页面的工作台，合并起来正好是文档中的两个实施环节：
1. info_classify  信息分类        —— 环节一 · 步骤一
2. data_map       数据分类与映射  —— 环节一 · 步骤二（产出信息数据交错映射关系表）
3. storage_select 存储技术选型    —— 环节二 · 步骤三
4. requirements   最低参数与可行性 —— 环节二 · 步骤四（产出数据存储技术要求）

没有配置大模型时自动回退到内置样例，保证演示页面始终可用；
内置样例以文档中的「鲜冬虫夏草温湿度监管」为原型。
"""

from __future__ import annotations

import copy
import time
from typing import Any

from . import llm

STAGES = ("info_classify", "data_map", "storage_select", "requirements")

STAGE_TITLES = {
    "info_classify": "信息分类",
    "data_map": "数据分类与映射",
    "storage_select": "存储技术选型",
    "requirements": "最低参数与可行性",
}

STAGE_GROUPS = {
    "info_classify": "环节一 · 设计数据信息映射关系",
    "data_map": "环节一 · 设计数据信息映射关系",
    "storage_select": "环节二 · 提出数据存储性能要求",
    "requirements": "环节二 · 提出数据存储性能要求",
}

SYSTEM_PROMPT = (
    "你是「领域知识工程学」中的逻辑化存储工程师，工程团队中的角色是数据架构师。\n"
    "逻辑化存储的定义：在任务范式下，以形式化搜集的预置信息资源库和主题化标引的本体库为基础，"
    "通过对两个库内的信息以及承载信息的数据类型进行标准化分类，建立信息数据交错映射关系，"
    "对未来任务运行过程中所需要保存的数据提出性能指标要求的工程方法。\n"
    "两个成果：信息数据交错映射关系表、数据存储技术要求。\n"
    "七类常见数据存储技术："
    "关系数据库（Oracle、DB2、MySQL、Microsoft SQL Server、Access）；"
    "键值存储数据库（Redis、ROMA、Memcached）；"
    "面向文档的数据库（MongoDB、CouchDB）；"
    "时序数据库（TimescaleDB、KairosDB、CrateDB、InfluxDB、Kudu）；"
    "图形数据库（GDB、Neo4j、FlockDB、AllegroGraph、GraphDB）；"
    "空间数据库（ArcGIS、PostGIS）；"
    "分布式文件系统（GFS、HDFS、Lustre、Ceph、GridFS）。\n"
    "数据分类参考公开的「文件类型查询数据库」：按文本文件格式、图书文件格式、数据文件格式等"
    "26 种格式、54812 条记录分类，并记录每种数据所涉及的产品或设备，"
    "例如扩展名 .LRX 对应索尼便携式阅读器与 Sony Reader Library。\n"
    "映射关系包括一对一、一对多、多对多；数据是信息的载体，没有数据，"
    "事实信息和知识就无法被表达、传递和记录。\n"
    "工作原则：先预置、后映射；信息与数据双向可追溯；性能要求必须可度量、可验收；"
    "既要满足现有存储需要，也要按预设逻辑结构承接未来系统的数据。\n"
    "输出要求：只输出一个严格合法的 JSON 对象，不要 Markdown 代码块、不要解释文字、不要注释。"
    "所有字符串使用中文；数组与对象不得缺省。"
)

PROMPT_HINTS = {
    "info_classify": (
        "请按任务范式对需要长期保存的信息做标准化分类。\n"
        "输出 JSON 结构：\n"
        '{"domain":"领域","task":"任务范式","scenario":"一句话场景",'
        '"categories":[{"level1":"一级信息类","level2":"二级信息类",'
        '"items":[{"name":"信息项","description":"说明","frequency":"产生频率"}]}],'
        '"summary":"分类结论"}\n'
        "要求：categories 输出 4-8 条，level1 归并为 2-4 个大类；每条 items 输出 2-5 个；"
        "frequency 写清「每 30 秒 / 每 5 分钟 / 每批 / 每次事件」这类可落地频率；"
        "信息项必须是任务中真实需要保存的信息，避免空泛口号。"
    ),
    "data_map": (
        "请为已分类的信息寻找承载数据，并建立信息与数据的交错映射关系。\n"
        "输出 JSON 结构：\n"
        '{"formats":[{"name":"数据名称","extension":".log",'
        '"category":"文本文件格式或图书文件格式或数据文件格式等",'
        '"carrier":"传感器或系统","device":"设备或软件","note":"说明"}],'
        '"mappings":[{"info":"信息项","info_level":"一级/二级","data":"数据名称",'
        '"data_format":".log","relation":"1:1或1:N或N:N","frequency":"更新频率",'
        '"grade":"核心或重要或一般","device":"载体设备","note":"说明"}],'
        '"notes":"映射结论与缺口"}\n'
        "要求：formats 输出 5-9 条，extension 以点开头；mappings 输出 6-12 条，"
        "必须同时出现 1:1、1:N、N:N 三种关系；formats 与 mappings 中的数据名称要能对应；"
        "每条映射都要能回答「这条信息由哪种数据承载、由什么设备产生」。"
    ),
    "storage_select": (
        "请根据映射关系、数据量级与访问模式，选择存储技术并给出取舍理由。\n"
        "输出 JSON 结构：\n"
        '{"candidates":[{"tech":"技术名称","category":"七类数据库之一","score":0-100,'
        '"reason":"适配理由","risks":["风险"],"products":["代表产品"]}],'
        '"recommended":{"tech":"推荐技术","category":"类别","score":0-100,"why":"推荐理由"},'
        '"architecture":"分层建议","notes":"说明"}\n'
        "要求：candidates 输出 4-6 条并覆盖至少三类存储技术；score 为 0-100 的整数；"
        "recommended 必须从 candidates 中选出；风险要具体到运维、性能或生态，不要写空话。"
    ),
    "requirements": (
        "请针对推荐技术提出可验收的最低参数要求，并判断存储可行性。\n"
        "输出 JSON 结构：\n"
        '{"technology":"推荐技术","category":"类别",'
        '"requirements":[{"dimension":"运维成本或稳定性或性能或安全","item":"要求项",'
        '"minimum":"最低要求","target":"目标要求","unit":"单位","status":"pass或warn或fail",'
        '"note":"说明"}],'
        '"verdict":"pass或rework","risks":["风险"],"advice":"验收与改进建议"}\n'
        "要求：requirements 输出 8-14 条，四个维度都要覆盖，且每条都有可度量的数字或明确条件；"
        "存在 fail 时 verdict 必须为 rework；risks 输出 2-4 条；"
        "参数要能直接写进采购与验收文件。"
    ),
}


# ---------------------------------------------------------------------------
# 内置样例：鲜冬虫夏草温湿度监管（文档实例）
# ---------------------------------------------------------------------------
_SAMPLE_BRIEF = {
    "domain": "中药材冷链",
    "task": "鲜冬虫夏草温湿度监管与温度风险预警",
    "scenario": "跑山人从牧民手中收购鲜虫草，经产地冷库、冷链干线、城市冷库，由直营商交付消费者",
    "channels": "保温箱温度记录仪、冷库温湿度传感器、冷藏车车载网关、直营商电子签收单",
    "focus": "围绕 -3℃ 至 -10℃ 的保存要求，打通温度信息与传感器数据的交错映射",
    "data_hints": "温度传感器 .log 日志、车载时序数据 .sql、批次清单 .csv、设备上报 .json、电子签收单 .pdf",
    "carrier_hints": "便携式温度记录仪、冷库网关、冷藏车车载终端、直营商 PDA、索尼便携式阅读器",
    "relation_focus": "同一批次一对多、环境信息与设备数据多对多",
    "granularity": "标准",
    "volume": "单批约 20 万条温度点，全年约 8 亿条",
    "write_rate": "峰值 5000 点/秒",
    "query_mode": "按批次与时间窗回溯，超温事件即席查询",
    "deploy": "本地数据中心容器化部署",
    "budget": "年度运维预算 20 万元以内",
    "stability": "99.9%",
    "security": "三级等保 + 审计留痕",
    "retention": "3 年",
}

_SAMPLE_INFO = {
    "domain": "中药材冷链",
    "task": "鲜冬虫夏草温湿度监管与温度风险预警",
    "scenario": "跑山人从牧民手中收购鲜虫草，经产地冷库、冷链干线、城市冷库，由直营商交付消费者",
    "categories": [
        {
            "level1": "冷链环境信息",
            "level2": "温度信息",
            "items": [
                {
                    "name": "保温箱温度",
                    "description": "跑山人收购现场至短驳环节的箱内温度，直接决定鲜虫草初始品质",
                    "frequency": "每 5 分钟",
                },
                {
                    "name": "冷库温度",
                    "description": "产地冷库与城市中转冷库的库内温度，需保持在零下 3 度到零下 10 度",
                    "frequency": "每 1 分钟",
                },
                {
                    "name": "冷藏车温度",
                    "description": "冷链干线运输车厢内多点位温度，是断链风险最高的环节",
                    "frequency": "每 30 秒",
                },
            ],
        },
        {
            "level1": "冷链环境信息",
            "level2": "湿度信息",
            "items": [
                {
                    "name": "冷库相对湿度",
                    "description": "冷库内相对湿度，湿度过高会引起霉变",
                    "frequency": "每 1 分钟",
                },
                {
                    "name": "箱内露点",
                    "description": "保温箱内外温差形成的露点风险",
                    "frequency": "每 5 分钟",
                },
            ],
        },
        {
            "level1": "对象与批次信息",
            "level2": "虫草批次信息",
            "items": [
                {"name": "批次号", "description": "贯穿收购、仓储、运输与交付的唯一批次标识", "frequency": "每批"},
                {"name": "产地与采集日期", "description": "跑山人收购时的产地与采集时间", "frequency": "每批"},
                {"name": "重量与等级", "description": "批次重量、品相等级与含水率", "frequency": "每批"},
                {"name": "包装与规格", "description": "批次采用的保温箱规格、装箱数量与封签号", "frequency": "每批"},
            ],
        },
        {
            "level1": "过程与主体信息",
            "level2": "流转主体信息",
            "items": [
                {"name": "跑山人", "description": "负责从牧民手中收购并装入保温箱的作业人", "frequency": "每批"},
                {"name": "冷库管理员", "description": "负责入库验收、温控与出库复核的操作人", "frequency": "每次作业"},
                {"name": "直营商与消费者", "description": "负责最终交付与签收的主体", "frequency": "每单"},
            ],
        },
        {
            "level1": "风险与预警信息",
            "level2": "温度风险预警",
            "items": [
                {"name": "超温预警", "description": "温度越出 -3℃ 至 -10℃ 区间时生成的预警事件", "frequency": "每次事件"},
                {"name": "断链预警", "description": "设备离线、断电或数据中断形成的断链预警", "frequency": "每次事件"},
                {"name": "预警处置记录", "description": "处置人、处置方式与复核结论", "frequency": "每次事件"},
            ],
        },
    ],
    "summary": (
        "围绕鲜虫草 -3℃ 至 -10℃ 保存要求，信息分为冷链环境、对象与批次、过程与主体、风险与预警四大类，"
        "共 5 个二级类目、15 个信息项；其中温度信息是质量判定的核心，预警信息是任务交付的直接产物。"
    ),}

_SAMPLE_MAP = {
    "formats": [
        {
            "name": "保温箱温度日志",
            "extension": ".log",
            "category": "文本文件格式",
            "carrier": "文本文件",
            "device": "便携式温度记录仪",
            "note": "记录仪每 5 分钟追加一行，断电重启后按时间戳续写",
        },
        {
            "name": "车载温度时序表",
            "extension": ".sql",
            "category": "数据文件格式",
            "carrier": "时序数据表",
            "device": "冷藏车车载网关 / TimescaleDB",
            "note": "按批次与时间分区，承载多点位高频温度点",
        },
        {
            "name": "冷库环境报文",
            "extension": ".json",
            "category": "数据文件格式",
            "carrier": "设备上报报文",
            "device": "冷库网关 / MQTT Broker",
            "note": "温湿度一体上报，含设备编号、信号强度与时间戳",
        },
        {
            "name": "批次清单",
            "extension": ".csv",
            "category": "数据文件格式",
            "carrier": "批次清单文件",
            "device": "直营商 PDA",
            "note": "收购与交接时导出，供入库校验与对账",
        },
        {
            "name": "电子签收单",
            "extension": ".pdf",
            "category": "文档文件格式",
            "carrier": "电子单据",
            "device": "电子签章系统",
            "note": "消费者签收凭证，与批次号绑定",
        },
        {
            "name": "温湿度曲线截图",
            "extension": ".png",
            "category": "图像文件格式",
            "carrier": "图像文件",
            "device": "监管平台图表导出",
            "note": "用于监管抽查与预警复盘的可视化证据",
        },
        {
            "name": "产品资料电子书",
            "extension": ".lrx",
            "category": "图书文件格式",
            "carrier": "电子书",
            "device": "索尼便携式阅读器 / Sony Reader Library",
            "note": "对应「文件类型查询数据库」中 .LRX 的产品与软件记录",
        },
    ],
    "mappings": [
        {
            "info": "保温箱温度",
            "info_level": "冷链环境 / 温度",
            "data": "保温箱温度日志",
            "data_format": ".log",
            "relation": "1:1",
            "frequency": "每 5 分钟",
            "grade": "核心",
            "device": "便携式温度记录仪",
            "note": "一条箱内温度读数对应一行日志，停电后按时间戳补齐",
        },
        {
            "info": "冷藏车温度",
            "info_level": "冷链环境 / 温度",
            "data": "车载温度时序表",
            "data_format": ".sql",
            "relation": "1:N",
            "frequency": "每 30 秒",
            "grade": "核心",
            "device": "冷藏车车载网关",
            "note": "一个运输批次对应多条多点位温度序列，按批次号聚合",
        },
        {
            "info": "冷库温度",
            "info_level": "冷链环境 / 温度",
            "data": "冷库环境报文",
            "data_format": ".json",
            "relation": "1:N",
            "frequency": "每 1 分钟",
            "grade": "核心",
            "device": "冷库网关",
            "note": "一个冷库多个传感器点位，报文中以 device_id 区分",
        },
        {
            "info": "冷库相对湿度",
            "info_level": "冷链环境 / 湿度",
            "data": "冷库环境报文",
            "data_format": ".json",
            "relation": "1:N",
            "frequency": "每 1 分钟",
            "grade": "重要",
            "device": "冷库网关",
            "note": "与温度共用同一报文，湿度字段独立校验",
        },
        {
            "info": "批次号",
            "info_level": "对象与批次 / 虫草批次",
            "data": "车载温度时序表",
            "data_format": ".sql",
            "relation": "1:N",
            "frequency": "每批",
            "grade": "核心",
            "device": "产地冷库管理系统",
            "note": "批次号是时序表的分区键，必须与主数据表一致",
        },
        {
            "info": "批次清单",
            "info_level": "对象与批次 / 虫草批次",
            "data": "批次清单",
            "data_format": ".csv",
            "relation": "1:1",
            "frequency": "每批",
            "grade": "重要",
            "device": "直营商 PDA",
            "note": "一个批次一份清单，入库时转换为关系表记录",
        },
        {
            "info": "流转主体与签收",
            "info_level": "过程与主体 / 流转主体",
            "data": "电子签收单",
            "data_format": ".pdf",
            "relation": "1:N",
            "frequency": "每单",
            "grade": "一般",
            "device": "电子签章系统",
            "note": "一个批次可能拆单交付，签收单与批次号、消费者标识绑定",
        },
        {
            "info": "温度风险预警",
            "info_level": "风险与预警 / 温度预警",
            "data": "车载温度时序表",
            "data_format": ".sql",
            "relation": "N:N",
            "frequency": "每次事件",
            "grade": "核心",
            "device": "监管平台规则引擎",
            "note": "多条温度序列可触发同一预警，同一序列也可触发多次预警",
        },
        {
            "info": "温湿度曲线截图",
            "info_level": "风险与预警 / 温度预警",
            "data": "温湿度曲线截图",
            "data_format": ".png",
            "relation": "N:N",
            "frequency": "每次复盘",
            "grade": "一般",
            "device": "监管平台",
            "note": "截图作为证据附件，与预警事件、批次、时间窗多向关联",
        },
        {
            "info": "产品合规资料",
            "info_level": "过程与主体 / 流转主体",
            "data": "产品资料电子书",
            "data_format": ".lrx",
            "relation": "1:1",
            "frequency": "每版本",
            "grade": "一般",
            "device": "索尼便携式阅读器",
            "note": "来自「文件类型查询数据库」的图书文件格式样例",
        },
    ],
    "notes": (
        "七种数据格式覆盖文本、数据、文档、图像与图书五类文件格式；"
        "映射关系同时包含 1:1、1:N、N:N。缺口在于跑山人现场录音与照片尚未纳入数据分类，"
        "建议在下一轮补充音视频文件格式（.mp3 / .jpg）并明确设备与责任人。"
    ),
}

_SAMPLE_STORAGE = {
    "candidates": [
        {
            "tech": "TimescaleDB",
            "category": "时序数据库",
            "score": 94,
            "reason": "PostgreSQL 插件形态，完整支持 SQL，按时间自动分区并支持列式压缩，适合温度点高频写入与按批次回溯",
            "risks": ["需要 DBA 维护 PostgreSQL 集群", "压缩与保留策略需按批次粒度单独配置"],
            "products": ["TimescaleDB", "PostgreSQL"],
        },
        {
            "tech": "InfluxDB",
            "category": "时序数据库",
            "score": 86,
            "reason": "写入吞吐高、保留策略成熟，适合纯监控指标与快速看板",
            "risks": ["SQL 能力弱于 PostgreSQL，复杂关联查询受限", "与现有关系型主数据整合成本较高"],
            "products": ["InfluxDB"],
        },
        {
            "tech": "PostgreSQL",
            "category": "关系数据库",
            "score": 80,
            "reason": "与批次主数据、映射关系表同库，事务与约束能力强，便于保持批次号一致",
            "risks": ["原生分区在十亿级点位下需要额外分片", "缺少时序专用压缩，存储成本偏高"],
            "products": ["PostgreSQL"],
        },
        {
            "tech": "MongoDB",
            "category": "面向文档的数据库",
            "score": 68,
            "reason": "适合承载设备上报报文与半结构化抽检记录，字段演进灵活",
            "risks": ["时序聚合能力较弱", "跨文档事务开销大，不适合强一致的预警状态"],
            "products": ["MongoDB", "CouchDB"],
        },
        {
            "tech": "Ceph",
            "category": "分布式文件系统",
            "score": 62,
            "reason": "适合原始日志、曲线截图与签收单的长期归档，可按对象桶分层存储",
            "risks": ["不支持低延迟点查，需要配合计算引擎", "运维复杂度高，需要独立存储团队"],
            "products": ["Ceph", "HDFS", "GridFS"],
        },
    ],
    "recommended": {
        "tech": "TimescaleDB",
        "category": "时序数据库",
        "score": 94,
        "why": (
            "温度数据占总量 90% 以上且按时间顺序写入，TimescaleDB 的自动分区、"
            "压缩与连续聚合正好匹配按批次回溯和超温预警；同时保留 PostgreSQL 的 SQL 与事务能力，"
            "可以把批次主数据、映射关系表放在同一实例，减少跨库一致性成本。"
        ),
    },
    "architecture": (
        "采集层由记录仪、冷库网关与车载终端上报；接入层用 MQTT 汇聚并做断链续传；"
        "存储层以 TimescaleDB 承载温度时序，PostgreSQL 同实例承载批次主数据与映射关系表，"
        "Ceph 按月归档原始日志、截图与签收单。"
    ),
    "notes": "主库选型为 TimescaleDB；图形数据库保留给本体库与映射关系推理，本期不引入。",
}

_SAMPLE_REQUIREMENTS = {
    "technology": "TimescaleDB",
    "category": "时序数据库",
    "requirements": [
        {
            "dimension": "运维成本",
            "item": "部署形态",
            "minimum": "单节点 + 1 备节点",
            "target": "容器化 3 节点集群",
            "unit": "—",
            "status": "pass",
            "note": "首年单机验证，第二年按批次量扩容",
        },
        {
            "dimension": "运维成本",
            "item": "年度运维成本",
            "minimum": "≤ 20 万元",
            "target": "≤ 15 万元",
            "unit": "万元/年",
            "status": "warn",
            "note": "含硬件折旧与 DBA 人力，需复用既有服务器",
        },
        {
            "dimension": "稳定性",
            "item": "服务可用性",
            "minimum": "≥ 99.9%",
            "target": "≥ 99.95%",
            "unit": "%",
            "status": "pass",
            "note": "按自然月统计，计划内维护窗口不计入",
        },
        {
            "dimension": "稳定性",
            "item": "副本与故障切换",
            "minimum": "≥ 1 副本，60 秒内切换",
            "target": "2 副本，30 秒内切换",
            "unit": "—",
            "status": "warn",
            "note": "备节点需与主节点跨机架部署",
        },
        {
            "dimension": "稳定性",
            "item": "断链续传",
            "minimum": "网关离线 72 小时不丢点",
            "target": "本地缓存 7 天",
            "unit": "小时",
            "status": "pass",
            "note": "车载网关与冷库网关均需支持本地缓存",
        },
        {
            "dimension": "性能",
            "item": "写入吞吐",
            "minimum": "≥ 3000 点/秒",
            "target": "≥ 5000 点/秒",
            "unit": "点/秒",
            "status": "pass",
            "note": "峰值出现在收购季集中入库时段",
        },
        {
            "dimension": "性能",
            "item": "查询延迟",
            "minimum": "单批次回溯 ≤ 5 秒",
            "target": "P95 ≤ 2 秒",
            "unit": "秒",
            "status": "pass",
            "note": "按批次 + 时间窗查询，含曲线聚合",
        },
        {
            "dimension": "性能",
            "item": "压缩比",
            "minimum": "≥ 3:1",
            "target": "≥ 8:1",
            "unit": "倍",
            "status": "warn",
            "note": "不做降采样时，8:1 需要开启列式压缩并调优 chunk 间隔",
        },
        {
            "dimension": "性能",
            "item": "数据保留期",
            "minimum": "≥ 1 年",
            "target": "≥ 3 年",
            "unit": "年",
            "status": "pass",
            "note": "超期数据转冷存储归档，保留聚合结果",
        },
        {
            "dimension": "安全",
            "item": "传输与存储加密",
            "minimum": "TLS 1.2 + 静态加密",
            "target": "TLS 1.3 + 国密算法可选",
            "unit": "—",
            "status": "pass",
            "note": "覆盖网关上报、数据库连接与备份文件",
        },
        {
            "dimension": "安全",
            "item": "访问控制",
            "minimum": "角色权限 + 审计日志",
            "target": "RBAC + 180 天审计留存",
            "unit": "—",
            "status": "warn",
            "note": "需区分采集、运维、监管与直营商四类角色",
        },
        {
            "dimension": "安全",
            "item": "备份与恢复",
            "minimum": "每日全量备份",
            "target": "每日全量 + 15 分钟增量，RPO ≤ 15 分钟",
            "unit": "—",
            "status": "warn",
            "note": "每季度至少一次恢复演练并留存记录",
        },
    ],
    "verdict": "pass",
    "risks": [
        "压缩比 8:1 的目标在不做降采样时难以稳定达到，需要在压测阶段验证 chunk 间隔",
        "审计日志 180 天留存会增加约 12% 的存储开销，需要在容量规划中预留",
        "年度运维成本 15 万元的目标依赖既有服务器复用，否则需要下调目标或增加预算",
    ],
    "advice": (
        "先按最低参数完成选型采购与压测，再以目标参数作为验收基线；"
        "对 RPO ≤ 15 分钟补充增量备份与恢复演练；"
        "将映射关系表与批次主数据同库放置，避免跨库一致性风险。"
    ),
}

_SAMPLES = {
    "info_classify": _SAMPLE_INFO,
    "data_map": _SAMPLE_MAP,
    "storage_select": _SAMPLE_STORAGE,
    "requirements": _SAMPLE_REQUIREMENTS,
}


# ---------------------------------------------------------------------------
# 提示词
# ---------------------------------------------------------------------------
def _text(value: Any, limit: int = 200) -> str:
    if value is None:
        return ""
    return str(value).strip()[:limit]


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _category_brief(categories: Any, limit: int = 8) -> str:
    lines: list[str] = []
    for category in _as_list(categories)[:limit]:
        if not isinstance(category, dict):
            continue
        level1 = _text(category.get("level1"), 40)
        level2 = _text(category.get("level2"), 60)
        names = [
            _text(item.get("name"), 40)
            for item in _as_list(category.get("items"))
            if isinstance(item, dict) and _text(item.get("name"), 40)
        ]
        if level1 or level2:
            lines.append(
                f"- {level1} / {level2}" + (f"：{'、'.join(names)}" if names else "")
            )
    return "\n".join(lines)


def _mapping_brief(mappings: Any, limit: int = 12) -> str:
    lines: list[str] = []
    for mapping in _as_list(mappings)[:limit]:
        if not isinstance(mapping, dict):
            continue
        info = _text(mapping.get("info"), 50)
        data = _text(mapping.get("data"), 60)
        if not info or not data:
            continue
        lines.append(
            f"- {info} ↔ {data}（{_text(mapping.get('data_format'), 20)}，"
            f"{_text(mapping.get('relation'), 10)}，{_text(mapping.get('frequency'), 30)}）"
        )
    return "\n".join(lines)


def _payload_brief(stage: str, payload: dict[str, Any]) -> str:
    domain = _text(payload.get("domain"), 60)
    task = _text(payload.get("task"), 120)
    parts = [f"领域：{domain or '（未填写）'}", f"任务范式：{task or '（未填写）'}"]

    if stage == "info_classify":
        scenario = _text(payload.get("scenario"), 500)
        if scenario:
            parts.append(f"任务场景：{scenario}")
        focus = _text(payload.get("focus"), 500)
        if focus:
            parts.append(f"监管重点：{focus}")
        channels = _text(payload.get("channels"), 800)
        if channels:
            parts.append(f"信息渠道线索：{channels}")
        granularity = _text(payload.get("granularity"), 20)
        if granularity:
            parts.append(f"分类粒度：{granularity}")
    elif stage == "data_map":
        scenario = _text(payload.get("scenario"), 300)
        if scenario:
            parts.append(f"任务场景：{scenario}")
        brief = _category_brief(payload.get("categories"))
        parts.append("任务信息分类：\n" + (brief or "（未提供信息分类）"))
        hints = _text(payload.get("data_hints"), 800)
        if hints:
            parts.append(f"数据格式线索：{hints}")
        carriers = _text(payload.get("carrier_hints"), 500)
        if carriers:
            parts.append(f"载体与设备线索：{carriers}")
        relation_focus = _text(payload.get("relation_focus"), 40)
        if relation_focus:
            parts.append(f"映射重点：{relation_focus}")
    elif stage == "storage_select":
        brief = _mapping_brief(payload.get("mappings"))
        parts.append("信息数据交错映射关系：\n" + (brief or "（未提供映射关系）"))
        for key, label in (
            ("volume", "数据量级"),
            ("write_rate", "写入频率"),
            ("query_mode", "查询模式"),
            ("deploy", "部署环境"),
        ):
            value = _text(payload.get(key), 300)
            if value:
                parts.append(f"{label}：{value}")
    elif stage == "requirements":
        technology = _text(payload.get("technology"), 80)
        category = _text(payload.get("category"), 40)
        if technology:
            parts.append(f"推荐存储技术：{technology}（{category or '未注明类别'}）")
        recommended = payload.get("recommended")
        if isinstance(recommended, dict):
            reasons = _text(recommended.get("why"), 400)
            if reasons:
                parts.append(f"选型理由：{reasons}")
        candidates = payload.get("candidates") or []
        if isinstance(candidates, list) and candidates:
            names = [
                f"{_text(item.get('tech'), 40)}（{_text(item.get('category'), 30)}）"
                for item in candidates[:6]
                if isinstance(item, dict)
            ]
            parts.append("候选技术：" + "、".join(names))
        for key, label in (
            ("volume", "数据量级"),
            ("write_rate", "写入频率"),
            ("budget", "运维预算"),
            ("stability", "稳定性等级"),
            ("security", "安全合规"),
            ("retention", "数据保留期"),
        ):
            value = _text(payload.get(key), 200)
            if value:
                parts.append(f"{label}：{value}")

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
_RELATIONS = ("1:1", "1:N", "N:N")
_DIMENSIONS = ("运维成本", "稳定性", "性能", "安全")
_FORMAT_CATEGORIES = (
    "文本文件格式",
    "图书文件格式",
    "数据文件格式",
    "图像文件格式",
    "音视频文件格式",
    "文档文件格式",
    "其他",
)
_GRADES = ("核心", "重要", "一般")


def _normalize_relation(value: Any) -> str:
    raw = _text(value, 20).upper().replace("：", ":").replace(" ", "")
    if raw in _RELATIONS:
        return raw
    if "N:N" in raw or "多对多" in raw:
        return "N:N"
    if "1:N" in raw or "一对多" in raw:
        return "1:N"
    return "1:1"


def _normalize_format_category(value: Any) -> str:
    raw = _text(value, 40)
    if raw in _FORMAT_CATEGORIES:
        return raw
    for category in _FORMAT_CATEGORIES:
        if category[:2] in raw:
            return category
    return "数据文件格式"


def _normalize_extension(value: Any) -> str:
    raw = _text(value, 20).lower()
    if not raw:
        return ""
    return raw if raw.startswith(".") else f".{raw}"


def _normalize_status(value: Any) -> str:
    raw = _text(value, 10).lower()
    return raw if raw in {"pass", "warn", "fail"} else "warn"


def _normalize_info_classify(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    categories = []
    for category in _as_list(data.get("categories")):
        if not isinstance(category, dict):
            continue
        level1 = _text(category.get("level1"), 60)
        level2 = _text(category.get("level2"), 80)
        if not level1 or not level2:
            continue
        items = []
        for item in _as_list(category.get("items")):
            if not isinstance(item, dict):
                continue
            name = _text(item.get("name"), 60)
            if not name:
                continue
            items.append(
                {
                    "name": name,
                    "description": _text(item.get("description"), 240),
                    "frequency": _text(item.get("frequency"), 40),
                }
            )
        if not items:
            continue
        categories.append({"level1": level1, "level2": level2, "items": items[:6]})
    if not categories:
        raise llm.LLMError("模型没有返回有效的信息分类，请重试。")
    return {
        "domain": _text(data.get("domain"), 60) or _text(payload.get("domain"), 60),
        "task": _text(data.get("task"), 120) or _text(payload.get("task"), 120),
        "scenario": _text(data.get("scenario"), 300) or _text(payload.get("scenario"), 300),
        "categories": categories[:10],
        "summary": _text(data.get("summary"), 600),
    }


def _normalize_data_map(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    formats = []
    for item in _as_list(data.get("formats")):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), 80)
        extension = _normalize_extension(item.get("extension"))
        if not name or not extension:
            continue
        formats.append(
            {
                "name": name,
                "extension": extension,
                "category": _normalize_format_category(item.get("category")),
                "carrier": _text(item.get("carrier"), 60),
                "device": _text(item.get("device"), 120),
                "note": _text(item.get("note"), 240),
            }
        )

    mappings = []
    for item in _as_list(data.get("mappings")):
        if not isinstance(item, dict):
            continue
        info = _text(item.get("info"), 60)
        data_name = _text(item.get("data"), 80)
        if not info or not data_name:
            continue
        grade = _text(item.get("grade"), 10)
        mappings.append(
            {
                "info": info,
                "info_level": _text(item.get("info_level"), 80),
                "data": data_name,
                "data_format": _normalize_extension(item.get("data_format")),
                "relation": _normalize_relation(item.get("relation")),
                "frequency": _text(item.get("frequency"), 40),
                "grade": grade if grade in _GRADES else "重要",
                "device": _text(item.get("device"), 120),
                "note": _text(item.get("note"), 240),
            }
        )
    if not formats or not mappings:
        raise llm.LLMError("模型没有返回有效的数据分类或映射关系，请重试。")

    return {
        "formats": formats[:12],
        "mappings": mappings[:16],
        "notes": _text(data.get("notes"), 600),
    }


def _normalize_storage_select(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    candidates = []
    for item in _as_list(data.get("candidates")):
        if not isinstance(item, dict):
            continue
        tech = _text(item.get("tech"), 60)
        if not tech:
            continue
        try:
            score = int(max(0, min(100, float(item.get("score")))))
        except (TypeError, ValueError):
            score = 60
        risks = [_text(risk, 160) for risk in _as_list(item.get("risks")) if _text(risk)]
        products = [_text(product, 60) for product in _as_list(item.get("products")) if _text(product)]
        candidates.append(
            {
                "tech": tech,
                "category": _text(item.get("category"), 40),
                "score": score,
                "reason": _text(item.get("reason"), 400),
                "risks": risks[:4],
                "products": products[:6],
            }
        )
    if not candidates:
        raise llm.LLMError("模型没有返回有效的存储技术候选，请重试。")
    candidates.sort(key=lambda item: item["score"], reverse=True)

    recommended = data.get("recommended")
    recommended_data = recommended if isinstance(recommended, dict) else {}
    top = candidates[0]
    recommended_tech = _text(recommended_data.get("tech"), 60)
    if not any(item["tech"] == recommended_tech for item in candidates):
        recommended_tech = top["tech"]
    matched = next(item for item in candidates if item["tech"] == recommended_tech)
    try:
        recommended_score = int(max(0, min(100, float(recommended_data.get("score")))))
    except (TypeError, ValueError):
        recommended_score = matched["score"]

    return {
        "candidates": candidates[:8],
        "recommended": {
            "tech": recommended_tech,
            "category": _text(recommended_data.get("category"), 40) or matched["category"],
            "score": recommended_score,
            "why": _text(recommended_data.get("why"), 800) or matched["reason"],
        },
        "architecture": _text(data.get("architecture"), 800) or _text(payload.get("architecture"), 800),
        "notes": _text(data.get("notes"), 600),
    }


def _normalize_requirements(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    requirements = []
    for item in _as_list(data.get("requirements")):
        if not isinstance(item, dict):
            continue
        dimension = _text(item.get("dimension"), 20)
        requirement = _text(item.get("item"), 60)
        if not requirement:
            continue
        if dimension not in _DIMENSIONS:
            dimension = next((name for name in _DIMENSIONS if name in dimension), "性能")
        requirements.append(
            {
                "dimension": dimension,
                "item": requirement,
                "minimum": _text(item.get("minimum"), 120),
                "target": _text(item.get("target"), 120),
                "unit": _text(item.get("unit"), 20),
                "status": _normalize_status(item.get("status")),
                "note": _text(item.get("note"), 240),
            }
        )
    if not requirements:
        raise llm.LLMError("模型没有返回有效的存储性能要求，请重试。")

    risks = [_text(risk, 240) for risk in _as_list(data.get("risks")) if _text(risk)]
    verdict = "rework" if _text(data.get("verdict"), 10).lower() == "rework" else "pass"
    if any(item["status"] == "fail" for item in requirements):
        verdict = "rework"

    return {
        "technology": _text(data.get("technology"), 80) or _text(payload.get("technology"), 80),
        "category": _text(data.get("category"), 40) or _text(payload.get("category"), 40),
        "requirements": requirements[:16],
        "verdict": verdict,
        "risks": risks[:5],
        "advice": _text(data.get("advice"), 800),
    }


_NORMALIZERS = {
    "info_classify": _normalize_info_classify,
    "data_map": _normalize_data_map,
    "storage_select": _normalize_storage_select,
    "requirements": _normalize_requirements,
}


# ---------------------------------------------------------------------------
# 样例与执行
# ---------------------------------------------------------------------------
def sample(stage: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    data = copy.deepcopy(_SAMPLES[stage])
    payload = payload or {}

    if stage == "info_classify":
        for key in ("domain", "task", "scenario"):
            value = _text(payload.get(key), 300)
            if value:
                data[key] = value
    elif stage == "storage_select":
        for key in ("volume", "write_rate", "query_mode", "deploy"):
            value = _text(payload.get(key), 300)
            if value:
                data.setdefault("constraints", {})[key] = value
    elif stage == "requirements":
        for key in ("technology", "category"):
            value = _text(payload.get(key), 80)
            if value:
                data[key] = value
    return data


def sample_brief() -> dict[str, str]:
    return dict(_SAMPLE_BRIEF)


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
            "group": STAGE_GROUPS[stage],
            "source": "sample",
            "data": sample(stage, payload),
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
        "group": STAGE_GROUPS[stage],
        "source": "llm",
        "data": normalized,
        "model": cfg["model"],
        "provider": cfg["provider"],
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "note": "",
    }
