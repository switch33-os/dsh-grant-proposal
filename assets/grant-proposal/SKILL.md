---
name: grant-proposal
description: 基金/项目申报书的工业化辅助流程：解析申报 docx 模板、约束章节结构、按规范生成 matplotlib 图表、依据历史评审意见识别高风险问题、交付前执行结构化自查；内置国自然、省基金、校级课题、大创四套 schema。用于减少格式错误、结构疏漏与重复返工，不替代研究内容创作。
whenToUse: 当用户要写/改/检查基金申请书、项目申报书、立项依据、大创申报书、课题申报材料，或需要“按模板检查章节是否齐全、字数是否超限、图表是否合规、有没有会被评审打回的问题”，或需要批量生成申报书配图而不想反复复制 matplotlib 代码时使用。
metadata:
  version: "1.0.0"
  author: "local"
  stack: ["python-docx", "matplotlib", "Pillow", "lxml"]
---

# 申报书工业化辅助（grant-proposal）

把申报书里**机械、可验证、反复返工**的部分固化成流程：模板解析 → 写作工单 → 结构对照 → 图表生成 → 交付前自查。

**边界（很重要）**：本技能只处理格式、结构、图表、引用、体例。它不生成研究内容，不替作者判断科学问题是否成立，不编造数据与文献。涉及“写什么”“为什么创新”的决定，必须由作者给出。

---

## 一、五步流水线

```text
① 模板解析   gp doctor / gp outline      拿到真实层级、版心、字数口径
② 写作工单   gp plan --schema X           按 schema 出章节清单 + 字数预算
③ 写作       （作者完成，AI 只做结构约束与措辞通顺）
④ 图表       gp fig render spec.json      声明式出图，不复制代码
⑤ 交付自查   gp selfcheck                 P0/P1/P2 分级报告，增量运行
```

增量规则：`selfcheck` 按“文件内容哈希 + schema + 规则版本”判断，未变化直接复用上次报告；`fig render` 按 spec 哈希跳过未变化的图。改一处不会引发全量重跑。

---

## 二、命令速查

所有命令在技能目录下执行（`python gp.py ...`）。路径按需替换。

| 目的 | 命令 |
|---|---|
| 文件体检（能不能打开、坏图、非法 MIME） | `python gp.py doctor 申报书.docx` |
| 修复坏图片关系（先自动备份） | `python gp.py doctor 申报书.docx --fix` |
| 看真实章节层级与每节字数 | `python gp.py outline 申报书.docx` |
| 列出内置 schema | `python gp.py schema list` |
| 看某套 schema 的章节骨架 | `python gp.py schema show nsfc_general` |
| 生成写作工单（markdown） | `python gp.py plan 申报书.docx --schema dachuang_scu --out 工单.md` |
| 只做结构对照 | `python gp.py check 申报书.docx --schema dachuang_scu` |
| 只做风险扫描 | `python gp.py review 申报书.docx` |
| 按 spec 出图 | `python gp.py fig render figs/manifest.json` |
| 检查生成图是否合规 | `python gp.py fig check figs --max-width-cm 14.6` |
| 交付前一键自查 | `python gp.py selfcheck 申报书.docx --schema dachuang_scu --figs figs` |
| 技能自评测（缺陷注入 + 人工评审对照） | `python gp.py eval --template 模板.docx --draft 正文.docx` |
| 看增量状态/历史 | `python gp.py state status 申报书.docx` |
| 强制重跑 | 任意命令加 `--force` |

机器可读输出：加 `--json`。`selfcheck` 存在 P0 时退出码为 1，可直接接 CI/预提交钩子。

---

## 三、schema：章节骨架 + 字数预算

| id | 适用 | 关键约束 |
|---|---|---|
| `nsfc_general` | 国自然面上/青年 | 立项依据与研究内容、研究基础与工作条件、4000—8000 字 |
| `provincial_fund` | 省基金/省重点研发 | 通用八段式，各省差异大，以实际模板为准 |
| `university_project` | 校级课题 | 五段不能缺：依据—内容—路线—成果—经费 |
| `dachuang_scu` | 大学生创新训练计划（川大版式） | 摘要 200 字、创新点 100 字、正文建议 8000 字以下 |

schema 是 `schemas/*.json`，纯 JSON，可手改。加一套新模板：

1. `python gp.py outline 新模板.docx` 看真实层级；
2. 复制最接近的 schema，改 `id/name/match/hanzi/require_figures`；
3. `gp check` 试跑，重点看“schema 未收录的标题”——那就是模板里有、骨架里没有的章节。

