# 评测方法

目标：回答“它到底有没有用”，而不是“感觉有用”。

分三层，从便宜到可信：

## L1 · 种子缺陷注入（有真值、可回归）

流程：造一份结构完整、基本合规的申报书 → 每次只注入一个已知缺陷 → 看对应规则是否**新出现**（相对干净基线）。

```bash
python gp.py eval --workdir .evalrun --out 记分卡.md
```

注入的 17 种缺陷与期望规则一一对应：

| 缺陷 | 期望规则 |
|---|---|
| 模板提示语未替换 | `placeholder_left` |
| `**加粗**` 残留 | `markdown_residue` |
| 中文句子里的半角逗号 | `halfwidth_punct` |
| 连续空段落 | `empty_paragraph` |
| 正文出现 楷体/仿宋/黑体 | `font_mixed` |
| 正文出现 8/9.5/10.5/14pt | `size_mixed` |
| 图号 1 → 3 | `number_gap` |
| 删掉正文「（图1）」 | `figure_not_referenced` |
| 正文加入 `[99]` | `citation_ghost` |
| 复制长段落 | `duplicate_paragraph` |
| 正文尾部加「2030年」 | `date_conflict` |
| 图片宽度 14 → 18cm | `figure_width_overflow` |
| 删除「3.2 技术路线」 | `missing_section` |
| 1.1 正文扩到 9600 字 | `total_over_words` |
| 包裹 `w:ins` | `tracked_changes` |
| 图片关系指向 `../NULL` | `docx_broken_rel` |
| `image/.jpg` | `docx_bad_mime` |

判据：

- **召回率** = 检出数 / 注入数，目标越高越好；
- **干净样本 P0 必须为 0**——这条比召回更重要，它测的是误报；
- **附带触发**（一个缺陷触发多条规则）越少，说明规则耦合越松。

## L2 · 对照历史人工评审（外部真值）

把一次真实的人工评审意见编码成 `examples/golden/*.json`，逐条核对工具是否也能发现。现有文档上验证不了的条目（项目专属提纲、封面信息）标 `verifiable:false`，**不参与算分**。

```bash
python gp.py eval \
  --template 模板.docx \
  --draft 正文.docx \
  --golden assets/grant-proposal/examples/golden/human_review_20261021.json
```

## L3 · 使用中（唯一能证明“提升”的一层）

| 指标 | 取自 | 目标 |
|---|---|---|
| 交付前 P0 / P1 数量 | `selfcheck` 报告 | P0 = 0 |
| 返工轮次 | `.gp/history.jsonl` 每次一行 | 逐版下降 |
| 图表一次成型率 | 第一次 `fig check` 全绿的比例 | 越高越省事 |
| 单份材料耗时 | 命令计时 | 秒级 |

“返工轮次”需要连续 3—5 份真实材料才有统计意义，是后续要积累的数据。

## 当前结果

环境：Windows 11 + Python 3.12 + matplotlib 3.11。

| 指标 | 结果 |
|---|---|
| 种子缺陷召回 | 17 / 17 |
| 干净样本基线 | P0 0 · P1 0 · P2 5（仅字数预算类） |
| 人工评审召回 | 11 / 11 可验证项（另 2 项不可验证） |
| 进程内耗时 | 冷 78 ms → 缓存 2 ms |
| CLI 耗时 | 冷 490 ms → 缓存 142 ms |
| 规则数 | 24 条（+3 条编排层） |

完整记分卡见 [`examples/eval/scorecard-2026-11-28.md`](../assets/grant-proposal/examples/eval/scorecard-2026-11-28.md)。

## 局限与防过拟合

**L1 的 100% 不等于“什么都不会漏”。** 测试集是本项目自己写的，规则和测试之间存在过拟合风险，尤其是“看到哪条没过就改规则”这种调法。

三条约束：

1. **留出集**：留 2—3 份没参与调参的真实文档，只在最后跑一次，不回头改规则；
2. **盲测**：先让工具跑，再人工独立评审，最后对答案——不要边看工具结果边改；
3. **先写反例**：新增规则时先写一个“当前会漏”的用例，再改代码，改完用它回测。

已知盲区：

- **修订痕迹里的文字** python-docx 读不到（`p.runs` 不含 `w:ins` 内的 run）。所以有修订的文档应先“接受所有修订”再自查；工具会报 P1 提醒。
- **项目专属提纲**无法用通用 schema 表达。这类检查需要为该模板单独写 schema。
- **语义类问题**（创新点是否成立、技术路线是否可行）不在范围内。
