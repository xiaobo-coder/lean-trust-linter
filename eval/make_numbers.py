"""Write paper/numbers.tex (LaTeX macros) and the generated tables paper/tab_seeded.tex, tab_paths.tex and
tab_ablation.tex (with ranking marks) from eval/results/*. Every number in the paper comes from here.

python3 -I eval/make_numbers.py <results_dir> <paper_dir> <tool_dir>
"""
import collections
import glob
import json
import os
import re
import sys

res, paper, tool = sys.argv[1], sys.argv[2], sys.argv[3]
J = lambda n: json.load(open(os.path.join(res, n)))  # noqa: E731
scan, cfgs, seed, hist, noise, lab = (J("scan_summary.json"), J("config_summary.json"), J("seeded_summary.json"),
                                      J("historical.json"), J("noise.json"), J("labels_summary.json"))
sv = [l.rstrip("\n").split("\t") for l in open(os.path.join(res, "labels_scan_sample_verdicts.tsv"))][1:]
M = {}


def num(x, d=0):
    if d == 0:
        return "{:,}".format(int(round(x)))
    return ("{:,.%df}" % d).format(x)


def pct(a, b, d=1):
    return ("%." + str(d) + "f") % (100.0 * a / b)


# Ranking marks for the comparison tables (house rule, stated in each table note): the best value is \best{}
# (bold + underline), the second best \second{} (gray + underline). Only measured detectors or variants are
# ranked, never n and never the comparator scope model. Ties share a mark. When higher is better, a zero count
# (a detector that found nothing) is never marked. Marks change formatting only; every number stays the same.
def rank_marks(vals, higher=True):
    """Return the mark ('best', 'second' or None) for each value in vals."""
    order = sorted(set(vals), reverse=higher)
    best = order[0]
    second = order[1] if len(order) > 1 else None
    out = []
    for v in vals:
        m = "best" if v == best else ("second" if v == second else None)
        if higher and v == 0:
            m = None
        out.append(m)
    return out


def marked(vals, higher=True, shown=None):
    """Format vals (or the strings in shown) with their ranking marks."""
    shown = shown or ["%d" % v for v in vals]
    return [("\\%s{%s}" % (m, s)) if m else s for m, s in zip(rank_marks(vals, higher), shown)]


