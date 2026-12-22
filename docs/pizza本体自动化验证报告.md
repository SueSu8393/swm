# Pizza 本体工作台自动化验证报告

验证日期：2026-12-21  
验证对象：<http://127.0.0.1:8006/module/swm-ontology>  
最终交付文件：`C:\Users\einst\Desktop\本体\pizza.owl`（RDF/XML，34,784 bytes，SHA-256 `f6b7480bb70a5da65efb974d69f79b7525929b3caba76e29a1405d384f3479ff`）

## 一、结论

1. **工作台可行**：真实浏览器在 `1680×1050` 打开页面、切换本体库、读取元素统计、导出 RDF/XML 均成功，控制台和页面错误为 0。导出文件名就是 `pizza.owl`，内容可由 RDFLib 和平台自身重新解析。
2. **原文件结构不完整**：原文件是 Protégé OWL/XML，只有 31 个概念类、6 个对象属性、9 条限制；没有数据属性、没有个体，全部实体没有标签和中文定义，对象属性没有定义域/值域，另有一对逆属性缺失、3 个标识拼写错误。原文件已备份到 `data/pizza-e2e/pizza.original.owl`。
3. **已补充并写回**：最终 `pizza.owl` 是通过页面「导出 → RDF/XML」真实下载、校验后写回的版本。结构上五类要素齐全：**32 个概念类、6 个对象属性、5 个数据属性、10 个个体、14 条类限制**；全部实体有中文标签和定义，6/6 对象属性有端点且逆属性成对，校验提示 0，Skill 就绪度 **95/100 卓越**。
4. **新 Skill 有效，但不能代替建模者终审**：它在真实模型模式下用约 14 秒一次通过，自动补齐 37 个实体的 88 个字段，把原文件从 **26 → 80（+54）**，并另存 `pizza-v1`，没有直接覆盖原库。它擅长标签、定义、端点和逆属性的初稿；但把 `hasIngredient` 的值域误收窄为顶料、在一条定义里提到本体中不存在的「培根」，且没有主动补数据属性、个体和缺失的披萨限制。这些已人工修正。
5. **顺带修复一个真实往返缺陷**：平台重导入自己导出的个体对象断言时，曾把断言再复制成「自定义公理」；现已修复并加回归测试，最终文件在真实服务上重导入后统计仍为 0 条多余公理。

## 二、文件前后对照

| 指标 | 原 Desktop 文件 / 原 `pizza` 库 | Skill 原始交付 `pizza-v1` | 人工补充后的最终 `pizza` |
| --- | ---: | ---: | ---: |
| 序列化格式 | OWL/XML，10,116 bytes | 库内模型 | RDF/XML，34,784 bytes，354 triples |
| 概念类 | 31 | 31 | **32** |
| 对象属性 | 6 | 6 | **6**（3 对逆属性，6/6 完整） |
| 数据属性 | 0 | 0 | **5** |
| 个体 | 0 | 0 | **10** |
| 类限制 Restrictions | 9 | 9 | **14** |
| 可推导公理 | 47 | 61 | **148** |
| 模型校验提示 | 37 | 0 | **0** |
| 概念类中文标签 / 定义 | 0/31，0/31 | 31/31，31/31 | **32/32，32/32** |
| 对象属性中文标签 / 定义 / 定义域 / 值域 | 全 0/6 | 全 6/6 | **全 6/6** |
| Skill 就绪度 | 26 待完善 | 80 良好 | **95 卓越** |

说明：最终文件保留 `custom_axioms = 0`，148 条公理由结构化字段统一推导，避免手写公理与字段两份真相。95 分未满的原因是「层次连通度」启发式只统计**直接**出现在属性端点中的 4/32 个类；其余类通过父类继承端点，并非缺少标签、定义或关系。

## 三、原来缺什么，补了什么

### 1. 元数据

