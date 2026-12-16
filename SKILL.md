---
name: faithful-rewrite-ai-wording
description: 科研写作保真改写：从含编号/黄色高亮的 .docx 原稿中定位 E01—E08 等圈定段落，按“删套式 / 整机械枚举 / 压冗长与近重复 / 落空泛表态”四式受控改写（可选 rewrite_config.json 配置语言、体裁、锁定目标、保留术语与压缩比），逐字保住数值、引文、否定、限定、研究状态、比较方向与术语，一条命令落盘十件契约产物（result.json / rewrites.json / checklist.json / protected.json / evidence.json / scope.json / report.md / revised.md / run-log.json / manifest.json），附逐段可替换成稿与保真核对表，再由独立脚本逐个回源复核。
---

# 科研写作保真改写（AI 特征如何改得更好）

场景：编辑已在 Word 原稿里用编号（E01、E02…）与黄色高亮圈定 8—9 处“AI 味”句段，要求作者交付**可直接替换原文的逐段成稿**与**保真核对表**。本 Skill 用确定性规则完成两件事：

1. **改得更好（四式）**：**删**无信息套式/元话语（众所周知、需要注意的是、值得注意的是、It is worth noting that、In other words、It is worth mentioning that 等）与空泛拔高（“具有重要的理论意义和广阔的应用前景”“对X具有重要的指导意义”“在X领域具有广阔的应用前景”“为X的设计提供了参考”“以期为后续研究提供参考”“which sheds new light on X”等）；**整**句首机械枚举（同段 ≥2 个“首先/其次/最后”“First/Second/Finally”才删）；**压**冗长短语为等义简洁表达、删与更早句近重复的复述句（相邻或同段非相邻均检查）；**落**无具体命题承接的抽象表态（删除而不编造新句）。
2. **一字不丢保真**：不新增任何事实、数据、引文或结论；数值/引文/否定逐次守恒，限定、增强语、研究状态、比较方向、术语至少保留一次；每条改动逐项回查并在保真核对表中给出原文/改稿依据。

## 一、运行时位置与十件产物

| 项 | 值 |
|---|---|
| Skill 安装位置 | `/skills/weekly-skill`（本文件所在目录即 `scripts/` 同级） |
| 案例输入 | `/input`（或运行器给定目录）下的 `.json`（`case.json` / `input.json` 等）、`.docx` 原稿，可选 `rewrite_config.json`；以实际给出的文件为准，不假设文件名 |
| 工作/输出目录 | `/app/output`：**十件产物一次落盘**；`/app/output/result.json` 是平台统一外层字段的机器可读结果 |
| 预算 | 64 次模型请求 / 900 秒 / 单次响应 16384 tokens；本流水线典型 < 0.5 秒、1 条命令、0 次额外模型请求 |
| 依赖 | 仅 Python 3 标准库（`argparse`/`hashlib`/`json`/`os`/`re`/`sys`/`zipfile`/`xml.etree.ElementTree`）。不联网、不装包、不调用外部渲染器、不产位图 |
| 唯一入口 | `python3 scripts/run_case.py --input <输入目录> --out /app/output` |

**每例固定顺序**：一条命令 `run_case.py` 写齐十件产物 → `verify_outputs.py --out /app/output --docx <原稿.docx>` 输出 `problems: 0` → 主响应直接给 `report.md` 的逐段替换稿与保真核对表。

| 产物（`--out` 目录） | 内容 | 一句话核对 |
|---|---|---|
| `result.json` | 外层 `case_id` / `result` / `evidence` / `status` / `uncertainties` + 计数 + 输入与复现说明 | 五外层字段齐全；`result.targets` 与 `rewrites.json` 全等 |
| `rewrites.json` | 逐目标记录：原文、改稿、逐段可替换段落、改动清单、保真分类计数 | 每目标 `status` 与 `edits` 一致；改稿严格变短或原文保留 |
| `checklist.json` | 保真核对表逐行：`check_id`、类别、核对项、原文依据、改稿依据、状态、说明 | 每目标一行以上；`pass` / `needs_review` 可逐条回源 |
| `protected.json` | 每个目标原文中的受保护词项与字符区间（8 类） | 区间切片逐字等于词项 |
| `evidence.json` | 每条核对项的原文锚点：`quote`、段落号、`start/end`、`verified` | `quote` 逐字等于原稿段落切片，`dangling` 正常为 0 |
| `scope.json` | 原稿名/哈希、段落与高亮总数、目标段落清单、生效配置、输入逐文件哈希、范围规则 | 复现时可核对输入未改动与配置 |
| `report.md` | 人读报告：指标行、逐段改写对照表、逐段替换稿、保真核对表、边界说明 | 报告每个数字与 `result.counts` 一致 |
| `revised.md` | 逐段可直接粘贴的替换稿（每目标一段 `paragraph_revised`） | 目标标题为 `## E01（段落 P2｜rewritten）` |
| `run-log.json` | 确定性步骤、输入哈希、配置步骤、计数、问题清单、除自身与 manifest 外八件哈希 | 不含时间戳、随机数、本机绝对路径 |
| `manifest.json` | 除自身外九件产物的 `sha256` 与字节数 | 逐文件复算一致 |

