# 金智维应用智能体原生平台 · SWM 演示程序

> 基于社会世界模型 SWM（Social World Model）的本体建模
> 以本体为核，贯通产品生产与商务双闭环。

一个可直接运行的高科技风格演示站点：FastAPI + Jinja2 + SQLite。首页采用无侧栏的全宽平铺布局：顶部一行平铺 DKE 生产法与 SWM 两张入口卡及产品商务闭环智能体；其下产品生产闭环智能体横跨整页成为主视觉，中心是放大的旋转魔方网络（仅动画，无文字）；平台概况三项指标移入底部固定 toolbar，页面底部保留项目运营指标（人力成本、硬件成本、项目到期时间、预算执行）。顶部导航为首页、初始化就绪、技能管理，页脚保留版权。

> **2026-12-20 更新**：`/module/design` 已重构为 Skill 驱动的简洁六阶段设计工作区（领域 → 用户设定 → 宏观建模 → 微观建模 → 领域普适产品设计 → 当前交付产品设计），可逐阶段编辑并导出 Markdown 文档与 OWL/Turtle；新增 `/module/skills` 技能管理与全站悬浮的 SWM 全局智能体（按模块显示、分模块记忆）。详见 [产品设计工作区](docs/产品设计工作台.md) 与 [智能体开发说明](docs/智能体开发说明.md)。

> **2026-12-21 更新 · doc-review-loop 融入公共 SWM 智能体**：`/module/swm-ontology` 不再单独增加顶部入口或第二个问答面板；新增 Skill 已收进右下角公共 **SWM 智能体**，只有一个问答入口。打开智能体直接说「用 doc-review-loop 审阅当前本体」→ 回答展示为与之前一致的建模审阅模板（四段进度、88/100 建模就绪度、26 段建模稿、逐条批注）；继续说「开始逐条修订并双检」「补充批注：…」「移除批注 #2」「当前本体的建模就绪度如何？」「重新审阅当前本体」都在同一对话完成。模板仍在原智能体内交互（选句/整段批注、运行、打开修订副本），退出模板回到普通气泡摘要，刷新仍恢复最新终态。原样内嵌用户提供的 `doc-review-loop`（含原版 `scripts/check_coverage.py` 交付门禁）：渲染 → 批注 → 逐条修订台账 → 机械覆盖 + 事实/格式/一致/范围四项内容自检 → 全部 PASS 才另存干净修订副本 vN 与改动对照，原库永不覆盖。普通建模知识问答仍用原对话气泡。详见 [doc-review-loop × 公共智能体问答模板](docs/doc-review-loop本体建模审阅.md)。

> **2026-12-22 更新 · 本体库怎么使用视频教程**：`/module/swm-ontology` 的公共 SWM 智能体快捷问题行首项新增 **「查看本体库怎么使用」**，点击即在同一页面播放约 9 分钟的真实录屏教程（中文配音 + 章节跳转 + 同步字幕）。影片从空白库开始搭建「智慧图书馆借阅本体」，完整演示新建概念类 / 关系 / 数据属性 / 个体 / 公理、节点与公理编辑、实体浏览器、网络图检索与画布操作、本体库设置与复制删除、RDF/XML / Turtle / JSON 导出、OWL 源码预览、Turtle 导入往返，以及公共智能体里的 `doc-review-loop` 渲染 → 批注 → 逐条修订 → 双检交付 → 打开修订副本验收。视频与封面均为项目内静态资产，不依赖外网；覆盖说明、章节时间与复现脚本见 [本体库视频教程](docs/本体库视频教程.md)。

> **模型设置**：顶部导航新增「模型设置」（`/settings`，别名 `/settings/llm`），提供统一的 OpenAI 兼容 API 接入页：7 个服务商预设、API Base URL / 模型 / API Key、生成参数、前测后存与掩码回显；配置写入共享 SQLite 设置，m01–m08 方法工作台与默认智能体直接复用。详见 [模型设置](docs/模型设置.md)。

> 顶栏品牌：**魔方幻影**；副标题：金智维应用智能体原生平台。品牌名可通过 `SWM_BRAND_NAME` 覆盖。

![首页](docs/assets/home.png)

### 技术栈

| 层 | 选型 |
| --- | --- |
| Web 框架 | FastAPI 0.115 |
| 模板引擎 | Jinja2 3.1 |
| 数据库 | SQLite（标准库 `sqlite3`，WAL 模式） |
| 前端 | 原生 HTML / CSS / JavaScript，无构建步骤 |
| 动效 | CSS Animation + SVG + Canvas 2D |
| 测试 | pytest + httpx TestClient |
| 运行 | Uvicorn / Python 3.13 |

---

## 一、快速开始

环境要求：Python 3.11+（已在 3.13 验证）。

