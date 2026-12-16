#!/usr/bin/env python3
"""Deterministic text scanners used by the faithful-rewrite pipeline.

Pure standard library (re, collections). No clock, no randomness, no network.
All scanners work on plain strings and return plain lists/dicts so that the
same functions can be re-implemented independently by verify_outputs.py.
"""
import re

# ---------------------------------------------------------------------------
# Filler spans that may legitimately disappear during rewriting. They are
# masked before protected-token extraction so that, e.g., "不难看出" is not
# mistaken for a negation "不".
# ---------------------------------------------------------------------------
FILLER_MASK = [
    "众所周知", "不难看出", "不难发现", "显而易见", "毋庸置疑",
    "值得注意的是", "值得一提的是", "需要指出的是", "需要说明的是",
    "需要强调的是", "必须指出的是", "应当指出的是", "应当说明的是",
    "综上所述", "总而言之", "总的来说", "简而言之", "概括而言",
    "It is well known that", "It is worth noting that", "It is important to note that",
    "It is noteworthy that", "It is clear that", "It is undeniable that",
    "It is obvious that", "It should be noted that", "It should be emphasized that",
    "It should be mentioned that", "There is no doubt that",
    "Notably", "Importantly", "Interestingly", "Strikingly", "Furthermore",
    "Moreover", "Additionally", "In addition", "In summary", "In conclusion",
    "To sum up", "Taken together", "Overall",
    "in order to", "due to the fact that", "owing to the fact that",
    "for the purpose of", "at the present time", "in the near future",
    "a large number of", "a small number of", "the majority of",
    "in spite of the fact that", "despite the fact that",
    "has the ability to", "have the ability to", "is able to", "are able to",
    "make a contribution to", "made a contribution to", "as a matter of fact",
    "in the event that", "a total of",
    # v1.1.0 additions: new fillers, wordy phrases and mechanical ordinals that
    # rewrite.py may delete (masked so their chars are never counted as
    # protected tokens, e.g. "First" -> booster "first", "不可否认" -> "不").
    "毫无疑问", "不可否认", "需要明确的是", "值得关注的是", "总体而言",
    "一般而言", "进一步而言", "具体而言", "换句话说", "换言之", "也就是说",
    "由此可见", "从某种意义上说", "从某种意义上讲", "就目前而言",
    "Importantly", "Crucially", "Essentially", "Basically", "In fact",
    "In essence", "In brief", "In short", "In a nutshell", "All in all",
    "By and large", "To conclude", "To summarize", "Briefly",
    "It is widely known that", "It is generally believed that", "It can be seen that",
    "It is often said that", "It goes without saying that",
    "prior to", "subsequent to", "in the absence of", "with the exception of",
    "in the context of", "an increasing number of", "for the reason that",
    "in the vicinity of", "the fact that",
    "首先", "其次", "再次", "最后", "第一", "第二", "第三", "第四", "第五",
    "其一", "其二", "其三", "一是", "二是", "三是",
    "Firstly", "Secondly", "Thirdly", "Fourthly", "Lastly", "Finally",
    "First", "Second", "Third", "Fourth",
    "目的是", "原因是",
    # v1.2.0 additions: new CN/EN meta-discourse, wordy phrases and tails that
    # rewrite.py may delete (masked before protected-token extraction).
    "需要注意的是", "值得指出的是", "应该指出的是", "应该说明的是", "值得说明的是",
    "值得强调的是", "需要说明一点", "不可否认的是", "显而易见的是", "统而言之",
    "简言之", "从总体上来看", "从总体上看", "不难理解", "不得不说",
    "特别需要指出的是", "特别值得注意的是",
    "In other words", "That is to say", "Put simply", "Simply put",
    "To put it simply", "Needless to say", "As is well known", "As we all know",
    "As is widely known",
    "It is important to realize that", "It must be noted that",
    "It is worth mentioning that", "It is worth emphasizing that",
    "It is worth pointing out that", "It should be kept in mind that",
    "It is necessary to note that", "One should note that", "We should note that",
    "on the basis of", "in the field of", "in the area of", "with regard to",
    "with respect to", "in relation to", "a variety of", "a wide range of",
    "a great deal of", "a large amount of", "a considerable amount of",
    "a significant number of", "a considerable number of", "is capable of",
    "are capable of", "as a consequence of", "in light of the fact that",
    "on account of the fact that", "in view of the fact that", "with the aim of",
    "by means of", "in the direction of", "so as to", "in an effort to",
    "each and every", "first and foremost",
    # v1.2.0: explicit restatement leads (meta-discourse shells whose reporting
    # verb such as 表明/显示 is not a substantive hedge of the sentence claim)
    "这一结果表明", "这一结果说明", "这一结果显示", "这一结果提示", "这一结果证实",
    "这一结果意味着", "这一结果证明", "该结果表明", "该结果说明", "该结果显示",
    "该结果提示", "该结果证实", "该结果意味着", "此结果表明", "此结果说明",
    "此结果显示", "此结果提示", "上述结果表明", "上述结果显示", "上述结果说明",
    "上述结果提示", "上述结果证实", "上述结果意味着", "上述发现表明", "上述发现显示",
    "上述发现说明", "上述发现提示", "这一发现表明", "这一发现显示", "这一发现说明",
    "这一发现提示", "该发现表明", "该发现显示", "该发现说明", "该发现提示",
    "这些结果表明", "这些结果显示", "这些结果说明", "这些结果提示",
]