## 二、输入发现与目标识别（E01—E08）

`run_case.py` 递归列出 `--input` 下全部文件（跳过 `__pycache__`/`.git`），按以下顺序定位：

1. **原稿 `.docx`**：优先文件名含 `C0/P0/case/原稿/manuscript/source/input` 的 `.docx`，忽略 `~$` 临时文件；没有 `.docx` → `fatal_no_docx`。
2. **`case_id`**：先取 `case.json` / `input.json` 的 `case_id`（或 `caseId`/案例编号/`id`），其次其它 JSON 的 `case_id`，再次原稿文件名前缀（如 `C01_固定案例.docx` → `C01`），否则 `"UNKNOWN"`。
3. **配置**（可选）：输入目录中名为 `rewrite_config.json`（或 `rewrite-config.json`）的 JSON，见 §三·B；缺省不报错，解析失败记 `config_unreadable` 并继续用默认值。
4. **目标清单**（三路，依次尝试；命中即用并记入 `scope.label_source`）：
   - `docx_labels`：扫描段落文本中 `E01`—`E99` 标记（正则 `(?<![A-Za-z0-9])E(\d{1,2})(?![0-9])`）。段首标记或“标记独占一段”优先于文中交叉引用；独占一段的标记指向**下一个非空段落**；同段多个标记时按标记所在句子为单位拆分。标记与紧邻的 `:：.、` 不进入正文。
   - `input_json`：遍历输入 JSON，查找含 `E01..E99` 字符串的对象，从 `paragraph/para/index/段` 取整数段号或按 `original/text/quote/原文/句子` 逐字定位段落；原文 < 段落 85% 时按句子为单位。
   - `highlight_order`：按文档顺序取含黄色高亮（`w:highlight` 或非白 `w:shd`）的段落，依次编号 `E01`、`E02`…。
   - 三路皆空 → `no_targets_found`（`status=failed`）。
5. **高亮区间**：每个目标记录原稿黄色高亮在目标正文坐标系中的 `{text,start,end}`；高亮用于标注具体 AI 式表达，改写以所属编号段落为替换单元。

**段落原文**由纯标准库解析 `word/document.xml`：`w:p` → 段落，`w:t` 文本、`w:tab`、`w:br` 还原，`w:rPr/w:highlight`（`val`）与 `w:rPr/w:shd`（非 `auto/ffffff/none` 的 `fill`）还原高亮区间。未编号段落不进入任何目标，也从不被写入改稿。

## 三、改写规则（四式受控改写）

规则是精确词面/句式匹配；每条命中记一条 `edits[]`：`{rule, category, before, after}`。**事务式护栏**：每条候选改动先试算——仅当改后仍满足 R4 保真、长度不增、整段压缩比不低于下限时才落盘，否则跳过该条（不会因一条越界而丢掉其他安全改动）。`category` 取六类：

