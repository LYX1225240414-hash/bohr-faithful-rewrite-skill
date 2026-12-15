#!/usr/bin/env python3
"""Deterministic, lossless four-move rewriter for AI-style academic wording.

Four controlled rewrite moves — no invented content is ever produced:

  删 (remove)      discourse fillers / formulaic lead-ins ("众所周知，", "It is worth noting that")
  整 (restructure) mechanical enumeration markers at sentence heads when >= 2 in one target
  压 (compress)    wordy phrase -> shorter equivalent; near-duplicate restatement dropped
  落 (ground)      evaluative tails / promotions with no concrete backing are dropped

Every applied edit is logged (before -> after). Protected tokens are conserved
transactionally: each candidate edit is kept only if the protected-token check
still passes and the compressed ratio stays above the configured floor; otherwise
the candidate is skipped (never silently breaks fidelity). Pure standard library
(re). No clock, no randomness, no network.
"""
import re

import textscan

DEFAULT_MIN_RATIO = 0.30

CN_FILLERS = (
    "众所周知", "不难看出", "不难发现", "显而易见", "毋庸置疑", "毫无疑问",
    "不可否认", "值得注意的是", "值得一提的是", "需要指出的是", "需要说明的是",
    "需要强调的是", "需要明确的是", "必须指出的是", "应当指出的是", "应当说明的是",
    "值得关注的是", "综上所述", "总而言之", "总的来说", "简而言之", "概括而言",
    "总体而言", "一般而言", "进一步而言", "具体而言", "换句话说", "换言之",
    "也就是说", "由此可见", "从某种意义上说", "从某种意义上讲", "就目前而言",
)

EN_FILLERS = (
    "Notably", "Importantly", "Interestingly", "Strikingly", "Crucially",
    "Essentially", "Basically", "Furthermore", "Moreover", "Additionally",
    "In addition", "In summary", "In conclusion", "To sum up", "Taken together",
    "Overall", "In fact", "In essence", "In brief", "In short", "In a nutshell",
    "All in all", "By and large", "To conclude", "To summarize", "Briefly",
)

EN_THAT_CLAUSES = (
    "It is well known that", "It is worth noting that", "It is important to note that",
    "It is noteworthy that", "It is clear that", "It is undeniable that",
    "It is obvious that", "It should be noted that", "It should be emphasized that",
    "It should be mentioned that", "There is no doubt that",
    "It is widely known that", "It is generally believed that", "It can be seen that",
    "It is often said that", "It goes without saying that",
)

EN_WORDY = [
    (r"\bin order to\b", "to"),
    (r"\bdue to the fact that\b", "because"),
    (r"\bowing to the fact that\b", "because"),
    (r"\bfor the purpose of\b", "to"),
    (r"\bat the present time\b", "now"),
    (r"\bin the near future\b", "soon"),
    (r"\ba large number of\b", "many"),
    (r"\ba small number of\b", "a few"),
    (r"\bthe majority of\b", "most"),
    (r"\bin spite of the fact that\b", "although"),
    (r"\bdespite the fact that\b", "although"),
    (r"\bhas the ability to\b", "can"),
    (r"\bhave the ability to\b", "can"),
    (r"\bis able to\b", "can"),
    (r"\bare able to\b", "can"),
    (r"\bmake a contribution to\b", "contribute to"),
    (r"\bmade a contribution to\b", "contributed to"),
    (r"\bas a matter of fact\b", "in fact"),
    (r"\bin the event that\b", "if"),
    (r"\ba total of (?=\d)", ""),
    (r"\bprior to\b", "before"),
    (r"\bsubsequent to\b", "after"),
    (r"\bin the absence of\b", "without"),
    (r"\bwith the exception of\b", "except"),
    (r"\bin the context of\b", "in"),
    (r"\ban increasing number of\b", "more"),
    (r"\ban? (?:large|huge|substantial) (?:number|amount) of\b", "many"),
    (r"\bfor the reason that\b", "because"),
    (r"\bin the vicinity of\b", "near"),
    (r"\bthe fact that\b", "that"),
]

