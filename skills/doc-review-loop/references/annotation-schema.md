# 批注数据结构与定位规则

## 一、annotations.json

审阅台导出、WorkBuddy 消费的契约。字段固定，不加自定义字段。

```json
{
  "document": "文档标题",
  "source": "源文件绝对路径",
  "kind": "docx|xlsx|md|txt",
  "exported_at": "2026-12-11T13:00:00.000Z",
  "rounds": 3,
  "annotations": [
    {
      "id": 1,
      "block": "b12",
      "sentence": 2,
      "rowId": null,
      "rowNo": null,
      "quote": "原文片段",
      "type": "revise",
      "requirement": "改成可量化的指标，并补数据来源"
    }
  ],
  "deletions": []
}
```

### 字段含义

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | 批注序号，1 起。台账用它对齐 |
| `block` | 是 | 块 id：`b<N>` 文本块，`s<N>` 工作表；**`__ALL__` 表示整篇意见** |
| `sentence` | 否 | 批注（issue/revise/add/question）**固定 `null`**，一律按整段处理；只有片段删除（`scope: "inline"`）才用句索引定位 |
| `rowId` | 否 | 表格行 id，如 `b8r3`、`s1r5` |
| `rowNo` | 否 | 表格行序号，1 起，表头不计 |
| `quote` | 否 | 用户选中/锚定的原文，定位校验用 |
| `type` | 是 | `issue` / `revise` / `add` / `question`（`delete` 只出现在删除项，见下） |
| `scope` | 否 | 删除项专用：`block` 整段/整行、`inline` 句内片段 |
| `cellIndex` | 否 | 表格内片段删除时的数据列序号，0 起（不含行号列），仅用于回显「第 N 行 第 M 列」 |
| `sentence_text` | 否 | 片段删除时的「该句全文」；表格单元格内删片段时存**该单元格全文** |
| `requirement` | 是 | 用户写的修改要求原文，不得改写 |

### 两个特殊块

- **`block: "__ALL__"` — 整篇意见。** 不定位到具体段，`quote` 固定为「整篇文档」。处理方式：做全文一致性 / 跨段统一动作（统一人称、统一术语、每节补导语），台账 `where` 写「整篇」。**不要**因为它没有具体位置就漏掉或标 blocked。
- **删除项（`type: "delete"`）— 两种粒度，处理方式不同。**
  - `scope: "block"`（整段/整行）：用户点 ✕，整块删掉。台账 `status: done`、`after: ""`、`note: "按用户要求直接删除"`。
  - `scope: "inline"`（片段）：用户选中字/词/句点「删除选中」，只删 `quote` 那串字符，**该句其余部分原样保留**。台账 `status: done`、`after` = 删完剩下的句子文本（不能为空）。表格里也支持：`rowId` + `rowNo` + `cellIndex` 标明位置，只允许在单个单元格内选，跨单元格会被拒绝；改 docx 时删的是该单元格文本里的这串字符，整行/整表结构不动。
  - `check_coverage.py` 对 `delete` 类豁免「after 非空」检查；整段删除天然 after 为空，片段删除应给出 after。

JSON 里删除项分两处：`deletions`（整段/整行）、`inline_deletions`（片段），两者也合并进了 `annotations`。优先读这两个数组，比 `annotations` 里的合并项更清楚。

**删除不是一种批注类型。** 页面上没有「建议删除」这个批注选项——要删就 ✕ 或「删除选中」，属动作；要解释怎么改，用 `revise` 写清要求。旧 JSON 里 `type: "delete"` 带 `requirement` 的，按删除项处理，不要当批注改。

### type 语义

- `issue` 标记问题：指出毛病，要求定位原因。通常需要解释或改。
- `revise` 要求修改：明确改成什么样。最常用。要删内容又需说明理由时用它，写「删掉 X，改成 Y」。
- `add` 建议补充：缺什么补什么。
- `question` 提问：只需回答，不改文件。回答写进交付说明。

## 二、中文清单格式（用户粘贴用）

```
【1】位置：第12段 整段
    原文：「……」          ← 锚点片段，可能只是该段的一部分，不要当成整段全文
    类型：要求修改
    要求：……
```

解析规则：

- `【N】` → `id`
- `位置：` 后面 → 人类可读位置，需映射回 block/sentence
  - `整篇文档（全文）` → `block = "__ALL__"`（不是某一段，勿按段匹配）
  - `第K段` → 该文档第 K 个文本块（标题、列表项按各自计数，不与段落混算）
  - `整段` → `sentence = null`（**批注清单里只有整段**）
  - `第K句` → 仅出现在片段删除清单，`sentence = K-1`
  - `标题N「…」` → 按标题文字匹配
  - `列表项K` → 第 K 个列表块
  - `Sheet「名」 第K行` → 该工作表 `rowNo = K`
  - `表格 第K行` → 无表名时按表格块出现顺序匹配
- `类型：` → 中文映射：标记问题→issue、要求修改→revise、建议补充→add、提问→question（清单里不会出现「建议删除」）
- `要求：` → 原样保留，含标点
- `== 直接删除清单 ==` 下的 `【删N】…位置：… 原文：「…」` → 归入 `deletions`，`type = "delete"`、`scope = "block"`；按位置 + 原文定位，删整段或整行
- `== 片段删除清单 ==` 下的 `【删片段N】位置：… 删除：「…」 该句全文：「…」` → 归入 `inline_deletions`，`type = "delete"`、`scope = "inline"`；用「该句全文」定位到句、再删「删除：」那串字符，句内其余保留

位置信息不足以唯一定位时，用 `原文` 做二次匹配；仍不唯一的，追问用户，不猜。

## 三、定位优先级

```
block id 命中  →  quote 文本包含关系命中（批注按整段定位，不比对句索引；句索引只用于片段删除）
```

三级全不命中 → `status: blocked`，note 写清"批注 #N 定位失败：block b12 不存在 / 该句已变化 / 原文『…』在当前版本找不到"。

## 四、ledger.json

```json
{
  "items": [
    {
      "annotation_id": 1,
      "status": "done",
      "where": "第12段 第2句",
      "before": "原文片段（≤80字）",
      "after": "改后片段（≤80字）",
      "note": ""
    }
  ],
  "checks": {"facts": "pass", "format": "pass", "consistency": "pass", "scope": "pass"}
}
```

- `annotation_id` 必须与 annotations.json 的 `id` 一一对应，不缺不多。
- `before`/`after` 不要求全文，但要能证明改动真实发生。
- `question` 类批注：`status: done`，`after` 可写"已回答：……"。
- `rejected` / `blocked` 必须写 `note`，空 note 视为不合格。