| 类别 | 式 | 处理 | 中文命中示例 | 英文命中示例 |
|---|---|---|---|---|
| `filler` | 删 | 删除句首/分句首无信息套式及其后标点，保留后文原句 | 众所周知 / 不难看出 / 由此可见 / 值得注意的是 / 需要注意的是 / 值得指出的是 / 需要指出的是 / 综上所述 / 总而言之 / 简言之 / 换言之 / 也就是说 / 统而言之 | It is well known that / It is worth noting that / It is worth mentioning that / There is no doubt that / In other words, / As we all know, / Notably, / Moreover, / Overall, / Taken together, / In fact, |
| `empty_promotion` | 落 | 删除无具体命题承接的空泛拔高与抽象表态（不含数值；句级删除限 ≤46 字且无数字） | “，具有重要的理论意义和广阔的应用前景”“，具有广阔的应用前景”“，以期为后续研究提供参考”“，对风电场运维具有重要的指导意义”“，在叶片运维领域具有广阔的应用前景”“，为检测系统的工程设计提供了参考”“。该方法具有重要的理论意义和实践价值。” | “, which is of great significance”“, providing valuable insights for instructors”“, which sheds new light on X”“, thereby contributing to a better understanding of X”“These findings provide important implications for X.” |
| `mechanical_structure` | 整 | 同段句首出现 ≥2 个不同枚举标记时删除这些标记（单个不删，避免误删步骤顺序） | 首先， / 其次， / 最后， / 第一， / 其一， / 一是， | First, / Second, / Finally, / Firstly, / Thirdly, |
| `wordiness` | 压 | 冗长短语换等义更短表达 | 由于X的原因→由于X；当前情况下→当前；目的是为了→目的是；能够→能；在X的过程中→在X中；对于X而言→对X而言；从X的角度来看→从X角度看；截至目前为止→截至目前 | in order to→to；due to the fact that→because；on the basis of→based on；a wide range of→various；a significant number of→many；is capable of→can；so as to→to；each and every→each；the fact that→that；a large number of→many；a total of 60→60 |
| `repetition` | 压 | 目标段内近重复：靠后句与任一**更早句**（相邻或非相邻）去首部复述导语（“这一结果说明”“上述结果表明/显示”“换言之”等）后 bigram Jaccard ≥ 0.75（相邻）/ ≥ 0.82（非相邻）或整句包含时删除该复述句；显式复述导语句与更早句 bigram 包含度 ≥ 0.55（相邻）/ ≥ 0.62（非相邻）也删；删后整段压缩比下限放宽为 `0.6×max_trim_ratio` | “X 为 68.4%。这一结果说明 X 为 68.4%。”→保留前句；“A 为 18%。B 为 6%。上述结果表明，A 为 18%。”→保留前两句 | 同理（相邻或段内非相邻近重复句） |
| `sentence_split` | 拆 | 已有缩短改动且长句（中文 >70 字、英文 >140 字符）含分号时拆为两句（仅在同次运行有净缩短时启用） | “；”→ “。”（70 字以上长句） | “; ” → “. ” |

**判定与护栏**
- **R1 只改目标段落**：只对目标正文（编号段落去掉标记；句子级目标只替换该句）应用规则；段落中未命中规则的文字逐字保留。
- **R2 不新增任何内容**：规则右侧只有等义更短表达或空串，不生成新事实、新数据、新引文、新结论、新修饰；`落` 只删抽象表态，不补写句子。
- **R3 原句更短才算改写**：`chars_after < chars_before` 且整段压缩比 ≥ 下限（去空白字符计；默认下限 `0.30`，可用 `author_preferences.max_trim_ratio` 配置，夹取到 0.3—0.9；含 `repetition` 改动时该次下限为 `0.6×` 下限）；未命中规则或命中后无变化 → `status=kept_original`，改稿等于原文；低于下限 → 回滚原文并记 `ratio_guard_reverted`。
- **R4 保真守恒（硬约束）**：改写前后按 8 类受保护词项核对——`number`（数字/小数/百分号）、`citation`（作者-年份括号、[n]、（作者，年）等）、`negation`（不/未/无/无法/并未/并非/not/no/never/without/cannot 等）、`hedge`（可能/或许/提示/表明/显示/大约/初步/may/might/could/suggest/indicate/possibly/likely 等）、`booster`（显著/明显/首次/关键/极大/significantly/novel/demonstrate/confirm 等）、`status`（计划/拟/待/未来/下一步/假设/模拟/示例/will/future/proposed/preliminary 等）、`direction`（高于/低于/增加/降低/提高/减少/higher/lower/increase/decrease 等）、`term`（`[A-Z]{2,}` 缩写、引号/书名号/方括号术语）。**每一个原文词项在改稿中至少出现一次**（`missing` 为空；重复复述句被压缩时，保留句中仍携带同一词项）；`number`/`citation`/`negation` 另须**零新增**（`added` 为空）。违反 → 该条改动不落盘；若最终仍违反（不应发生）→ 整目标回滚并记 `fidelity_guard_reverted`。
- **R5 套式词先遮蔽再提取**：提取受保护词项前，先把将被删除的套式/冗长短语/枚举标记/保留术语（`preserve_terms`）/显式复述导语（如“上述结果表明”“这一结果说明”）遮蔽为空格或占位符，避免“不难看出”“First”“不可否认”“（上述结果）表明”里的否定词、booster 或报告动词被误判（复述导语中的报告动词不是对命题本身的限定）。
- **R6 比例与清理**：删除后清理重复标点与多余空格，英文句首及句号后首字母大写；不做同义替换（除表中固定短语）、不调语序、不改数字格式。
- **R7 高亮覆盖判定**：某个高亮文本能被至少一条 `edits.before` 包含（去空白比较），或该高亮恰为 `preserve_terms` 中的保留术语 → `addressed=true`；否则 `all_highlights_addressed=false`，核对表追加一条 `needs_human_review`（不谎称已改善）。
- **R8 保真优先于表达**：涉及研究状态、条件、否定、引文、数值、比较方向的任何改写都不做；候选改动若会丢失任何受保护词项即自动跳过，宁可保留原文并标待复核。
- **R9 配置锁定**：`locked_targets` / `locked_paragraphs` 命中的目标不执行任何规则，原文逐字保留，`guard=locked_by_config`，核对表记一条 `config_lock`（`pass`，不计待复核）。