CN_WORDY = [
    (r"(由于|因为)([^，。；：\n]{1,24}?)的原因", r"\1\2"),
    (r"(目前|当前|现阶段)情况下", r"\1"),
    (r"目的是为了", "目的是"),
    (r"原因是因为", "原因是"),
    (r"能够", "能"),
]

_CN_VAL = (
    r"(?:(?:理论|现实|实践|学术|应用|工程|社会|经济|参考|指导|推广|科学|实际)?的?"
    r"(?:意义|价值|前景|潜力)"
    r"|(?:意义|价值|前景|潜力)"
    r"|(?:指导|参考|借鉴|示范|推动|引领)作用)"
)
_CN_PROMO_CORE = (
    r"(?:这|该|此)?(?:一)?(?:研究|结果|发现|结论|工作|成果|方法|方案|设计|模型|框架|策略|系统)?"
    r"(?:也|还|无疑)?(?:具有|有着)(?:重要|重大|深远|广阔|良好|巨大|突出)?的?"
    r"(?:" + _CN_VAL + r")"
    r"(?:[和与及、][^，。；：]{0,20}?(?:意义|价值|作用|前景|潜力))?"
)

CN_PROMO = [
    (re.compile(r"[，,]\s*" + _CN_PROMO_CORE), "empty_value"),
    (re.compile(
        r"[，,]\s*(?:具有|展现出?|呈现出?|彰显出?)(?:良好|优异|广阔|巨大|重要)(?:的)?"
        r"(?:发展前景|应用前景|应用价值|推广价值|潜力)"),
     "empty_prospect"),
    (re.compile(
        r"[，,]\s*(?:这|该|此)?(?:一)?(?:研究|结果|发现|结论|工作|成果|方法|方案|设计|模型|框架|策略|系统)?"
        r"(?:可|也|还)?(?:为|给)[^，。；：]{0,26}?"
        r"(?:后续|未来|相关|同类|其他|进一步|该领域|这一领域|此类)[^，。；：]{0,12}?"
        r"(?:研究|工作|实践|应用|教学|设计|决策)(?:提供|奠定)了?[^，。；：]{0,16}?"
        r"(?:参考|借鉴|启示|依据|基础|支撑|思路|视角)"),
     "empty_future_reference"),
    (re.compile(
        r"[，,]?\s*以期[^。！？!?\n]{0,48}?(?:提供|贡献|奠定)[^。！？!?\n]{0,24}"),
     "empty_purpose_tail"),
]

CN_PROMO_SENTENCE = [
    (re.compile(
        r"(?:^|(?<=[。！？!?]))\s*" + _CN_PROMO_CORE + r"[。！？!?]?"),
     "empty_value_sentence"),
]

EN_PROMO = [
    (re.compile(
        r"(?:,\s*|\s+)(?:which|and\s+(?:this|it))\s+(?:is|are)\s+of\s+"
        r"(?:great|significant|important|considerable)\s+(?:significance|importance|value)"
        r"(?=\s*[.;]|$)"),
     "empty_significance"),
    (re.compile(
        r",\s*(?:thereby\s+|thus\s+)?(?:providing|offering)\s+"
        r"(?:new\s+|valuable\s+|useful\s+|practical\s+|theoretical\s+)?"
        r"(?:insights?|references?|guidance|perspectives?|implications?)\s+(?:into|for|to)\s+[^,.;\n]+"),
     "empty_insight_tail"),
    (re.compile(
        r",\s*(?:which|and\s+(?:this|it))\s+(?:provides?|offers?|paves?\s+the\s+way\s+for)\s+"
        r"(?:a\s+|an\s+|new\s+|valuable\s+|practical\s+|theoretical\s+){1,3}"
        r"(?:references?|basis|foundation|insights?|perspectives?|guidance|direction)s?\s+"
        r"(?:for|to|into)\s+[^,.;\n]+"),
     "empty_reference_tail"),
    (re.compile(
        r",\s*(?:highlighting|underscoring|emphasizing)\s+(?:the\s+)?"
        r"(?:importance|significance|value|role)\s+of\s+[^,.;\n]+"),
     "empty_highlight_tail"),
]

