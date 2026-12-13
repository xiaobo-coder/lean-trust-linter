"""Ablation of the configuration-aware contribution, in one counting unit, on the corpus and both seeded sets.

python3 -I eval/ablation.py <data_root> <results_dir>

Variants: grep-basic, grep-ext, grep-ph (raw lines), leantrust --no-config (same lexer and rules, config used only
to find the challenge), leantrust (full), leantrust after the cache-reset allowlist entry, and leantrust
--strict-paths. Unit: a distinct (project, configuration, file, line, rule family) item at flag or review level; for grep,
one item per rule family whose keyword matches the line. Candidates are the items that labels_config.tsv marks
as candidates. Writes ablation.json, ablation_items.tsv (the items of the corpus variants that are not in the
full leantrust output, with their source line, for reading) and ablation_seeded.jsonl. Read-only; no Lean.
"""
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tool"))
sys.path.insert(0, HERE)
from leantrust import lex as L  # noqa: E402
from leantrust import project as P  # noqa: E402
from leantrust import suppress as Sup  # noqa: E402
import corpus_check as CC  # noqa: E402
import run_indep as RI  # noqa: E402
import run_seeded as RS  # noqa: E402

FAMILY = {}
for r in ("sorry_in_def", "sorry_in_type", "sorry_in_proof", "sorry_toplevel", "sorry_ax", "placeholder",
          "unnamed_placeholder", "sorry_in_def_named"):
    FAMILY[r] = "sorry"
for r in ("native_decide", "reduce_bool", "trust_compiler", "implemented_by", "extern", "unsafe"):
    FAMILY[r] = "compiled"
FAMILY.update(axiom_decl="axiom", opaque_decl="opaque", set_option_weakening="option",
              build_option_weakening="option", env_meta_cmd="meta", macro_hides_term="meta",
              set_option_semantic="option_semantic", include_cmd="section_hypothesis")
GREP_BASIC_FAMILY = [("sorry", re.compile(r"\b(sorry|admit)\b")), ("axiom", re.compile(r"\baxiom\b"))]
GREP_FAMILY = [("sorry", re.compile(r"\b(sorry|admit|sorryAx)\b")), ("axiom", re.compile(r"\baxiom\b")),
               ("compiled", re.compile(r"\b(native_decide|implemented_by|extern|unsafe|ofReduceBool|ofReduceNat|"
                                       r"trustCompiler)\b")),
               ("opaque", re.compile(r"\bopaque\b")),
               ("option", re.compile(r"\b(skipKernelTC|debug\.\w+|bootstrap\.\w+)\b"))]
VARIANTS = {"no_config": dict(use_config=False), "full": {}, "strict": dict(strict=True)}
SORRY_ONLY = re.compile(r"^\s*(?:·\s*)?(?:by\s+)?sorry\s*$")


def family(cat):
    return FAMILY.get(cat, cat)  # config rules are their own family


def items(proj, findings):
    return {(proj, f["config"], f["file"], int(f["line"]), family(f["cat"])) for f in findings
            if f["level"] in ("flag", "review") and not f.get("suppressed")}


def grep_items(key0, rel, text, rx, families):
    code = L.strip(text)[0].split("\n")
    out, in_comment = set(), set()
    for i, ln in enumerate(text.split("\n"), 1):
        if not rx.search(ln):
            continue
        for fam, frx in families:
            if frx.search(ln):
                key = key0 + (rel, i, fam)
                out.add(key)
                if not frx.search(code[i - 1] if i - 1 < len(code) else ""):
                    in_comment.add(key)
    return out, in_comment


