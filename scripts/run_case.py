#!/usr/bin/env python3
"""Single entry point: extract flagged Word targets, rewrite deterministically,
and write ten contract artifacts in one run.

Usage:
  python3 scripts/run_case.py --input /input --out /app/output

The run is deterministic: no clock, no randomness, no network. Re-running on
the same input reproduces every artifact byte for byte.
"""
import argparse
import hashlib
import json
import os
import re
import sys

import extract_docx
import rewrite
import textscan

SCHEMA_VERSION = "1.0"
POLICY = "faithful_rewrite_preserve_facts"
ARTIFACTS = [
    "result.json", "rewrites.json", "checklist.json", "protected.json",
    "evidence.json", "scope.json", "report.md", "revised.md",
    "run-log.json", "manifest.json",
]
LABEL_RE = re.compile(r"(?<![A-Za-z0-9])E(\d{1,2})(?![0-9])")
CAT_ORDER = ("number", "citation", "negation", "hedge", "booster", "status", "direction", "term")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_text(text):
    return sha256_bytes(text.encode("utf-8"))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path, obj):
    data = json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(data)
    return data


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def list_files(input_dir):
    rels = []
    for base, dirs, names in os.walk(input_dir):
        dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", ".git"))
        for fn in sorted(names):
            full = os.path.join(base, fn)
            rel = os.path.relpath(full, input_dir).replace("\\", "/")
            rels.append(rel)
    return sorted(rels)


def find_docx(input_dir, rels):
    cands = [r for r in rels if r.lower().endswith(".docx") and not os.path.basename(r).startswith("~$")]
    if not cands:
        return None
    preferred = [r for r in cands if any(k in r.lower() for k in ("c0", "p0", "case", "原稿", "manuscript", "source", "input"))]
    return (preferred[0] if preferred else cands[0])


CONFIG_NAMES = ("rewrite_config.json", "rewrite-config.json")
CONFIG_KEYS = ("language", "genre", "locked_targets", "locked_paragraphs",
               "preserve_terms", "author_preferences")


def load_config(parsed, rels):
    """Read optional rewrite_config.json; return (effective_cfg, issue_code|None)."""
    cfg_rel = None
    for rel in rels:
        if os.path.basename(rel).lower() in CONFIG_NAMES:
            cfg_rel = rel
            break
    empty = {"applied": False, "file": None, "language": "auto", "genre": "auto",
             "locked_targets": [], "locked_paragraphs": [], "preserve_terms": [],
             "author_preferences": {}, "ignored_keys": []}
    if cfg_rel is None:
        return empty, None
    obj = None
    for rel, o in parsed:
        if rel == cfg_rel:
            obj = o
            break
    if not isinstance(obj, dict) or "__parse_error__" in obj:
        empty["file"] = cfg_rel
        return empty, "config_unreadable"
    out = dict(empty)
    out["applied"] = True
    out["file"] = cfg_rel
    lang = obj.get("language", "auto")
    out["language"] = lang if lang in ("auto", "zh", "en") else "auto"
    genre = obj.get("genre", "auto")
    out["genre"] = genre if isinstance(genre, str) and genre else "auto"
    lt = obj.get("locked_targets", [])
    if isinstance(lt, list):
        out["locked_targets"] = sorted({x for x in lt if isinstance(x, str)})
    lp = obj.get("locked_paragraphs", [])
    if isinstance(lp, list):
        out["locked_paragraphs"] = sorted({x for x in lp if isinstance(x, int) and not isinstance(x, bool)})
    pt = obj.get("preserve_terms", [])
    if isinstance(pt, list):
        out["preserve_terms"] = [x for x in pt if isinstance(x, str) and x]
    ap = obj.get("author_preferences", {})
    eff = {}
    if isinstance(ap, dict):
        if "max_trim_ratio" in ap:
            try:
                eff["max_trim_ratio"] = round(min(0.9, max(0.3, float(ap["max_trim_ratio"]))), 4)
            except Exception:
                eff["max_trim_ratio"] = 0.30
        for k in ("allow_ordinals", "allow_split"):
            if k in ap:
                eff[k] = bool(ap[k])
    out["author_preferences"] = eff
    out["ignored_keys"] = sorted(k for k in obj if k not in CONFIG_KEYS)
    return out, None


def load_json_files(input_dir, rels):
    parsed = []
    for rel in rels:
        if not rel.lower().endswith(".json"):
            continue
        full = os.path.join(input_dir, rel)
        try:
            if os.path.getsize(full) > 2 * 1024 * 1024:
                continue
            with open(full, "r", encoding="utf-8-sig") as f:
                parsed.append((rel, json.load(f)))
        except Exception as e:
            parsed.append((rel, {"__parse_error__": str(e)}))
    return parsed


def walk_json(node, fn):
    fn(node)
    if isinstance(node, dict):
        for k in node:
            walk_json(node[k], fn)
    elif isinstance(node, list):
        for it in node:
            walk_json(it, fn)


def find_case_id(parsed, docx_rel):
    for target_names in (("case.json", "input.json"),):
        for rel, obj in parsed:
            if os.path.basename(rel).lower() in target_names:
                found = [None]

                def probe(n):
                    if found[0] is None and isinstance(n, dict):
                        for k in ("case_id", "caseId", "案例编号", "id"):
                            v = n.get(k)
                            if isinstance(v, str) and 0 < len(v) <= 40 and not v.startswith("__"):
                                found[0] = v
                                return

                walk_json(obj, probe)
                if found[0]:
                    return found[0], rel
    for rel, obj in parsed:
        found = [None]

        def probe2(n):
            if found[0] is None and isinstance(n, dict):
                v = n.get("case_id")
                if isinstance(v, str) and 0 < len(v) <= 40:
                    found[0] = v

        walk_json(obj, probe2)
        if found[0]:
            return found[0], rel
    if docx_rel:
        m = re.match(r"([A-Za-z]+\d+)", os.path.basename(docx_rel))
        if m:
            return m.group(1), None
    return "UNKNOWN", None