- 原名 `pizza`、占位 IRI `…/untitled-ontology-14`、描述与版本为空。
- 最终：名称 `Pizza 披萨本体`、IRI `https://ontology.kingsware.cn/pizza`、前缀 `pizza`、版本 `1.1.0`，补充领域范围与用途说明。

### 2. 概念类与层次

- 全部 32 个概念类补充中文 `rdfs:label` 与 `rdfs:comment`，消除空标签/空定义。
- 修正原文件中的标识拼写：`PIzzaTopping → PizzaTopping`、`PapperTopping → PepperTopping`、`ParmezanTopping → ParmesanTopping`，并同步更新父子关系、属性端点和限制填充类。**若外部系统按旧 IRI 引用过拼错的类，需要同步迁移。**
- 新增公共父类 `PizzaComponent 披萨组成要素`，让 `PizzaBase` 与 `PizzaTopping` 都成为它的子类；这使通用关系 `hasIngredient` 的值域有合法的共同上位类，同时保持披萨与组成要素互斥。
- 补充不相交公理：披萨 ↔ 组成要素、饼底 ↔ 顶料，以及奶酪/肉类/海鲜/蔬菜四个顶料大类两两不相交（8 组、双向 16 条）。

### 3. 对象属性

- 6 个对象属性全部补充中文标签、定义、定义域、值域：`hasIngredient / isIngredientOf`、`hasBase / isBaseOf`、`hasTopping / isToppingOf`。
- 修正并闭合三对逆属性，端点严格互换；`hasIngredient.domain = Pizza`、`range = PizzaComponent`，其子属性 `hasBase` 指向 `PizzaBase`、`hasTopping` 指向 `PizzaTopping` 与上位属性兼容。
- `hasBase` 标为函数式 Functional，`isBaseOf` 标为逆函数式 InverseFunctional，表达「一个披萨恰有一个饼底」。

### 4. 数据属性（原来完全没有）

| 标识 | 中文标签 | 定义域 | 值域 | 特征 |
| --- | --- | --- | --- | --- |
| `hasName` | 名称 | Pizza | `xsd:string` | Functional |
| `hasMenuPrice` | 菜单价格 | Pizza | `xsd:decimal` | Functional |
| `hasCalorieValue` | 热量值 | Pizza | `xsd:integer` | Functional |
| `isVegetarian` | 是否素食 | Pizza | `xsd:boolean` | Functional |
| `hasSpicinessLevel` | 辣度等级 | Pizza | `xsd:integer` | Functional |

### 5. 个体（原来完全没有）

新增 10 个**合成样例个体**：3 个披萨样例（玛格丽特、美式辣味、苏豪），2 个饼底样例（薄脆、厚底），5 个顶料样例（莫扎里拉奶酪、番茄、墨西哥辣椒、意式辣香肠、橄榄）。共 24 条对象断言、15 条带 `xsd` 数据类型的字面量断言，正反对象属性断言双向成对，用来验证类型、关系、数据类型与往返。

> 样例中的价格、热量、素食/辣度布尔与整数均为**测试用合成值**，已在每个个体的定义以及属性定义中标明，不代表真实门店报价、营养检测或配方事实。

### 6. 类限制与公理

- `Pizza`：`hasBase exactly 1 PizzaBase`、`hasTopping some PizzaTopping`。
- `MargheritaPizza`：保留原 3 条（饼底 + 莫扎里拉 + 番茄）。
- `AmericanHotPizza`：原有 3 条基础上补 `hasBase some PizzaBase` 与 `hasTopping some PepperoniTopping`。
- `SohoPizza`：原有 3 条基础上补 `hasBase some PizzaBase`。
- 合计由 9 条增至 14 条。披萨品种配方限制属于领域建模判断，尤其 AmericanHot 的辣香肠成份，建议由业务方确认后再用于生产。

## 四、自动化过程与证据

环境：Windows、Python 3.13、Playwright 1.60 / Chromium 无头、RDFLib；真实服务 `127.0.0.1:8006`。自动化脚本在 `data/pizza-e2e/`。