def mask_fillers(text):
    out = text
    for phrase in FILLER_MASK:
        if re.search(r"[A-Za-z]", phrase):
            out = re.sub(re.escape(phrase), lambda m: " " * len(m.group(0)), out, flags=re.I)
        else:
            out = out.replace(phrase, " " * len(phrase))
    return out


# ---------------------------------------------------------------------------
# Protected token patterns (applied to filler-masked text)
# ---------------------------------------------------------------------------
PATTERNS = {
    "number": re.compile(r"\d+(?:[.,]\d+)*(?:\s*[%％‰])?"),
    "citation": re.compile(
        r"\([A-Z][A-Za-z\-]+(?:\s+et\s+al\.?)?,?\s*(?:19|20)\d{2}[a-z]?\)"
        r"|（[^（）]{1,40}[，,]\s*(?:19|20)\d{2}[a-z]?）"
        r"|\([^()]{1,40},\s*(?:19|20)\d{2}[a-z]?\)"
        r"|\[\d+(?:\s*[-–—,，]\s*\d+)*\]"
        r"|［\d+(?:\s*[-–—,，]\s*\d+)*］"
        r"|【\d+(?:\s*[-–—,，]\s*\d+)*】"),
    "negation": re.compile(
        r"并未|尚未|无法|并非|没有|不是|不能|不会|不|未|无|否|非"
        r"|\b(?:not|no|never|without|unable|neither|nor|none|hardly|scarcely|cannot)\b",
        re.I),
    "hedge": re.compile(
        r"可能|或许|也许|似乎|大概|大致|大约|估计|推测|倾向于|有望|预期|预计"
        r"|初步|一定程度上|提示|暗示|表明|显示|有待|假设|假定"
        r"|\b(?:may|might|could|suggest|suggests|suggested|indicate|indicates|indicated"
        r"|appear|appears|seem|seems|likely|unlikely|possible|possibly|potential"
        r"|potentially|probably|perhaps|approximately|roughly|tend|tends|tended"
        r"|propose|proposed|preliminary|would|should)\b",
        re.I),
    "booster": re.compile(
        r"显著|明显|大幅|极大|大大|充分|完全|必然|一定|彻底|高度|极为|至关重要|关键"
        r"|首次|填补空白|前所未有"
        r"|\b(?:significantly|substantially|dramatically|markedly|greatly|considerably"
        r"|remarkably|novel|first|crucial|vital|essential|prove|proves|proved|demonstrate"
        r"|demonstrates|demonstrated|confirm|confirms|confirmed|unprecedented)\b",
        re.I),
    "status": re.compile(
        r"计划|拟|拟采用|待|有待|未来|下一步|探索|尝试|设想|预期目标|准备|预实验|草案|方案"
        r"|假设性|模拟|仿真|构造示例|示例|拟定|将开展|将采用|将|处于"
        r"|\b(?:plan|planned|plans|will|future|pending|draft|proposal|hypothes\w*"
        r"|simulat\w*|synthetic|illustrat\w*|toy\s+model|example|examples|proposed\s+framework)\b",
        re.I),
    "direction": re.compile(
        r"高于|低于|大于|小于|增加|降低|上升|下降|提高|减少|正相关|负相关|优于|劣于"
        r"|超过|不足|更强|更弱|更快|更慢|增强|减弱|升高|下降"
        r"|\b(?:higher|lower|increase[sd]?|decreas(?:e|ed|es)|greater|smaller|positive"
        r"|negative|more\s+than|less\s+than|outperform\w*|exceed\w*|reduce[sd]?|elevat\w*)\b",
        re.I),
    "term": re.compile(
        r"\b[A-Z]{2,}\d*\b"
        r"|“[^”]{1,40}”|「[^」]{1,40}」|【[^】]{1,20}】"),
}

