#!/usr/bin/env python3
"""Independent reviewer-side verifier for the ten faithful-rewrite artifacts.

Does NOT import any module from this bundle: all patterns and invariants are
re-implemented here so a bug in the pipeline cannot hide itself.

Usage:
  python3 scripts/verify_outputs.py --out /app/output --docx /input/C01.docx
  python3 scripts/verify_outputs.py --out example/outputs/P01 --doc example/cases/P01/doc.json
Prints ``problems: N``; exit code 0 only when N == 0.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
ARTIFACTS = [
    "result.json", "rewrites.json", "checklist.json", "protected.json",
    "evidence.json", "scope.json", "report.md", "revised.md",
    "run-log.json", "manifest.json",
]
EDIT_CATS = ("filler", "wordiness", "empty_promotion", "mechanical_structure",
             "repetition", "sentence_split")
FID_CATS = ("number", "citation", "negation", "hedge", "booster", "status", "direction", "term")
EXTRA_CHECK_CATS = ("config_lock",)
GUARDS = ("ok", "no_change", "ratio_guard_reverted", "fidelity_guard_reverted", "locked_by_config")
NUM_RE = re.compile(r"\d+(?:[.,]\d+)*(?:\s*[%％‰])?")
CIT_RE = re.compile(
    r"\([A-Z][A-Za-z\-]+(?:\s+et\s+al\.?)?,?\s*(?:19|20)\d{2}[a-z]?\)"
    r"|（[^（）]{1,40}[，,]\s*(?:19|20)\d{2}[a-z]?）"
    r"|\([^()]{1,40},\s*(?:19|20)\d{2}[a-z]?\)"
    r"|\[\d+(?:\s*[-–—,，]\s*\d+)*\]"
    r"|［\d+(?:\s*[-–—,，]\s*\d+)*］"
    r"|【\d+(?:\s*[-–—,，]\s*\d+)*】")
FILLERS_NUM = [
    "a total of", "in order to", "a large number of", "a small number of",
    "the majority of", "due to the fact that", "despite the fact that",
]


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def squash(s):
    return re.sub(r"\s+", "", s or "")


def flex_find(raw, frag):
    if not frag:
        return -1
    i = raw.find(frag)
    if i >= 0:
        return i
    chunks = [re.escape(c) for c in re.split(r"\s+", frag.strip()) if c]
    if not chunks:
        return -1
    m = re.search(r"\s*".join(chunks), raw)
    return m.start() if m else -1


def mask_for_numbers(s):
    out = s
    for p in FILLERS_NUM:
        out = re.sub(re.escape(p), " ", out, flags=re.I)
    return out


def counts_of(pattern, text):
    out = {}
    for m in pattern.finditer(text):
        key = m.group(0).lower()
        out[key] = out.get(key, 0) + 1
    return out


def paragraphs_from_docx(path):
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml")
    root = ET.fromstring(xml)
    body = root.find(W + "body")
    out = []
    for p in body.iter(W + "p"):
        buf = []
        for t in p.iter(W + "t"):
            buf.append(t.text or "")
        out.append({"index": len(out) + 1, "text": "".join(buf)})
    return out


def load_paragraphs(args):
    if args.docx:
        return paragraphs_from_docx(args.docx)
    if args.doc:
        with open(args.doc, encoding="utf-8") as f:
            doc = json.load(f)
        return [{"index": p["index"], "text": p["text"]} for p in doc.get("paragraphs", [])]
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True)
    ap.add_argument("--docx", help="original .docx (preferred)")
    ap.add_argument("--doc", help="doc.json fallback")
    ap.add_argument("--input", help="input directory for re-hashing inputs (optional)")
    args = ap.parse_args()

    problems = []
    P = problems.append
    out = args.out

    def load(name):
        p = os.path.join(out, name)
        if not os.path.isfile(p):
            P("missing artifact: %s" % name)
            return None, None
        data = open(p, "rb").read()
        if name.endswith(".json"):
            try:
                return json.loads(data.decode("utf-8")), data
            except Exception as e:
                P("invalid json %s: %s" % (name, str(e)[:80]))
                return None, data
        return data.decode("utf-8"), data

    objs = {}
    raws = {}
    for name in ARTIFACTS:
        obj, data = load(name)
        objs[name] = obj
        raws[name] = data
    if any(objs[n] is None for n in ARTIFACTS):
        print("problems: %d" % len(problems))
        for x in problems:
            print(" -", x)
        return 1

    result = objs["result.json"]
    rewrites = objs["rewrites.json"]
    checklist = objs["checklist.json"]
    protected = objs["protected.json"]
    evidence = objs["evidence.json"]
    scope = objs["scope.json"]
    runlog = objs["run-log.json"]
    manifest = objs["manifest.json"]
    report = objs["report.md"]
    revised_md = objs["revised.md"]

    # 1. hashes
    mf = {f["name"]: f for f in manifest.get("files", [])}
    if manifest.get("file_count") != len(mf):
        P("manifest.file_count mismatch")
    if set(mf) != set(ARTIFACTS) - {"manifest.json"}:
        P("manifest.files set mismatch")
    for name, f in mf.items():
        if name in raws and raws[name] is not None:
            data = raws[name] if isinstance(raws[name], bytes) else raws[name].encode("utf-8")
            if sha_bytes(data) != f.get("sha256") or len(data) != f.get("bytes"):
                P("manifest hash/bytes mismatch: %s" % name)
    la = {f["name"]: f for f in runlog.get("artifacts", [])}
    if set(la) != set(ARTIFACTS) - {"manifest.json", "run-log.json"}:
        P("run-log.artifacts set mismatch")
    for name, f in la.items():
        data = raws[name] if isinstance(raws[name], bytes) else raws[name].encode("utf-8")
        if sha_bytes(data) != f.get("sha256") or len(data) != f.get("bytes"):
            P("run-log artifact hash mismatch: %s" % name)

    # 2. case_id consistency
    cids = {
        "result": result.get("case_id"), "rewrites": rewrites.get("case_id"),
        "checklist": checklist.get("case_id"), "protected": protected.get("case_id"),
        "evidence": evidence.get("case_id"), "scope": scope.get("case_id"),
        "run-log": runlog.get("case_id"), "manifest": manifest.get("case_id"),
    }
    if len(set(json.dumps(v) for v in cids.values())) != 1:
        P("case_id inconsistent across artifacts: %s" % cids)

    # 3. targets
    targets = rewrites.get("targets", [])
    rtargets = result.get("result", {}).get("targets", [])
    tids = [t["target_id"] for t in targets]
    if len(tids) != len(set(tids)):
        P("duplicate target ids")
    if [t["target_id"] for t in rtargets] != tids:
        P("result.targets ids differ from rewrites.targets")
    if rewrites.get("count") != len(targets):
        P("rewrites.count mismatch")

    paragraphs = load_paragraphs(args)
    para_map = {p["index"]: p["text"] for p in paragraphs} if paragraphs is not None else None
    raw_by_tid = {}
    if para_map is not None:
        for t in targets:
            pi = t.get("paragraph_index")
            if pi not in para_map:
                P("paragraph %s not in input" % pi)
            else:
                raw_by_tid[t["target_id"]] = para_map[pi]

    seen_para = set()
    for t in targets:
        tid = t["target_id"]
        o, r = t.get("original_text", ""), t.get("revised_text", "")
        edits = t.get("edits", [])
        if not o.strip():
            P("%s empty original_text" % tid)
        if t.get("chars_before") != len(squash(o)) or t.get("chars_after") != len(squash(r)):
            P("%s chars_before/after mismatch" % tid)
        st = t.get("status")
        if st == "rewritten":
            if not edits or r == o:
                P("%s status rewritten without edits" % tid)
            if len(squash(r)) >= len(squash(o)):
                P("%s rewritten not shorter" % tid)
        elif st == "kept_original":
            if edits or r != o:
                P("%s status kept_original but text/edits changed" % tid)
        else:
            P("%s invalid status %s" % (tid, st))
        if t.get("unit") == "paragraph":
            if t.get("paragraph_original") != o or t.get("paragraph_revised") != r:
                P("%s paragraph_* mismatch for paragraph unit" % tid)
        else:
            if r not in t.get("paragraph_revised", "") or o not in t.get("paragraph_original", ""):
                P("%s sentence unit not embedded in paragraph_*" % tid)
        for e in edits:
            b = e.get("before", "")
            a = e.get("after", "")
            if not b:
                P("%s empty edit.before" % tid)
                continue
            if flex_find(o, b) < 0:
                P("%s edit.before not found in original: %r" % (tid, b[:30]))
            if a and r.find(a) < 0:
                P("%s edit.after not found in revised: %r" % (tid, a[:30]))
            if e.get("category") not in EDIT_CATS:
                P("%s unknown edit category %s" % (tid, e.get("category")))
        if para_map is not None and tid in raw_by_tid:
            raw = raw_by_tid[tid]
            if t.get("paragraph_original") not in raw:
                P("%s paragraph_original is not a substring of the source paragraph" % tid)
            if t.get("paragraph_index") in seen_para and t.get("unit") == "paragraph":
                P("%s shares paragraph with another paragraph-unit target" % tid)
            seen_para.add(t.get("paragraph_index"))
        # independent fidelity: numbers & citations
        o_n = counts_of(NUM_RE, mask_for_numbers(o))
        r_n = counts_of(NUM_RE, mask_for_numbers(r))
        for k, v in o_n.items():
            if r_n.get(k, 0) < 1:
                P("%s number lost: %s" % (tid, k))
        for k, v in r_n.items():
            if o_n.get(k, 0) < 1:
                P("%s number added: %s" % (tid, k))
        o_c = counts_of(CIT_RE, o)
        r_c = counts_of(CIT_RE, r)
        if set(o_c) != set(r_c):
            P("%s citation tokens changed: %s -> %s" % (tid, o_c, r_c))
        fid = t.get("fidelity", {})
        if not fid.get("ok"):
            P("%s fidelity.ok false" % tid)
        cats = fid.get("categories", {})
        if "number" in cats:
            exp = cats["number"].get("original", {})
            if {k: v for k, v in exp.items()} != o_n:
                P("%s reported number tokens differ from independent scan" % tid)
            if cats["number"].get("missing") or cats["number"].get("added"):
                P("%s reported number missing/added" % tid)
        if "citation" in cats:
            if cats["citation"].get("original", {}) != o_c:
                P("%s reported citation tokens differ from independent scan" % tid)
            if cats["citation"].get("missing") or cats["citation"].get("added"):
                P("%s reported citation missing/added" % tid)
        for c, info in cats.items():
            if info.get("missing"):
                P("%s fidelity category %s reports missing tokens" % (tid, c))

    # 4. protected.json
    ptargets = {x["target_id"]: x for x in protected.get("targets", [])}
    if set(ptargets) != set(tids) or protected.get("count") != len(tids):
        P("protected.json targets mismatch")
    for t in targets:
        tid = t["target_id"]
        pt = ptargets.get(tid)
        if not pt:
            continue
        o = t["original_text"]
        for cat, spans in pt.get("categories", {}).items():
            if pt.get("counts", {}).get(cat) != len(spans):
                P("%s protected count mismatch for %s" % (tid, cat))
            for sp in spans:
                if o[sp["start"]:sp["end"]] != sp["text"]:
                    P("%s protected span slice mismatch (%s)" % (tid, cat))
        num_spans = sorted(sp["text"] for sp in pt.get("categories", {}).get("number", []))
        if num_spans != sorted(m for m in NUM_RE.findall(mask_for_numbers(o))):
            P("%s protected numbers differ from independent scan" % tid)

    # 5. checklist
    rows = checklist.get("rows", [])
    if checklist.get("count") != len(rows) or checklist.get("summary", {}).get("items") != len(rows):
        P("checklist count mismatch")
    n_pass = sum(1 for r in rows if r.get("status") == "pass")
    n_nr = sum(1 for r in rows if r.get("status") == "needs_review")
    if checklist.get("summary", {}).get("pass") != n_pass or checklist.get("summary", {}).get("needs_review") != n_nr:
        P("checklist summary counts mismatch")
    if n_pass + n_nr != len(rows):
        P("checklist has rows with invalid status")
    cids_rows = [r.get("check_id") for r in rows]
    if len(cids_rows) != len(set(cids_rows)):
        P("duplicate check_id")
    tmap = {t["target_id"]: t for t in targets}
    for r in rows:
        if r.get("target_id") not in tmap:
            P("check row references unknown target %s" % r.get("target_id"))
            continue
        if not re.fullmatch(r"%s-\d{2}" % re.escape(r["target_id"]), r.get("check_id", "")):
            P("check_id format bad: %s" % r.get("check_id"))
        if r.get("paragraph_index") != tmap[r["target_id"]]["paragraph_index"]:
            P("check row paragraph_index mismatch: %s" % r.get("check_id"))
        oe = r.get("original_evidence", "")
        p_orig = tmap[r["target_id"]].get("paragraph_original", "")
        if not oe or flex_find(p_orig, oe) < 0:
            P("check row evidence not verbatim in paragraph_original: %s (%r)" % (r.get("check_id"), oe[:24]))
        if r.get("category") not in EDIT_CATS + FID_CATS + ("needs_human_review",) + EXTRA_CHECK_CATS:
            P("unknown checklist category %s: %s" % (r.get("category"), r.get("check_id")))
        if r.get("status") == "pass" and r.get("category") not in EDIT_CATS:
            if not r.get("revised_evidence"):
                P("passing fidelity row lacks revised_evidence: %s" % r.get("check_id"))
        if r.get("category") == "config_lock":
            if r.get("target_id") in tmap:
                tt = tmap[r.get("target_id")]
                if tt.get("guard") != "locked_by_config" or tt.get("status") != "kept_original" \
                        or tt.get("original_text") != tt.get("revised_text"):
                    P("config_lock row but target not locked verbatim: %s" % r.get("check_id"))
        if not isinstance(r.get("check"), str) or not r["check"].strip():
            P("check row missing check text: %s" % r.get("check_id"))
        if not isinstance(r.get("note"), str) or not r["note"].strip():
            P("check row missing note: %s" % r.get("check_id"))

    # 6. evidence
    erows = evidence.get("rows", [])
    if evidence.get("count") != len(erows) or evidence.get("anchors") != erows:
        P("evidence count/anchors mismatch")
    ev_ids = [e.get("check_id") for e in erows]
    if len(ev_ids) != len(set(ev_ids)):
        P("duplicate evidence check_id")
    row_by_id = {r["check_id"]: r for r in rows}
    for e in erows:
        cid = e.get("check_id")
        if cid not in row_by_id:
            P("evidence references unknown check_id %s" % cid)
            continue
        if e.get("category") != row_by_id[cid].get("category"):
            P("evidence category differs from checklist row: %s" % cid)
        if not e.get("quote") or e.get("verified") is not True:
            P("evidence row not verified/nonempty: %s" % cid)
        if para_map is not None:
            pi = e.get("paragraph_index")
            if pi not in para_map:
                P("evidence paragraph missing: %s" % cid)
            elif para_map[pi][e.get("start"):e.get("end")] != e.get("quote"):
                P("evidence slice mismatch: %s" % cid)
    dangling = len(rows) - len(erows)
    if evidence.get("dangling") != dangling:
        P("evidence dangling mismatch: declared %s actual %s" % (evidence.get("dangling"), dangling))

    # 7. counts
    counts = result.get("counts", {})
    exp_counts = {
        "targets_total": len(targets),
        "targets_rewritten": sum(1 for t in targets if t.get("status") == "rewritten"),
        "targets_kept": sum(1 for t in targets if t.get("status") == "kept_original"),
        "edits_total": sum(len(t.get("edits", [])) for t in targets),
        "check_items": len(rows),
        "checks_pass": n_pass,
        "checks_needs_review": n_nr,
        "evidence_rows": len(erows),
        "evidence_verified": sum(1 for e in erows if e.get("verified") is True),
        "evidence_dangling": dangling,
        "protected_tokens": sum(
            sum(x.get("counts", {}).get(c, 0) for c in x.get("counts", {})) for x in ptargets.values()),
        "artifacts": 10,
    }
    for k, v in exp_counts.items():
        if counts.get(k) != v:
            P("counts.%s mismatch: declared %s expected %s" % (k, counts.get(k), v))
        if result.get("result", {}).get("counts", {}).get(k) != v:
            P("result.result.counts.%s mismatch" % k)
        if runlog.get("counts", {}).get(k) != v:
            P("run-log.counts.%s mismatch" % k)
    if para_map is not None:
        if counts.get("paragraphs_total") != len(para_map):
            P("paragraphs_total mismatch")
        exp_paras = sorted({t["paragraph_index"] for t in targets})
        if scope.get("target_paragraphs") != exp_paras:
            P("scope.target_paragraphs mismatch")
        if scope.get("paragraphs_total") != len(para_map):
            P("scope.paragraphs_total mismatch")
        if scope.get("paragraphs_out_of_scope") != len(para_map) - len(exp_paras):
            P("scope.paragraphs_out_of_scope mismatch")
        if args.docx:
            if scope.get("docx_sha256") != sha_bytes(open(args.docx, "rb").read()):
                P("scope.docx_sha256 mismatch")
    if scope.get("targets_total") != len(targets):
        P("scope.targets_total mismatch")

    # 7b. guards / config echo
    for t in targets:
        if t.get("guard") not in GUARDS:
            P("%s unknown guard value %s" % (t["target_id"], t.get("guard")))
        if t.get("guard") == "locked_by_config":
            if t.get("status") != "kept_original" or t.get("revised_text") != t.get("original_text"):
                P("%s locked_by_config but text changed" % t["target_id"])
    cfgo = scope.get("config")
    if cfgo is not None:
        if not isinstance(cfgo, dict) or "applied" not in cfgo:
            P("scope.config malformed")
        else:
            locked = set(cfgo.get("locked_targets", [])) | set(cfgo.get("locked_paragraphs", []))
            for t in targets:
                should = t["target_id"] in locked or t["paragraph_index"] in locked
                isl = t.get("guard") == "locked_by_config"
                if should != isl:
                    P("%s lock config mismatch (should=%s is=%s)" % (t["target_id"], should, isl))

    # 8. status / issues
    issues = runlog.get("issues", [])
    if counts.get("issues") != len(issues):
        P("counts.issues mismatch")
    if len(targets) == 0:
        exp_status = "failed"
    elif issues or n_nr > 0:
        exp_status = "partial"
    else:
        exp_status = "ok"
    if result.get("status") != exp_status:
        P("result.status %s expected %s" % (result.get("status"), exp_status))
    if runlog.get("status") != exp_status:
        P("run-log.status %s expected %s" % (runlog.get("status"), exp_status))
    if runlog.get("exit_code") != (0 if exp_status == "ok" else 4):
        P("run-log.exit_code mismatch")
    for k in ("case_id", "result", "evidence", "status", "uncertainties"):
        if k not in result:
            P("result.json missing outer field %s" % k)
    if result.get("evidence") != erows:
        P("result.evidence differs from evidence.rows")
    if not isinstance(result.get("uncertainties"), list):
        P("result.uncertainties not a list")

    # 9. report.md / revised.md
    if ("# 保真改写报告（case_id=%s）" % result.get("case_id")) not in report:
        P("report title/case_id missing")
    for needle in (
        "目标总数：%d（已改写 %d / 保留原文 %d）" % (exp_counts["targets_total"], exp_counts["targets_rewritten"], exp_counts["targets_kept"]),
        "编辑操作：%d 条" % exp_counts["edits_total"],
        "保真核对项：%d 条（通过 %d / 待复核 %d）" % (exp_counts["check_items"], n_pass, n_nr),
        "证据锚点：%d 条（已验证 %d，悬空 %d）" % (len(erows), exp_counts["evidence_verified"], dangling),
        "校验问题：%d 条" % len(issues),
        "状态：%s" % exp_status,
    ):
        if needle not in report:
            P("report.md missing line: %s" % needle)
    for r in rows:
        if report.count("| %s |" % r["check_id"]) != 1:
            P("report.md checklist row count != 1 for %s" % r["check_id"])
    for t in targets:
        tid = t["target_id"]
        if rev_missing := (t.get("paragraph_revised", "") not in revised_md):
            P("revised.md missing paragraph_revised for %s" % tid)
        if ("## %s（段落 P%d｜%s）" % (tid, t["paragraph_index"], t.get("status"))) not in revised_md:
            P("revised.md missing header for %s" % tid)
        if ("### %s｜段落 P%d｜%s" % (tid, t["paragraph_index"], t.get("status"))) not in report:
            P("report.md missing detail header for %s" % tid)
    table_rows = [ln for ln in report.splitlines() if re.match(r"^\| E\d+ \| P\d+ \|", ln)]
    if len(table_rows) != len(targets):
        P("report.md target table rows %d != targets %d" % (len(table_rows), len(targets)))

    # 10. inputs hashes if --input given
    if args.input:
        for m in scope.get("inputs", []):
            p = os.path.join(args.input, m["name"])
            if not os.path.isfile(p):
                P("scope input missing on disk: %s" % m["name"])
            elif sha_bytes(open(p, "rb").read()) != m["sha256"]:
                P("scope input hash mismatch: %s" % m["name"])

    print("problems: %d" % len(problems))
    for x in problems:
        print(" -", x)
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