## 三·B `rewrite_config.json`（可选，全部键可缺省）

| 键 | 类型 | 默认 | 作用 |
|---|---|---|---|
| `language` | enum `auto`/`zh`/`en` | `auto` | `zh` 只用中文规则族、`en` 只用英文规则族；`auto` 两族均启用（中英混排段落各自命中） |
| `genre` | string | `auto` | 体裁标注（如 `research_paper`/`proposal`/`report`），原样记入 `scope.config.genre` |
| `locked_targets` | string[] | `[]` | 目标编号（如 `["E05"]`）逐字锁定，不改写 |
| `locked_paragraphs` | int[] | `[]` | 段落号（1 起）逐字锁定，不改写 |
| `preserve_terms` | string[] | `[]` | 术语清单：改写前以占位符遮蔽、改后还原，任何规则不得改动其字符；高亮恰为该术语时视为已处理 |
| `author_preferences.max_trim_ratio` | number 0.3—0.9 | `0.30` | 整段压缩比下限（越小允许删减越多） |
| `author_preferences.allow_ordinals` | bool | `true` | 是否启用 `mechanical_structure` 枚举标记删除 |
| `author_preferences.allow_split` | bool | `true` | 是否启用长句分号拆分 |
| 其它键 | any | — | 忽略并列入 `scope.config.ignored_keys` |

生效值逐项写入 `scope.json.config`（`applied/file/language/genre/locked_targets/locked_paragraphs/preserve_terms/author_preferences/ignored_keys`），`result.inputs.config_file/config_applied` 与 `run-log.steps[load_config]` 同步记录。配置缺失时 `applied=false`、`file=null`，产物字段不变。文件坏 JSON → 记 `config_unreadable`，按默认值继续（十件照写）。

## 四、`rewrites.json` 逐字段

顶层：`{case_id, policy:"faithful_rewrite_preserve_facts", count, targets:[...]}`。每个目标：

| 字段 | 类型 | 含义与判定 |
|---|---|---|
| `target_id` | string | `E01`…（来自 Word 标记/输入 JSON/高亮顺序），唯一、升序 |
| `paragraph_index` | int | 原稿段落号（`doc.json` 从 1 起） |
| `unit` | enum | `paragraph`（整段替换）或 `sentence`（同段多标记/JSON 给出句中原文时只替换该句） |
| `label_found` / `label_source` | bool / enum | 是否在原稿正文见到编号标记；`docx_labels`/`input_json`/`highlight_order` |
| `language` | enum | `zh`/`en`/`unknown`（按中文字符与拉丁字母占比） |
| `original_text` | string | 被改写的原文单元（段落文本去掉编号标记后的完整文本；句子级为目标句） |
| `revised_text` | string | 改写成稿（`kept_original` 时与 `original_text` 全等） |
| `paragraph_original` / `paragraph_revised` | string | 原稿段落去掉编号标记的正文 / 应用改稿后的**可直接粘贴整段**；`unit=paragraph` 时二者分别等于 `original_text`/`revised_text` |
| `chars_before` / `chars_after` | int | 去空白字符数；`rewritten` 必须 `chars_after < chars_before` |
| `status` | enum | `rewritten`（至少一条 edit）或 `kept_original`（无 edit，原文保留） |
| `all_highlights_addressed` | bool | 段落内每个高亮都被某条 edit 覆盖 |
| `highlights` | array | `{text,start,end,addressed}`，区间相对 `original_text` |
| `edits` | array | `{rule,category,before,after}`，按应用顺序；`category` ∈ `filler`/`empty_promotion`/`mechanical_structure`/`wordiness`/`repetition`/`sentence_split`；`before` 必须逐字见于 `original_text`，`after` 非空时必须见于 `revised_text` |
| `guard` | enum | `ok`（正常改写）/`no_change`（无规则命中）/`ratio_guard_reverted`（低于压缩比下限回滚）/`fidelity_guard_reverted`（保真回滚）/`locked_by_config`（配置锁定，原文保留） |
| `fidelity.ok` | bool | 8 类均无 missing（每个原文词项至少保留一次），且 number/citation/negation 无 added |
| `fidelity.violations` | string[] | 违规类别如 `number_missing`；正常为空 |
| `fidelity.categories.<cat>` | object | `{original:{词项:次数}, revised:{…}, missing:[], added:[]}`，词项为去空白/小写归并的计数键 |

## 五、`checklist.json`（保真核对表）逐字段

顶层：`{case_id, count, summary:{items, pass, needs_review, categories}, rows:[...]}`。每行：