1. **页面基线**（`ui_verify_export.py` 前半段及 Skill 脚本）：打开真实 URL，切换到 `pizza`，确认默认名称/统计/无重复 Skill 顶部入口，再在右下角唯一公共 SWM 智能体中点击预设「用 doc-review-loop 审阅当前本体」。
2. **真实 Skill 修订**（`run_skill_revise.py`）：同一页面点击「开始逐条修订与双检」，等待终态。第一轮 `or-fd7a7ba7b824`：12 个建模块、7 条规则预检；`engine=model`，`attempts=1`，返工 0 轮；交付独立库 `pizza-v1`，原 `pizza` 未被 Skill 修改。证据：`baseline-draft-session.json`、`baseline-final-session.json`、`02-skill-baseline-draft.png`、`baseline-final.png`。
3. **人工补充**（`enrich_pizza.py`）：以 Skill 交付的中文文本为初稿，纠正语义问题并补元数据、数据属性、个体、限制与不相交；生成 `enriched-model.json`。通过平台 API 保存到 `pizza`，真实 UI 刷新确认统计与实体浏览器数量，再从导出菜单真实下载 `pizza.owl`，用 RDFLib 解析后写回 Desktop。证据：`03-pizza-completed-workbench.png`、`04-pizza-entity-browser.png`、`exported-pizza.owl`。
4. **第二轮 Skill 复检**（`run_skill_revise.py pizza after-enrichment`）：`or-555b81f1eff0`，当前 `pizza` 渲染 17 个建模块、审阅前 **95/100 卓越**、规则预检 **0 条**，等待建模者按需手写批注，不伪造修订。证据：`after-enrichment-draft-session.json`、`after-enrichment-final.png`。
5. **往返**：平台自身对增强模型的 RDF/XML 与 Turtle 重新解析，四类实体数量与标签、定义、端点、逆属性、限制、类型、断言均一致，平台校验 0 条；最终 Desktop RDF/XML 经 RDFLib 解析为 354 triples，OWL 类型计数为 32 类 / 6 对象属性 / 5 数据属性 / 10 个体。真实服务重启后重新导入最终文件，统计为 `custom_axioms=0, axioms=148`，随后已删除临时导入库。

## 五、新加入 Skill 的实际效果评估

### 做得好的部分

- **入口统一**：页面无旧 `drl-banner` / `drl-open` 重复入口；公共智能体显示 `SKILL · doc-review-loop · 生效中`，模板确实挂进同一个 `#ga-panel`，宽度实测 `1480×910`，页面无横向溢出。
- **预检定位准确**：原文件识别出 `missing_class_label(31)`、`missing_class_comment(31)`、`missing_relation_label(6)`、`missing_relation_comment(6)`、`missing_relation_domain(6)`、`missing_relation_range(6)`、`missing_inverse(2)`，共 7 组批注，没有把缺失项误报成存在。
- **受控且可追溯**：只改授权字段；模型选择已有语义相反的 `hasIngredient ↔ isIngredientOf` 建立双向逆属性而不是乱造新关系；88 处改动均有 before → after；机械覆盖、facts、format、consistency、scope、原版 `check_coverage.py` 六项全 PASS；原件未改，干净副本另存。
- **结果大部分可直接用**：31 个类标签/定义与 6 个关系标签基本准确（如 Margherita/玛格丽特披萨、Jalapeño/墨西哥辣椒、ThinAndCrispy/薄脆饼底），把粗糙英文本体很快提升为可读中文模型。

### 暴露的短板（重要）

