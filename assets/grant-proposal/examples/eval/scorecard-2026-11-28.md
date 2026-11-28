# grant-proposal 技能评测记分卡

- schema：`dachuang_scu`
- 干净样本基线：P0 0 · P1 0 · P2 5（1 条规则触发）
- **种子缺陷召回：17/17 = 100.0%**
- 耗时：冷启动 78 ms · 命中缓存 2 ms · 改一处重跑 88 ms（缓存命中=True）

## 逐条缺陷注入

| # | 注入缺陷 | 期望规则 | 检出 | 耗时 | 附带触发 |
|---|---|---|---|---|---|
| 1 | `placeholder_left` | `placeholder_left` | ✅ | 88 ms | — |
| 2 | `markdown_residue` | `markdown_residue` | ✅ | 83 ms | — |
| 3 | `halfwidth_punct` | `halfwidth_punct` | ✅ | 93 ms | — |
| 4 | `empty_paragraph` | `empty_paragraph` | ✅ | 89 ms | — |
| 5 | `font_mixed` | `font_mixed` | ✅ | 92 ms | — |
| 6 | `size_mixed` | `size_mixed` | ✅ | 86 ms | — |
| 7 | `number_gap` | `number_gap` | ✅ | 79 ms | — |
| 8 | `figure_not_referenced` | `figure_not_referenced` | ✅ | 84 ms | — |
| 9 | `citation_ghost` | `citation_ghost` | ✅ | 76 ms | — |
| 10 | `duplicate_paragraph` | `duplicate_paragraph` | ✅ | 123 ms | — |
| 11 | `date_conflict` | `date_conflict` | ✅ | 70 ms | — |
| 12 | `figure_width_overflow` | `figure_width_overflow` | ✅ | 73 ms | — |
| 13 | `missing_section` | `missing_section` | ✅ | 76 ms | — |
| 14 | `total_over_words` | `total_over_words` | ✅ | 93 ms | `section_over_budget` |
| 15 | `tracked_changes` | `tracked_changes` | ✅ | 75 ms | — |
| 16 | `docx_broken_rel` | `docx_broken_rel` | ✅ | 8 ms | `cannot_open`, `structure_unavailable` |
| 17 | `docx_bad_mime` | `docx_bad_mime` | ✅ | 81 ms | — |

## 对照人工评审：11/11 = 100.0%

| 编号 | 人工评审发现 | 对应规则 | 工具检出 |
|---|---|---|---|
| H01 | 文件包损坏：图片关系指向 ../NULL | `docx_broken_rel` | ✅ |
| H02 | 1.1.3 层级断裂（风险清单被提升为同级章节） | `empty_shell_section` | —（该文档不可验证） |
| H03 | 缺“国内外研究现状及发展动态分析” | `missing_section` | ✅ |
| H04 | 图未在正文引称 | `figure_not_referenced` | ✅ |
| H05 | 表未在正文引称 | `table_not_referenced` | ✅ |
| H06 | 正文字体混排 | `font_mixed` | ✅ |
| H07 | 正文字号混排 | `size_mixed` | ✅ |
| H08 | 图片过高，易跨页 | `figure_too_tall` | ✅ |
| H09 | 空段落过多 | `empty_paragraph` | ✅ |
| H10 | 图缺“注/来源” | `caption_source_missing` | ✅ |
| H11 | Markdown 残留 | `markdown_residue` | ✅ |
| H12 | 图片宽度超版心 | `figure_width_overflow` | ✅ |
| H13 | 封面起止年份与正文引用冲突 | `date_conflict` | —（该文档不可验证） |

## 怎么读这份结果

- 召回率高 = 规则确实在做事；漏检的条目要补规则或补 schema。
- 附带触发多 = 规则之间耦合紧，可能带来噪音，需要收窄。
- 缓存命中耗时应显著低于冷启动，否则增量没生效。
- 干净样本的 P0 必须为 0，否则说明有误报（假阳性）。
