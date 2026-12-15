# SUBMISSION.md

## 好任务

本题属于科研写作赛道的「保真改写」：编辑已在 Word 原稿中用编号（E01—E08）与黄色高亮圈定若干 AI 味句段，作者需要逐段交付可直接替换原文的成稿，并附保真核对表；改写要真正改善表达（清套话、删空泛拔高、等义简洁化），同时一字不丢地保住事实、条件、引文落点、证据关系与论断力度。本 Skill 面向的正是这类「只改圈定段落、逐段可替换、保真可逐项核对」的任务：输入是含编号/高亮标记的 `.docx` 原稿与案例 JSON，输出是十件机器可读 + 人读产物；不处理整篇自由创作、不处理未编号段落、不做语义扩写或事实补全，也不输出任何未在原稿出现的数字、引文或结论。

选择理由：写作者（尤其是模型）在「改得更好」时最容易越界——把“可能”改成“表明”、把“计划开展”写成“已完成”、删套话时顺手删掉限定与数值、把引文改挂到另一句主张。一个只靠提示词的改写很容易在这里失分；把「受控删减规则 + 受保护词项守恒 + 逐字回源证据 + 保真核对表」做成可重复执行的契约，才能让增益稳定且可被独立复核。

## 好作品

入口为 `SKILL.md`（契约，241 行），配套 6 个纯标准库脚本与 1 个公开开发样例：

- `scripts/run_case.py`：**唯一入口**。递归发现输入 `.docx` 与 `.json`，`extract_docx.py` 解析段落与黄色高亮；按三级优先识别目标（Word 正文 `E01..` 标记 → 输入 JSON 的 E 编号映射 → 高亮段落按文档顺序），生成 `rewrites.json` 原文/改稿/逐段可替换段落、`protected.json` 八类受保护词项、`checklist.json` 保真核对表、`evidence.json` 逐字锚点、`scope.json`、`report.md`、`revised.md`、`run-log.json`、`manifest.json` 与 `result.json` 共十件产物，一次落盘；异常输入也照写齐十件（`status=failed` 或 `partial`）。
- `scripts/rewrite.py`：确定性受控删减规则，只做三类 `filler`（句首/分句首无信息套式）、`empty_promotion`（纯评价性附加句段）、`wordiness`（英文冗长短语等义简洁化）；不生成新内容，不调语序，不改数字、引文、否定、限定、研究状态、比较方向、术语。命中与护栏（压缩比下限、保真回滚）全部记入 `edits[]` 与 `guard`。
- `scripts/textscan.py`：8 类受保护词项扫描（number / citation / negation / hedge / booster / status / direction / term），提取前先遮蔽将被删除的套式短语，避免“不难看出”“There is no doubt that”里的否定词被误计。
- `scripts/verify_outputs.py`：**独立复核器**，不 import 同包任何脚本，自行重写正则与不变量；对十件产物逐个复算哈希、计数、受保护数字与引文、证据切片、状态与报告行，输出 `problems: N`。
- `scripts/extract_docx.py` / `scripts/sample_docx.py`：标准库 `.docx` 抽取与由 `⟦…⟧` 标记文本生成字节确定的测试原稿（固定 zip 时间戳，仅测试用，不随包附带任何二进制）。

调用：`python3 scripts/run_case.py --input /input --out /app/output`；复核：`python3 scripts/verify_outputs.py --out /app/output --docx <原稿.docx>`。契约逐字段写明输入发现顺序、十件产物每个字段的类型/取值/判定、规则清单、状态唯一规则、问题码与异常处置表、换案例复用方式与资源清单。复用到新案例不需要改脚本：编号位置、段落数、中英文比例、是否带公开样例都由同一入口识别。

## 好效果

以下均为本地实际运行结果（Python 3.13 标准库环境，本机无 pandas/numpy 等第三方库）：

- **P01 公开开发样例**（自编教育学期刊稿，11 段、9 处黄色高亮 = E01—E09）：`run_case.py` 输出 `status=ok`、9/9 目标改写、9 条删减操作、22 条保真核对全部 `pass`、22 条证据全部 `verified=true`、`dangling=0`；`verify_outputs.py --docx` 输出 `problems: 0`；单次约 0.24 秒；同一输入连续两次运行十件产物 md5 逐字节一致，且与随包 `example/outputs/P01/` 完全一致。改例：E01「众所周知，形成性反馈是……（李华，2023）。」→「形成性反馈是……（李华，2023）。」；E03 删去「，具有重要的理论意义和广阔的应用前景」；E07「It is worth noting that the effect…」→「The effect…」；数值、引文、否定、限定词逐项核对保留。
- **边界样例**（不随包，本地运行）：E02 英文 8 个高亮段落（无 E 标记 → 走 `highlight_order` 回退），7 段改写、1 段高亮无安全规则命中 → `status=kept_original`、核对表追加 `needs_human_review`、`status=partial`、退出 4、十件产物齐全、`verify_outputs.py` 为 `problems: 0`；E03 仅 JSON 给出 E01 映射、无标记无高亮 → 经 `input_json` 命中并改写；E04 标记独占一段 → 指向下一段；E05 缺原稿、E06 坏 JSON 且无目标 → `status=failed`、十件仍落盘、`problems: 0`；E07 单行单高亮 → `status=ok`。
- **反例/篡改检出**：对 P01 产物做 6 类篡改（改稿数字 2023→2024、清空 `revised.md`、改错 `status`、删除核对行、写入绝对路径、改错计数），`verify_outputs.py` 全部以 `problems: N>0`（退出 1）检出；手工把改稿数字改掉会同时触发 `number lost/added` 与证据/计数不一致。
- **包体与依赖**：仅 `json`/`re`/`os`/`sys`/`argparse`/`hashlib`/`zipfile`/`xml.etree.ElementTree` 标准库；无联网、无时钟、无随机、无外部渲染器、无位图。
- **已知限制**：规则只覆盖词典中列出的套式、空泛拔高与冗长短语；被高亮但未命中的表达会原样保留并标 `needs_human_review`（不谎称改善）；不处理语义级重排、同义替换或长句拆分；句子级目标仅在同段多标记或 JSON 给出句中片段时启用；不解析 `.doc` 旧格式、批注或修订痕迹，仅识别 `w:highlight` 与非白 `w:shd`；所有结论以本地自编样例为准，未获得任何平台基准分数。