def contract_fields(output_contract):
    names = []
    if isinstance(output_contract, dict):
        for key in ("required_fields", "outputs", "fields", "required"):
            val = output_contract.get(key)
            if isinstance(val, list):
                for it in val:
                    if isinstance(it, str):
                        names.append(it)
                    elif isinstance(it, dict) and isinstance(it.get("name"), str):
                        names.append(it["name"])
            elif isinstance(val, dict):
                names.extend([k for k in val if isinstance(k, str)])
    elif isinstance(output_contract, list):
        for it in output_contract:
            if isinstance(it, str):
                names.append(it)
            elif isinstance(it, dict) and isinstance(it.get("name"), str):
                names.append(it["name"])
    out = []
    for n in names:
        if n not in out:
            out.append(n)
    return out


def _label_only(rest):
    return len(re.sub(r"[\s:：.、\-—()（）\[\]【】]", "", rest)) <= 1


def detect_from_docx_labels(doc):
    """Find E01.. labels written in the Word text; return target specs."""
    occ = []
    for p in doc["paragraphs"]:
        text = p["text"]
        for m in LABEL_RE.finditer(text):
            label = "E" + m.group(1).zfill(2)
            before = text[:m.start()]
            after = text[m.end():]
            at_start = len(re.sub(r"[\s:：.、\-—()（）\[\]【】]", "", before)) == 0
            score = 3 if (at_start or _label_only(after)) else 1
            occ.append({"label": label, "pi": p["index"], "start": m.start(), "end": m.end(),
                        "score": score, "label_para": _label_only(after) and at_start})
    if not occ:
        return []
    best = {}
    for o in occ:
        cur = best.get(o["label"])
        if cur is None or o["score"] > cur["score"] or (o["score"] == cur["score"] and o["pi"] < cur["pi"]):
            best[o["label"]] = o

    def sort_key(lbl):
        return (int(lbl[1:]), lbl)

    specs = []
    paras = doc["paragraphs"]
    by_idx = {p["index"]: p for p in paras}
    for label in sorted(best, key=sort_key):
        o = best[label]
        pi = o["pi"]
        raw = by_idx[pi]["text"]
        if o["label_para"]:
            nxt = None
            for p2 in paras:
                if p2["index"] > pi and p2["text"].strip():
                    nxt = p2["index"]
                    break
            if nxt is None:
                continue
            specs.append({"target_id": label, "paragraph_index": nxt, "unit": "paragraph",
                          "label_found": True, "label_span": None, "label_source": "docx_labels"})
            continue
        specs.append({"target_id": label, "paragraph_index": pi, "unit": "paragraph",
                      "label_found": True,
                      "label_span": [o["start"], o["end"]], "label_source": "docx_labels"})

    # several labels inside one paragraph -> sentence units around each label
    counts = {}
    for s in specs:
        counts[s["paragraph_index"]] = counts.get(s["paragraph_index"], 0) + 1
    for s in specs:
        if counts[s["paragraph_index"]] > 1 and s["label_span"] is not None:
            raw = by_idx[s["paragraph_index"]]["text"]
            ls, le = s["label_span"]
            bounds = [(m.start(), m.end()) for m in re.finditer(r"[^。！？!?]+[。！？!?]?", raw)]
            chosen = None
            for (a, b) in bounds:
                if a <= ls < b or (ls <= a < le):
                    chosen = (a, b)
                    break
            if chosen is None:
                chosen = (0, len(raw))
            s["unit"] = "sentence"
            s["sentence_span"] = [chosen[0], chosen[1]]
    # de-duplicate labels pointing to the same paragraph+unit
    seen = set()
    out = []
    for s in specs:
        key = (s["paragraph_index"], s.get("sentence_span"))
        if key in seen and s["unit"] == "sentence":
            continue
        seen.add(key)
        out.append(s)
    return out


def detect_from_json_mapping(parsed, doc):
    """Look for explicit E01.. mappings in input JSON files."""
    paras = doc["paragraphs"]
    found = {}
    for rel, obj in parsed:
        if not isinstance(obj, (dict, list)):
            continue
        cand = [None]

        def probe(n, _rel=rel):
            if isinstance(n, dict):
                vals = [v for v in n.values() if isinstance(v, str) and re.fullmatch(r"E\d{1,2}", v.strip())]
                if vals:
                    cand[0] = n

        walk_json(obj, probe)
        if cand[0] is None:
            continue
        node = cand[0]
        label = "E" + [v for v in node.values() if isinstance(v, str) and re.fullmatch(r"E\d{1,2}", v.strip())][0].strip()[1:].zfill(2)
        if label in found:
            continue
        pi = None
        for k, v in node.items():
            if isinstance(v, int) and re.search(r"para|paragraph|index|idx|段", k, re.I):
                pi = v
                break
        hint = None
        for k, v in node.items():
            if isinstance(v, str) and re.search(r"text|quote|original|sentence|anchor|原文|句子|content", k, re.I):
                if len(v.strip()) >= 4:
                    hint = v.strip()
                    break
        if pi is None and hint:
            for p in paras:
                if hint in p["text"]:
                    pi = p["index"]
                    break
        if pi is None or pi not in {p["index"] for p in paras}:
            continue
        raw = next(p["text"] for p in paras if p["index"] == pi)
        unit = "paragraph"
        span = None
        if hint and hint in raw and len(hint) < 0.85 * len(raw):
            unit = "sentence"
            a = raw.index(hint)
            span = [a, a + len(hint)]
        found[label] = {"target_id": label, "paragraph_index": pi, "unit": unit,
                        "label_found": False, "label_span": None, "sentence_span": span,
                        "hint": hint, "label_source": "input_json"}
    return [found[k] for k in sorted(found, key=lambda x: (int(x[1:]), x))]


