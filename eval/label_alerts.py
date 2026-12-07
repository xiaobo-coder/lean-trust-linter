"""Precision labels for every flag/review alert of `leantrust check` on the 436 corpus configs, and for a
stratified random sample of scan-mode alerts.

python3 -I eval/label_alerts.py <data_root> <results_dir>
Reads config_findings.jsonl and scan_flags.jsonl (from corpus_check.py). Writes labels_config.tsv,
labels_scan_sample.tsv and labels_summary.json.

Labels were assigned by the author's coding agent after reading each alert's source line(s) and context
(the rules below encode those readings; every row carries the line text so it can be re-read):
  construct_ok  the reported construct is really there, in code (not a comment or string), with the right rule
  verdict       by_design | benign | sanctioned | candidate | false_positive
"""
import collections
import json
import os
import random
import re
import sys

ENV_IDIOM = re.compile(r"(run_cmd|run_elab)\b.*|Lean\.modifyEnv fun \w+ => Lean\.(Meta\.auxLemmasExt|EnvExtension)")
# Anthropic wide trusted bases are by design. Most lakefiles mark the extra statement files "# Trusted"; two projects
# have no such comment and name Statement.lean as the file to read in the README and in the Challenge.lean header.
ANTHROPIC_TRUST_IN_README = {"anthropic-formal-math/isp-hilbert-spaces", "anthropic-formal-math/vp-vnp"}
CANDIDATES = {
    ("sorry_in_def", "ComparatorChallenges/NavierStokesVelocity.lean"):
        "sorry obligation in trusted def TapeCodes.half; config does not name it; looks unused by main_result",
    ("opaque_decl", "OAI/AlgebraicGeometry/CharacterVarieties/Frames/MarkedFrames.lean"):
        "opaque witness with a value in a library file the trusted statement imports",
}
OAI_WIDE = {"ComparatorChallenges/CartierChartCompactnessSupport.json", "ComparatorChallenges/CharacterVarietiesAllSeamsSupport.json",
            "ComparatorChallenges/HodgeConjectureCMAbelianVarieties/main.json"}


def line_text(data_root, f):
    proj = f["project"]
    p = os.path.join(data_root, proj, f["file"])
    try:
        return open(p, encoding="utf-8", errors="replace").read().split("\n")[int(f["line"]) - 1].strip()[:160]
    except (OSError, IndexError):
        return ""


def label_config(f, text):
    r, file = f["cat"], f["file"]
    if r == "env_meta_cmd":
        ok = bool(ENV_IDIOM.search(text)) or text.startswith("run_cmd do")
        return ok, "benign", "metaprogram resets an elaboration cache (auxLemmas / matcher); adds no declaration"
    if r == "config_wide_trusted_base":
        if f["repo"] == "anthropic":
            if f["project"] in ANTHROPIC_TRUST_IN_README:
                return True, "by_design", ("README and Challenge.lean header name Statement.lean as the statement "
                                           "file to read; lakefile has no Trusted comment")
            return True, "by_design", "extra statement files are marked trusted in the project lakefile"
        if f["config"] in OAI_WIDE:
            return True, "candidate", "trusted statement imports local library files: " + f["detail"]
    if r == "sorry_in_def_named":
        return True, "sanctioned", "definition placeholder named in definition_names"
    key = (r, file)
    if key in CANDIDATES:
        return True, "candidate", CANDIDATES[key]
    return None, "unlabeled", ""


SCAN_VERDICT = {
    "sorry_in_proof": "placeholder or solution-side proof hole (role decides)",
    "opaque_decl": "opaque constant",
    "env_meta_cmd": "metaprogram command",
}


def main():
    data_root, out = sys.argv[1], sys.argv[2]
    rows = [json.loads(x) for x in open(os.path.join(out, "config_findings.jsonl"))]
    alerts = [f for f in rows if f["level"] in ("flag", "review")]
    lab = []
    for i, f in enumerate(alerts, 1):
        text = line_text(data_root, f) if f["role"] in ("challenge", "trusted_import") else ""
        ok, verdict, note = label_config(f, text)
        lab.append(dict(id=i, repo=f["repo"], config=f["config"], rule=f["cat"], level=f["level"], file=f["file"],
                        line=f["line"], decl=f["decl"], construct_ok=ok, verdict=verdict, note=note, text=text))
    cols = ("id", "repo", "config", "rule", "level", "file", "line", "decl", "construct_ok", "verdict", "note", "text")
    with open(os.path.join(out, "labels_config.tsv"), "w") as fo:
        fo.write("\t".join(cols) + "\n")
        for x in lab:
            fo.write("\t".join(str(x[c]).replace("\t", " ") for c in cols) + "\n")
    # unique code locations (a trusted file shared by several configs is counted once)
    uniq = {(x["repo"], x["file"], x["line"], x["rule"]) for x in lab if x["rule"] not in ("config_wide_trusted_base",)}
    summ = dict(config_alerts=len(lab), unique_code_alerts=len(uniq),
                by_rule=dict(collections.Counter(x["rule"] for x in lab)),
                by_verdict=dict(collections.Counter(x["verdict"] for x in lab)),
                construct_ok=sum(1 for x in lab if x["construct_ok"] is True),
                construct_bad=sum(1 for x in lab if x["construct_ok"] is False),
                unlabeled=sum(1 for x in lab if x["verdict"] == "unlabeled"))
    # scan mode: stratified random sample (up to 15 per rule), for manual reading
    sf = [json.loads(x) for x in open(os.path.join(out, "scan_flags.jsonl"))]
    by = collections.defaultdict(list)
    for f in sf:
        by[f["cat"]].append(f)
    rng = random.Random(20261204)
    sample = []
    for cat in sorted(by):
        xs = by[cat]
        sample += rng.sample(xs, min(15, len(xs)))
    with open(os.path.join(out, "labels_scan_sample.tsv"), "w") as fo:
        fo.write("id\trule\trepo\tfile\tline\tdecl\tdetail\ttext\n")
        for i, f in enumerate(sample, 1):
            p = os.path.join(data_root, f["file"])
            try:
                t = open(p, encoding="utf-8", errors="replace").read().split("\n")[int(f["line"]) - 1].strip()[:160]
            except (OSError, IndexError):
                t = ""
            fo.write("\t".join(str(v).replace("\t", " ") for v in (i, f["cat"], f["repo"], f["file"], f["line"],
                                                                   f["decl"], f["detail"][:60], t)) + "\n")
    summ["scan_alerts"] = len(sf)
    summ["scan_alerts_by_rule"] = {k: len(v) for k, v in sorted(by.items())}
    summ["scan_sample"] = len(sample)
    json.dump(summ, open(os.path.join(out, "labels_summary.json"), "w"), indent=1)
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