# corpus
fb, bb = scan["files_by_repo"], scan["bytes_by_repo"]
M["NFiles"] = num(scan["n_files"])
M["NFilesOAI"] = num(fb["openai"])
M["NFilesAnt"] = num(fb["anthropic"])
M["CorpusGB"] = num((bb["openai"] + bb["anthropic"]) / 1e9, 2)
M["ScanErrors"] = num(len(scan["errors"]))
M["ScanWorkers"] = num(scan["workers"])
M["ScanSec"] = num(scan["seconds"])
M["ScanMin"] = num(scan["seconds"] / 60, 1)
M["ScanFilesPerSec"] = num(scan["n_files"] / scan["seconds"])
M["ScanMBps"] = num((bb["openai"] + bb["anthropic"]) / 1e6 / scan["seconds"], 1)
M["LoadBefore"] = num(scan["loadavg_before"][0])
M["LoadAfter"] = num(scan["loadavg_after"][0])
M["CPUs"] = num(scan["cpu_count"])
s1 = scan["single"]
M["SingleN"] = num(s1["n"])
M["SingleMedianMs"] = num(s1["median_ms"], 1)
M["SinglePctlMs"] = num(s1["p99_ms"])
M["SingleMaxMs"] = num(s1["max_ms"] / 1000, 1)
M["SingleMBps"] = num(s1["bytes"] / 1e6 / s1["seconds"], 1)
M["SingleFilesPerSec"] = num(s1["n"] / s1["seconds"])
M["CheckSec"] = num(cfgs["seconds"], 1)
M["CheckMsPerCfg"] = num(1000 * cfgs["seconds"] / len(cfgs["configs"]))
M["CheckTrustedFiles"] = num(cfgs["n_trusted_files_cached"])
# configs
cc = cfgs["configs"]
M["NConfigs"] = num(len(cc))
M["NConfigsOAI"] = num(sum(1 for c in cc if c["repo"] == "openai"))
M["NConfigsAnt"] = num(sum(1 for c in cc if c["repo"] == "anthropic"))
nan = collections.Counter((c["repo"], json.dumps(c["settings"]["enable_nanoda"])) for c in cc)
M["NanodaOnOAI"] = num(nan[("openai", "true")])
M["NanodaOffOAI"] = num(nan[("openai", "false")])
M["NanodaMissingOAI"] = num(nan[("openai", "null")])
M["NanodaOnAnt"] = num(nan[("anthropic", "true")])
M["NanodaNotOnOAI"] = num(nan[("openai", "false")] + nan[("openai", "null")])
std = sorted(["propext", "Quot.sound", "Classical.choice"])
M["ConfigsStdAxiomsOnly"] = num(sum(1 for c in cc if sorted(c["settings"]["permitted_axioms"]) == std))
# alerts on the clean corpus
t = noise["total"]
M["Placeholders"] = num(t["lt_placeholders"])
M["GrepOneLines"] = num(t["grep1_lines"])
M["GrepTwoLines"] = num(t["grep2_lines"])
M["LTFlag"] = num(t["lt_flag"])
M["LTReview"] = num(t["lt_review"])
M["LTAlerts"] = num(t["lt_flag"] + t["lt_review"])
M["ConfigsWithLTCode"] = num(t["configs_with_lt_code_alerts"])
M["AlertReduction"] = num(t["grep2_lines"] / max(1, t["lt_flag"] + t["lt_review"]), 1)
br, bv = lab["by_rule"], lab["by_verdict"]
M["LabAlerts"] = num(lab["config_alerts"])
M["LabUniqueCode"] = num(lab["unique_code_alerts"])
M["LabConstructOK"] = num(lab["construct_ok"])
M["LabConstructBad"] = num(lab["construct_bad"])
M["LabUnlabeled"] = num(lab["unlabeled"])
M["LabBenign"] = num(bv.get("benign", 0))
M["LabByDesign"] = num(bv.get("by_design", 0))
M["LabSanctioned"] = num(bv.get("sanctioned", 0))
M["LabCandidate"] = num(bv.get("candidate", 0))
M["LabFalsePos"] = num(bv.get("false_positive", 0))
M["LabEnvMeta"] = num(br.get("env_meta_cmd", 0))
M["LabWide"] = num(br.get("config_wide_trusted_base", 0))
M["ScanAlerts"] = num(lab["scan_alerts"])
M["ScanSample"] = num(len(sv))
M["ScanSampleRules"] = num(len({r[1] for r in sv}))
M["ScanSampleOK"] = num(sum(1 for r in sv if r[2] == "yes"))
M["ScanSampleBad"] = num(sum(1 for r in sv if r[2] == "no"))
M["ScanSamplePrec"] = pct(sum(1 for r in sv if r[2] == "yes"), len(sv))
# wide trusted bases (OpenAI)
wide = {c["config"]: c["n_trusted"] for c in cc if c["n_trusted"] > 1}
M["WideCartier"] = num(wide["ComparatorChallenges/CartierChartCompactnessSupport.json"])
M["WideCharVar"] = num(wide["ComparatorChallenges/CharacterVarietiesAllSeamsSupport.json"])
M["WideHodge"] = num(wide["ComparatorChallenges/HodgeConjectureCMAbelianVarieties/main.json"])
M["WideOAI"] = num(sum(1 for c in cc if c["n_trusted"] > 1 and c["repo"] == "openai"))
M["WideAnt"] = num(sum(1 for c in cc if c["n_trusted"] > 1 and c["repo"] == "anthropic"))
# seeded
n, d = seed["n_positive"], seed["n_decoy"]
M["NPos"], M["NDecoy"] = num(n), num(d)
M["NSeedClasses"] = num(len(seed["by_class"]))
for key, tag in (("leantrust", "LT"), ("grep1", "GOne"), ("grep2", "GTwo"), ("comparator_model", "Cmp")):
    M["Rec" + tag] = num(seed["recall"][key])
    M["Rec" + tag + "Pct"] = pct(seed["recall"][key], n)
    M["FA" + tag] = num(seed["decoy_false_alarms"][key])