| 字段 | 类型 | 含义与判定 |
|---|---|---|
| `check_id` | string | `E01-01` 格式（目标号 + 两位流水），全表唯一 |
| `target_id` / `paragraph_index` | string / int | 必须对应 `rewrites.json` 的目标与段落号 |
| `category` | enum | `filler`/`wordiness`/`empty_promotion`/`mechanical_structure`/`repetition`/`sentence_split`（改动项）、`number`/`citation`/`negation`/`hedge`/`booster`/`status`/`direction`/`term`（保真项）、`config_lock`（配置锁定项）、`needs_human_review`（待复核项） |
| `check` | string | 核对项说明（改动项：处理类别；保真项：该类保留要求；待复核：是否已实质改善） |
| `original_evidence` | string | 原文逐字依据：改动项为 `edits.before`（去除首尾空白），保真项为原文首个受保护词项，待复核为高亮文本或原文开头；**必须逐字可在 `paragraph_original` 中定位** |
| `revised_evidence` | string | 改稿依据：改动项为 `after`（删除为空串 `""`），保真项为改稿中同一词项，待复核为 `""` |
| `status` | enum | `pass`（核对通过；含 `config_lock` 锁定项）或 `needs_review`（保真项缺失/新增，或规则未覆盖高亮需人工复核表达改善） |
| `note` | string | 改动项记 `before → after`；保真项记原文/改稿词项计数 JSON；待复核记原因 |

行序：先按目标顺序，目标内先改动项、再按 `number→citation→negation→hedge→booster→status→direction→term` 的保真项、最后 `needs_human_review`；`locked_by_config` 目标只写一行 `config_lock`（`original_evidence` 与 `revised_evidence` 均为原文片段，`status=pass`）。`summary.items = len(rows)`，`summary.pass`/`summary.needs_review` 为对应状态行数。

## 六、`protected.json` 与 `evidence.json`

- `protected.json`：`{case_id, count, targets:[{target_id, paragraph_index, categories:{number:[{text,start,end}],…}, counts:{类别:数量}}]}`。8 类键固定；`text == original_text[start:end]`；`counts[cat] == len(categories[cat])`；提取前按 R5 遮蔽套式短语。
- `evidence.json`：`{case_id, count, dangling, rows:[...], anchors:[与 rows 相同]}`。每行 `{check_id, target_id, category, quote, paragraph_index, start, end, verified}`；`quote == 原稿段落文本[start:end]`（对 `checklist.json` 中每条能定位 `original_evidence` 的行各一行）；`dangling = check_items - len(rows)`，正常为 0；`result.evidence` 与 `rows` 全等。

## 七、`result.json` 逐字段

| 字段 | 类型 | 含义 |
|---|---|---|
| `case_id` | string | 案例编号（见第二节） |
| `result.policy` | string | 固定 `faithful_rewrite_preserve_facts` |
| `result.targets` | array | 逐目标：`{target_id, paragraph_index, unit, status, original_text, revised_text, paragraph_original, paragraph_revised, edits:[{category,before,after}], highlights, checks:{total,pass,needs_review}}` |
| `result.counts` | object | 与顶层 `counts` 相同 |
| `evidence` | array | 与 `evidence.json.rows` 全等 |
| `status` | enum | `ok`（有目标、无 issue、无待复核）；`partial`（有目标，但存在 issue 或待复核项）；`failed`（无可用目标/致命输入） |
| `uncertainties` | string[] | `issue:<code>:<target_id或case>`、`needs_review:<check_id>:<category>`，并固定含“机械校验只确认字段完整、编号覆盖、证据逐字回源与受保护词项守恒，不替代人工语义判断。” |
| `deliverables` | object | 十个产物名 → 文件名（同名） |
| `counts` | object | `targets_total`、`targets_rewritten`、`targets_kept`、`edits_total`、`check_items`、`checks_pass`、`checks_needs_review`、`evidence_rows`、`evidence_verified`、`evidence_dangling`、`protected_tokens`、`paragraphs_total`、`highlights_total`、`issues`、`artifacts`(=10) |
| `inputs` | object | `{input_file_count, docx, docx_sha256, paragraphs_total, highlights_total, label_source, contract_source, config_file, config_applied}`（不含输入目录名，换目录重跑逐字节一致） |
| `reproducibility` | object | `{schema_version:"1.0", pipeline:[9 步], deterministic:true, clock:false, network:false, random:false}` |
| `outputs` | object | 输入 JSON 声明 `output_contract` 时按字段名填（顶层优先，其次 `result.result` 内字段，未识别填 `null`）；未声明为 `{}` |
| `contract_fields` | string[] | 本次实际填充的声明字段名 |

## 八、`run-log.json`、`manifest.json`、`report.md`、`revised.md`