EN_PROMO_SENTENCE = re.compile(
    r"(?:^|(?<=[.!?])\s+)(?:These|The|Our|This)\s+"
    r"(?:findings?|results?|study|work|framework|approach|analysis)\s+"
    r"(?:provide|provides|offer|offers|have|has|yield|yields|carry|carries)\s+"
    r"(?:important\s+|valuable\s+|practical\s+|useful\s+|theoretical\s+|broad\s+)?"
    r"(?:implications?|insights?)\s+(?:for|into|on)\s+[^.!?\n]+[.!?]"
)

CN_ORDINALS = ("首先", "其次", "再次", "最后", "第一", "第二", "第三", "第四", "第五",
               "其一", "其二", "其三", "一是", "二是", "三是")
EN_ORDINALS = ("Firstly", "Secondly", "Thirdly", "Fourthly", "Lastly", "Finally",
               "First", "Second", "Third", "Fourth")

_CN_F = "|".join(re.escape(p) for p in sorted(CN_FILLERS, key=len, reverse=True))
CN_FILLER_RE = re.compile(r"(^|[。！？!?；;，,\n])\s*(" + _CN_F + r")\s*[，,、：:]\s*")
EN_FILLER_RE = re.compile(
    r"(^|[.!?]\s+|\n\s*)(?:" + "|".join(re.escape(p) for p in sorted(EN_FILLERS, key=len, reverse=True)) + r")\s*[,:]\s*")
CN_ORDINAL_RE = re.compile(
    r"(^|[。！？!?；;\n])\s*(" + "|".join(CN_ORDINALS) + r")\s*[，,、：:]\s*")
EN_ORDINAL_RE = re.compile(
    r"(^|[.!?]\s+|\n\s*)(" + "|".join(EN_ORDINALS) + r")\s*[,:]\s+")


_RESTATE_LEAD = re.compile(
    r"^(?:这一结果|该结果|此结果|这一发现|该发现|这些结果|上述结果|上述发现)"
    r"(?:说明|表明|显示|证实|意味着|提示)[，,：:]?\s*"
    r"|^(?:换言之|换句话说|也就是说|简而言之|总之|综上)[，,：:]?\s*")


def _norm_sentence(text):
    t = (text or "").strip()
    prev = None
    while prev != t:
        prev = t
        t = _RESTATE_LEAD.sub("", t, count=1).strip()
    return t


def _cap(text):
    if text and text[0].islower():
        return text[0].upper() + text[1:]
    return text


def _squash(text):
    return re.sub(r"\s+", "", text or "")


def _split_spans(text):
    spans = []
    start = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in "。！？":
            j = i + 1
            while j < n and text[j] in "”’\"'）)":
                j += 1
            spans.append((start, j))
            start = j
            i = j
            continue
        if ch in ".!?" and (i + 1 >= n or text[i + 1] in " \n\t\""):
            spans.append((start, i + 1))
            start = i + 1
            i += 1
            continue
        i += 1
    if start < n:
        spans.append((start, n))
    return [(a, b) for a, b in spans if text[a:b].strip()]