CATEGORY_LABELS = {
    "number": "数值",
    "citation": "引文",
    "negation": "否定",
    "hedge": "限定/证据强度",
    "booster": "强调/增强语",
    "status": "研究状态",
    "direction": "比较方向",
    "term": "术语/缩写",
}

_CJK = re.compile(r"[\u4e00-\u9fff]")


def language_of(text):
    cjk = len(_CJK.findall(text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if cjk == 0 and latin == 0:
        return "unknown"
    return "zh" if cjk >= latin * 0.5 else "en"


def find_tokens(text, category, masked=False):
    src = mask_fillers(text) if masked else text
    return PATTERNS[category].findall(src)


def protected_spans(text):
    """Return ``{category: [{text, start, end}, ...]}`` on the raw text."""
    masked = mask_fillers(text)
    out = {}
    for cat in ("number", "citation", "negation", "hedge", "booster", "status", "direction", "term"):
        spans = []
        for m in PATTERNS[cat].finditer(masked):
            frag = text[m.start():m.end()]
            if frag.strip():
                spans.append({"text": frag, "start": m.start(), "end": m.end()})
        out[cat] = spans
    return out


def counter(values):
    out = {}
    for v in values:
        key = v if not re.search(r"[A-Za-z]", v) else v.lower()
        out[key] = out.get(key, 0) + 1
    return out


# Every protected token type must survive at least once in the revision (a
# repeated restatement may be compressed away while the kept sentence still
# carries the same number/citation/hedge/booster/status/direction/term).
# number / citation / negation are strict on additions (nothing new may appear).
STRICT_CATS = ("number", "citation", "negation")


def compare_category(original, revised, category):
    before = counter(find_tokens(original, category, masked=True))
    after = counter(find_tokens(revised, category, masked=True))
    missing = sorted(k for k in before if after.get(k, 0) == 0)
    added = sorted(k for k in after if before.get(k, 0) == 0)
    return {
        "category": category,
        "original": before,
        "revised": after,
        "missing": missing,
        "added": added,
        "preserved": not missing,
    }


def fidelity_report(original, revised):
    """Per-category token comparison between original and revised text."""
    cats = ("number", "citation", "negation", "hedge", "booster", "status", "direction", "term")
    report = {c: compare_category(original, revised, c) for c in cats}
    bad = []
    for c in cats:
        r = report[c]
        if r["missing"]:
            bad.append("%s_missing" % c)
        if c in STRICT_CATS and r["added"]:
            bad.append("%s_added" % c)
    return {"categories": report, "violations": bad, "ok": not bad}


def squash(text):
    return re.sub(r"\s+", "", text or "")


def char_count(text):
    return len(squash(text))


def bigrams(text):
    s = squash(text)
    return {s[i:i + 2] for i in range(max(0, len(s) - 1))}


def similarity(a, b):
    ba, bb = bigrams(a), bigrams(b)
    if not ba or not bb:
        return 0.0
    return len(ba & bb) / float(len(ba | bb))


def split_sentences(text):
    """Split into sentence-ish units keeping terminal punctuation."""
    parts = re.split(r"(?<=[。！？!?])\s*", text.strip())
    return [p for p in parts if p]
