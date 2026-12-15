# 保真改写报告（case_id=E02）

- 目标总数：5（已改写 4 / 保留原文 1）
- 编辑操作：8 条
- 保真核对项：13 条（通过 13 / 待复核 0）
- 证据锚点：13 条（已验证 13，悬空 0）
- 校验问题：0 条
- 状态：ok

## 逐段改写对照

| 编号 | 段落 | 单位 | 状态 | 字数 原→改 | 改动摘要 | 保真通过/总 |
|---|---|---|---|---|---|---|
| E01 | P2 | paragraph | rewritten | 113→92 | First,→∅；. Second,→. ；. Finally,→.  | 4/4 |
| E02 | P3 | paragraph | rewritten | 32→13 | 这一结果说明干预组完成率为…→∅ | 2/2 |
| E03 | P4 | paragraph | rewritten | 75→35 | , providing v…→∅ | 2/2 |
| E04 | P5 | paragraph | rewritten | 40→16 | 能够→能；众所周知，→∅；，具有重要的理论意义和广阔…→∅ | 4/4 |
| E05 | P6 | paragraph | kept_original | 21→21 | （无安全规则命中，保留原文） | 1/1 |

## 逐段替换稿（可直接粘贴）

### E01｜段落 P2｜rewritten

原文：First, the pilot recruited 48 undergraduates. Second, each student completed two surveys. Finally, the logs were coded for dropout.

改稿：The pilot recruited 48 undergraduates. Each student completed two surveys. The logs were coded for dropout.

### E02｜段落 P3｜rewritten

原文：干预组完成率为 68.4%。这一结果说明干预组完成率为 68.4%。

改稿：干预组完成率为 68.4%。

### E03｜段落 P4｜rewritten

原文：The framework was tested on 120 students, providing valuable insights for instructors.

改稿：The framework was tested on 120 students.

### E04｜段落 P5｜rewritten

原文：众所周知，自适应反馈（AF）能够提升完成率，具有重要的理论意义和广阔的应用前景。

改稿：自适应反馈（AF）能提升完成率。

### E05｜段落 P6｜kept_original

原文：综上所述，样本量有限，结论仍需进一步验证。

改稿：综上所述，样本量有限，结论仍需进一步验证。

## 保真核对表

| 核对编号 | 目标 | 类别 | 核对项 | 原文依据 | 改稿依据 | 状态 |
|---|---|---|---|---|---|---|
| E01-01 | E01 | mechanical_structure | 删除句首机械枚举标记（同段 >=2 个才启用） | First,  | — | pass |
| E01-02 | E01 | mechanical_structure | 删除句首机械枚举标记（同段 >=2 个才启用） | . Second,  | .  | pass |
| E01-03 | E01 | mechanical_structure | 删除句首机械枚举标记（同段 >=2 个才启用） | . Finally,  | .  | pass |
| E01-04 | E01 | number | 原文全部数值与百分号逐字保留 | 48 | 48 | pass |
| E02-01 | E02 | repetition | 删除与前句近重复的复述句（保真词项仍保留） | 这一结果说明干预组完成率为 68.4%。 | — | pass |
| E02-02 | E02 | number | 原文全部数值与百分号逐字保留 | 68.4% | 68.4% | pass |
| E03-01 | E03 | empty_promotion | 删除空泛拔高/抽象表态（意义/前景/未来参考）附加语 | , providing valuable insights for instructors | — | pass |
| E03-02 | E03 | number | 原文全部数值与百分号逐字保留 | 120 | 120 | pass |
| E04-01 | E04 | wordiness | 冗长短语替换为等义简洁表达 | 能够 | 能 | pass |
| E04-02 | E04 | filler | 删除句首无信息套式/元话语 | 众所周知， | — | pass |
| E04-03 | E04 | empty_promotion | 删除空泛拔高/抽象表态（意义/前景/未来参考）附加语 | ，具有重要的理论意义和广阔的应用前景 | — | pass |
| E04-04 | E04 | term | 原文大写缩写与引号术语保留 | AF | AF | pass |
| E05-01 | E05 | config_lock | 按 rewrite_config 锁定目标，原文逐字保留 | 综上所述，样本量有限，结论仍需进 | 综上所述，样本量有限，结论仍需进 | pass |

## 边界与方法说明

- 仅处理 Word 中编号/高亮定位的目标段落；未编号段落逐字不动。
- 改写仅做四类受控操作（删套式/整机械枚举/压冗长与近重复/落空泛表态）；不新增事实、数据、引文或结论。
- 如输入提供 rewrite_config.json，按其 language / genre / locked_targets / locked_paragraphs / preserve_terms / author_preferences 执行；锁定目标逐字保留并记 config_lock。
- 保真核对表逐项列出原文数值、引文、否定、限定、状态、方向、术语在改稿中的保留情况。
- 机械校验只确认字段完整、编号覆盖、证据逐字回源与受保护词项守恒，不替代人工语义判断。