class _Session:
    def __init__(self, original, lang_mode, min_ratio, allow_ordinals, allow_split, preserve_terms):
        self.original = original
        self.lang_mode = lang_mode if lang_mode in ("auto", "zh", "en") else "auto"
        self.allow_cn = self.lang_mode in ("auto", "zh")
        self.allow_en = self.lang_mode in ("auto", "en")
        self.min_ratio = min_ratio
        self.allow_ordinals = allow_ordinals
        self.allow_split = allow_split
        self.text = original
        self.ops = []
        self.placeholders = []
        self._mask_terms(preserve_terms or [])

    # -- preserve_terms masking -------------------------------------------
    def _mask_terms(self, terms):
        for i, term in enumerate(terms):
            if isinstance(term, str) and term and term in self.text:
                ph = "\ue000%d\ue001" % i
                self.placeholders.append((ph, term))
                self.text = self.text.replace(term, ph)

    def _restore(self, text):
        out = text
        for ph, term in self.placeholders:
            out = out.replace(ph, term)
        return out

    # -- transactional commit ---------------------------------------------
    def _in_original(self, frag):
        f = self._restore(frag)
        if not f.strip():
            return False
        if f in self.original:
            return True
        return _squash(f) in _squash(self.original)

    def _fid_ok(self, cand_plain, relax_strict):
        fid = textscan.fidelity_report(self.original, cand_plain)
        if fid["ok"]:
            return True
        if not relax_strict:
            return False
        # repetition of a near-duplicate sentence may drop a second occurrence
        # of a number/citation; every protected token must still appear at least once
        for c in ("number", "citation", "negation", "hedge", "booster", "status", "direction", "term"):
            if fid["categories"][c]["revised"] == {} and fid["categories"][c]["original"]:
                return False
            for k in fid["categories"][c]["missing"]:
                if fid["categories"][c]["revised"].get(k, 0) == 0:
                    return False
            if c in ("number", "citation", "negation") and fid["categories"][c]["added"]:
                return False
        return True

    def _resolve_before(self, before_work):
        """Return an original-verbatim fragment for the edit log, or None."""
        b = self._restore(before_work)
        for c in (b, b.strip(), b.strip().rstrip("。！？!?.;；，,")):
            if c and self._in_original(c):
                return c
        return None

    def _commit(self, before_work, after_work, cand_work, rule, category, relax_strict=False):
        before_plain = self._resolve_before(before_work)
        if before_plain is None:
            return False
        after_plain = self._restore(after_work)
        cand_plain = self._restore(cand_work)
        if False:
            return False
        cur_len = len(_squash(self._restore(self.text)))
        new_len = len(_squash(cand_plain))
        base_len = len(_squash(self.original))
        if new_len > cur_len:
            return False
        floor = self.min_ratio * 0.6 if relax_strict else self.min_ratio
        if base_len and new_len / float(base_len) < floor:
            return False
        if not self._fid_ok(cand_plain, relax_strict):
            return False
        self.text = cand_work
        self.ops.append({"rule": rule, "category": category, "before": before_plain, "after": after_plain})
        return True

    def apply_sub(self, rule, category, pattern, repl, flags=0, max_hits=99, guard=None):
        hits = 0
        pos = 0
        while hits < max_hits:
            m = pattern.search(self.text, pos)
            if not m:
                break
            frag = m.group(0)
            if guard is not None and not guard(m, self.text):
                pos = m.end()
                continue
            new = repl(m)
            if new == frag:
                pos = m.end()
                continue
            cand = self.text[:m.start()] + new + self.text[m.end():]
            if self._commit(frag, new, cand, rule, category):
                hits += 1
                pos = m.start() + len(new)
            else:
                pos = m.end()
        return hits

    # -- rule passes -------------------------------------------------------
    def pass_wordy(self):
        if self.allow_en:
            for pat_s, repl in EN_WORDY:
                pat = re.compile(pat_s, re.I)

                def rep(m, _r=repl):
                    after = _r
                    if m.group(0)[:1].isupper() and after:
                        after = _cap(after)
                    return after

                self.apply_sub("en_wordy:" + pat_s.strip("\\b").replace("\\", ""), "wordiness", pat, rep)
        if self.allow_cn:
            for pat_s, repl in CN_WORDY:
                pat = re.compile(pat_s)

                def rep2(m, _r=repl):
                    out = m.expand(_r) if "\\" in _r else _r
                    return out

                self.apply_sub("cn_wordy:" + pat_s, "wordiness", pat, rep2)

    def pass_fillers(self):
        if self.allow_cn:
            self.apply_sub("cn_discourse_filler", "filler", CN_FILLER_RE,
                           lambda m: m.group(1))
        if self.allow_en:
            self.apply_sub("en_discourse_filler", "filler", EN_FILLER_RE,
                           lambda m: m.group(1))

            def _that_repl(m):
                return m.group(1)

            for phrase in EN_THAT_CLAUSES:
                pat = re.compile(r"(^|[.!?]\s+|\n\s*)" + re.escape(phrase) + r"\s+")
                self.apply_sub("en_that_clause", "filler", pat, _that_repl)

    def pass_promotions(self):
        if self.allow_cn:
            for pat, name in CN_PROMO:
                self.apply_sub(name, "empty_promotion", pat, lambda m: "")
            for pat, name in CN_PROMO_SENTENCE:
                self.apply_sub(name, "empty_promotion", pat, lambda m: "", guard=self._clean_deletion)
        if self.allow_en:
            for pat, name in EN_PROMO:
                self.apply_sub(name, "empty_promotion", pat, lambda m: "")

            def _sent_repl(m):
                return ""

            self.apply_sub("en_sentence_promo", "empty_promotion", EN_PROMO_SENTENCE, _sent_repl)

    def _clean_deletion(self, m, text):
        # sentence-level promo may only be dropped when it is short, carries no
        # numbers and ends at a sentence boundary (never swallows a following clause)
        frag = m.group(0).strip()
        if not frag or len(_squash(frag)) > 46:
            return False
        if re.search(r"[0-9０-９]", frag):
            return False
        tail = text[m.end():m.end() + 1]
        if tail and tail not in " \n\t" and not frag[-1:] in "。！？!?":
            return False
        return True

    def pass_ordinals(self):
        if not self.allow_ordinals:
            return
        if self.allow_cn:
            ms = list(CN_ORDINAL_RE.finditer(self.text))
            if len({m.group(2) for m in ms}) >= 2:
                self.apply_sub("cn_mechanical_ordinal", "mechanical_structure", CN_ORDINAL_RE,
                               lambda m: m.group(1))
        if self.allow_en:
            ms = list(EN_ORDINAL_RE.finditer(self.text))
            if len({m.group(2) for m in ms}) >= 2:
                self.apply_sub("en_mechanical_ordinal", "mechanical_structure", EN_ORDINAL_RE,
                               lambda m: m.group(1))

    def pass_repetition(self):
        for _ in range(4):
            spans = _split_spans(self.text)
            if len(spans) < 2:
                return
            did = False
            for i in range(len(spans) - 1, 0, -1):
                a, b = spans[i]
                pa, pb = spans[i - 1]
                s_cur = self.text[a:b]
                s_prev = self.text[pa:pb]
                n_cur = _norm_sentence(s_cur)
                n_prev = _norm_sentence(s_prev)
                if len(_squash(n_cur)) < 10 or len(_squash(n_prev)) < 10:
                    continue
                duplicate = (textscan.similarity(n_cur, n_prev) >= 0.75
                             or _squash(n_cur) in _squash(n_prev))
                if not duplicate and _RESTATE_LEAD.match(s_cur.strip()):
                    # explicit restatement lead ("这一结果说明…") with most of its
                    # content bigrams already present in the previous sentence
                    bc, bp = textscan.bigrams(n_cur), textscan.bigrams(n_prev)
                    if bc and len(bc & bp) / float(len(bc)) >= 0.55:
                        duplicate = True
                if not duplicate:
                    continue
                cand = self.text[:a] + self.text[b:]
                if self._commit(s_cur, "", cand, "adjacent_restatement", "repetition", relax_strict=True):
                    did = True
                    break
            if not did:
                return

    def pass_split(self):
        if not self.allow_split:
            return
        if len(_squash(self.text)) >= len(_squash(self.original)):
            return  # only alongside at least one shortening edit
        for _ in range(3):
            changed = False
            for a, b in _split_spans(self.text):
                seg = self.text[a:b]
                if self.allow_cn and "；" in seg and len(_squash(seg)) > 70:
                    idx = self.text.find("；", a, b)
                    new = self.text[:idx] + "。" + self.text[idx + 1:]
                    if self._commit("；", "。", new, "zh_semicolon_split", "sentence_split"):
                        changed = True
                        break
                if self.allow_en and "; " in seg and len(_squash(seg)) > 140:
                    idx = self.text.find("; ", a, b)
                    nxt = self.text[idx + 2:idx + 3]
                    rep = ". " + (_cap(nxt) if nxt else "")
                    new = self.text[:idx] + rep + self.text[idx + 3:]
                    if self._commit("; " + nxt, rep, new, "en_semicolon_split", "sentence_split"):
                        changed = True
                        break
            if not changed:
                return

    def finish(self, original):
        text = self.text
        revised = self.text
        text = _cleanup(revised, self.original)
        revised = self._restore(text).strip()
        revised = _ensure_terminal(self.original, revised)
        if not revised or revised == original:
            return original, [], {"guard": "no_change", "fallback": False, "rule_count": 0, "ratio": 1.0}
        base = max(1.0, float(len(_squash(original))))
        ratio = round(len(_squash(revised)) / base, 4)
        if len(_squash(revised)) >= len(_squash(original)):
            return original, [], {"guard": "no_change", "fallback": False, "rule_count": 0, "ratio": 1.0}
        floor = self.min_ratio * 0.6 if any(o["category"] == "repetition" for o in self.ops) else self.min_ratio
        if ratio < floor:
            return original, [], {"guard": "ratio_guard_reverted", "fallback": True, "rule_count": 0, "ratio": ratio}
        ops = []
        for op in self.ops:
            if op["after"] and op["after"] not in revised:
                continue
            ops.append(op)
        return revised, ops, {"guard": "ok", "fallback": False, "rule_count": len(ops), "ratio": ratio}