- `run-log.json`：`{case_id, schema_version, tool:"run_case.py", status, exit_code(0 ok / 4 partial|failed), python:"主.次", network:false, clock:false, random:false, inputs:[{role:"input_file",name,sha256}], steps:[discover,load_config,extract_docx,detect_targets,rewrite,fidelity_check,build_checklist,evidence_anchor,assemble,manifest], counts, issues:[{code,target_id,detail}], artifacts:[除 run-log 与 manifest 外八件 {name,sha256,bytes}]}`；`load_config` 步记 `{step:"load_config", applied, locked}`；不含时间戳与绝对路径。
- `scope.json`：`{case_id, docx, docx_sha256, paragraphs_total, highlights_total, targets_total, label_source, target_paragraphs:[段落号升序], paragraphs_out_of_scope, scope_rule, config:{applied,file,language,genre,locked_targets,locked_paragraphs,preserve_terms,author_preferences,ignored_keys}, inputs:[{name,bytes,sha256}]}`；`target_paragraphs` = 去重后的目标段落号，`paragraphs_out_of_scope = paragraphs_total - len(target_paragraphs)`，`inputs` 为 `--input` 下逐文件哈希（按相对路径排序）。
- `manifest.json`：`{case_id, schema_version, file_count:9, files:[除 manifest 外九件 {name,sha256,bytes}]}`。
- `report.md` 固定行：标题 `# 保真改写报告（case_id=…）`；`- 目标总数：N（已改写 a / 保留原文 b）`；`- 编辑操作：E 条`；`- 保真核对项：M 条（通过 P / 待复核 R）`；`- 证据锚点：X 条（已验证 V，悬空 D）`；`- 校验问题：I 条`；`- 状态：…`；表 `| 编号 | 段落 | 单位 | 状态 | 字数 原→改 | 改动摘要 | 保真通过/总 |` 每目标一行；`## 逐段替换稿（可直接粘贴）` 每目标 `### E01｜段落 P2｜状态` + `原文：…` + `改稿：…`；`## 保真核对表` 表头 `| 核对编号 | 目标 | 类别 | 核对项 | 原文依据 | 改稿依据 | 状态 |` 每核对项一行；`## 边界与方法说明`（三条：范围、四式不改事实、config 规则）。单元格内 `|` 转义为 `\|`、换行替为空格。**主响应可直接用这份表与替换稿作答。**
- `revised.md`：`# 逐段替换稿（case_id=…）`，每目标 `## E01（段落 P2｜rewritten）` + 空行 + `paragraph_revised` + 空行。

## 九、校验、问题码与状态

**问题码**（记入 `run-log.issues` 与 `uncertainties`）：

| 问题码 | 触发条件 | 级别 |
|---|---|---|
| `fatal_input_dir_missing` | `--input` 不存在 | 致命 |
| `fatal_no_docx` / `fatal_docx_unreadable` | 输入目录无 `.docx` / 无法解析 `word/document.xml` | 致命 |
| `no_targets_found` | 无编号标记、无 JSON 映射、无高亮段落 | 致命 |
| `input_json_unreadable` | 某 `.json` 解析失败（其余流程继续） | 结构 |
| `config_unreadable` | `rewrite_config.json` 解析失败或非对象（按默认配置继续，十件照写） | 结构 |
| `empty_target_text` | 目标段落去标记后无正文 | 结构 |
| `duplicate_target_id` | 目标编号重复 | 结构 |
| `target_unresolved` | 原稿有 E 标记但解析不到其段落 | 结构 |
| `fidelity_violation` | 改写违反 R4（正常已被回滚，回滚后仍记） | 软 |
| `rewrite_guard_ratio_guard_reverted` / `rewrite_guard_fidelity_guard_reverted` | 安全护栏回滚某目标 | 软 |
| `evidence_dangling` | 存在无法逐字定位的核对依据 | 软 |

**状态唯一规则**：`records == 0` → `failed`；否则任一无 `ok` 条件（`issues` 非空或 `checks_needs_review > 0`）→ `partial`；否则 `ok`。`exit_code`：`ok`→0，`partial`/`failed`→4；`--out` 不可写→2 且不谎称成功。**任何输入异常也必须写齐十件产物**（空目标、`status=failed`、计数清零、`uncertainties` 说明缺什么），输出目录永不为空。