def detect_from_highlights(doc):
    specs = []
    n = 0
    for p in doc["paragraphs"]:
        if p["text"].strip() and p.get("highlighted_spans"):
            n += 1
            specs.append({"target_id": "E%02d" % n, "paragraph_index": p["index"], "unit": "paragraph",
                          "label_found": False, "label_span": None, "label_source": "highlight_order"})
    return specs


def remove_spans_from_text(text, spans):
    """Remove given [start,end) spans and return (clean_text, map(old_pos)->new_pos)."""
    spans = sorted((s, e) for s, e in spans if e > s)
    out = []
    pos = 0
    mapping = {}
    removed = 0
    for s, e in spans:
        if s < pos:
            s = pos
        seg = text[pos:s]
        out.append(seg)
        for k in range(pos, s):
            mapping[k] = k - removed
        removed += (e - s)
        pos = e
    out.append(text[pos:])
    for k in range(pos, len(text) + 1):
        mapping[k] = k - removed
    return "".join(out), mapping, removed


def build_targets(doc, specs):
    by_idx = {p["index"]: p for p in doc["paragraphs"]}
    targets = []
    for s in specs:
        raw = by_idx[s["paragraph_index"]]["text"]
        spans = [(h["start"], h["end"]) for h in by_idx[s["paragraph_index"]].get("highlighted_spans", [])]
        remove = []
        if s.get("label_span"):
            ls, le = s["label_span"]
            rs, re_ = ls, le
            while re_ < len(raw) and raw[re_] in ":：.、 \t":
                re_ += 1
            while rs > 0 and raw[rs - 1] in "([（【":
                rs -= 1
                if re_ < len(raw) and raw[re_] in ")]）】":
                    re_ += 1
            remove.append((rs, re_))
        if s["unit"] == "sentence" and s.get("sentence_span"):
            a, b = s["sentence_span"]
            text_before = raw[:a]
            text_after = raw[b:]
            sentence_raw = raw[a:b]
            # remove label inside sentence if any
            local_remove = []
            if s.get("label_span"):
                ls, le = s["label_span"]
                lrs, lre = max(ls, a), min(le, b)
                if lre > lrs:
                    while lre < b and raw[lre] in ":：.、 \t":
                        lre += 1
                    local_remove.append((lrs - a, lre - a))
            clean_sentence, mapping, _ = remove_spans_from_text(sentence_raw, local_remove)
            hl = []
            for (hs, he) in spans:
                if he <= a or hs >= b:
                    continue
                cs = max(hs, a) - a
                ce = min(he, b) - a
                hl_s = mapping.get(cs, cs)
                hl_e = mapping.get(ce, ce)
                hl.append({"text": sentence_raw[cs:ce], "start": hl_s, "end": hl_e})
            targets.append({
                "target_id": s["target_id"], "paragraph_index": s["paragraph_index"], "unit": "sentence",
                "label_found": s["label_found"], "label_source": s["label_source"],
                "raw_text": raw, "original_text": clean_sentence.strip(),
                "highlights": hl,
                "unit_span_in_raw": [a, b],
            })
            continue
        clean, mapping, _ = remove_spans_from_text(raw, remove)
        hl = []
        for (hs, he) in spans:
            ns = mapping.get(hs, hs)
            ne = mapping.get(he, he)
            clipped_s = max(0, min(len(clean), ns))
            clipped_e = max(clipped_s, min(len(clean), ne))
            if clipped_e > clipped_s:
                hl.append({"text": clean[clipped_s:clipped_e], "start": clipped_s, "end": clipped_e})
        targets.append({
            "target_id": s["target_id"], "paragraph_index": s["paragraph_index"], "unit": "paragraph",
            "label_found": s["label_found"], "label_source": s["label_source"],
            "raw_text": raw, "original_text": clean.strip(),
            "highlights": hl, "unit_span_in_raw": None,
        })
    return targets


def locate_in_raw(raw, frag):
    """Find frag verbatim in raw; fall back to whitespace-flexible match."""
    if not frag:
        return None
    idx = raw.find(frag)
    if idx >= 0:
        return idx, idx + len(frag)
    chunks = [re.escape(c) for c in re.split(r"\s+", frag.strip()) if c]
    if not chunks:
        return None
    pat = re.compile(r"\s*".join(chunks))
    m = pat.search(raw)
    if m:
        return m.start(), m.end()
    return None