```powershell
cd C:\Users\einst\Documents\source\swm

# 1. 安装依赖（本机已安装可跳过）
python -m pip install -r requirements.txt

# 2. 启动
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

也可以直接运行脚本：

```powershell
.\run.ps1 -Reload        # PowerShell
run.bat                  # CMD
```

打开 <http://127.0.0.1:8000>。

首次启动会自动创建 `data/swm.db`、建表并写入 36 个模块与 7 个分组，并幂等载入内置 Skill 与示例设计。删除该文件后重启即可重新初始化。

### 更新信息实体库

`/module/info-entity` 的数据来自《社会世界模型词表词典》Excel，已预先导入为
`app/data/info_entity.db`。源表更新后重新导入即可（服务无需改路由）：

```powershell
python scripts/import_info_entity.py
# 或指定源文件
python scripts/import_info_entity.py --source "D:\path\to\词表词典.xlsx"
```

---

## 二、功能一览

| 能力 | 说明 |
| --- | --- |
| 全宽平铺布局 | 移除整个左侧栏；宽屏（`>1500px`）顶部一行平铺 DKE 生产法卡、SWM 入口卡与产品商务闭环，三者同为 `232px` 高；`≤1500px` 时 DKE / SWM 两张横向宽卡占一行、商务闭环全宽换行。其下产品生产闭环五环主视觉、初始化就绪、底座与项目指标均为全宽面板（首页不再限制 `1600px` 最大宽度） |
| 流动箭头 | 商务闭环 7 段青绿流光箭头 + 回流线；生产闭环五环轨道分段流光、顺时针箭头错峰脉冲 |
| 商务网络背景 | 商务闭环面板内 Canvas 网络从左向右持续流动，与整体青 / 青绿 / 紫主题同色系 |
| 品牌魔方动画 | 左上角透明 Logo 背景 + 旋转 3D 魔方网络；`brand-cube.js` 同一套渲染逻辑同时驱动左上角 56px 品牌魔方与首页生产闭环中心的放大魔方，主题青绿 / 青色 / 紫色，支持 `prefers-reduced-motion` 静态绘制 |
| 生产闭环五环主视觉 | 「产品生产闭环智能体」横跨整页宽度：设计、生成、开发、交付、运维 5 个环节沿 `1100 × 360` 超宽椭圆轨道顺时针排布，节点含编号、英文名与副标题；中心椭圆仅保留放大的旋转魔方动画（无文字、无网络画布）；`≤1200px` 降级为纵向五环节列表 |
| 底部固定 toolbar | 左下角的平台概况三项指标移入底部工具栏：`08 生产方法`、`36 导航模块`、`今日访问`（实时刷新），配 `PLATFORM PULSE · 平台概况` 标识；毛玻璃底栏固定视口底部，页面底部预留等高留白，页脚始终位于工具栏之上 |
| 八种生产方法 | 首页不再展示「领域知识工程八种生产方法智能体」区块；m01–m08 仍作为独立模块页保留，可从站点地图或 `/module/<code>` 进入 |
| 项目运营指标 | 人力成本、硬件成本、项目到期倒计时、交付进度、6 个月成本走势、预算执行环 |
| 紧凑底座 | 信息与数据底座、金智维、全球 AI 基础设施横向短标签平铺，AI 只展示前 4 项并链接全部 |
| 全模块导航 | 每个方块、卡片、环节均可点击进入对应模块页 |
| 粒子背景 | 原生 Canvas 粒子网络，鼠标吸附连线、随页面持续运动 |
| 模块空白页 | 其余模块路由渲染占位页，顶部面包屑 + 空白画布 + 同组导航，无多余模块头与开发信息 |
| 知识内容折叠 | m01–m08 方法页的中间知识整块默认折叠成一行「知识内容」入口，展开后再按章节二级折叠，工作台紧跟在知识之后；支持全部展开 / 收起、锚点自动展开与打印前展开 |
| 形式化搜集页 | 方法定义、三大类十一小类预置资源库、四环节流程、组织建设实例；内置四步大模型工作台，支持可配置 OpenAI 兼容 API，未配置时自动回退内置样例 |
| 主题化标引页 | 冬虫夏草标注案例、通用 / 领域 / 实例三层本体图、形式与内容主题词集、典型事件标注模板、自动标注、关系词与部门父类样例；内置四步大模型标引工作台，支持可配置 OpenAI 兼容 API |
| 逻辑化存储页 | 五层结构、两类成果、七类数据库技术、两环节四步骤、鲜虫草温湿度实例；内置四步映射工作台，产出交错映射关系表与可验收的存储技术要求 |
| 关联化分析页 | 方法定义、因果与相关两条分析路径、两系统五要素坐标系、三环节流水线、鸿茅药酒 / 藏药 / 疫苗案例；内置四步分析工作台，从实例统计走到业务模型 |
| 数量化计算页 | 指标五值、基础 / 领域属性、三环节流水线、通用 / 专业 / 应用模型、传染病 / 配料合规 / 人口 CGE / 救灾评价案例、算法五特征与 SGD 案例；内置四步大模型工作台（指标群 → 模型 → 算法 → 求解校验）与可交互参保率算例 |
| 结构化表达页 | 工程链路图、模板库 / 指令库两类预置资源、优先调用与其次设计两环节、形式三步 + 内容两步设计法、危化品简报 / 六味地黄丸 / 法律草案案例；内置四步大模型工作台（需求与资源 → 模板设计 → 内容与赋值 → 指令设计），产出可预览的确定性正文与可执行指令 |
| 反馈化控制页 | 开环 / 闭环对照、监测对策 / 对象行为 / 人机机机三重反馈、监测与对策两层次、偏离判断 → 归因 → 方案重制 → 重新监测四环节、藏药药品抽检偏离算例与夜间驾驶对策升级案例；内置四步大模型工作台与可交互合格率偏离算例，支持可配置 OpenAI 兼容 API |
| 可视化呈现页 | 时间 vs 空间艺术对照、图像谱系（照片 / 地图 / 书法 / 卫星云图 / 图表 / X 光片）、高频词 → 词云互动演示、比较 / 联系 / 分布 / 构成四类信息与 21 种图形的可选缩略图、视觉捕捉 → 信息传达 → 印象留存三环节与藏药首页 / 16K 大屏案例；内置 2 排 8 列大屏模拟器与四步大模型工作台（信息要素 → 图表选型 → 视觉编排 → 印象留存），可导出可视化规范 |
| **初始化就绪 · 项目工作台（新增）** | `/dke`：把《领域知识工程初始化条件》的两类条件落成可运行系统。项目四全底图与任务边界；客体账（十八库资源候选／核验、七元主题知识覆盖）；主体账（自然人四项基础能力、数字人模型与知识绑定）；就绪门禁与不可变基线快照。首页新增入口、顶部导航新增「初始化就绪」。**示例试点只有范围定义，不含伪造的已核验证据；内置样例不可核验为正式证据。** |
| **预置构件中心（新增）** | `/dke/library`：十八库逐库展示主要知识流向、SWM 现有底座起点、项目必需标记，以及已核验／待核验／样例待换计数，明确区分「已列分类」与「已有馆藏」。 |
| **m01 / m02 入项目（新增）** | 两个工作台新增「初始化就绪」桥接栏与「保存到项目」。m01 成果服务端留痕，第 04 步执行记录进入资源候选并自动映射体裁到库；m02 四环节成果留痕并抽取主题知识候选（对象系统、主动系统、目标约束等可归入七元的内容）。重复保存自动去重；原浏览器 `localStorage` 继续保留为草稿。 |
| K-APA 产品页 | 按官网 tech-apa 内容重建：产品动画 Hero、定义与四类典型任务、四种运行模式标签页（对话即开发 / 自主规划 / 对话生成脚本 / 工作流）、四项选择理由、能力数据与行动区，附同组导航与官网原文入口 |
| RPA 技术页 | 按官网 r-p-ajishu 内容重建：产品动画 Hero、技术定义与四项特征、2×2 核心能力卡（自主可控 / 能力规模 / 场景验证 / 标准认证）、幻觉治理四项机制、能力数据与行动区，附同组导航与官网原文入口 |
| **SWM 本体工作台（构建增强）** | `/module/swm-ontology`：左侧同一侧栏用 **「本体库 / 实体浏览器」两个 Tab** 切换；所有本体库（含内置示例）均可从条目右侧删除，删除内置库后不会在刷新或重启时自动重建。实体浏览器按概念类 / 关系 / 数据属性 / 个体浏览与搜索，点击实体后网络图自动补入隐藏节点、居中缩放并高亮，同时把键盘焦点交给画布；对象关系会高亮对应连线（含自反关系的环形连线）。网络图支持按名称、标识或别名搜索节点，输入即高亮全部命中，`↑/↓` 选择、`Enter` 定位，`Ctrl+K` 聚焦搜索框。网络图上方新增「构建」工具栏，可直接**新建概念类、关系（对象属性）、数据属性、个体**，弹窗内即可设置定义域 / 值域 / 数据类型 / 所属类；右侧「节点编辑 / 公理编辑」Tab 可直接新增、修改、删除自定义公理（类型、主语、宾语、谓词、备注，实时 Manchester 预览），并可查看由实体字段推导出的公理、点击「编辑来源」回到对应实体修改。顶部重复的独立本体智能体按钮已移除，统一使用右下角 SWM 智能体。详见 [本体工作台与智能体](docs/本体工作台与智能体.md) |
| 信息本体网 | 从《社会世界模型词表词典》页签 1 导入十三层词表：11,129 个节点、2,592 个词形、7,595 条完整路径；支持树形下钻、全文检索、层级分布、同名定位与路径总表 CSV 导出 |
| 模板覆盖 | 新增 `app/templates/modules/<code>.html` 即自动替换占位页，路由零改动 |
| 信息实体库 | 九个本体工作表（词典 / 行业 / 领域 / 层级 / 区域）按树、表、链三种视图呈现，支持全文检索、筛选、分页与逐层下钻 |
| SQLite 数据 | 内容源启动时幂等同步至 SQLite，记录页面访问统计与大模型配置；信息实体库另有独立 `app/data/info_entity.db` |
| **产品设计工作区（Skill 驱动，重构）** | `/module/design`：删除 Hero、漏斗、工程准绳等冗长知识介绍，以「应用智能体产品设计」Skill 串起领域、用户设定、宏观建模、微观建模、领域普适产品设计、当前交付产品设计六阶段。可从 3 个领域示例或空白领域新建，逐阶段修改文本和表格、自动保存、查看字段与交付物；右侧可让智能体起草建议（先预览再应用）、在线预览并下载 Markdown 设计文档与 `.ttl` OWL 2 领域模型。旧 `/api/design/*` 50 项底稿与评审发布接口保留兼容但页面不再加载。详见 [产品设计工作区](docs/产品设计工作台.md) |
| **技能管理（新增）** | `/module/skills`（`/skills` 重定向）：内置 Skill「应用智能体产品设计」源包位于 `skills/product-design/`（`SKILL.md` + `skill.json`），六个阶段、38 个字段契约。管理页可搜索、查看阶段指令与字段、编辑基本信息与 stages JSON、新建自定义 Skill、启停、复制、导出 JSON、删除未使用副本；内置 Skill 受保护但可编辑或复制。 |
| **SWM 全局智能体（新增）** | 全站 base 布局右下角悬浮入口（`partials/global_agent.html`、`global-agent.css/js`），所有模块自动出现，可拖动与收起。`/api/agent/meta` 按进入模块返回不同欢迎语/预设问题/实时事实（设计项目进度、Skill 数、本体库等）；`/api/agent/chat/stream` 用 SSE，复用 DeepSeek Harness 与平台模型配置；未配置时是明确标注的本地导览。按匿名访客×模块在 SQLite 独立记忆，切换模块自动收起且不串线，返回恢复历史。本体工作台顶部独立的智能体按钮已移除，由本入口统一承接；原 `/api/ontology/agent/*` 写入接口保留兼容。开发接入方式见 [智能体开发说明](docs/智能体开发说明.md) |
| **模型设置（新增）** | `/settings`：顶部导航直达的模型接入控制台。支持 DeepSeek、通义千问 DashScope、Moonshot、智谱 GLM、OpenAI、Ollama 本地与自定义 OpenAI 兼容端点；可选择服务商预设并配置 API Base URL、模型 ID、API Key、温度与最大输出 tokens。支持未保存草稿测试连接、显式清除或替换 Key、未保存离开提醒、配置概览与生效范围。Key 只写不读、仅显示掩码，切换服务商或 API 地址后旧 Key 不会自动沿用。保存即写入平台共享设置，m01–m08 下一次生成直接使用；智能体未单独配置时自动继承，已有专用配置会在页面提示。详见 [模型设置](docs/模型设置.md) |
| JSON API | 模块、分组、统计、健康检查与 m01 / m02 / m03 / m04 / m05 / m06 / m07 / m08 分步生成，附 Swagger 文档 |
| 响应式 | 桌面、平板、手机多断点适配，移动端提供方法列表与横向流程 |
| 可访问性 | 键盘焦点、跳转链接、`prefers-reduced-motion`、打印样式 |

![项目运营指标](docs/assets/project.png)

![形式化搜集 · 方法页](docs/assets/m01.png)

![形式化搜集 · 大模型工作台](docs/assets/m01-workbench.png)

![主题化标引 · 方法页](docs/assets/m02.png)

![主题化标引 · 本体库工作台](docs/assets/m02-workbench.png)

![逻辑化存储 · 方法页](docs/assets/m03.png)

![逻辑化存储 · 交错映射工作台](docs/assets/m03-workbench.png)

![逻辑化存储 · 信息数据交错映射关系](docs/assets/m03-workbench-map.png)

![关联化分析 · 方法页](docs/assets/m04.png)

![关联化分析 · 业务模型工作台](docs/assets/m04-workbench.png)

![数量化计算 · 方法页](docs/assets/m05-top.png)

![数量化计算 · 指标群](docs/assets/m05-indicators.png)

![数量化计算 · 求解与校验](docs/assets/m05-workbench-solve.png)

![数量化计算 · 参保率互动算例](docs/assets/m05-calculator-live.png)

![结构化表达 · 方法页](docs/assets/m06.png)

![结构化表达 · 内容与本体赋值工作台](docs/assets/m06-workbench.png)

![结构化表达 · 风险预警简报案例](docs/assets/m06-case.png)

![反馈化控制 · 方法页](docs/assets/m07-top.png)

![反馈化控制 · 三重反馈与归因路径](docs/assets/m07-attribution.png)

![反馈化控制 · 药品合格率偏离算例](docs/assets/m07-deviation-live.png)

![反馈化控制 · 方案重制与评价工作台](docs/assets/m07-workbench-plan.png)

![可视化呈现 · 方法页](docs/assets/m08.png)

![可视化呈现 · 四类信息与 21 种图形](docs/assets/m08-charts.png)

![可视化呈现 · 图表选型工作台](docs/assets/m08-workbench.png)

![可视化呈现 · 视觉编排工作台](docs/assets/m08-workbench-layout.png)

![可视化呈现 · 印象留存与一页式总览](docs/assets/m08-workbench-impression.png)

![K-APA 智能流程自动化平台页](docs/assets/kapa.png)

![RPA 技术页](docs/assets/rpa.png)

![SWM 本体工作台 · 本体库 / 网络图 / Protégé 式节点编辑器](docs/assets/onto-studio.png)

![SWM 本体工作台 · 实体浏览器位于左侧 Tab，点击实体同步聚焦画布](docs/assets/onto-entity-focus.png)

![SWM 本体工作台 · 网络图节点搜索与命中高亮](docs/assets/onto-graph-search.png)

![SWM 本体工作台 · 公理编辑：直接维护与推导来源](docs/assets/onto-axiom-editor.png)

![信息本体网 · 社会世界模型词表](docs/assets/info-ontology.png)

![信息本体网 · 完整路径总表](docs/assets/info-ontology-paths.png)

![信息实体库 · 九类本体资产总览](docs/assets/info-entity.png)

![信息实体库 · 区县以下区划检索](docs/assets/info-entity-table.png)

![模块占位页](docs/assets/module.png)

移动端自动降级：DKE / SWM 两张入口卡平铺为一行（`≤400px` 逐张纵向平铺），商务闭环横向滑动，全宽生产闭环在 `≤1200px` 切换为纵向五环节列表；底部 toolbar 保持固定并自动收拢为指标条，顶部仅保留首页入口。

<img src="docs/assets/mobile.png" alt="移动端首页" width="320">

---

## 三、页面与接口

| 路径 | 说明 |
| --- | --- |
| `/` | 首页驾驶舱 |
| `/module/{code}` | 模块页（默认占位页，可被同名模板覆盖） |
| `/dke` | 初始化就绪 · 项目工作台（可用 `?project=<id>` 选择项目） |
| `/dke/library` | 预置构件中心 · 十八库资产地图（可用 `?project=<id>` 查看项目覆盖） |
| `/settings`、`/settings/llm` | 模型设置 · 统一的大模型 API 接入配置页（顶部导航「模型设置」） |
| `/sitemap` | 站点地图与开发入口 |
| `/architecture` | 307 跳转至平台架构模块 |
| `/swm` | 307 跳转至 SWM 本体模块 |
| `/api/docs` | Swagger 交互文档 |
| `/api/health` | 健康检查 |
| `/api/groups` | 全部分组 |
| `/api/modules?group=methods` | 模块列表，可按分组过滤 |
| `/api/modules/{code}` | 单个模块详情 |
| `/api/stats` | 平台统计与访问量 |
| `GET /api/settings/llm` | 读取平台共享的大模型配置：服务商、Base URL、模型、生成参数、掩码 Key、来源与生效范围；不返回明文 Key |
| `PUT /api/settings/llm` | 保存共享配置；`api_key` 留空保留原值，`clear_key: true` 清除已保存的 Key，校验不通过返回 400 / 422 |
| `POST /api/settings/llm/test` | 测试连通性；不带请求体测试已保存配置，带表单字段则只测试草稿、不写入 SQLite；未配置返回 400，上游失败返回 502 |
| `/api/m01/config` | 读取 / 保存 m01 大模型配置（Key 掩码） |
| `/api/m01/stage` | m01 四环节生成（支持强制内置样例） |
| `/api/m02/config` | 读取 / 保存 m02 大模型配置（与 m01 共用，Key 掩码） |
| `/api/m02/stage` | m02 四步标引生成：形式标注 / 内容标注 / 关系指引 / 本体库组装 |
| `/api/m02/sample-material` | m02 内置示例素材（冬虫夏草采集管理） |
| `/api/m03/config` | 读取 / 保存 m03 大模型配置（与 m01 共用，Key 掩码） |
| `/api/m03/stage` | m03 四环节生成：信息分类 / 数据分类与映射 / 技术选型 / 参数要求 |
| `/api/m03/sample-brief` | m03 内置示例任务（鲜虫草温湿度监管） |
| `/api/m04/config` | 读取 / 保存 m04 大模型配置（与 m01 共用，Key 掩码） |
| `/api/m04/stage` | m04 四环节生成：实例统计 / 实例分析 / 类分析 / 业务模型 |
| `/api/m04/sample-material` | m04 内置事件素材与实例素材（疫苗监管案例） |
| `/api/m05/config` | 读取 / 保存 m05 大模型配置（与 m01 共用，Key 掩码） |
| `/api/m05/stage` | m05 四步生成：指标群 / 数学模型 / 算法设计 / 求解与校验 |
| `/api/m05/sample-material` | m05 内置示例素材与算例参数（农民工参保率案例） |
| `/api/m06/config` | 读取 / 保存 m06 大模型配置（与 m01 共用，Key 掩码） |
| `/api/m06/stage` | m06 四步生成：需求与资源 / 模板设计 / 内容与赋值 / 指令设计 |
| `/api/m06/sample-material` | m06 内置任务素材与实体素材（危化品风险预警案例） |
| `/api/m07/config` | 读取 / 保存 m07 大模型配置（与 m01 共用，Key 掩码） |
| `/api/m07/stage` | m07 四环节生成：偏离判断 / 偏离归因 / 方案重制与评价 / 重新监测 |
| `/api/m07/sample-material` | m07 内置监测、归因、方案与再监测素材（藏药药品抽检案例） |
| `/api/m08/config` | 读取 / 保存 m08 大模型配置（与 m01 共用，Key 掩码） |
| `/api/m08/stage` | m08 四环节生成：信息要素结构化 / 图表选型 / 视觉编排 / 印象留存 |
| `/api/m08/sample-material` | m08 内置新知识信息、图表约束、场地与标识素材（藏药监管平台案例） |
| `/api/dke/catalog` | 初始化就绪目录：十八库、七元范式、四项基础能力与默认必需库 |
| `/api/dke/overview` | 初始化就绪总览（项目数、已放行数、首页示例入口） |
| `/api/dke/projects`、`POST /api/dke/projects` | 项目列表与新建项目（四全底图、目标用户、任务边界、必需库） |
| `/api/dke/projects/{id}`、`PATCH` | 项目详情、两本账、阻塞项、生命周期与快照；更新范围或必需库 |
| `POST /api/dke/projects/{id}/resources`、`PATCH /api/dke/resources/{rid}` | 手工登记资源（待核验）；核验通过／退回／撤回。样例条目核验返回 409 |
| `POST /api/dke/projects/{id}/knowledge`、`PATCH /api/dke/knowledge/{kid}` | 手工登记七元主题知识（待核验）；核验／退回／撤回。样例候选不可核验 |
| `POST /api/dke/projects/{id}/actors`、`PATCH /api/dke/actors/{aid}` | 登记自然人或数字角色；核验自然人的能力证据、数字人的模型与知识绑定说明 |
| `POST /api/dke/projects/{id}/import/m01` | 保存 m01 当前环节结果：全部服务端留痕；`execute` 的 records 进入资源候选，按体裁映射并去重 |
| `POST /api/dke/projects/{id}/import/m02` | 保存 m02 已完成环节结果：服务端留痕；从内容／关系／本体输出抽取可归入七元的知识候选并去重 |
| `POST /api/dke/projects/{id}/snapshots` | 就绪门禁：两轴全部通过才可由责任人批准，冻结带 SHA-256 摘要的不可变基线快照；否则 409 并返回阻塞项 |
| `/api/skills/*` | Skill 列表、新建、详情、更新、启停、复制、导出、删除；详情含阶段指令与字段契约 |
| `/api/skill-projects/domains` | 领域模板摘要（银行对公信贷、医院心血管慢病、制造设备预测性维护） |
| `/api/skill-projects/*` | 设计项目：领域创建、阶段读取/保存、重命名/删除；`/document` 与 `/export/document` 输出 Markdown；`/ontology` 与 `/export/ontology.ttl` 输出 OWL/Turtle；`/stages/{key}/draft` 智能体起草建议（不自动保存） |
| `/api/agent/*` | 全局智能体：`meta` 模块上下文、`history` 分模块记忆、`chat` / `chat/stream`、`config` / `config/test`；本体智能体 `/api/ontology/agent/*` 保持独立 |
| `/api/design/*`（兼容保留） | 旧版产品设计工作台：指南目录、项目与 50 项底稿、5.1 矩阵标定、内部/双线评审、用户确认、不可变发布、设计变更、报告预览与导出；页面已不再使用，见 [产品设计工作区](docs/产品设计工作台.md) |
| `/api/ontology/list` | 本体列表与统计 |
| `/api/ontology/{id}` | 读取 / 保存 / 删除本体 |
| `/api/ontology/import` | 导入 OWL/XML（Protégé）、RDF/XML、Turtle 或 SWM JSON 本体（按内容自动识别） |
| `/api/ontology/{id}/export?format=rdfxml` | 导出本体（rdfxml / turtle / json） |
| `/api/ontology/analyze` | 草稿公理推导与完整性校验（不落库） |
| `/ontology/swm-social-world.owl` | 挂载的核心本体 OWL（RDF/XML），另有 `.ttl` / `.json` |
| `/ontology/swm-vocabulary.owl` | 挂载的十三层全量词表 OWL（13,632 个概念类），另有 `.ttl` |
| `/api/info-entity/meta` | 信息实体库 9 个数据集总览与筛选分面 |
| `/api/info-entity/tree/{key}` | 树形数据集完整节点数组（词典 / 行业 / 市场监管） |
| `/api/info-entity/node/{key}/{id}` | 树节点详情、祖先链与定义 |
| `/api/info-entity/search/dictionary?q=` | 词典名称、备注与定义全文检索 |
| `/api/info-entity/rows/{key}` | 明细表分页、关键词与筛选查询 |
| `/api/info-entity/hierarchy` | 政府侧 / 市场侧层级链 |
| `/api/info-ontology` | 社会世界模型词表完整树与统计 |
| `/api/info-ontology/summary` | 词表统计摘要（层级 / 分支 / 路径） |

模块编码共 36 个（新增 `skills` 技能管理），完整清单见 [docs/页面清单.md](docs/页面清单.md)。

---

## 四、目录结构

```text
swm/
├─ app/
│  ├─ main.py              # FastAPI 入口、中间件、异常页
│  ├─ config.py            # 站点常量与环境变量
│  ├─ content.py           # 内容源（分组/模块/首页文案/环形布局/项目指标）
│  ├─ db.py                # SQLite 建表、同步、查询、访问统计
│  ├─ templating.py        # Jinja2 环境
│  ├─ routers/
│  │  ├─ pages.py          # 首页、模块页、站点地图
│  │  ├─ dke.py            # 初始化就绪 API（项目、两本账、成果导入、快照）
│  │  ├─ api.py            # JSON API
│  │  ├─ m01.py            # 形式化搜集工作台 API
│  │  ├─ m02.py            # 主题化标引工作台 API
│  │  ├─ m03.py            # 逻辑化存储工作台 API
│  │  ├─ m04.py            # 关联化分析工作台 API
│  │  ├─ m05.py            # 数量化计算工作台 API
│  │  ├─ m06.py            # 结构化表达工作台 API
│  │  ├─ m07.py            # 反馈化控制工作台 API
│  │  ├─ m08.py            # 可视化呈现工作台 API
│  │  ├─ info_ontology.py  # 社会世界模型词表 API
│  │  ├─ ontology.py       # 本体工作台 API（CRUD / 导入导出 / 分析）
│  │  ├─ ontology_agent.py # 本体智能体 API（配置 / 样例 / 插入当前本体库）
│  │  ├─ skills.py         # Skill 管理、Skill 驱动的设计项目、文档与 TTL 导出
│  │  ├─ settings.py       # 模型设置 API（共享配置读取 / 保存 / 草稿连通性测试）
│  │  └─ agent.py          # SWM 全局智能体：meta / history / chat(SSE) / config
│  ├─ services/
│  │  ├─ llm.py            # OpenAI 兼容大模型客户端与配置
│  │  ├─ dke_readiness.py  # 初始化就绪：十八库目录、就绪计算、核验、导入与基线快照
│  │  ├─ formal_collection.py  # 四环节提示词、校验与内置样例
│  │  ├─ thematic_indexing.py  # m02 四步提示词、校验与内置样例
│  │  ├─ logical_storage.py    # m03 四环节提示词、校验与内置样例
│  │  ├─ relational_analysis.py # m04 四环节提示词、校验与内置样例
│  │  ├─ quantitative_computation.py # m05 四步提示词、校验与内置样例
│  │  ├─ structured_expression.py # m06 四步提示词、校验与内置样例
│  │  ├─ feedback_control.py  # m07 四环节提示词、校验与内置样例
│  │  ├─ visual_presentation.py # m08 四环节提示词、校验与内置样例
│  │  ├─ vocabulary.py     # 词表 JSON 读取与统计缓存
│  │  ├─ ontology.py       # 本体存储、默认本体种子、导入导出编排
│  │  ├─ ontology_agent.py # DeepSeek Harness 无头运行时、Prompt、草案清洗合并与写库
│  │  ├─ skills.py         # 内置 Skill 种子、定义校验、CRUD/复制/导出
│  │  ├─ design_domains.py # 三个可修改领域示例模板
│  │  ├─ design_studio.py  # 设计项目、六阶段保存/进度、Markdown、导出编排
│  │  ├─ design_ttl.py     # 设计模型 → OWL 2 Turtle（仅标准库）
│  │  ├─ global_agent.py   # 全局智能体上下文/记忆/提示词/本地导览/阶段起草
│  │  ├─ ontology_artifacts.py # 读取生成的默认本体与 OWL 挂载清单
│  │  └─ owl.py            # 轻量 OWL/XML / RDF/XML / Turtle 解析、序列化与公理推导
│  ├─ templates/
│  │  ├─ base.html         # 全局骨架（粒子、页头、页脚）
│  │  ├─ index.html        # 首页
│  │  ├─ dke.html          # 初始化就绪：项目工作台 / 预置构件中心
│  │  ├─ placeholder.html  # 模块空白页
│  │  ├─ sitemap.html
│  │  ├─ 404.html
│  │  ├─ partials/         # header / footer / macros / global_agent
│  │  └─ modules/          # 可选：模块页面模板（覆盖占位页）
│  │     ├─ m01.html       # 形式化搜集业务页
│  │     ├─ m02.html       # 主题化标引业务页
│  │     ├─ m03.html       # 逻辑化存储业务页
│  │     ├─ m04.html       # 关联化分析业务页
│  │     ├─ m05.html       # 数量化计算业务页
│  │     ├─ m06.html       # 结构化表达业务页
│  │     ├─ m07.html       # 反馈化控制业务页
│  │     ├─ m08.html       # 可视化呈现业务页
│  │     ├─ kapa.html      # K-APA 智能流程自动化平台页
│  │     ├─ rpa.html       # RPA 技术页
│  │     ├─ info-ontology.html # 信息本体网 · 社会世界模型词表
│  │     ├─ design.html    # Skill 驱动的简洁产品设计工作区
│  │     ├─ skills.html    # 技能管理
│  │     └─ swm-ontology.html # SWM 本体工作台
│  └─ static/
│     ├─ css/theme.css     # 设计令牌、页头页脚、通用组件
│     ├─ css/home.css      # 首页
│     ├─ css/page.css      # 模块页、站点地图、404
│     ├─ css/m01.css       # 形式化搜集页
│     ├─ css/m02.css       # 主题化标引页
│     ├─ css/m03.css       # 逻辑化存储页
│     ├─ css/m04.css       # 关联化分析页
│     ├─ css/m05.css       # 数量化计算页
│     ├─ css/m06.css       # 结构化表达页
│     ├─ css/m07.css       # 反馈化控制页
│     ├─ css/m08.css       # 可视化呈现页
│     ├─ css/dke.css       # 初始化就绪、首页入口与 m01/m02 桥接栏
│     ├─ css/kw.css        # K-APA / RPA 产品页
│     ├─ css/info-ontology.css # 信息本体网 · 词表
│     ├─ css/ontology.css  # 本体工作台：表单、树、模态框、画布等通用组件
│     ├─ css/ontology-studio.css # 本体工作台：本体库 / 网络图 / 节点编辑 / 智能体布局
│     ├─ css/design-studio.css # 产品设计六阶段工作区
│     ├─ css/skills.css    # 技能管理
│     ├─ css/global-agent.css # 全局智能体悬浮入口与面板
│     ├─ js/particles.js   # 粒子背景
│     ├─ js/app.js         # 入场动画、访问统计
│     ├─ js/collapse.js    # 模块页知识内容两级折叠（整块默认收起、按章节展开）
│     ├─ js/ring-net.js    # 历史八方法中心网络动效（首页已不再引用）
│     ├─ js/commerce-net.js # 商务闭环横向网络背景
│     ├─ js/brand-cube.js  # 左上角品牌魔方 + 生产闭环中心放大魔方（同一套渲染）
│     ├─ js/dke.js         # 初始化就绪页面交互（新建、登记、核验、放行）
│     ├─ js/dke-bridge.js  # m01/m02 保存到项目的桥接层
│     ├─ js/m01.js         # 工作台状态机、大模型配置、导出、保存到项目
│     ├─ js/m02.js         # 标引工作台状态机、配置、三元组图谱与导出
│     ├─ js/m03.js         # 映射工作台状态机、配置、CSV 导出
│     ├─ js/m04.js         # 分析工作台状态机、配置、报告导出
│     ├─ js/m05.js         # 计算工作台状态机、配置、参保率算例与导出
│     ├─ js/m06.js         # 表达工作台状态机、配置、正文预览与报告导出
│     ├─ js/m07.js         # 控制工作台状态机、配置、偏离算例、CSV 与报告导出
│     ├─ js/m08.js         # 呈现工作台状态机、配置、词云与大屏模拟、四类图形、规范导出
│     ├─ js/kw.js          # 产品页标签页与产品动画播放控制
│     ├─ js/info-ontology.js # 词表树、检索、路径总表
│     ├─ js/ontology.js    # 本体编辑、语义网络、导入导出
│     ├─ js/design-studio.js # 设计工作区交互（阶段表单、自动保存、预览、起草建议）
│     ├─ js/skills.js      # Skill 列表/详情/新建编辑 JSON/启停复制删除
│     ├─ js/global-agent.js # 全局智能体：模块上下文、分模块记忆、SSE、设置
│     ├─ js/home.js        # 预留：信息面板联动（当前首页未引入）
│     ├─ img/m06/          # m06 案例配图（简报模板、法律草案、工程链路）
│     ├─ img/m08/          # m08 案例配图（词云、图像谱系、思维指南、三环节、大屏）
│     ├─ img/kw/           # K-APA / RPA 产品页配图与产品动画
│     └─ img/logo.svg      # 金智维 Logo
├─ data/swm.db             # 运行时自动生成（不纳入版本管理）
├─ data/ontology/          # 生成的 SWM 本体：swm-social-world.{json,owl,ttl}、swm-vocabulary.{owl,ttl}、manifest.json
├─ skills/product-design/  # 内置产品设计 Skill：SKILL.md（方法指令）+ skill.json（六阶段字段契约）
├─ docs/                   # 开发文档、设计规范、页面清单、需求对照
├─ scripts/new_page.py     # 生成模块空白模板
├─ scripts/import_vocab.py  # 解析词表 Excel 页签 1 → data/vocab/swm_vocab.json
├─ scripts/build_swm_ontology.py # 由词表词典生成 SWM 本体与 OWL 挂载文件
├─ scripts/capture_swm_ontology.py # 本体工作台截图与浏览器自检
├─ scripts/capture_design_studio.py # 设计/技能/全局智能体真实浏览器端到端验收与截图
├─ tests/test_smoke.py     # 冒烟测试
├─ requirements.txt
├─ run.ps1 / run.bat
└─ README.md
```

---

## 五、开发文档

| 文档 | 内容 |
| --- | --- |
| [开发文档](docs/开发文档.md) | 架构、数据模型、新增页面、API、部署与排错 |
| [智能体开发说明](docs/智能体开发说明.md) | 全局智能体架构、模块上下文扩展、分模块记忆、SSE、配置安全、受控动作与新模块接入步骤 |
| [产品设计工作区与 Skill 管理](docs/产品设计工作台.md) | Skill 源包、六阶段字段、领域模板、文档与 OWL/TTL 映射、管理 API |
| [本体工作台与智能体](docs/本体工作台与智能体.md) | SWM 本体工作台与专用本体智能体 |
| [设计规范](docs/设计规范.md) | 色彩、字体、组件、动效、响应式、可访问性 |
| [页面清单](docs/页面清单.md) | 36 个模块的路由、编码、分组与状态 |
| [需求对照](docs/需求对照.md) | 8 项需求与实现位置逐条对照 |

### 重新导入词表数据

信息本体网读取 `data/vocab/swm_vocab.json`。源 Excel 更新后重新解析即可，服务无需重启：

```powershell
python -m pip install openpyxl
python scripts/import_vocab.py
# 可选：--source "D:\path\to\词表.xlsx" --out data\vocab\swm_vocab.json
```

解析规则：按 13 个层级列自上而下还原纵向合并单元格的父子关系；连续重复名称合并为同一节点；
单元格中的 `// 注解`、`（详见表 X）` 与换行说明拆分为词义注解；空行与只重复上一行的数据行不计入路径。

### 重新生成 SWM 本体与挂载 OWL

`/module/swm-ontology` 的默认本体、`data/ontology/` 下挂载到 `/ontology` 的 OWL 文件都由同一份 Excel 生成；页面可通过「查看 OWL 源码」「导出」打开或下载当前本体库：

```powershell
python scripts/build_swm_ontology.py
# 可选：--source "D:\path\to\词表词典.xlsx" --out-dir data\ontology
# 只生成核心本体（跳过 13,632 类的全量词表 OWL）：--skip-vocabulary
```

生成规则：

1. 核心本体取词典前五层（201 个概念类），构成社会世界模型 → 社会底图 / 任务范式 / 信息表达；
   词表前五层中的粒度阶梯（门类 / 大类、中央、总部、省级 / 地级）不作 `subClassOf` 处理，
   改由表 1（门类 20 + 大类 97）、表 2 市场监管（138 个领域）、表 3（政府侧 6 + 市场侧 8 级）、
   表 4（省级行政区 34 个个体）展开。
2. 每条概念保留词表编码、原始名称、备注与完整定义；核心本体附带 12 条关系、6 个数据函数与 7 条互斥公理。
3. 输出 `data/ontology/swm-social-world.{json,owl,ttl}`、`swm-vocabulary.{owl,ttl}` 与 `manifest.json`，
   由 FastAPI 挂载到 `/ontology`；重新生成后内置本体按产物签名自动重建（`app_settings.ontology_seed_signature`），
   用户新建的本体与在页面上的编辑不会被覆盖。

### 本体智能体（DeepSeek Harness）

「本体智能体」的推理运行时是本机安装的 **DeepSeek Harness**（`dsh --profile headless` 加临时 profile patch），不是页面内置的规则抽取或假回退。服务端只把模型输出当作待校验的 JSON 草案：先做标识清洗、父类 / 定义域 / 值域标签解析、已有标识去重与数据类型归一，再通过现有 OWL 规范化写入 SQLite。

- **模型设置**：智能体弹窗右上角「模型设置」可填写 OpenAI 兼容的 Base URL、模型 ID 与 API Key；API Key 仅写不读，保存在 `app_settings`（`ontology_agent.*`）。未填写专用 Key 时沿用平台 `llm.*` 配置；也可用 `SWM_ONTOLOGY_AGENT_API_KEY`、`SWM_ONTOLOGY_AGENT_TIMEOUT` 环境变量。
- **运行时定位**：默认使用 Windows 打包安装的 `DeepSeek Harness.exe`（`ELECTRON_RUN_AS_NODE=1` 运行安装目录内的 `lib/bin.js`）；可用 `SWM_DSH_NODE_EXECUTABLE`、`SWM_DSH_INSTALL_DIR`、`SWM_DSH_HOME` 覆盖。独立 DSH home 与工作目录位于 `data/ontology-agent/`。
- **样例**：内置「智慧医院 · 慢病全程管理」一段话、「电商订单 · 数据结构」嵌套 JSON、「科研项目 · 二维表」CSV 三个样例，点击即可载入编辑。
- **安全边界**：临时 patch 关闭了工具调用行，Key 仅通过子进程环境变量 `SWM_AGENT_API_KEY` 传递，不写入 patch 文件、命令行、日志或浏览器存储；智能体只新增实体，不修改或删除已有内容。
- **验证**：`tests/test_ontology_agent.py` 用桩运行时覆盖清洗合并、配置脱敏、API 写入与错误路径；另已在本机用真实 DeepSeek API 经 DeepSeek Harness 完成连通性、空库插入与界面端到端验证。

### 新增一个模块页面（三步）

```powershell
# 1. 生成空白模板
python scripts/new_page.py ontology-tool

# 2. 编辑 app/templates/modules/ontology-tool.html

# 3. 刷新 http://127.0.0.1:8000/module/ontology-tool
```

模板可用上下文：`module`、`group`、`siblings`、`prev_module`、`next_module`、`stats`。
无需修改路由、数据库或导航。

若模板沿用「方法知识 → 工作台」的分段，给中间的知识 `<section>` 加上 `data-collapse`
（不要加在工作台 section 上）：`js/collapse.js` 会把这些 section 收进一个默认折叠的
「知识内容」区块，展开整块后仍按章节二级折叠，工作台因此紧跟知识之后；
锚点、全部展开 / 收起与打印展开均自动可用。

---

## 六、测试

```powershell
python -m pytest tests -q
```

覆盖首页关键内容、36 个模块路由、404、站点地图、重定向、API、静态资源；包括初始化就绪、本体工作台与本体写入 API、旧设计工作台接口、Skill 管理与设计工作区、全局智能体模块记忆。当前 **77 passed, 85 subtests passed**。真实浏览器端到端验收与截图见 `scripts/capture_swm_ontology.py`、`scripts/capture_design_studio.py`，报告与图片在 `data/_shots/`（不入库）。

---

## 七、初始化就绪（第一阶段已实现）

这一层是把《领域知识工程初始化条件》从说明书变为系统运行态的最小实现。原稿与既有 SWM 词表、本体、信息实体库均不被替换；新业务记录单独存于 `data/swm.db` 的 `dke_*` 表。

### 7.1 打开与体验

1. 启动后访问首页，八法环下方新增「初始化就绪」入口，顶部导航新增同名入口；直接地址为 <http://127.0.0.1:8006/dke>。
2. 首次启动会自动建一个明确标注的 **示例项目**：公平竞争审查 · 初始化试点（示例）。它只有四全底图和任务边界，**没有任何已核验证据**；页面显示「范围已明确」与 4 项阻塞，就绪分不虚高。
3. 点「新建项目」，填写真实项目范围并勾选试点必需库（至少 1 个）。
4. 在项目工作台向下：预置信息资源（客体账·十八库）→ 主题知识库（七元覆盖）→ 领域知识工程师（主体账）→ 工作台运行留痕。
5. 进入 `/module/m01` 或 `/module/m02`，在工作台桥接栏选择目标项目，生成结果后点击结果工具栏的「保存到项目」：
   - m01 所有环节留痕；第 04 步「任务执行与检验」的 `records` 自动成为资源候选；按体裁可映射到领导指示库、党的文献库、法律法规库等，未识别时归入政策措施库。
   - m02 已生成的形式／内容／关系／本体结果全部留痕；内容标注的 `system`、关系三元组可归入七元的 `tail_element`、通用本体根名称（如“政务系统”映射主动系统）会抽取为知识候选。不能归入七元的输出仍保留运行 JSON，不强行贴标签。
6. 回到项目工作台：待核验条目逐条「核验通过／退回」。资源可切回待审；知识条目按七元分布；主体档案按自然人和数字角色核验。
7. 两轴全绿后，就绪门禁出现批准表单；批准后冻结基线快照（SHA-256 摘要），项目进入「已放行」。

### 7.2 就绪规则（当前实现）

| 轴 | 检查项 | 正式放行口径 |
| --- | --- | --- |
| 范围 | 行业、领域、层级、区域、目标用户、任务边界 | 全部有值 |
| 客体·预置资源 | 试点必需库被有效覆盖 | 每个必需库至少有 1 条 `verified` 且非内置样例的资源条目 |
| 客体·主题知识 | 七元主题知识覆盖 | 主动系统、对象系统、问题驱动、目标约束、事实激活、知识制导、任务赋值均有已核验、非样例知识条目 |
| 主体·自然人 | 四项基础能力并集 | 至少 1 位已核验自然人，且能力并集覆盖需求还原、情报整编、知识萃取、逻辑呈现；无能力者不可核验 |
| 主体·数字人 | 数字角色及绑定 | 至少 1 个已核验数字角色，且填写模型／知识版本／工具边界说明；空绑定不可核验 |

**诚实性约束**：来自未配置模型回退或「内置样例」的结果 `source=sample`，在导入时 `is_sample=1`；可保存、可查看、可退回，但核验接口返回 `409`，绝不计入正式就绪。只有真实模型输出（或手工登记）经责任人核验后才计数。手工登记与测试占位数据同样需要人工确认真实性。

### 7.3 数据与实现

- 新增表：`dke_projects`、`dke_resource_items`、`dke_knowledge_items`、`dke_actors`、`dke_runs`、`dke_snapshots`。均在 `app/db.py` 的幂等 SCHEMA 中，已有数据库重启自动补建，不删旧数据。
- 核心逻辑：`app/services/dke_readiness.py`；API：`app/routers/dke.py`；页面：`app/templates/dke.html`；样式与脚本：`app/static/css/dke.css`、`dke.js`、`dke-bridge.js`。
- 页面由服务端渲染，JS 只负责调用 API 并刷新；`localStorage` 仅保留工作台草稿和最近项目选择，不再是这些成果的唯一存储。
- 样例去重：同一项目、方法、环节、结果数据指纹唯一；重复保存同结果不会重复生成候选条目或运行记录。
- 可运行的完整验收路径见 `tests/test_smoke.py` 的 `test_dke_*`；真实浏览器驱动验收另见 `docs/初始化就绪第一阶段实施说明.md`。

### 7.4 本阶段边界（未冒充已完成）

- 未实现真实爬虫、PDF/OCR 解析、向量检索、对象存储、鉴权与多租户；目前资源以结构化元数据登记／工作台导入为主。
- m01 仍以模型生成或内置样例为主，尚未直接对接十八库真实全量馆藏；信息实体库仅作为既有底座被引用，不在此阶段被重写。
- m02 候选的七元归类是确定性的轻量映射；更高质量的领域本体发布、实例级查询与推理仍属后续。
- 需求还原、逻辑呈现专窗、动态反馈飞轮、模板／指令版本化尚未实现；本阶段交付的是项目、两本账、候选入库、核验、门禁与快照。
- 单机演示没有账号体系，「批准人」是登记文本而非认证身份；不能把它当作生产审计或真实业务核验。

---

## 八、版权

© 2026 金智维人工智能股份有限公司 · 保留所有权利

本演示程序仅用于方案展示与后续开发脚手架，Logo 与品牌素材版权归金智维所有。