匹配按关键词包含，不要求标题逐字一致；层级允许 ±2 偏差（模板常把层级写错）。

---

## 四、图表：给 JSON，不写代码

以前每张图都要复制一段 matplotlib，现在改 `data` 即可。

支持的 recipe：

| recipe | 用途 | 必填 |
|---|---|---|
| `bars` | 纵向柱状 + 数值标签 | `data.labels/values` |
| `barh` | 横向排名 + 右侧来源列 | `data.items[{label,value,note}]` |
| `grouped` | 分组柱状（多系列） | `data.labels/series` |
| `line` | 多系列折线 | `data.x/series` |
| `donut_pair` | 双环形对照 | `data.panels` |
| `flow` | 纵向流程链 + 侧注 | `data.stages` |
| `layers` | 分层架构条 + 高亮层 | `data.rows` |
| `timeline` | 时间轴 | `data.points` |
| `matrix` | 表格矩阵（政策对照） | `data.cols/rows` |

最小 spec：

```json
{
  "id": "fig1",
  "recipe": "barh",
  "size_cm": [15.0, 8.0],
  "caption": "图1　企业侧的治理缺口",
  "source": "数据来源：IBM (2025)",
  "data": {"items": [{"label": "缺失访问控制", "value": 97, "note": "IBM, 2025"}]},
  "options": {"value_suffix": "%", "xmax": 140, "threshold": 80, "note_x": 112}
}
```

一次出多张：写 `manifest.json`（`{"outdir": "figs", "max_width_cm": 14.6, "figs": [...]}`），见 `examples/figs/manifest.json`。`max_width_cm` 会直接收窄所有超宽图，省得画完才发现越界。

内置规范（不用每次设）：中文优先字体栈、300dpi、白底 RGB、`bbox_inches=tight` 后再收口到 `size_cm` 以内（只缩不放）、左下角“资料来源”。配色沿用低饱和的青/赭色系，印刷友好。

图宽默认给 15cm；如果版心更窄，`gp fig check --max-width-cm 14.6` 会报出来。

---

## 五、交付前自查：P0 / P1 / P2

| 级别 | 含义 | 典型项 |
|---|---|---|
| P0 | 不修不能交 | 文件损坏、模板提示语未替换、关键章节缺失、字数严重超限 |
| P1 | 评审会扣分 | 图表未在正文引称、编号跳号、图宽超版心、字体字号混排、引注对不上 |
| P2 | 体例与文字 | 空段过多、半角标点、重复段落、数据无出处、图缺来源 |

报告自动写到 `<文件名>.自查报告.md` 与同名 `.json`。每条都带：证据（定位到具体图表/段落）、改法。规则参数在 `rules/review_rules.json`，可增删占位符、阈值、半角字符表。

规则只做“可自动验证”的事。像“创新点是否成立”“技术路线是否可行”这类，报告会明确留给人工。

---

## 六、常见坑（多数是踩过的）

1. **模板本身是坏的**：图片关系指向 `../NULL`，python-docx 直接打不开。先 `gp doctor --fix`，它会先备份再换占位图。
2. **版心宽度不是 15cm**：A4 左右边距 3.17cm 时版心只有 14.66cm，15cm 的图会越界 3—4mm。用 `gp outline` 看实际版心，再定图宽。
3. **`bbox_inches="tight"` 会改变物理尺寸**：出图后必须收口，否则“设了 15cm、出来 15.3cm”。
4. **字数口径**：模板说“8000 字”通常指汉字，字符数会多 30%—40%。报告同时给汉字与字符。
5. **图题在图下、表题在表上**；图必须被正文引称（“（图1）”“如图1所示”），否则评审认为图是贴上去的。
6. **层级断裂**：子项被提升为同级章节，目录里出现“空壳章节”。`check` 的 `empty_shell_section` 会提示。
7. **Markdown / CSS 残留**：`**加粗**`、`var(--monospace)` 会原样打印。
8. **参考文献与正文引注对不上**：正文出现 [21] 但只有 20 条，或文献从未被引用。
9. **封面起止年份与正文引用年份冲突**（尤其跨年申报）。
10. **修订痕迹与批注**没清，发给评审会看到过程。
11. **外部链接图片**：换机器变红叉，务必嵌入。
12. **重复段落**：同一案例在“现状/缺口/意义”讲三遍，读起来像凑字数。