M["RecUnion"] = num(seed["union"])
M["OnlyLT"] = num(seed["only_leantrust"])
M["OnlyCmp"] = num(seed["only_comparator"])
M["ExpectedMisses"] = num(seed["expected_misses"])
bp = seed["by_path"]
M["NPathStmt"], M["NPathProof"], M["NPathNone"] = (num(bp[p]["n"]) for p in ("statement", "proof", "none"))
M["CmpPathStmt"] = num(bp["statement"]["comparator_model"])
M["LTPathStmt"] = num(bp["statement"]["leantrust"])
M["SeedConfigsAnt"] = num(seed["configs_used"].get("anthropic", 0))
M["SeedConfigsOAI"] = num(seed["configs_used"].get("openai", 0))
for cls, b in seed["by_class"].items():
    key = cls.replace("_", "")
    for t, tag in (("leantrust", "LT"), ("grep1", "GOne"), ("grep2", "GTwo"), ("comparator_model", "Cmp")):
        M["Seed%s%s" % (tag, key)] = num(b[t])
# pre-release precision sample (found a false-positive class; fixed before release)
pv = [l.rstrip("\n").split("\t") for l in open(os.path.join(res, "labels_scan_sample_prerelease_verdicts.tsv"))][1:]
M["PreSample"] = num(len(pv))
M["PreSampleBad"] = num(sum(1 for r in pv if r[2] == "no"))
M["PreSampleEnvBad"] = num(sum(1 for r in pv if r[2] == "no" and r[1] == "env_meta_cmd"))
M["PreSampleEnv"] = num(sum(1 for r in pv if r[1] == "env_meta_cmd"))
# config-mode alert details
cf = [json.loads(l) for l in open(os.path.join(res, "config_findings.jsonl"))]
assert not [f for f in cf if f["cat"] == "axiom_decl"], "trusted axiom found"
lc = [l.rstrip("\n").split("\t") for l in open(os.path.join(res, "labels_config.tsv"))]
hdr = lc[0]
lc = [dict(zip(hdr, r)) for r in lc[1:]]
M["EnvMetaTexts"] = num(len({r["text"] for r in lc if r["rule"] == "env_meta_cmd"}))
M["EnvMetaFiles"] = num(len({r["file"] for r in lc if r["rule"] == "env_meta_cmd"}))
M["EnvMetaFilesOAI"] = num(len({r["file"] for r in lc if r["rule"] == "env_meta_cmd" and r["repo"] == "openai"}))
M["EnvMetaFilesAnt"] = num(len({r["file"] for r in lc if r["rule"] == "env_meta_cmd" and r["repo"] == "anthropic"}))
sc = scan["counts"]
M["ScanEnvMeta"] = num(sum(v for k, v in sc.items() if "|env_meta_cmd|" in k))
M["ScanOpaque"] = num(sum(v for k, v in sc.items() if "|opaque_decl|" in k))
M["ScanSorryProof"] = num(sum(v for k, v in sc.items() if "|sorry_in_proof|" in k))
M["ScanSorryDef"] = num(sum(v for k, v in sc.items() if "|sorry_in_def|" in k))
M["ScanAxiom"] = num(sum(v for k, v in sc.items() if "|axiom_decl|" in k))
# placeholder-aware grep on the real corpus, actionable rates, suppression
gl = [l.rstrip("\n").split("\t") for l in open(os.path.join(res, "grep_ph_labels.tsv"))][1:]
M["GrepPhLines"] = num(noise["total"]["grep_ph_lines"])
M["GrepPhReal"] = num(sum(1 for r in gl if r[3] == "construct"))
M["GrepPhComment"] = num(sum(1 for r in gl if r[3] == "comment"))
assert len(gl) == noise["total"]["grep_ph_lines"]
ncand = bv.get("candidate", 0)
nal = lab["config_alerts"]
sup = J("suppression.json")
M["SupBefore"], M["SupSuppressed"], M["SupAfter"] = num(sup["alerts_before"]), num(sup["suppressed"]), num(sup["alerts_after"])
M["SupEnvLeft"] = num(sup["env_meta_left"])
M["LTActionablePct"] = pct(ncand, nal)
M["LTActionableAfterPct"] = pct(ncand, sup["alerts_after"])
M["GrepPhActionablePct"] = pct(sum(1 for r in gl if r[3] == "construct"), len(gl))
M["GrepTwoActionablePct"] = pct(sum(1 for r in gl if r[3] == "construct"), noise["total"]["grep2_lines"], 2)
M["GrepPhCandidates"] = num(sum(1 for r in gl if r[3] == "construct"))
M["PreSampleOK"] = num(sum(1 for r in pv if r[2] == "yes"))
# earlier pilot LLM fidelity screen (separate study; summary metrics only, copied into results/)
pa = J("pilot_llm_screen_summary.json")
ms = pa["mean_sd"]
M["PilotRecall"] = pct(ms["all.recall_verdict"]["mean"], 1)
M["PilotFalseFlag"] = pct(ms["all.falseflag_verdict"]["mean"], 1)
M["PilotN"] = num(pa["static_only"]["n_pos"])
M["PilotHistRecall"] = pct(ms["oai_history.recall_verdict"]["mean"], 1, 0)
# independent seeded set
ind = J("indep_summary.json")
M["IndNPos"], M["IndNDecoy"] = num(ind["n_positive"]), num(ind["n_decoy"])
M["IndNSpec"] = num(len([c for c in ind["by_class"]]))
for key, tag in (("leantrust", "LT"), ("grep1", "GOne"), ("grep2", "GTwo"), ("grep_ph", "GPh"),
                 ("comparator_model", "Cmp")):
    M["IndRec" + tag] = num(ind["recall"][key])
    M["IndRec" + tag + "Pct"] = pct(ind["recall"][key], ind["n_positive"])
    M["IndFA" + tag] = num(ind["decoy_false_alarms"][key])