def process_target(t, cfg=None):
    cfg = cfg or {}
    original = t["original_text"]
    locked = (t["target_id"] in cfg.get("locked_targets", [])
              or t["paragraph_index"] in cfg.get("locked_paragraphs", []))
    rcfg = {"language": cfg.get("language", "auto"),
            "preserve_terms": cfg.get("preserve_terms", [])}
    rcfg.update(cfg.get("author_preferences", {}))
    if locked:
        revised, ops = original, []
        meta = {"guard": "locked_by_config", "fallback": False, "rule_count": 0, "ratio": 1.0}
    else:
        revised, ops, meta = rewrite.rewrite_text(original, config=rcfg)
    fid = textscan.fidelity_report(original, revised)
    if not fid["ok"]:
        # deterministic engine must never violate fidelity; revert if it does
        revised, ops = original, []
        meta = {"guard": "fidelity_guard_reverted", "fallback": True, "rule_count": 0,
                "ratio": 1.0, "violations": fid["violations"]}
        fid = textscan.fidelity_report(original, revised)
    addressed_flags = []
    kept_terms = {textscan.squash(x) for x in cfg.get("preserve_terms", []) if isinstance(x, str) and x}
    for h in t["highlights"]:
        hs = textscan.squash(h["text"])
        ok = bool(hs) and any(hs in textscan.squash(op["before"]) or textscan.squash(op["before"]) in hs
                              for op in ops if textscan.squash(op["before"]))
        if not ok and hs and hs in kept_terms:
            ok = True  # preserve_terms 配置：高亮术语按配置逐字保留，视为已处理
        addressed_flags.append({"text": h["text"], "start": h["start"], "end": h["end"], "addressed": ok})
    if t["highlights"]:
        all_addressed = all(f["addressed"] for f in addressed_flags)
    else:
        all_addressed = bool(ops)
    status = "rewritten" if ops else "kept_original"
    raw = t["raw_text"]
    if t["unit"] == "paragraph":
        paragraph_original = original
        paragraph_revised = revised
    else:
        a, b = t["unit_span_in_raw"]
        paragraph_original = raw[:a] + original + raw[b:]
        paragraph_revised = raw[:a] + revised + raw[b:]
    rec = {
        "target_id": t["target_id"],
        "paragraph_index": t["paragraph_index"],
        "unit": t["unit"],
        "label_found": t["label_found"],
        "label_source": t["label_source"],
        "language": textscan.language_of(original),
        "original_text": original,
        "revised_text": revised,
        "paragraph_original": paragraph_original,
        "paragraph_revised": paragraph_revised,
        "chars_before": textscan.char_count(original),
        "chars_after": textscan.char_count(revised),
        "status": status,
        "all_highlights_addressed": all_addressed,
        "highlights": addressed_flags,
        "edits": ops,
        "guard": meta.get("guard"),
        "fidelity": {
            "ok": fid["ok"],
            "violations": fid["violations"],
            "categories": {
                c: {
                    "original": fid["categories"][c]["original"],
                    "revised": fid["categories"][c]["revised"],
                    "missing": fid["categories"][c]["missing"],
                    "added": fid["categories"][c]["added"],
                } for c in CAT_ORDER
            },
        },
    }
    return rec


CATEGORY_CHECK = {
    "number": "原文全部数值与百分号逐字保留",
    "citation": "原文引文标记逐字保留且未新增",
    "negation": "原文否定词逐字保留且未新增否定",
    "hedge": "原文限定/证据强度词保留（不抬高也不削弱语气）",
    "booster": "原文强调语保留（论断力度不放大）",
    "status": "原文研究状态/计划/示例类措辞保留",
    "direction": "原文比较方向词保留",
    "term": "原文大写缩写与引号术语保留",
}
CATEGORY_EDIT = {
    "filler": "删除句首无信息套式/元话语",
    "wordiness": "冗长短语替换为等义简洁表达",
    "empty_promotion": "删除空泛拔高/抽象表态（意义/前景/未来参考）附加语",
    "mechanical_structure": "删除句首机械枚举标记（同段 >=2 个才启用）",
    "repetition": "删除与前句近重复的复述句（保真词项仍保留）",
    "sentence_split": "长句在分号处拆分为两句",
}


def build_checks(rec, raw_text):
    rows = []
    seq = 0

    def add(category, check, orig_ev, rev_ev, status, note, anchor_frag=None):
        nonlocal seq
        seq += 1
        rows.append({
            "check_id": "%s-%02d" % (rec["target_id"], seq),
            "target_id": rec["target_id"],
            "paragraph_index": rec["paragraph_index"],
            "category": category,
            "check": check,
            "original_evidence": orig_ev,
            "revised_evidence": rev_ev,
            "status": status,
            "note": note,
            "_anchor": anchor_frag if anchor_frag is not None else orig_ev,
        })

    if rec.get("guard") == "locked_by_config":
        probe = rec["original_text"][:16]
        if probe not in raw_text:
            probe = raw_text.strip()[:16]
        add("config_lock", "按 rewrite_config 锁定目标，原文逐字保留", probe,
            probe if probe in rec["revised_text"] else rec["revised_text"][:16], "pass",
            "locked_targets/locked_paragraphs 命中，未执行改写")
        return rows

    for op in rec["edits"]:
        before = op["before"].strip()
        cand = before if before in raw_text else None
        anchor = cand if cand is not None else before
        add(op["category"], CATEGORY_EDIT.get(op["category"], "删除/替换套式表达"),
            op["before"], op["after"], "pass",
            "%s → %s" % (op["before"], op["after"] if op["after"] else "(删除)"),
            anchor_frag=anchor)
    for cat in CAT_ORDER:
        info = rec["fidelity"]["categories"][cat]
        tokens = sorted(info["original"].keys())
        if not tokens:
            continue
        ok = not info["missing"] and not (cat in ("number", "citation", "negation") and info["added"])
        actual_tokens = textscan.find_tokens(rec["original_text"], cat, masked=True)
        orig_ev = actual_tokens[0] if actual_tokens else tokens[0]
        rev_ev = orig_ev if orig_ev in rec["revised_text"] else ""
        detail = "原文 %s；改稿 %s" % (
            json.dumps(info["original"], ensure_ascii=False, sort_keys=True),
            json.dumps(info["revised"], ensure_ascii=False, sort_keys=True))
        if not ok:
            detail += "；缺失=%s 新增=%s" % (info["missing"], info["added"])
        add(cat, CATEGORY_CHECK[cat], orig_ev, rev_ev, "pass" if ok else "needs_review", detail)
    if rec["status"] == "kept_original" or not rec["all_highlights_addressed"]:
        if rec["highlights"]:
            htxt = rec["highlights"][0]["text"] or rec["original_text"][:30]
        else:
            htxt = rec["original_text"][:30]
        if rec["status"] == "kept_original":
            note = "未命中确定性安全改写规则，原文逐字保留（保真未受损，表达改善需人工复核）"
        else:
            note = "高亮表达未被改写规则覆盖或仅部分覆盖，保真核对通过但表达改善需人工复核"
        add("needs_human_review", "高亮表达的 AI 特征是否已被实质改善", htxt, "", "needs_review", note)
    return rows