def _cleanup(text, original):
    out = text
    out = re.sub(r"[ \t]+([,.;:!?])", r"\1", out)
    out = re.sub(r"([,;:])[ \t]+([,.;:])", r"\2", out)
    out = re.sub(r"，\s*([，。；：！？])", r"\1", out)
    out = re.sub(r"([，。；：！？])\s*，", r"\1", out)
    out = re.sub(r"^\s*[，,。；;：:]\s*", "", out)
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    out = out.strip()
    if re.search(r"[A-Za-z]", out):
        out = re.sub(r"([.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), out)
    if out[:1].islower() and original[:1].isupper():
        out = out[0].upper() + out[1:]
    return out


def _ensure_terminal(original, revised):
    if not revised:
        return revised
    orig_tail = original.rstrip()[-1:] if original.strip() else ""
    if orig_tail in "。！？.!?" and revised[-1:] not in "。！？.!?”\"）)":
        if re.search(r"[\u4e00-\u9fff]", original):
            revised = revised + "。"
        else:
            revised = revised + ("." if orig_tail != "?" else "?")
    return revised


def rewrite_text(original, language=None, config=None):
    """Return ``(revised, ops, meta)`` for one flagged text unit.

    ``config`` may carry ``language`` (auto/zh/en), ``max_trim_ratio``,
    ``allow_ordinals``, ``allow_split`` and ``preserve_terms``.
    """
    cfg = config or {}
    lang_mode = cfg.get("language") or language or "auto"
    if lang_mode not in ("auto", "zh", "en"):
        lang_mode = "auto"
    if lang_mode == "auto" and language in ("zh", "en") and cfg.get("language") is None:
        lang_mode = "auto"  # both rule families still allowed for mixed text
    min_ratio = cfg.get("max_trim_ratio") or DEFAULT_MIN_RATIO
    try:
        min_ratio = min(0.9, max(0.3, float(min_ratio)))
    except Exception:
        min_ratio = DEFAULT_MIN_RATIO
    allow_ordinals = bool(cfg.get("allow_ordinals", True))
    allow_split = bool(cfg.get("allow_split", True))
    terms = cfg.get("preserve_terms") or []

    s = _Session(original, lang_mode, min_ratio, allow_ordinals, allow_split, terms)
    s.pass_wordy()
    s.pass_fillers()
    s.pass_promotions()
    s.pass_ordinals()
    s.pass_repetition()
    s.pass_split()
    return s.finish(original)