def corpus(data_root, out):
    labels = [l.rstrip("\n").split("\t") for l in open(os.path.join(out, "labels_config.tsv"), encoding="utf-8")]
    hdr = labels[0]
    labels = [dict(zip(hdr, r)) for r in labels[1:]]
    # labels_config.tsv rows follow the flag/review rows of config_findings.jsonl; take the project from there
    cf = [json.loads(x) for x in open(os.path.join(out, "config_findings.jsonl"), encoding="utf-8")]
    cf = [f for f in cf if f["level"] in ("flag", "review")]
    assert len(cf) == len(labels)
    for f, r in zip(cf, labels):
        assert (f["cat"], f["file"], str(f["line"])) == (r["rule"], r["file"], r["line"])
        r["project"] = f["project"]
    cand = {(r["project"], r["config"], r["file"], int(r["line"])) for r in labels if r["verdict"] == "candidate"}
    verdict = {(r["project"], r["config"], r["file"], int(r["line"]), family(r["rule"])): r["verdict"]
               for r in labels}
    allow = Sup.load_allowlist(os.path.join(HERE, "allowlist-cache-reset.json"))
    greps = (("grep_basic", RS.GREP1, GREP_BASIC_FAMILY), ("grep_ext", RS.GREP2, GREP_FAMILY),
             ("grep_ph", RS.GREP_PH, GREP_FAMILY))
    acc = {v: set() for v in ("grep_basic", "grep_ext", "grep_ph", "no_config", "full", "full_allowlist", "strict")}
    comment = {g[0]: set() for g in greps}
    src = {}
    window_only = []
    cache = {}
    for c in CC.configs(data_root):
        res = {v: P.check_config(c, None, cache, **kw) for v, kw in VARIANTS.items()}
        root = res["full"]["project_root"]
        cfg_rel = res["full"]["config"]
        proj = os.path.relpath(root, data_root)
        for v in VARIANTS:
            acc[v] |= items(proj, res[v]["findings"])
        full = [dict(f) for f in res["full"]["findings"] if f["level"] in ("flag", "review")]
        Sup.apply(full, allow, inline=True)
        acc["full_allowlist"] |= items(proj, full)
        for f in full:
            if f.get("suppressed"):
                own = open(f["path"], encoding="utf-8", errors="replace").read().split("\n")[f["line"] - 1]
                if not any(e["match"] is None or e["match"].search(own) for e in allow):
                    window_only.append((proj, cfg_rel, f["file"], f["line"]))
        for rel in res["full"]["trusted_files"]:
            text = open(os.path.join(root, rel), encoding="utf-8", errors="replace").read()
            lines = text.split("\n")
            for g, rx, fams in greps:
                it, cm = grep_items((proj, cfg_rel), rel, text, rx, fams)
                acc[g] |= it
                comment[g] |= cm
                for key in it:
                    src[key[:4]] = lines[key[3] - 1].strip()[:140]
        for v in ("no_config", "strict"):
            for f in res[v]["findings"]:
                if f.get("path") and f["role"] in ("challenge", "trusted_import"):
                    key = (proj, cfg_rel, f["file"], int(f["line"]))
                    if key not in src:
                        src[key] = open(f["path"], encoding="utf-8", errors="replace").read().split("\n")[
                            int(f["line"]) - 1].strip()[:140]
    summ = {}
    for v, s in acc.items():
        found = {k[:4] for k in s} & cand
        # unique source items: a trusted file shared by several configurations of one project counts once
        d = dict(items=len(s), unique_source_items=len({(k[0],) + k[2:] for k in s}), candidates_found=len(found),
                 candidates=len(cand), by_family=dict(sorted(collections.Counter(k[4] for k in s).items())))
        if v in comment:
            d["comment_or_string_items"] = len(comment[v])
        if v.startswith("full") or v in ("strict", "no_config"):
            d["by_label"] = dict(sorted(collections.Counter(verdict.get(k, "unlabeled") for k in s).items()))
        summ[v] = d
    summ["full_allowlist"]["suppressed_items"] = len(acc["full"] - acc["full_allowlist"])
    summ["full_allowlist"]["suppressed_by_window_only"] = len(window_only)
    summ["full_allowlist"]["suppressed_candidates"] = len({k[:4] for k in acc["full"] - acc["full_allowlist"]} & cand)
    new_strict = acc["strict"] - acc["full"]
    summ["strict"]["new_items"] = len(new_strict)
    summ["strict"]["new_by_family"] = dict(sorted(collections.Counter(k[4] for k in new_strict).items()))
    summ["strict"]["new_unique_source_items"] = len({(k[0],) + k[2:] for k in new_strict})
    summ["no_config"]["extra_items"] = len(acc["no_config"] - acc["full"])
    summ["no_config"]["missing_items"] = len(acc["full"] - acc["no_config"])
    with open(os.path.join(out, "ablation_items.tsv"), "w", encoding="utf-8") as fo:
        fo.write("variant\tproject\tconfig\tfile\tline\tfamily\ttext\n")
        for v in ("strict", "no_config"):
            for k in sorted(acc[v] - acc["full"]):
                fo.write("\t".join([v, k[0], k[1], k[2], str(k[3]), k[4], src.get(k[:4], "").replace("\t", " ")])
                         + "\n")
    return summ


def seeded(data_root, out):
    rows = []
    for name, plan in (("main", RS.plan), ("second", RI.plan)):
        for k, c, cfg, position in plan(data_root):
            r = RS.run_case(k, c, cfg, position, variants=VARIANTS)
            assert r["lt_full"] == r["leantrust"]
            r["set"] = name
            rows.append(r)
    with open(os.path.join(out, "ablation_seeded.jsonl"), "w", encoding="utf-8") as fo:
        for r in rows:
            fo.write(json.dumps({k: r[k] for k in ("set", "k", "cls", "variant", "path", "leantrust", "grep1", "grep2",
                                                   "grep_ph", "lt_no_config", "lt_no_config_rules", "lt_strict",
                                                   "lt_strict_rules", "leantrust_rules", "grep_lines")},
                                ensure_ascii=False) + "\n")

    def partial(r, v):
        """Second-set section-hypothesis cases found only through the inserted placeholder `sorry`."""
        if r["cls"] != "S2":
            return False
        if v.startswith("grep"):
            ls = r["grep_lines"][v]
            return bool(ls) and all(SORRY_ONLY.match(x) for x in ls)
        rules = r["leantrust_rules"] if v == "leantrust" else r["lt_%s_rules" % v]
        return bool(rules) and set(rules) <= {"unnamed_placeholder", "sorry_in_proof"}

    cols = ("grep1", "grep2", "grep_ph", "no_config", "leantrust", "strict")
    summ = {}
    for name in ("main", "second"):
        pos = [r for r in rows if r["set"] == name and r["cls"] != "decoy"]
        dec = [r for r in rows if r["set"] == name and r["cls"] == "decoy"]
        d = dict(n_positive=len(pos), n_decoy=len(dec))
        for v in cols:
            key = v if v in ("grep1", "grep2", "grep_ph", "leantrust") else "lt_" + v
            det = [r for r in pos if r[key]]
            d[v] = dict(detected=len(det), partial=sum(1 for r in det if partial(r, v)),
                        misses=[r["k"] for r in pos if not r[key]], decoy_alarms=sum(1 for r in dec if r[key]),
                        statement_detected=sum(1 for r in det if r["path"] == "statement"),
                        statement_direct=sum(1 for r in det if r["path"] == "statement" and not partial(r, v)))
        d["n_statement"] = sum(1 for r in pos if r["path"] == "statement")
        summ[name] = d
    return summ


def main():
    data_root, out = sys.argv[1], sys.argv[2]
    doc = dict(corpus=corpus(data_root, out), seeded=seeded(data_root, out))
    json.dump(doc, open(os.path.join(out, "ablation.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps(doc, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