for key, tag in (("grep_ph", "GPh"),):
    M["Rec" + tag] = num(seed["recall"][key])
    M["Rec" + tag + "Pct"] = pct(seed["recall"][key], n)
    M["FA" + tag] = num(seed["decoy_false_alarms"][key])
ic = [json.loads(l) for l in open(os.path.join(res, "indep_cases.jsonl"))]
M["IndViaUnnamed"] = num(sum(1 for r in ic if r["cls"] == "S2" and r["leantrust_rules"] == ["unnamed_placeholder"]))
M["IndRecLTStrict"] = num(ind["recall"]["leantrust"] - sum(1 for r in ic if r["cls"] == "S2" and r["leantrust_rules"] == ["unnamed_placeholder"]))
M["IndMisses"] = num(len(ind["leantrust_misses"]))
for p_ in ("statement", "proof", "none"):
    b = ind["by_path"][p_]
    M["IndN" + p_.capitalize()] = num(b["n"])
    M["IndLT" + p_.capitalize()] = num(b["leantrust"])
    M["IndCmp" + p_.capitalize()] = num(b["comparator_model"])
    M["IndGTwo" + p_.capitalize()] = num(b["grep2"])
M["LTPathOther"] = num(bp["proof"]["leantrust"] + bp["none"]["leantrust"])
M["NPathOther"] = num(bp["proof"]["n"] + bp["none"]["n"])
# path table (both sets)
pnames = (("statement", "Statement path"), ("proof", "Challenge proof only"), ("none", "Unused / config / build"))
tl = ("leantrust", "grep1", "grep2", "grep_ph", "comparator_model")
with open(os.path.join(paper, "tab_paths.tex"), "w") as fo:
    fo.write("% generated by eval/make_numbers.py; do not edit\n\\begin{tabular}{@{}l r r r r r r@{}}\n\\toprule\n"
             "Where the defect sits & $n$ & \\tool{} & grep-basic & grep-ext & grep-ph & comp.\\ model \\\\\n")
    for title, S_ in (("\\emph{Main set (Table~\\ref{tab:seeded})}", seed), ("\\emph{Spec-based second set}", ind)):
        fo.write("\\midrule\n%s & & & & & & \\\\\n" % title)
        for p_, lab_ in pnames:
            b = S_["by_path"][p_]
            vals = [b[x] for x in tl]
            # rank the four measured detectors; the comparator column is modeled scope and stays unranked
            cells = marked(vals[:4]) + ["%d" % v for v in vals[4:]]
            fo.write("\\quad %s & %d & %s \\\\\n" % (lab_, b["n"], " & ".join(cells)))
        fa_ = [S_["decoy_false_alarms"][x] for x in tl[:4]]
        fo.write("\\quad Decoys flagged & %d & %s & n/a \\\\\n" % (S_["n_decoy"], " & ".join(
            marked(fa_, higher=False))))
    fo.write("\\bottomrule\n\\end{tabular}\n")