---

## 七、目录

```text
grant-proposal/
├── gp.py                    # 命令入口
├── gpkit/
│   ├── docxutil.py          # 体检 / 修复 / 版心
│   ├── structure.py         # 标题层级、字数、图表、引注抽取
│   ├── schema.py            # 骨架匹配与结构对照
│   ├── figstyle.py          # 字体/配色/保存规范
│   ├── figrecipes.py        # 9 种声明式 recipe
│   ├── figcheck.py          # 成品图合规检查
│   ├── rules.py             # P0/P1/P2 规则
│   ├── selfcheck.py         # 汇总报告
│   ├── state.py             # 增量状态
│   └── cli.py
├── schemas/                 # 4 套申报书骨架（JSON）
├── rules/review_rules.json  # 可调规则参数
└── examples/figs/           # 图表 manifest 示例
```

状态写在目标文件同目录的 `.gp/` 下（`last_selfcheck.json`、`history.jsonl`），可随项目一起打包，也可 `gp state clear` 清掉。

---

## 八、安装位置与更新

本技能以 DSH 插件形式安装，可直接在左侧栏 **插件** 页开关：

```text
~/.dsh/profiles/desktop/plugins/grant-proposal-bundle/assets/grant-proposal/
```

关闭后，`grant-proposal` 从后续会话的技能目录中消失。更新技能内容：

```powershell
cd <agent-skills 目录>
powershell -ExecutionPolicy Bypass -File .\install-grant-proposal.ps1
```

不改插件也能用：技能本体是纯 Python，`cd` 进去直接 `python gp.py ...` 即可。

冒烟测试（不依赖外部文档）：

```powershell
python tests/test_smoke.py
```

---

## 九、典型一次完整用法

```powershell
$py = "python"   # 换成实际解释器
$doc = "D:\work\申报书.docx"

# 0. 先看模板/初稿能不能用
& $py gp.py doctor $doc --fix

# 1. 结构 + 字数
& $py gp.py outline $doc

# 2. 按目标申报类型出工单
& $py gp.py plan $doc --schema dachuang_scu --out 工单.md

# 3. 出图（改 manifest 的 data 即可）
& $py gp.py fig render figs\manifest.json

# 4. 交付前自查（P0 清零再交）
& $py gp.py selfcheck $doc --schema dachuang_scu --figs figs
```

`selfcheck` 通过前不要提交。P0 清零、P1 逐条确认后，格式层面即可送审；研究内容仍需作者与导师把关。

---

## 十、怎么验证它有效（而不是“感觉有用”）

三层验证，从便宜到可信：

### L1 规则级：种子缺陷注入（有真值、可复跑）

造一份干净样本 → 每次只注入一个已知缺陷 → 看对应规则是否“新出现”。
这既是召回率，也是回归测试（改规则后跑一遍，防止把已修好的问题改回去）。

```powershell
python gp.py eval --workdir .evalrun --out 记分卡.md
```

| 指标 | 含义 | 判据 |
|---|---|---|
| 种子缺陷召回 | 检出数 / 注入数 | ≥90%（17 条全中才算稳） |
| 干净样本 P0 | 合规文档上的阻断误报 | 必须为 0 |
| 附带触发 | 一个缺陷触发多条规则 | 越少说明规则耦合越松 |

### L2 外部真值：对照历史人工评审

把评审意见编码成 `examples/golden/*.json`，逐条核对工具是否也能发现。
现有文档无法验证的条目（如项目专属提纲、封面信息）标 `verifiable:false`，不参与算分。

```powershell
python gp.py eval --template 模板.docx --draft 正文.docx
```

### L3 使用中：返工率与耗时

- 交付前 P0 数量（目标 0）与 P1 数量；
- 初稿 → 提交的**返工轮次**（`.gp/history.jsonl` 记录每次运行，能看出 P0 怎么降的）；
- 单份材料自查耗时，以及图表“一次成型率”（第一次 `fig check` 就全绿的比例）。

### 必读：L1 的 100% 不等于“什么都不会漏”

测试集是本技能自己写的，规则与测试存在过拟合风险。防过拟合的三条做法：

1. **留出集**：留 2—3 份没参与调参的真实文档，只在最后跑一次；
2. **盲测**：先让工具跑，再人工独立评审，最后对答案——不要边看工具结果边改规则；
3. **先写反例**：新增规则时，先写一个“当前会漏”的用例，再改代码，改完用它回测。