1. **把「全部通过」当成语义正确的风险**：模型给 `hasIngredient` 的值域选了 `PIzzaTopping`、`isIngredientOf` 的定义域也选了 `PIzzaTopping`；但其子属性 `hasBase` 的范围是 `PizzaBase`，饼底并非顶料。这是不严谨的过窄概括，然而内部一致性与「公理与一致性 15/15」仍满分。原因是现有四项自检只比对逆属性、同名标签、新增校验提示与改动归属，不检查子属性端点是否被上位属性覆盖。
2. **文字幻觉能穿过事实门禁**：`MeatTopping` 的定义出现本体里没有的「培根类肉类配料」，语句也不通顺。事实检查只验证字段授权与证据，不是逐句事实核验；最终必须人工读一遍。
3. **覆盖的是「已有元素的质量」，不是领域完整性**：没有针对「缺少数据属性」「没有个体」「具名披萨缺少必需限制」的预检类型；交付后属性规范度仍 0/15，层次连通度仅从 14 升到 14.6，说明了盲区。最终的数据属性、个体和 5 条新增限制是本次人工按建模经验补的，不是 Skill 自动产出。
4. **不能重命名标识**：拼写错误 `PIzzaTopping / PapperTopping / ParmezanTopping` 在原始交付中保留，最终由人工迁移并同步引用。这是刻意的作用域限制，不是故障，但用户需要知道。

**适用建议**：把该 Skill 当作本体审阅的首轮预检/标注/低风险文字修订助手，效果明显；交付前增加领域专家核对端点、限制与定义。若继续产品化，优先在一致性门禁补「子属性 domain/range 与上位属性兼容」检查，并为对象/数据属性完整性、个体断言一致性增加规则。

## 六、顺带修复的导入缺陷

- **现象**：把增强文件第一次重新导入平台时，四个数据/对象属性和个体统计正确，但 `custom_axioms` 变成 24，`axioms` 变成 172。检查发现 24 条全是 `imported-*` 的自定义公理，内容正是样例个体的 `hasBase / hasTopping / isBaseOf / isToppingOf` 对象断言。
- **原因**：`app/services/owl.py` 的 `model_from_triples` 已把对象/数据属性断言结构化放进 `individuals[].assertions`，随后生成「未知谓词自定义公理」时没有排除这些已建模的谓词，导致同一断言两份表达。
- **修复**：对个体主题，跳过已识别的对象属性/数据属性谓词，不再重复生成自定义公理。改动 5 行，未触及 Skill 核心服务。
- **回归**：`tests/test_ontology.py` 新增 `test_individual_assertions_roundtrip_without_duplicate_axioms`，覆盖 RDF/XML 与 Turtle 两条往返，含对象断言、反向对象断言和带 `xsd:string` 的字面量断言。
- **验证**：`pytest tests/test_ontology.py -q` → **16 passed, 3 subtests passed**；`pytest tests/test_ontology_review.py -q` → **10 passed**；最终 `pytest -q` → **99 passed, 97 subtests passed**。真实服务已重启加载修复（PID 14288），最终 `pizza` 仍持久化为 32/6/5/10、0 警告。

## 七、产物索引

| 产物 | 位置 |
| --- | --- |
| 最终交付本体 | `C:\Users\einst\Desktop\本体\pizza.owl` |
| 原文件备份（未修改） | `data/pizza-e2e/pizza.original.owl` |
| Skill 原始交付模型 | 运行中的本体库 `pizza-v1`；本地快照 `data/pizza-e2e/delivered-v1-model.json` |
| 增强后模型与生成文件 | `data/pizza-e2e/enriched-model.json`、`pizza-enriched.rdf.xml`、`pizza-enriched.ttl` |
| 浏览器导出原件 | `data/pizza-e2e/exported-pizza.owl` |
| 真实页面截图 | `01-pizza-before.png`、`02-skill-baseline-draft.png`、`baseline-final.png`、`03-pizza-completed-workbench.png`、`04-pizza-entity-browser.png`、`after-enrichment-final.png` |
| 自动化脚本 | `data/pizza-e2e/run_skill_revise.py`、`enrich_pizza.py`、`ui_verify_export.py` |
| 测试日志 | `data/pizza-e2e/ontology-regression-pytest.txt`、`review-regression-pytest.txt`、`full-pytest-after-fix.txt` |