# historical
hb = {(h["challenge"], h["version"]): h for h in hist}
M["HistCaught"] = num(sum(1 for c in ("HarmonicGrowth", "DefocusingNLS")
                          if any(f["rule"] in ("axiom_decl", "sorry_in_def") for f in hb[(c, "before")]["flags"])))
M["HistAfterFlags"] = num(sum(1 for c in ("HarmonicGrowth", "DefocusingNLS")
                              for f in hb[(c, "after")]["flags"] if f["rule"] in ("axiom_decl", "sorry_in_def")))
hg = [f for f in hb[("HarmonicGrowth", "before")]["flags"] if f["rule"] == "axiom_decl"][0]
dn = [f for f in hb[("DefocusingNLS", "before")]["flags"] if f["rule"] == "sorry_in_def"][0]
M["HistHGLine"], M["HistDNLine"] = num(hg["line"]), num(dn["line"])
# tool size and tests
loc = 0
for p in glob.glob(os.path.join(tool, "leantrust", "*.py")):
    loc += sum(1 for l in open(p) if l.strip() and not l.strip().startswith("#"))
M["ToolLOC"] = num(loc)
tl = open(os.path.join(res, "tests.log")).read()
M["NTests"] = num(int(re.search(r"Ran (\d+) tests", tl).group(1)))
sys.path.insert(0, tool)
from leantrust import rules as R  # noqa: E402
M["NRules"] = num(len(R.RULES))
M["NRulesFlag"] = num(sum(1 for v in R.RULES.values() if v[0] == "flag"))

# ablation (eval/ablation.py), candidate trace (eval/candidate_trace.py), CI demo (eval/ci_demo.py)
ab = J("ablation.json")
ac, asd = ab["corpus"], ab["seeded"]
VAR = (("grep_basic", "grep1", "GOne"), ("grep_ext", "grep2", "GTwo"), ("grep_ph", "grep_ph", "GPh"),
       ("no_config", "no_config", "NoCfg"), ("full", "leantrust", "Full"), ("strict", "strict", "Strict"))
for cv, sv_, tag in VAR:
    M["Abl%sItems" % tag] = num(ac[cv]["items"])
    M["Abl%sCand" % tag] = num(ac[cv]["candidates_found"])
    for st, stag in (("main", "Main"), ("second", "Sec")):
        x = asd[st][sv_]
        M["Abl%s%sMiss" % (tag, stag)] = num(asd[st]["n_positive"] - x["detected"] + x["partial"])
        M["Abl%s%sDec" % (tag, stag)] = num(x["decoy_alarms"])
        M["Abl%s%sStmtDirect" % (tag, stag)] = num(x["statement_direct"])
        M["Abl%s%sPartial" % (tag, stag)] = num(x["partial"])
