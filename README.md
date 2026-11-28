# dsh-grant-proposal · 申报书工坊

[![npm](https://img.shields.io/npm/v/dsh-grant-proposal?color=2A6F7F)](https://www.npmjs.com/package/dsh-grant-proposal)
[![license](https://img.shields.io/badge/license-MIT-2A6F7F)](LICENSE)
[![CI](https://github.com/switch33-os/dsh-grant-proposal/actions/workflows/ci.yml/badge.svg)](https://github.com/switch33-os/dsh-grant-proposal/actions/workflows/ci.yml)
[![topic](https://img.shields.io/badge/topic-dsh--plugin-2A6F7F)](https://github.com/topics/dsh-plugin)

> 把基金/项目申报书里**机械、可验证、反复返工**的部分固化成流程：模板解析 → 写作工单 → 结构对照 → 声明式出图 → 交付前自查。

**它不写研究内容，也不编数据。** 只处理格式、结构、图表、引用、体例——那些每次都要重来一遍、又确实能机械判定的部分。

![技术路线图示例](docs/assets/fig-flow.png)

---

## 解决什么

申报书返工大多不是研究没想清楚，而是这些：

| 常见返工 | 这里的处理 |
|---|---|
| 模板本身是坏的，打不开 | `gp doctor --fix`：先备份，再修坏图片关系与非法 MIME |
| 不知道模板到底要哪些章节 | `gp plan`：按 schema 出写作工单，带字数预算与配图要求 |
| 目录里出现“空壳章节” | `gp check`：层级断裂、子项被提升都会报 |
| 图每次都复制粘贴 matplotlib | `gp fig render`：给 JSON 出图，9 种 recipe、统一配色与尺寸 |
| 图宽超版心、图太高跨页 | 出图时按 `max_width_cm` 收口，`gp fig check` 再验一遍 |
| 图表没在正文引称 | `gp selfcheck`：逐图检查“（图N）”引用 |
| 字数超了才发现 | 按汉字/字符双口径统计，并按章节给预算 |
| 引注与参考文献对不上 | 正文 `[n]` 与文献条目双向核对 |
| 模板提示语、`**加粗**`、`var(--x)` 残留 | 占位符与 Markdown 残留规则 |
| 每次改一个字都要全量重审 | 内容哈希增量：未变化直接复用上次报告 |

## 安装

### 方式一：插件市场（推荐）

在 DeepSeek Harness 的 **插件 → 插件市场** 里搜索 `dsh-grant-proposal` 安装。

### 方式二：npm

```bash
npm i -g dsh-grant-proposal
# 或在 profile 里
dsh plugin --profile desktop add dsh-grant-proposal
```

### 方式三：本地安装（开发）

```powershell
git clone https://github.com/switch33-os/dsh-grant-proposal.git
cd dsh-grant-proposal
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
```

安装后重启 DeepSeek Harness，新会话的技能目录里出现 `grant-proposal`，左侧栏 **插件** 页可随时开关。

### 方式四：不装插件直接用

技能本体是纯 Python，零配置：

```bash
cd assets/grant-proposal
python gp.py schema list
```

## 30 秒上手

```bash
python gp.py doctor 申报书.docx --fix      # 体检 + 修复（先备份）
python gp.py outline 申报书.docx           # 真实层级、每节字数、版心
python gp.py plan 申报书.docx --schema dachuang_scu --out 工单.md
python gp.py fig render figs/manifest.json # 声明式出图
python gp.py selfcheck 申报书.docx --schema dachuang_scu --figs figs
```

`selfcheck` 输出 P0/P1/P2 分级报告，每条带「证据 + 定位 + 改法」；P0 非零时退出码为 1，可接 CI 或预提交钩子。

## 命令

| 命令 | 作用 |
|---|---|
| `gp doctor FILE [--fix]` | 文件体检：坏图片关系、非法 MIME、外部链接图、修订痕迹、批注 |
| `gp outline FILE` | 标题层级、每节字数、图表数、版心尺寸 |
| `gp schema list\|show` | 查看内置申报书骨架 |
| `gp plan FILE --schema X` | 生成写作工单（章节 + 预算 + 配图要求） |
| `gp check FILE --schema X` | 只做结构对照 |
| `gp review FILE` | 只做风险扫描 |
| `gp fig render SPEC\|MANIFEST` | 按 JSON 出图，未变化的图自动跳过 |
| `gp fig check DIR` | 检查成品图 dpi/尺寸/色彩/透明底 |
| `gp selfcheck FILE --schema X --figs DIR` | 交付前一体化自查（增量） |
| `gp eval [--template ... --draft ...]` | 技能自评测：种子缺陷注入 + 人工评审对照 + 耗时 |
| `gp state status\|clear FILE` | 查看/清除增量状态 |

任意命令加 `--json` 输出机器可读结果。

## 内置 schema

| id | 适用 |
|---|---|
| `dachuang_scu` | 大学生创新训练计划（川大版式），10 个一级章节、28 个节点 |
| `nsfc_general` | 国自然面上/青年，按报告正文提纲 |
| `provincial_fund` | 省基金/省重点研发，通用八段式 |
| `university_project` | 校级课题，五段不能缺 |

schema 是 `assets/grant-proposal/schemas/*.json`，纯 JSON，可手改、可新增；匹配按关键词包含，不要求标题逐字一致，层级允许 ±2 偏差。

## 图表：给 JSON，不写代码

```json
{
  "id": "fig1",
  "recipe": "barh",
  "size_cm": [15.0, 8.0],
  "caption": "图1　企业侧的治理缺口",
  "source": "数据来源：IBM (2025)",
  "data": {"items": [{"label": "缺失访问控制", "value": 97, "note": "IBM, 2025"}]},
  "options": {"value_suffix": "%", "xmax": 140, "threshold": 80}
}
```

9 种 recipe：`bars` `barh` `grouped` `line` `donut_pair` `flow` `layers` `timeline` `matrix`。
统一 300 dpi、白底 RGB、中文优先字体栈、`bbox_inches=tight` 后再收口到 `size_cm`（只缩不放）、左下角自动“资料来源”。

一次出多张用 manifest，`max_width_cm` 会直接收窄超宽图：

```bash
python gp.py fig render examples/figs/manifest.json
python gp.py fig check examples/figs/out --max-width-cm 14.6
```

## 评测

技能自带可复跑的评测器，不靠“感觉有用”：

| 层 | 指标 | 当前结果 |
|---|---|---|
| L1 种子缺陷注入 | 召回率（17 种缺陷） | **17/17** |
| L1 误报 | 干净样本 P0 | **0** |
| L2 对照人工评审 | 召回率（11 条可验证项） | **11/11** |
| L3 耗时 | 冷启动 / 缓存命中 | 490 ms / **142 ms** |

```bash
python gp.py eval --template 模板.docx --draft 正文.docx --out 记分卡.md
```

> L1 的 100% 不等于“什么都不会漏”：测试集是本项目自带的，存在过拟合风险。评审方法论与防过拟合协议见 [docs/evaluation.md](docs/evaluation.md)。

## 架构

```text
申报书.docx
   │
   ├─ doctor ── 文件体检/修复（zip 层，损坏也能跑）
   ├─ outline ─ 标题树·字数·图表·引注·字体（python-docx + 表格单元格展开）
   ├─ check ─── schema 匹配 → 缺失/顺序/空壳/预算
   ├─ review ── 24 条规则 → P0/P1/P2
   ├─ fig ───── manifest → 9 种 recipe → 300dpi PNG + 收口
   └─ selfcheck ─ 汇总 + 增量指纹 + 报告（md/json）
```

模块说明见 [docs/architecture.md](docs/architecture.md)。

## 设计边界

- 只做**可自动验证**的事；创新点是否成立、技术路线是否可行，留给作者。
- 扫描类规则只做“提示 + 定位 + 改法”，不自动改正文（`doctor --fix` 只修文件结构，且先备份）。
- 不联外网、不上传文档；状态只写在文档同目录的 `.gp/` 下。

## 环境

- Node.js ≥ 24（作为 DSH 插件）
- Python ≥ 3.10，依赖 `python-docx`、`matplotlib`、`Pillow`、`lxml`、`numpy`
- 已测：Windows 11 + DSH Desktop；macOS/Linux 应可用，字体回退到 Noto Sans CJK

## 开发

```bash
npm test        # 校验 package.json 与 dsh.bundle.patch
npm run test:py # 8 项冒烟测试
npm run eval    # 生成评测记分卡
```

CI 在每次 push/PR 时跑上述检查。

## 许可

MIT © 2026 switch33-os

---

### English

`dsh-grant-proposal` is an Agent Skill + DSH bundle for Chinese research-grant proposals: it parses `.docx` templates, checks section structure against four built-in schemas (NSFC / provincial / university / undergraduate innovation program), renders publication-ready matplotlib figures from JSON specs, flags high-risk formatting issues derived from real reviewer feedback, and runs an incremental pre-submission self-check. It deliberately does **not** write research content.

```bash
npm i -g dsh-grant-proposal     # or install from the DSH plugin market
python assets/grant-proposal/gp.py selfcheck proposal.docx --schema nsfc_general
```
