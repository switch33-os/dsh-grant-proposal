# Changelog

## 1.0.0 (2026-11-28)

首个公开版本。

- 申报书结构对照：4 套 schema（`dachuang_scu` / `nsfc_general` / `provincial_fund` / `university_project`），关键词匹配，层级容差 ±2。
- docx 体检与修复：坏图片关系（`../NULL`）、非法 MIME、外部链接图、修订痕迹、批注；修复前自动备份。
- 解析能力：展开表格单元格段落（很多申报书正文在表格里）、手动编号层级推断、汉字/字符双口径字数、版心核算。
- 声明式图表：9 种 recipe（bars/barh/grouped/line/donut_pair/flow/layers/timeline/matrix），300 dpi、白底 RGB、按 `size_cm` 收口、按 spec 哈希增量。
- 交付前自查：24 条规则，P0/P1/P2 分级；输出 markdown + JSON；增量指纹、历史记录。
- 自评测：17 种种子缺陷注入、对照人工评审真值、耗时基准。
- DSH 插件封装：`dsh.bundle.patch`、可开关、本地安装脚本。