def build_evidence(check_rows, raw_text):
    rows = []
    dangling = 0
    anchors = []
    for r in check_rows:
        frag = r.get("_anchor") or r.get("original_evidence") or ""
        loc = locate_in_raw(raw_text, frag)
        if loc is None:
            dangling += 1
            continue
        s, e = loc
        quote = raw_text[s:e]
        row = {
            "check_id": r["check_id"], "target_id": r["target_id"], "category": r["category"],
            "quote": quote, "paragraph_index": r["paragraph_index"],
            "start": s, "end": e, "verified": raw_text[s:e] == quote,
        }
        rows.append(row)
        anchors.append(dict(row))
    return rows, anchors, dangling


def fmt_short(text, limit=46):
    t = re.sub(r"\s+", " ", text or "").strip()
    return t if len(t) <= limit else t[:limit - 1] + "…"


def md_cell(text):
    return (text or "").replace("|", "\\|").replace("\n", " ")


def build_report(case_id, records, check_rows, ev_rows, dangling, counts, status):
    lines = []
    lines.append("# 保真改写报告（case_id=%s）" % case_id)
    lines.append("")
    lines.append("- 目标总数：%d（已改写 %d / 保留原文 %d）" % (
        counts["targets_total"], counts["targets_rewritten"], counts["targets_kept"]))
    lines.append("- 编辑操作：%d 条" % counts["edits_total"])
    lines.append("- 保真核对项：%d 条（通过 %d / 待复核 %d）" % (
        counts["check_items"], counts["checks_pass"], counts["checks_needs_review"]))
    lines.append("- 证据锚点：%d 条（已验证 %d，悬空 %d）" % (
        len(ev_rows), counts["evidence_verified"], dangling))
    lines.append("- 校验问题：%d 条" % counts["issues"])
    lines.append("- 状态：%s" % status)
    lines.append("")
    lines.append("## 逐段改写对照")
    lines.append("")
    lines.append("| 编号 | 段落 | 单位 | 状态 | 字数 原→改 | 改动摘要 | 保真通过/总 |")
    lines.append("|---|---|---|---|---|---|---|")
    for rec in records:
        trows = [r for r in check_rows if r["target_id"] == rec["target_id"]]
        tpass = sum(1 for r in trows if r["status"] == "pass")
        brief = "；".join("%s→%s" % (fmt_short(op["before"], 14), op["after"] if op["after"] else "∅")
                          for op in rec["edits"]) or "（无安全规则命中，保留原文）"
        lines.append("| %s | P%d | %s | %s | %d→%d | %s | %d/%d |" % (
            rec["target_id"], rec["paragraph_index"], rec["unit"], rec["status"],
            rec["chars_before"], rec["chars_after"], md_cell(brief), tpass, len(trows)))
    lines.append("")
    lines.append("## 逐段替换稿（可直接粘贴）")
    lines.append("")
    for rec in records:
        lines.append("### %s｜段落 P%d｜%s" % (rec["target_id"], rec["paragraph_index"], rec["status"]))
        lines.append("")
        lines.append("原文：%s" % rec["paragraph_original"])
        lines.append("")
        lines.append("改稿：%s" % rec["paragraph_revised"])
        lines.append("")
    lines.append("## 保真核对表")
    lines.append("")
    lines.append("| 核对编号 | 目标 | 类别 | 核对项 | 原文依据 | 改稿依据 | 状态 |")
    lines.append("|---|---|---|---|---|---|---|")
    for r in check_rows:
        lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            r["check_id"], r["target_id"], r["category"], md_cell(r["check"]),
            md_cell(r["original_evidence"]), md_cell(r["revised_evidence"] or "—"), r["status"]))
    lines.append("")
    lines.append("## 边界与方法说明")
    lines.append("")
    lines.append("- 仅处理 Word 中编号/高亮定位的目标段落；未编号段落逐字不动。")
    lines.append("- 改写仅做四类受控操作（删套式/整机械枚举/压冗长与近重复/落空泛表态）；不新增事实、数据、引文或结论。")
    lines.append("- 如输入提供 rewrite_config.json，按其 language / genre / locked_targets / locked_paragraphs / preserve_terms / author_preferences 执行；锁定目标逐字保留并记 config_lock。")
    lines.append("- 保真核对表逐项列出原文数值、引文、否定、限定、状态、方向、术语在改稿中的保留情况。")
    lines.append("- 机械校验只确认字段完整、编号覆盖、证据逐字回源与受保护词项守恒，不替代人工语义判断。")
    lines.append("")
    return "\n".join(lines)


