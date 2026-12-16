# SUBMISSION.md

## 好任务

本题属于科研写作赛道的「保真改写」：编辑已在 Word 原稿中用编号（E01—E08）与黄色高亮圈定若干 AI 味句段，作者需要逐段交付可直接替换原文的成稿，并附保真核对表；改写要真正改善表达（删套话、整机械结构、压重复与冗词、删空泛拔高），同时一字不丢地保住事实、条件、引文落点、证据关系与论断力度。本 Skill 面向的正是这类「只改圈定段落、逐段可替换、保真可逐项核对」的任务：输入是含编号/高亮标记的 `.docx` 原稿、案例 JSON 与可选的 `rewrite_config.json`，输出是十件机器可读 + 人读产物；不处理整篇自由创作、不处理未编号段落、不做扩写或事实补全，也不输出任何未在原稿出现的数字、引文或结论。

选择理由：写作者（尤其是模型）在「改得更好」时最容易两端失守——要么只删几句套话（几乎不产生相对白板的增量），要么越界把“可能”改成“表明”、把“计划开展”写成“已完成”、删限定时顺手删掉数值、把引文改挂到另一句主张。一个只靠提示词的改写很容易在这里失分；把「删/整/压/落四式受控改写 + 事务式保真护栏 + 逐字回源证据 + 保真核对表 + 配置化边界」做成可重复执行的契约，才能让增益稳定且可被独立复核。

## 好作品

入口为 `SKILL.md`（契约，279 行、约 35 KB），配套 6 个纯标准库脚本、两个公开样例（P01 / E02）：

- `scripts/run_case.py`：**唯一入口**。递归发现输入 `.docx`、`.json` 与可选 `rewrite_config.json`；`extract_docx.py` 解析段落与黄色高亮；按三级优先识别目标（Word 正文 `E01..` 标记 → 输入 JSON 的 E 编号映射 → 高亮段落按文档顺序），再按配置（`language` 规则族、`locked_targets`/`locked_paragraphs` 锁定、`preserve_terms` 术语占位保护、`author_preferences.max_trim_ratio`/`allow_ordinals`/`allow_split`）确定改写上下文；一次落盘十件产物：`result.json`、`rewrites.json`、`checklist.json`、`protected.json`、`evidence.json`、`scope.json`、`report.md`、`revised.md`、`run-log.json`、`manifest.json`；异常输入（缺原稿、坏 JSON、坏配置、无目标）也照写齐十件。
- `scripts/rewrite.py`：**四式受控改写内核**（v1.1.0 相对 v1.0.0 的主变量；v1.2.0 只扩充规则覆盖）：① 删：中英套式/元话语（众所周知、值得注意的是、需要注意的是、值得指出的是、It is worth noting that、It is worth mentioning that、In other words、As we all know、In fact 等）；② 整：同段句首出现 ≥2 个不同枚举标记（首先/其次/最后、First/Second/Finally 等）才删（单个保留，避免误删步骤顺序）；③ 压：中英冗长短语等义简洁化（由于X的原因→由于X、能够→能、在X的过程中→在X中、对于X而言→对X而言、in order to→to、on the basis of→based on、a wide range of→various、a significant number of→many、is capable of→can、the fact that→that、a total of 60→60 等），以及**目标段内**近重复压缩（靠后句与任一更早句——相邻或非相邻——去首部复述导语如“这一结果说明”“上述结果表明/显示”后 bigram Jaccard ≥ 0.75（相邻）/≥ 0.82（非相邻）或整句包含、或显式复述导语句 bigram 包含度 ≥ 0.55（相邻）/≥ 0.62（非相邻）时删该复述句；把 v1.0.0 的“只删套话”扩展到删复述句）；④ 落：删除无具体命题承接的空泛拔高与抽象表态（“具有重要的理论意义和广阔的应用前景”“对X具有重要的指导意义”“在X领域具有广阔的应用前景”“为X的设计提供了参考”“以期为后续研究提供参考”“该方法具有重要的理论意义和实践价值。”“These findings provide important implications for X.”“which sheds new light on X”“thereby contributing to a better understanding of X”等），只删不编；另有分号长句拆分（`sentence_split`，仅在同次运行已有净缩短时启用）。**事务式护栏**：每条候选改动先试算保真、长度与压缩比，通过才落盘，否则跳过该条（不会因一条越界而丢掉其余安全改动）；命中与护栏全部记入 `edits[]` 与 `guard`。
- `scripts/textscan.py`：8 类受保护词项扫描（number / citation / negation / hedge / booster / status / direction / term）；提取前先遮蔽将被删除的套式、冗长短语、枚举标记与保留术语，避免“不难看出”“First”“不可否认”里的否定词或 booster 被误计。
- `scripts/verify_outputs.py`：**独立复核器**，不 import 同包任何脚本，自行重写正则与不变量；对十件产物复算哈希、计数、受保护词项（每个原文数值/引文至少保留一次且无新增）、证据切片、锁定目标与配置一致性、状态与报告行，输出 `problems: N`。
- `scripts/extract_docx.py` / `scripts/sample_docx.py`：标准库 `.docx` 抽取与由 `⟦…⟧` 标记文本生成字节确定的测试原稿（固定 zip 时间戳，仅测试用，不随包附带任何二进制）。

调用：`python3 scripts/run_case.py --input /input --out /app/output`；复核：`python3 scripts/verify_outputs.py --out /app/output --docx <原稿.docx>`。契约逐字段写明输入发现顺序、十件产物每个字段的类型/取值/判定、六类编辑与五值 `guard`、配置项逐字段、状态唯一规则、问题码与异常处置表、换案例复用方式与资源清单。复用到新案例不需要改脚本：编号位置、段落数、中英文比例、是否带配置与公开样例都由同一入口识别。