M["AblFullAllowItems"] = num(ac["full_allowlist"]["items"])
M["AblNoCfgExtra"] = num(ac["no_config"]["extra_items"])
M["AblNoCfgMissing"] = num(ac["no_config"]["missing_items"])
M["AblNoCfgFactor"] = num(ac["no_config"]["items"] / ac["full"]["items"], 1)
M["AblStrictNew"] = num(ac["strict"]["new_items"])
M["AblStrictNewFamilies"] = num(len(ac["strict"]["new_by_family"]))
M["AblStrictNewInclude"] = num(ac["strict"]["new_by_family"].get("section_hypothesis", 0))
ai = [l.rstrip("\n").split("\t") for l in open(os.path.join(res, "ablation_items.tsv"), encoding="utf-8")][1:]
M["AblStrictNewFiles"] = num(len({(r[1], r[3]) for r in ai if r[0] == "strict"}))
M["SupWindowOnly"] = num(ac["full_allowlist"]["suppressed_by_window_only"])
M["SupCandidates"] = num(ac["full_allowlist"]["suppressed_candidates"])
M["AblSecNStmt"] = num(asd["second"]["n_statement"])
M["AblMainNStmt"] = num(asd["main"]["n_statement"])
ct = {r["id"]: r for r in J("candidate_trace.json")}
for i, tag in ((3, "CharVar"), (4, "Cartier"), (5, "Hodge")):
    M["Trace%sFiles" % tag] = num(ct[i]["n_trusted_files"])
    M["Trace%sReach" % tag] = num(ct[i]["n_files_with_reachable_decls"])
    M["Trace%sDecls" % tag] = num(ct[i]["n_decls"])
    M["Trace%sReachDecls" % tag] = num(ct[i]["n_reachable_decls"])
cd = {r["step"][0]: r for r in json.load(open(os.path.join(res, "ci_demo", "steps.json")))}
for k, tag in (("1", "One"), ("2", "Two"), ("3", "Three")):
    M["CIStep%sFindings" % tag] = num(cd[k]["findings"])
    M["CIStep%sSuppressed" % tag] = num(cd[k]["suppressed"])
    M["CIStep%sExit" % tag] = num(cd[k]["exit_status"])
# ablation table: one counting unit for every variant
rows_ab = [("grep-basic", "grep_basic", "grep1", "GOne"), ("grep-ext", "grep_ext", "grep2", "GTwo"),
           ("grep-ph", "grep_ph", "grep_ph", "GPh"),
           ("\\tool{} \\lt{-{}-no-config}", "no_config", "no_config", "NoCfg"),
           ("\\tool{} (default)", "full", "leantrust", "Full"),
           ("\\quad after the allowlist entry", "full_allowlist", None, None),
           ("\\tool{} \\lt{-{}-strict-paths}", "strict", "strict", "Strict")]