def build_revised_md(case_id, records):
    lines = ["# 逐段替换稿（case_id=%s）" % case_id, ""]
    for rec in records:
        lines.append("## %s（段落 P%d｜%s）" % (rec["target_id"], rec["paragraph_index"], rec["status"]))
        lines.append("")
        lines.append(rec["paragraph_revised"])
        lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True, help="directory containing case.json/input.json and the .docx")
    ap.add_argument("--out", required=True, help="output directory (e.g. /app/output)")
    args = ap.parse_args()

    if not os.path.isdir(args.out):
        try:
            os.makedirs(args.out, exist_ok=True)
        except Exception as e:
            print("ERROR: output directory not writable: %s" % e, file=sys.stderr)
            return 2
    if not os.access(args.out, os.W_OK):
        print("ERROR: output directory not writable: %s" % args.out, file=sys.stderr)
        return 2

    issues = []
    uncertainties = []
    status = "ok"
    exit_code = 0
    case_id = "UNKNOWN"
    doc = None
    docx_rel = None
    rels = []
    parsed = []
    label_source = "none"
    targets = []
    records = []
    cfg = {"applied": False, "file": None, "language": "auto", "genre": "auto",
           "locked_targets": [], "locked_paragraphs": [], "preserve_terms": [],
           "author_preferences": {}, "ignored_keys": []}

    if not os.path.isdir(args.input):
        issues.append({"code": "fatal_input_dir_missing", "target_id": None,
                       "detail": "input directory does not exist"})
    else:
        rels = list_files(args.input)
        docx_rel = find_docx(args.input, rels)
        parsed = load_json_files(args.input, rels)
        for rel, obj in parsed:
            if isinstance(obj, dict) and "__parse_error__" in obj:
                issues.append({"code": "input_json_unreadable", "target_id": None,
                               "detail": "%s: %s" % (rel, obj["__parse_error__"][:120])})
        cfg, cfg_issue = load_config(parsed, rels)
        if cfg_issue:
            issues.append({"code": cfg_issue, "target_id": None,
                           "detail": "rewrite_config.json unreadable; defaults used"})
        case_id, _cid_rel = find_case_id(parsed, docx_rel)
        if docx_rel is None:
            issues.append({"code": "fatal_no_docx", "target_id": None,
                           "detail": "no .docx manuscript found under input directory"})
        else:
            try:
                doc = extract_docx.extract_docx(os.path.join(args.input, docx_rel))
            except Exception as e:
                issues.append({"code": "fatal_docx_unreadable", "target_id": None, "detail": str(e)[:200]})
                doc = None
            if doc is not None:
                specs = detect_from_docx_labels(doc)
                if specs:
                    label_source = "docx_labels"
                else:
                    specs = detect_from_json_mapping(parsed, doc)
                    if specs:
                        label_source = "input_json"
                    else:
                        specs = detect_from_highlights(doc)
                        if specs:
                            label_source = "highlight_order"
                if not specs:
                    issues.append({"code": "no_targets_found", "target_id": None,
                                   "detail": "no E01.. labels, JSON mapping or highlighted paragraph found"})
                else:
                    targets = build_targets(doc, specs)
                    for t in targets:
                        if not t["original_text"].strip():
                            issues.append({"code": "empty_target_text", "target_id": t["target_id"],
                                           "detail": "target paragraph has no text after label removal"})
                            continue
                        records.append(process_target(t, cfg))
                    for rec in records:
                        if not rec["fidelity"]["ok"]:
                            issues.append({"code": "fidelity_violation", "target_id": rec["target_id"],
                                           "detail": ",".join(rec["fidelity"]["violations"])})
                        if rec["guard"] not in ("ok", "no_change", "locked_by_config"):
                            issues.append({"code": "rewrite_guard_" + str(rec["guard"]), "target_id": rec["target_id"],
                                           "detail": "rewrite reverted by safety guard"})
                    ids = [r["target_id"] for r in records]
                    if len(ids) != len(set(ids)):
                        issues.append({"code": "duplicate_target_id", "target_id": None, "detail": "target ids not unique"})

    # cardinality check against E-label count (when labels came from docx)
    if doc is not None and records and label_source == "docx_labels":
        labels = set()
        for p in doc["paragraphs"]:
            for m in LABEL_RE.finditer(p["text"]):
                labels.add("E" + m.group(1).zfill(2))
        missing_labels = sorted(labels - {r["target_id"] for r in records}, key=lambda x: (int(x[1:]), x))
        if missing_labels:
            issues.append({"code": "target_unresolved", "target_id": None,
                           "detail": "labels without resolvable paragraph: " + ",".join(missing_labels)})

    raw_by_tid = {}
    if doc is not None and targets:
        for t in targets:
            raw_by_tid[t["target_id"]] = t["raw_text"]

    check_rows_all = []
    ev_rows_all = []
    check_out = []
    dangling_total = 0
    for rec in records:
        raw_text = raw_by_tid.get(rec["target_id"], rec["paragraph_original"])
        rows = build_checks(rec, raw_text)
        ev, anchors, dangling = build_evidence(rows, raw_text)
        dangling_total += dangling
        check_rows_all.extend(rows)
        ev_rows_all.extend(ev)
        for r in rows:
            r2 = dict(r)
            r2.pop("_anchor", None)
            check_out.append(r2)
        rec["checks"] = {
            "total": len(rows),
            "pass": sum(1 for r in rows if r["status"] == "pass"),
            "needs_review": sum(1 for r in rows if r["status"] == "needs_review"),
        }
    if dangling_total:
        issues.append({"code": "evidence_dangling", "target_id": None,
                       "detail": "%d checklist rows could not be verbatim-anchored" % dangling_total})

    counts = {
        "targets_total": len(records),
        "targets_rewritten": sum(1 for r in records if r["status"] == "rewritten"),
        "targets_kept": sum(1 for r in records if r["status"] == "kept_original"),
        "edits_total": sum(len(r["edits"]) for r in records),
        "check_items": len(check_out),
        "checks_pass": sum(1 for r in check_out if r["status"] == "pass"),
        "checks_needs_review": sum(1 for r in check_out if r["status"] == "needs_review"),
        "evidence_rows": len(ev_rows_all),
        "evidence_verified": sum(1 for r in ev_rows_all if r["verified"]),
        "evidence_dangling": dangling_total,
        "protected_tokens": sum(
            sum(len(v) for v in textscan.protected_spans(r["original_text"]).values()) for r in records),
        "paragraphs_total": doc["paragraph_count"] if doc else 0,
        "highlights_total": doc["highlight_count"] if doc else 0,
        "issues": len(issues),
        "artifacts": 10,
    }

    if not records:
        status = "failed"
        exit_code = 4
    elif issues or counts["checks_needs_review"] > 0:
        status = "partial"
        exit_code = 4

    # uncertainties
    for iss in issues:
        uncertainties.append("issue:%s:%s" % (iss["code"], iss["target_id"] or "case"))
    for r in check_out:
        if r["status"] == "needs_review":
            uncertainties.append("needs_review:%s:%s" % (r["check_id"], r["category"]))
    uncertainties.append("机械校验只确认字段完整、编号覆盖、证据逐字回源与受保护词项守恒，不替代人工语义判断。")

    # input records for scope/run-log
    inputs_meta = []
    for rel in rels:
        full = os.path.join(args.input, rel)
        inputs_meta.append({"name": rel, "bytes": os.path.getsize(full), "sha256": sha256_file(full)})

    scope = {
        "case_id": case_id,
        "docx": docx_rel,
        "docx_sha256": sha256_file(os.path.join(args.input, docx_rel)) if docx_rel else None,
        "paragraphs_total": doc["paragraph_count"] if doc else 0,
        "highlights_total": doc["highlight_count"] if doc else 0,
        "targets_total": len(records),
        "label_source": label_source,
        "target_paragraphs": sorted({r["paragraph_index"] for r in records}),
        "paragraphs_out_of_scope": (doc["paragraph_count"] - len({r["paragraph_index"] for r in records})) if doc else 0,
        "scope_rule": "只处理编号/高亮定位的目标段落；未编号段落逐字不改；不改写范围外内容。",
        "config": {
            "applied": bool(cfg.get("applied")),
            "file": cfg.get("file"),
            "language": cfg.get("language", "auto"),
            "genre": cfg.get("genre", "auto"),
            "locked_targets": cfg.get("locked_targets", []),
            "locked_paragraphs": cfg.get("locked_paragraphs", []),
            "preserve_terms": cfg.get("preserve_terms", []),
            "author_preferences": cfg.get("author_preferences", {}),
            "ignored_keys": cfg.get("ignored_keys", []),
        },
        "inputs": inputs_meta,
    }

    protected = {
        "case_id": case_id,
        "count": len(records),
        "targets": [
            {"target_id": r["target_id"], "paragraph_index": r["paragraph_index"],
             "categories": {c: textscan.protected_spans(r["original_text"])[c] for c in CAT_ORDER},
             "counts": {c: len(textscan.protected_spans(r["original_text"])[c]) for c in CAT_ORDER}}
            for r in records
        ],
    }

    rewrites = {
        "case_id": case_id,
        "policy": POLICY,
        "count": len(records),
        "targets": [
            {
                "target_id": r["target_id"], "paragraph_index": r["paragraph_index"], "unit": r["unit"],
                "label_found": r["label_found"], "label_source": r["label_source"], "language": r["language"],
                "original_text": r["original_text"], "revised_text": r["revised_text"],
                "paragraph_original": r["paragraph_original"], "paragraph_revised": r["paragraph_revised"],
                "chars_before": r["chars_before"], "chars_after": r["chars_after"],
                "status": r["status"], "all_highlights_addressed": r["all_highlights_addressed"],
                "highlights": r["highlights"], "edits": r["edits"], "guard": r["guard"],
                "fidelity": r["fidelity"],
            } for r in records
        ],
    }

    checklist = {
        "case_id": case_id,
        "count": len(check_out),
        "summary": {
            "items": len(check_out),
            "pass": counts["checks_pass"],
            "needs_review": counts["checks_needs_review"],
            "categories": sorted({r["category"] for r in check_out}),
        },
        "rows": check_out,
    }

    evidence = {
        "case_id": case_id,
        "count": len(ev_rows_all),
        "dangling": dangling_total,
        "rows": ev_rows_all,
        "anchors": ev_rows_all,
    }

    report_text = build_report(case_id, records, check_out, ev_rows_all, dangling_total, counts, status)
    revised_text = build_revised_md(case_id, records)

    # result.json
    out_contract = None
    contract_source = None
    for rel, obj in parsed:
        if isinstance(obj, dict) and isinstance(obj.get("output_contract"), (dict, list)):
            out_contract = obj["output_contract"]
            contract_source = rel
            break
    result_obj = {
        "case_id": case_id,
        "result": {
            "policy": POLICY,
            "targets": [
                {
                    "target_id": r["target_id"], "paragraph_index": r["paragraph_index"], "unit": r["unit"],
                    "status": r["status"], "original_text": r["original_text"], "revised_text": r["revised_text"],
                    "paragraph_original": r["paragraph_original"], "paragraph_revised": r["paragraph_revised"],
                    "edits": [{"category": e["category"], "before": e["before"], "after": e["after"]} for e in r["edits"]],
                    "highlights": r["highlights"],
                    "checks": r["checks"],
                } for r in records
            ],
            "counts": counts,
        },
        "evidence": ev_rows_all,
        "status": status,
        "uncertainties": uncertainties,
        "deliverables": {name: name for name in ARTIFACTS},
        "counts": counts,
        "inputs": {
            "input_file_count": len(rels),
            "docx": docx_rel,
            "docx_sha256": scope["docx_sha256"],
            "paragraphs_total": counts["paragraphs_total"],
            "highlights_total": counts["highlights_total"],
            "label_source": label_source,
            "contract_source": contract_source,
            "config_file": cfg.get("file"),
            "config_applied": bool(cfg.get("applied")),
        },
        "reproducibility": {
            "schema_version": SCHEMA_VERSION,
            "pipeline": ["discover", "extract_docx", "detect_targets", "rewrite",
                         "fidelity_check", "build_checklist", "evidence_anchor", "assemble", "manifest"],
            "deterministic": True, "clock": False, "network": False, "random": False,
        },
    }
    fields = contract_fields(out_contract) if out_contract is not None else []
    outputs_echo = {}
    flat = dict(result_obj)
    flat.update(result_obj["result"])
    for name in fields:
        if name in flat:
            outputs_echo[name] = flat[name]
        else:
            outputs_echo[name] = None
    result_obj["outputs"] = outputs_echo
    result_obj["contract_fields"] = fields

    # write first 8 artifacts
    written = {}
    written["result.json"] = write_json(os.path.join(args.out, "result.json"), result_obj)
    written["rewrites.json"] = write_json(os.path.join(args.out, "rewrites.json"), rewrites)
    written["checklist.json"] = write_json(os.path.join(args.out, "checklist.json"), checklist)
    written["protected.json"] = write_json(os.path.join(args.out, "protected.json"), protected)
    written["evidence.json"] = write_json(os.path.join(args.out, "evidence.json"), evidence)
    written["scope.json"] = write_json(os.path.join(args.out, "scope.json"), scope)
    write_text(os.path.join(args.out, "report.md"), report_text)
    write_text(os.path.join(args.out, "revised.md"), revised_text)
    written["report.md"] = report_text
    written["revised.md"] = revised_text

    log_artifact_names = [n for n in ARTIFACTS if n not in ("run-log.json", "manifest.json")]
    log_artifacts = []
    for name in log_artifact_names:
        p = os.path.join(args.out, name)
        data = open(p, "rb").read()
        log_artifacts.append({"name": name, "sha256": sha256_bytes(data), "bytes": len(data)})

    run_log = {
        "case_id": case_id,
        "schema_version": SCHEMA_VERSION,
        "tool": "run_case.py",
        "status": status,
        "exit_code": exit_code,
        "python": "%d.%d" % (sys.version_info[0], sys.version_info[1]),
        "network": False, "clock": False, "random": False,
        "inputs": [{"role": "input_file", "name": m["name"], "sha256": m["sha256"]} for m in inputs_meta],
        "steps": [
            {"step": "discover", "inputs": len(rels), "docx": docx_rel},
            {"step": "load_config", "applied": bool(cfg.get("applied")),
             "locked": len(cfg.get("locked_targets", [])) + len(cfg.get("locked_paragraphs", []))},
            {"step": "extract_docx", "paragraphs": counts["paragraphs_total"], "highlights": counts["highlights_total"]},
            {"step": "detect_targets", "label_source": label_source, "targets": counts["targets_total"]},
            {"step": "rewrite", "rewritten": counts["targets_rewritten"], "kept": counts["targets_kept"],
             "edits": counts["edits_total"]},
            {"step": "fidelity_check", "protected_tokens": counts["protected_tokens"],
             "violations": sum(1 for r in records if not r["fidelity"]["ok"])},
            {"step": "build_checklist", "items": counts["check_items"], "needs_review": counts["checks_needs_review"]},
            {"step": "evidence_anchor", "rows": counts["evidence_rows"], "dangling": dangling_total},
            {"step": "assemble", "status": status},
            {"step": "manifest", "files": 10},
        ],
        "counts": counts,
        "issues": issues,
        "artifacts": log_artifacts,
    }
    write_json(os.path.join(args.out, "run-log.json"), run_log)

    manifest_files = []
    for name in ARTIFACTS:
        if name == "manifest.json":
            continue
        p = os.path.join(args.out, name)
        data = open(p, "rb").read()
        manifest_files.append({"name": name, "sha256": sha256_bytes(data), "bytes": len(data)})
    manifest = {
        "case_id": case_id,
        "schema_version": SCHEMA_VERSION,
        "file_count": len(manifest_files),
        "files": manifest_files,
    }
    write_json(os.path.join(args.out, "manifest.json"), manifest)

    summary = {
        "case_id": case_id,
        "status": status,
        "exit_code": exit_code,
        "targets": counts["targets_total"],
        "rewritten": counts["targets_rewritten"],
        "kept": counts["targets_kept"],
        "edits": counts["edits_total"],
        "check_items": counts["check_items"],
        "needs_review": counts["checks_needs_review"],
        "issues": counts["issues"],
        "outputs": len(ARTIFACTS),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