**`verify_outputs.py` 独立复核**（不 import 同包任何脚本，自行重写正则与不变量）：
1. 十件齐全且 JSON 可解析；`manifest.files` 九件、`run-log.artifacts` 八件哈希/字节数与磁盘一致；八个 JSON 的 `case_id` 一致。
2. `result.targets` 与 `rewrites.targets` 编号顺序一致；每个 `rewritten` 有 edits 且改稿更短，`kept_original` 无 edits 且改稿等于原文；`chars_before/after` 与去空白长度一致；`paragraph_original` 是原稿段落的逐字子串；`edits.before` 见于原文、`after` 见于改稿。
3. 独立重算 number / citation 词项集合与 `fidelity` 报告一致（每个原文数值至少出现一次且无新增、引文词项集合不变），missing/added 为空；独立重算受保护数字区间切片等于原文；`guard` 取值合法，`locked_by_config` 目标必须 `kept_original` 且改稿等于原文，`scope.config` 的锁定集合与 `guard` 逐目标一致。
4. 核对表：`count/summary` 与行一致、`check_id` 唯一且格式正确、类别合法、每行 `original_evidence` 逐字可在 `paragraph_original` 定位、`pass` 的保真行有 `revised_evidence`、`config_lock` 行对应的目标确为逐字锁定。
5. 证据：每行 `quote == 原稿段落[start:end]`、`verified=true`、`dangling == check_items - len(rows)`；`result.evidence == evidence.rows`。
6. `counts` 各项由产物重算一致；`status`/`exit_code` 与规则一致；`report.md` 六条固定行与全部编号/核对行在表中各出现一次；`revised.md` 含每目标 `paragraph_revised` 与标题行；`scope.json` 段落数/目标段落/输入哈希一致。
7. 输出 `problems: N`，仅 N=0 退出 0。

## 十、异常处置

| 情形 | 脚本行为 | 交付口径 |
|---|---|---|
| 输入目录找不到 `.docx` | 仍写十件：`status=failed`、`targets_total=0`、issue `fatal_no_docx`、退出 4 | `uncertainties` 说明缺原稿，不编造段落 |
| `.docx` 损坏或非合法 OOXML | 同上，issue `fatal_docx_unreadable` | 不谎称抽取成功 |
| 无 E 标记 / 无 JSON 映射 / 无高亮段落 | `no_targets_found`，十件照写，`status=failed` | 需人工确认编号方式，不猜测段落 |
| 编号标记独占一段 | 指向下一个非空段落（标记段本身不改） | 正常继续 |
| 同段多个 E 标记 | 按标记所在句子拆分为多个 `unit=sentence` 目标 | 每个编号一条记录 |
| 输入 JSON 损坏 | 记 `input_json_unreadable`，其余输入继续解析 | `status` 可为 `partial` |
| 高亮颜色非 yellow（`w:shd` 底纹） | 解析为高亮区间，`color` 记 `shd:RRGGBB` | 正常继续 |
| 某目标无规则命中 | `status=kept_original`，改稿=原文，核对表加 `needs_human_review` | `status=partial`，如实标待复核 |
| `rewrite_config.json` 缺失 | 默认配置（`applied=false`），字段照写 | 正常继续 |
| `rewrite_config.json` 坏 JSON | 记 `config_unreadable`，按默认配置继续 | `status=partial`，十件照写 |
| 目标命中 `locked_targets`/`locked_paragraphs` | 原文逐字保留，`guard=locked_by_config`，核对表写一行 `config_lock`（pass） | 不计待复核；其余目标正常改写 |
| 规则命中后违反保真或压缩过度 | 回滚该目标为原文并记 issue | 不冒险交付失真改稿 |
| `case.json` 声明 `output_contract` | `result.outputs` 按字段名填并写 `contract_fields` | 声明字段不丢 |
| `/app/output` 不可写 | stderr 报真实错误，退出 2 | 不谎称成功 |

## 十一、换案例复用

- 换题不改脚本：固定案例的 E01—E08 只需在原稿中以文本编号或黄色高亮出现；编号位置、段落数量、中英文比例、是否有公开案例（P01 为 9 处）都由同一入口自动识别。
- 只给 `.docx` 与 `case.json` 时可运行：`python3 scripts/run_case.py --input /input --out /app/output`；输入目录名不进入任何产物，换目录重跑逐字节一致，产物字段不变。
- 每个案例输出到各自目录（如 `/app/output/C01`、`/app/output/C02`）；重复运行覆盖同目录，逐字节一致。
- 增加新规则只需在 `rewrite.py` 的常量表追加精确短语（保持只删不增、等义更短；事务式护栏会自动拦截任何丢词项的候选）；`textscan.py` 的遮蔽表同步加入被删短语，避免套式词被计入受保护词项；`verify_outputs.py` 无需改动。
- 语言/体裁/锁定范围/保留术语变化用 `rewrite_config.json` 表达（§三·B），不改变十件产物字段；`auto` 下中文与英文规则在同一入口内按各自模式生效，混合段落可同时命中。

## 十二、资源清单