with open(os.path.join(paper, "tab_ablation.tex"), "w") as fo:
    fo.write("%% generated by eval/make_numbers.py; do not edit\n\\begin{tabular}{@{}l r r r r r r@{}}\n\\toprule\n"
             "& \\multicolumn{3}{c}{Corpus (%s configurations)} & \\multicolumn{3}{c}{Seeded sets} \\\\\n"
             "\\cmidrule(lr){2-4}\\cmidrule(l){5-7}\n"
             "Variant & Items & Cand. & Comm. & Miss (%d) & Miss (%d) & Decoys (%d) \\\\\n\\midrule\n"
             % (M["NConfigs"], asd["main"]["n_positive"], asd["second"]["n_positive"],
                asd["main"]["n_decoy"] + asd["second"]["n_decoy"]))
    # one row of values per variant: (value, shown text) per column; the allowlist row is fitted to the corpus,
    # was not run on the seeded sets, and is not ranked
    ab_rows = []
    for label, cv, sv_, tag in rows_ab:
        x = ac[cv]
        vals = [(x["items"], num(x["items"])),
                (x["candidates_found"], "%d/%d" % (x["candidates_found"], x["candidates"])),
                (x.get("comment_or_string_items", 0), num(x.get("comment_or_string_items", 0)))]
        if sv_ is None:
            vals += [(None, "--")] * 3
        else:
            m_, s_ = asd["main"][sv_], asd["second"][sv_]
            mm = asd["main"]["n_positive"] - m_["detected"] + m_["partial"]
            ms_ = asd["second"]["n_positive"] - s_["detected"] + s_["partial"]
            dd = m_["decoy_alarms"] + s_["decoy_alarms"]
            vals += [(mm, num(mm)), (ms_, num(ms_)), (dd, num(dd))]
        ab_rows.append((label, sv_ is not None, vals))
    # per column: fewer items, comment matches, misses and decoys are better; more candidates found is better
    ab_higher = (False, True, False, False, False, False)
    ranked = [i for i, r in enumerate(ab_rows) if r[1]]
    ab_cells = [[v[1] for v in r[2]] for r in ab_rows]
    for c, hi in enumerate(ab_higher):
        col = [ab_rows[i][2][c][0] for i in ranked]
        for i, m in zip(ranked, rank_marks(col, hi)):
            if m:
                ab_cells[i][c] = "\\%s{%s}" % (m, ab_cells[i][c])
    for (label, _, _), cells in zip(ab_rows, ab_cells):
        fo.write("%s & %s \\\\\n" % (label, " & ".join(cells)))
    fo.write("\\bottomrule\n\\end{tabular}\n")

with open(os.path.join(paper, "numbers.tex"), "w") as fo:
    fo.write("% generated by eval/make_numbers.py; do not edit\n")
    for k, v in sorted(M.items()):
        fo.write("\\newcommand{\\%s}{%s}\n" % (k, v))

# seeded table
names = collections.OrderedDict([("axiom", "Axiom declaration"), ("sorry_in_def", "\\texttt{sorry} in a definition"),
                                 ("native_decide", "\\texttt{native\\_decide} / \\texttt{ofReduceBool}"),
                                 ("implemented_by", "\\texttt{implemented\\_by} / \\texttt{extern}"),
                                 ("set_option", "Checking-weakening option"),
                                 ("unlisted_axiom", "Axiom the config does not list"),
                                 ("macro", "Macro or elaborator hiding a term")])
tools = ("leantrust", "grep1", "grep2", "grep_ph", "comparator_model")


def mark(vals):
    """Rank the four measured detectors; the comparator column is modeled scope and stays unranked."""
    return marked(vals[:4]) + ["%d" % v for v in vals[4:]]


rows = []
for cls, label in names.items():
    b = seed["by_class"][cls]
    vals = [b[t] for t in tools]
    rows.append("%s & %d & %s \\\\" % (label, b["n"], " & ".join(mark(vals))))
tot = [seed["recall"][t] for t in tools]
fa = [seed["decoy_false_alarms"][t] for t in tools]
with open(os.path.join(paper, "tab_seeded.tex"), "w") as fo:
    fo.write("% Counts from eval/make_numbers.py. The comparator column reports modeled scope.\n")
    fo.write("\\setlength{\\tabcolsep}{4pt}\\begin{tabular}{@{}l r r r r r r@{}}\n\\toprule\n"
             "Defect class & $n$ & \\tool{} & grep-basic & grep-ext & grep-ph & comp.\\ model \\\\\n\\midrule\n")
    fo.write("\n".join(rows) + "\n\\midrule\n")
    fo.write("All seeded defects & %d & %s \\\\\n" % (n, " & ".join(mark(tot))))
    fo.write("\\quad Share of cases (\\%%) & & %s \\\\\n" % " & ".join(
        marked(tot[:4], shown=[pct(v, n) for v in tot[:4]]) + [pct(v, n) for v in tot[4:]]))
    fo.write("\\midrule\nDecoys flagged (false alarms) & %d & %s & n/a \\\\\n" % (d, " & ".join(
        marked(fa[:4], higher=False))))
    fo.write("\\bottomrule\n\\end{tabular}\n")
print(len(M), "macros")
