#!/usr/bin/env python3
"""Deterministic, lossless rule engine for AI-style academic wording.

Only the flagged paragraph is rewritten. Every rule is an exact lexical
pattern; no rule invents content, changes a number, citation, negation,
hedge, status word, comparison direction or claim booster. Each applied
edit is logged (before -> after) so the fidelity checklist can be audited.

Pure standard library (re). No clock, no randomness, no network.
"""
import re

MIN_RATIO = 0.45

CN_FILLERS = (
    "众所周知", "不难看出", "不难发现", "显而易见", "毋庸置疑",
    "值得注意的是", "值得一提的是", "需要指出的是", "需要说明的是",
    "需要强调的是", "必须指出的是", "应当指出的是", "应当说明的是",
    "综上所述", "总而言之", "总的来说", "简而言之", "概括而言",
)

EN_FILLERS = (
    "Notably", "Importantly", "Interestingly", "Strikingly", "Furthermore",
    "Moreover", "Additionally", "In addition", "In summary", "In conclusion",
    "To sum up", "Taken together", "Overall",
)

EN_THAT_CLAUSES = (
    "It is well known that", "It is worth noting that", "It is important to note that",
    "It is noteworthy that", "It is clear that", "It is undeniable that",
    "It is obvious that", "It should be noted that", "It should be emphasized that",
    "It should be mentioned that", "There is no doubt that",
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
]

CN_PROMO = [
    (re.compile(
        r"[，,]\s*(?:这|该[^，。；]{0,8})?(?:具有|有着)(?:重要|重大|深远)(?:的)?"
        r"(?:理论|现实|科学|实际|学术)?意义"
        r"(?:[和与及](?:广阔|重要|潜在)?(?:的)?(?:应用|推广|市场)?(?:前景|价值))?"),
     "empty_significance"),
    (re.compile(
        r"[，,]\s*(?:具有|展现(?:出)?|呈现(?:出)?|彰显(?:出)?)(?:良好|优异|广阔|巨大|重要)(?:的)?"
        r"(?:发展前景|应用前景|应用价值|推广价值|潜力)"),
     "empty_significance"),
]

EN_PROMO = [
    (re.compile(
        r"(?:,\s*|\s+)(?:which|and\s+(?:this|it))\s+(?:is|are)\s+of\s+"
        r"(?:great|significant|important|considerable)\s+(?:significance|importance|value)"
        r"(?=\s*[.;]|$)"),
     "empty_significance"),
]


def _cap_first(text):
    if text and text[0].islower():
        return text[0].upper() + text[1:]
    return text


def _apply_cn_fillers(text, ops):
    alt = "|".join(sorted(CN_FILLERS, key=len, reverse=True))
    pat = re.compile(r"(^|[。！？!?；;，,\n])\s*(" + alt + r")\s*[，,、]\s*")

    def repl(m):
        ops.append({"rule": "cn_discourse_filler", "category": "filler",
                    "before": m.group(2), "after": ""})
        return m.group(1)

    return pat.sub(repl, text)


def _apply_en_fillers(text, ops):
    new = text
    for phrase in EN_THAT_CLAUSES:
        pat = re.compile(r"(^|[.!?]\s+|\n\s*)" + re.escape(phrase) + r"\s+")
        while True:
            m = pat.search(new)
            if not m:
                break
            head = new[:m.start()]
            sep = m.group(1)
            rest = new[m.end():]
            if rest and rest[0].islower():
                rest = rest[0].upper() + rest[1:]
            new = head + sep + rest
            ops.append({"rule": "en_that_clause", "category": "filler",
                        "before": phrase, "after": ""})
    alt = "|".join(re.escape(p) for p in EN_FILLERS)
    pat = re.compile(r"(^|[.!?]\s+|\n\s*)(?:" + alt + r")\s*,\s*")
    while True:
        m = pat.search(new)
        if not m:
            break
        head = new[:m.start()]
        sep = m.group(1)
        rest = new[m.end():]
        if rest and rest[0].islower():
            rest = rest[0].upper() + rest[1:]
        new = head + sep + rest
        ops.append({"rule": "en_discourse_filler", "category": "filler",
                    "before": m.group(0).strip(" .!?\n"), "after": ""})
    return new


def _apply_wordy(text, ops):
    for pat_s, repl in EN_WORDY:
        pat = re.compile(pat_s, re.I)

        def sub(m, _r=repl, _p=pat_s):
            before = m.group(0)
            after = _r
            if before[:1].isupper() and after:
                after = after[0].upper() + after[1:]
            ops.append({"rule": "en_wordy:" + _p.strip("\\b"), "category": "wordiness",
                        "before": before, "after": after})
            return after

        text = pat.sub(sub, text)
    return text


def _apply_promo(text, ops):
    for pat, name in CN_PROMO + EN_PROMO:
        def sub(m, _n=name):
            ops.append({"rule": _n, "category": "empty_promotion",
                        "before": m.group(0), "after": ""})
            return ""

        text = pat.sub(sub, text)
    return text


def _cleanup(text, lang):
    out = text
    out = re.sub(r"[ \t]+([,.;:!?])", r"\1", out)
    out = re.sub(r"([,;:])[ \t]+([,.;:])", r"\2", out)
    out = re.sub(r"，\s*([，。；：！？])", r"\1", out)
    out = re.sub(r"([，。；：！？])\s*，", r"\1", out)
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    out = out.strip()
    if lang == "en" and out[:1].islower() and text[:1].isupper():
        out = out[0].upper() + out[1:]
    return out


def rewrite_text(original, language=None):
    """Return ``(revised, ops, meta)`` for one flagged text unit."""
    lang = language or ("zh" if re.search(r"[\u4e00-\u9fff]", original) else "en")
    ops = []
    text = original
    text = _apply_wordy(text, ops)
    text = _apply_en_fillers(text, ops)
    text = _apply_cn_fillers(text, ops)
    text = _apply_promo(text, ops)
    revised = _cleanup(text, lang)
    if not revised or revised == original:
        return original, [], {"guard": "no_change", "fallback": False, "rule_count": 0, "ratio": 1.0}
    ratio = len(re.sub(r"\s+", "", revised)) / max(1.0, float(len(re.sub(r"\s+", "", original))))
    meta = {"guard": "ok", "fallback": False, "rule_count": len(ops), "ratio": round(ratio, 4)}
    if ratio < MIN_RATIO:
        meta = {"guard": "ratio_guard_reverted", "fallback": True, "rule_count": 0, "ratio": round(ratio, 4)}
        return original, [], meta
    return revised, ops, meta