| 文件 | 用途 | 是否必需 |
|---|---|---|
| `SKILL.md` | 本契约 | 必需 |
| `SUBMISSION.md` | 提交说明（好任务/好作品/好效果） | 必需 |
| `GITHUB_URL.txt` | 公开仓库链接与入口文件 | 必需 |
| `scripts/run_case.py` | 唯一入口：发现→抽取→识别目标→改写→保真核对→锚点→十件产物 | 必需 |
| `scripts/rewrite.py` | 确定性删减规则引擎（中英） | 必需 |
| `scripts/textscan.py` | 受保护词项扫描、套式遮蔽、保真比对 | 必需 |
| `scripts/extract_docx.py` | `.docx` 段落与高亮抽取（纯标准库） | 必需 |
| `scripts/verify_outputs.py` | 独立复核器（不 import 同包脚本），输出 `problems: N` | 必需 |
| `scripts/sample_docx.py` | 由 `⟦…⟧` 标记文本生成字节确定的测试 `.docx`（含固定 zip 时间戳） | 测试用 |
| `example/cases/P01/` | 公开开发样例：`input.json`、`doc_markup.txt`、`scope.md` | 参考 |
| `example/outputs/P01/` | 由本包在 P01 上真跑出的十件产物（与重跑逐字节一致） | 参考 |
| `example/cases/E02/` | 第二公开样例：四式改写 + `rewrite_config.json`（锁定 E05、保留术语、压缩比 0.3） | 参考 |
| `example/outputs/E02/` | 由本包在 E02 上真跑出的十件产物（含 `config_lock` 行） | 参考 |

## 十三、最小示例（P01 / E02 公开开发样例）

输入（P01）：`doc_markup.txt` 中 `E01 ⟦众所周知⟧，形成性反馈是影响在线学习坚持性的关键因素之一（李华，2023）。`

```bash
# 1) 由标记文本生成原稿 .docx（评测环境已有原稿，可跳过）
python3 scripts/sample_docx.py --markup example/cases/P01/doc_markup.txt --out /app/work/P01_公开开发案例.docx
# → paragraphs=11（9 处黄色高亮 = 9 个编号目标 E01—E09）

# 2) 唯一命令写齐十件产物（输入目录放 .docx + input.json + 其它案例文件）
python3 scripts/run_case.py --input /input --out /app/output
# → {"case_id":"P01","status":"ok","exit_code":0,"targets":9,"rewritten":9,"kept":0,
#    "edits":9,"check_items":21,"needs_review":0,"issues":0,"outputs":10}

# 3) 独立复核
python3 scripts/verify_outputs.py --out /app/output --docx /input/P01_公开开发案例.docx
# → problems: 0
```

E01 改写结果：`形成性反馈是影响在线学习坚持性的关键因素之一（李华，2023）。`（删去“众所周知，”）；E05 `a total of 60`→`60`；其核对行 `E01-01 filler / E01-02 number(2023) / E01-03 citation(（李华，2023）) / E01-04 booster(关键)` 全部 `pass`。

配置样例 E02（`input.json` + `rewrite_config.json` + `doc_markup.txt`，5 个目标）：

```bash
python3 scripts/sample_docx.py --markup example/cases/E02/doc_markup.txt --out /app/work/E02_公开样例.docx
python3 scripts/run_case.py --input <含 E02 三件与 E02_公开样例.docx 的目录> --out /app/output
# → {"case_id":"E02","status":"ok","exit_code":0,"targets":5,"rewritten":4,"kept":1,
#    "edits":8,"check_items":13,"needs_review":0,"issues":0,"outputs":10}
```

| 目标 | 命中 | 结果 |
|---|---|---|
| E01 | `mechanical_structure` ×3（First/Second/Finally，同段 3 个才删） | `The pilot recruited 48 undergraduates. Each student completed two surveys. The logs were coded for dropout.` |
| E02 | `repetition`（删“这一结果说明干预组完成率为 68.4%。”，数值 68.4 在保留句仍在） | `干预组完成率为 68.4%。` |
| E03 | `empty_promotion`（`, providing valuable insights for instructors`） | `The framework was tested on 120 students.` |
| E04 | `wordiness`(能够→能) + `filler`(众所周知，) + `empty_promotion`(，具有重要的理论意义和广阔的应用前景)；`自适应反馈（AF）` 按 `preserve_terms` 原样保留 | `自适应反馈（AF）能提升完成率。` |
| E05 | `locked_targets` 命中 → 不改写，`guard=locked_by_config`，核对行 `E05-01 config_lock pass` | `综上所述，样本量有限，结论仍需进一步验证。` |

反例（边界）：若某处高亮为 `⟦Despite the small sample, the effect remained significant after adjustment⟧.`，无规则命中 → `status=kept_original`、改稿与原文全等、核对表追加 `needs_human_review`（`status=partial`，退出 4）；若手工把改稿中的 `2023` 改成 `2024`，`verify_outputs.py` 报 `number lost / added` 与 `problems: N>0` 且不通过。