## 好效果

以下均为本地实际运行结果（Python 3.13 纯标准库环境，本机未安装 pandas/numpy/matplotlib/python-docx 等第三方库）：

- **P01 公开开发样例**（自编教育学期刊稿，11 段、9 处黄色高亮 = E01—E09）：`run_case.py` 输出 `status=ok`、9/9 目标改写、9 条编辑操作、21 条保真核对全部 `pass`、21 条证据全部 `verified=true`、`dangling=0`；`verify_outputs.py --docx` 输出 `problems: 0`；单次约 0.4 秒；同一输入连续两次运行十件产物 md5 逐字节一致，且与随包 `example/outputs/P01/` 完全一致。改例：E01 删「众所周知，」；E04 删句中「综上所述，」；E03/E08 删空泛前景；E05 `a total of 60`→`60`；E06 `in order to`→`to`；E07 `It is worth noting that`→删；数值、引文、否定、限定词逐项核对保留。
- **E02 配置与四式公开样例**（自编合成，7 段、5 目标：`rewrite_config.json` 锁定 E05、保留术语“自适应反馈（AF）”、`max_trim_ratio=0.3`）：`status=ok`、4 改写 + 1 锁定、8 条编辑、13 条核对全 `pass`、`problems: 0`、两跑逐字节一致且与随包 `example/outputs/E02/` 一致。实际效果：E01 英文 `First/Second/Finally` 三个机械枚举标记同段才删除（`The pilot recruited 48 undergraduates. Each student completed two surveys. The logs were coded for dropout.`）；E02 删除复述句“这一结果说明干预组完成率为 68.4%。”保留 `干预组完成率为 68.4%。`；E03 删 `, providing valuable insights for instructors`；E04 同时命中 `能够→能`、删 `众所周知，`、删 `，具有重要的理论意义和广阔的应用前景` 且术语原样保留 → `自适应反馈（AF）能提升完成率。`；E05 锁定目标原文不动，核对表记 `E05-01 config_lock pass`。
- **仿固定案例段落探针（不随包，本地运行，v1.2.0 复跑）**：C01 式可行性报告段（7 目标）——`需要注意的是，` 删除；`首先/其次/最后` 三标记删除且不碰数字（`1:1`、`2 MW`）与“拟/尚未/待”状态词；`，在叶片运维领域具有广阔的应用前景` 与 `，对风电场运维具有重要的指导意义` 两条空泛尾删除；`在方案设计的过程中→在方案设计中`、`，为风电叶片检测系统的工程设计提供了参考` 删除；相邻重复整句删后句；已清楚段与仅含“拟/待”段无规则命中→`kept_original`、`needs_human_review`。C02 式生态段——3 句段中“上述结果表明，增温使土壤呼吸速率提高 18%。”与前句非相邻近重复被删（保留“18%”）；相邻重复“这一结果可能是由于叶片比叶面积增大所致。”删后句（“可能”仍保留在保留句）。C03 式英文段——`In other words,`、`As we all know,`、`It is worth mentioning that` 删除；`a wide range of→various`；`, which sheds new light on how learners negotiate meaning` 删除；`on the basis of→based on`；`3 of 12 sessions`、`24 hours`、`Grade 10` 等数字全部保留。三组探针各跑 2 次十件产物 md5 逐字节一致、`verify_outputs.py problems: 0`。反向护栏：含 `无损检测`（“无”属否定保护）的拔高尾被事务式护栏拒绝删除（不丢受保护词项）。
- **边界与异常（本地运行）**：E02 英文 8 高亮段落（无 E 标记 → `highlight_order` 回退）7 改写、1 段无规则命中 → `status=kept_original`、`needs_human_review`、`status=partial`、退出 4、十件齐全、`problems: 0`；仅 JSON 映射无标记无高亮、标记独占一段、单行英文、缺原稿、坏 JSON + 无目标均行为与契约一致且 `problems: 0`；`rewrite_config.json` 坏 JSON → `config_unreadable`、`applied=false`、其余照常；`locked_paragraphs=[4]` → 仅 E03 锁定、其余 8 目标正常改写；`language: en` 下中文规则族停用（无改动）；`allow_ordinals: false` 下枚举保留；`max_trim_ratio: 0.85` 时仅删到下限为止。
- **反例/篡改检出**：对 P01 产物做 6 类篡改（改稿数字 2023→2024、清空 `revised.md`、改错 `status`、删除核对行、写入绝对路径、改错计数），`verify_outputs.py` 全部以 `problems: N>0`（退出 1）检出。
- **包体与依赖**：35 个文本文件、约 319 KB（≤50 文件 / ≤500KB 单文件 / ≤2MB）；仅 `json`/`re`/`os`/`sys`/`argparse`/`hashlib`/`zipfile`/`xml.etree.ElementTree` 标准库；无联网、无时钟、无随机、无外部渲染器、无位图代码。
- **已知限制**：规则是词面/句式级确定性改写，不生成新句；不覆盖语义级重排、同义替换（表内固定短语除外）或非词典表述；被高亮但未命中的表达原样保留并标 `needs_human_review`（不谎称改善）；不处理 `.doc` 旧格式、批注或修订痕迹；重复句压缩只覆盖同一目标段内（相邻或非相邻）且受保真护栏约束（若被删句含唯一数值/引文/受保护词项会自动跳过）；所有结论以本地自编样例为准，未获得任何平台基准分数。
