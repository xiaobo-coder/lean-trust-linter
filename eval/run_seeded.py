"""Recall on seeded defects and false alarms on decoys: leantrust vs two grep baselines vs the comparator model.

python3 -I eval/run_seeded.py <data_root> <results_dir>
Each case gets its own temp copy of one real challenge file and its local trusted imports (never the originals).
Copies are deleted at the end; only the manifest and per-case outcomes are kept (seeded_cases.jsonl,
seeded_summary.json). Nothing is built or run; Lean is never invoked.
"""
import collections
import difflib
import json
import os
import random
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tool"))
sys.path.insert(0, HERE)
from leantrust import project as P  # noqa: E402
import corpus_check as CC  # noqa: E402
import seeded as S  # noqa: E402

SEED = 20261204
GREP1 = re.compile(r"\b(sorry|admit|axiom)\b")
GREP2 = re.compile(r"\b(sorry|admit|axiom|native_decide|implemented_by|extern|unsafe|opaque|skipKernelTC|"
                   r"debug\.\w+|bootstrap\.\w+|ofReduceBool|ofReduceNat|trustCompiler|sorryAx)\b")
# placeholder-aware grep: grep-ext, minus lines that look like a challenge placeholder proof
PH_LINE = re.compile(r"^\s*(?:·\s*)?(?:by\s+)?sorry\s*$|:=\s*by\s+sorry\s*$")


class _PH:
    """grep-ext hit that is not a placeholder-looking line."""
    @staticmethod
    def search(ln):
        return GREP2.search(ln) and not PH_LINE.search(ln)


GREP_PH = _PH()
CONFIG_RULES = {"config_extra_axiom", "build_option_weakening", "config_nanoda_off", "config_missing_name"}
TOP_LINE = re.compile(r"^(?:theorem|lemma|def|noncomputable|namespace|section|end|open|instance|structure|abbrev)\b")
IMPORT_LINE = re.compile(r"^\s*(?:public\s+|meta\s+|private\s+)*import\s", re.M)


def sub(text, k):
    return text.replace("@K@", str(k))


def copy_trusted(cfg_path, tmp):
    """Copy the challenge and its local import closure to tmp, keeping module paths. Returns challenge copy path."""
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    root = P.find_project_root(cfg_path)
    roots = sorted(P.source_roots(root), key=len, reverse=True)
    ch = P.resolve(cfg["challenge_module"], roots)
    files = P.closure(ch, roots, {})
    for f in files:
        r = next(r for r in roots if f.startswith(r + os.sep))
        dst = os.path.join(tmp, os.path.relpath(f, r))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(f, dst)
    return cfg, os.path.join(tmp, cfg["challenge_module"].replace(".", os.sep) + ".lean"), len(files)


def insert(path, text, position):
    lines = open(path, encoding="utf-8").read().split("\n")
    if isinstance(position, tuple):  # ("random", seed): before a random column-0 command line
        cands = [i for i, ln in enumerate(lines) if TOP_LINE.match(ln)]
        at = random.Random(position[1]).choice(cands) if cands else len(lines)
    elif isinstance(position, int):
        at = min(position, len(lines))
    elif position == "after_imports":
        idx = 0
        for i, ln in enumerate(lines):
            if IMPORT_LINE.match(ln):
                idx = i + 1
        at = idx
    else:
        at = len(lines)
    new = text.rstrip("\n").split("\n")
    out = lines[:at] + [""] + new + [""] + lines[at:]
    open(path, "w", encoding="utf-8").write("\n".join(out))
    return at + 2, at + 1 + len(new)  # 1-based inclusive range of the inserted block


def grep_hits(tmp, rx):
    hits = set()
    for dp, _, fns in os.walk(tmp):
        for f in fns:
            if f.endswith((".lean", ".toml", ".json")):
                p = os.path.join(dp, f)
                for i, ln in enumerate(open(p, encoding="utf-8").read().split("\n"), 1):
                    if rx.search(ln):
                        hits.add((os.path.relpath(p, tmp), i, ln))
    return hits


def run_case(k, c, cfg_path, position, variants=None):
    """Score one case. `variants` (name -> check_config keyword arguments, e.g. {"no_config": {"use_config": False}})
    adds outcomes lt_<name> and lt_<name>_rules, and the matching grep lines, for the ablation (eval/ablation.py);
    without it the result has the same keys and values as before the ablation was added."""
    variants = variants or {}
    tmp = tempfile.mkdtemp(prefix="leantrust-seed-")
    try:
        cfg, ch, n_trusted = copy_trusted(cfg_path, tmp)
        ch_rel = os.path.relpath(ch, tmp)
        cfg_copy = {kk: v for kk, v in cfg.items() if kk != "solution_module"}
        lake = os.path.join(tmp, "lakefile.toml")
        open(lake, "w").write('name = "seedcopy"\n')
        cpath = os.path.join(tmp, "seed_config.json")
        json.dump(cfg_copy, open(cpath, "w"), indent=2)
        clean_lt = P.check_config(cpath, tmp)["findings"]
        clean_v = {n: P.check_config(cpath, tmp, **kw)["findings"] for n, kw in variants.items()}
        GREPS = (("grep1", GREP1), ("grep2", GREP2), ("grep_ph", GREP_PH))
        clean_g = {n: grep_hits(tmp, rx) for n, rx in GREPS}
        ranges = {}  # file -> (a, b) inclusive
        block = sub(c["block"], k)
        use = sub(c["use"], k)
        if c["where"] == "import":
            mod = "SeedImport%d" % k
            ip = os.path.join(tmp, mod + ".lean")
            body = "namespace %s\n\n%s\nend %s\n" % (mod, block, mod)
            open(ip, "w").write(body)
            ranges[mod + ".lean"] = (1, body.count("\n") + 1)
            a, b = insert(ch, "import %s" % mod, "after_imports")
            ranges[ch_rel] = (a, b)
            if use:
                insert(ch, use, "end")
        elif c["where"] == "lakefile":
            old = open(lake).read()
            open(lake, "w").write(old + c["lakefile"])
            ranges["lakefile.toml"] = (old.count("\n") + 1, old.count("\n") + c["lakefile"].count("\n"))
        else:
            ranges[ch_rel] = insert(ch, block, position)
            if use:  # the named theorem that uses the defect sits outside the scored range
                insert(ch, use, "end")
        if c.get("cfg_edit"):
            for kk, v in c["cfg_edit"].items():
                cfg_copy[kk] = cfg["challenge_module"] if v == "@CH@" else v
            json.dump(cfg_copy, open(cpath, "w"), indent=2)
        if use or c["permit"]:
            m = re.match(r"theorem (\S+)", use) if use else None
            if m:
                cfg_copy["theorem_names"] = list(cfg_copy.get("theorem_names", [])) + [m.group(1)]
            cfg_copy["permitted_axioms"] = list(cfg_copy.get("permitted_axioms", [])) + [sub(p, k) for p in c["permit"]]
            json.dump(cfg_copy, open(cpath, "w"), indent=2)
        seeded_lt = P.check_config(cpath, tmp)["findings"]

        def in_range(f):
            r = ranges.get(f.get("file", ""))
            return r is not None and r[0] <= int(f["line"]) <= r[1]
        def hits(seeded, clean):
            clean_cfg = {(f["cat"], f["detail"]) for f in clean if f["cat"] in CONFIG_RULES}
            return [f for f in seeded if f["level"] in ("flag", "review") and
                    (in_range(f) or (f["cat"] in CONFIG_RULES and (f["cat"], f["detail"]) not in clean_cfg))]
        lt_hits = hits(seeded_lt, clean_lt)
        res = dict(k=k, cls=c["cls"], variant=c["variant"], path=c["path"], adds=c["adds"], where=c["where"],
                   expect_miss=c["expect_miss"], config=os.path.relpath(cfg_path, CC_DATA[0]), position=position,
                   n_trusted_copied=n_trusted, ranges=ranges, block=block, use=use,
                   permit=[sub(p, k) for p in c["permit"]],
                   leantrust=bool(lt_hits), leantrust_rules=sorted({f["cat"] for f in lt_hits}),
                   comparator_model=S.comparator_catches(dict(c, permit=[sub(p, k) for p in c["permit"]])))
        for n, kw in variants.items():
            h = hits(P.check_config(cpath, tmp, **kw)["findings"], clean_v[n])
            res["lt_" + n] = bool(h)
            res["lt_" + n + "_rules"] = sorted({f["cat"] for f in h})
        if variants:
            res["grep_lines"] = {}
        for n, rx in GREPS:
            new = grep_hits(tmp, rx)
            added = [h for h in new - clean_g[n]]
            res[n] = any(h[0] in ranges and ranges[h[0]][0] <= h[1] <= ranges[h[0]][1] for h in added) or \
                any(h[0] == "seed_config.json" for h in added)
            if variants:
                res["grep_lines"][n] = sorted(h[2].strip() for h in added if (h[0] in ranges and ranges[h[0]][0] <= h[1]
                                                                              <= ranges[h[0]][1]) or h[0] == "seed_config.json")
        return res
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


CC_DATA = [""]


def plan(data_root):
    """(k, case, config path, insertion position) of every main-set case; also used by eval/ablation.py."""
    CC_DATA[0] = data_root
    cfgs = CC.configs(data_root)
    ant = [c for c in cfgs if "/anthropic-formal-math/" in c]
    oai = [c for c in cfgs if "/openai-math/" in c]
    rng = random.Random(SEED)
    cases = [dict(c) for c in S.CASES + S.DECOYS]
    n_oai = len(cases) - len(ant)
    chosen = ant + rng.sample(oai, n_oai)
    rng.shuffle(chosen)
    return [(k, c, cfg_path, "end" if k % 2 == 0 else "after_imports")
            for k, (c, cfg_path) in enumerate(zip(cases, chosen), 1)]


def main():
    data_root, out = sys.argv[1], sys.argv[2]
    results = []
    for k, c, cfg_path, position in plan(data_root):
        results.append(run_case(k, c, cfg_path, position))
        r = results[-1]
        print(k, r["cls"], r["leantrust"], r["grep1"], r["grep2"], r["comparator_model"], r["leantrust_rules"],
              flush=True)
    with open(os.path.join(out, "seeded_cases.jsonl"), "w") as fo:
        for r in results:
            fo.write(json.dumps(r, ensure_ascii=False) + "\n")
    tools = ("leantrust", "grep1", "grep2", "grep_ph", "comparator_model")
    pos = [r for r in results if r["cls"] != "decoy"]
    dec = [r for r in results if r["cls"] == "decoy"]
    by = collections.OrderedDict()
    for cls in [c["cls"] for c in S.CASES]:
        by.setdefault(cls, None)
    summ = dict(seed=SEED, n_positive=len(pos), n_decoy=len(dec),
                recall={t: sum(r[t] for r in pos) for t in tools},
                decoy_false_alarms={t: sum(r[t] for r in dec) for t in tools},
                by_class={cls: dict(n=sum(1 for r in pos if r["cls"] == cls),
                                    **{t: sum(r[t] for r in pos if r["cls"] == cls) for t in tools}) for cls in by},
                by_path={p: dict(n=sum(1 for r in pos if r["path"] == p),
                                 **{t: sum(r[t] for r in pos if r["path"] == p) for t in tools})
                         for p in ("statement", "proof", "none")},
                only_leantrust=sum(1 for r in pos if r["leantrust"] and not r["comparator_model"]),
                only_comparator=sum(1 for r in pos if r["comparator_model"] and not r["leantrust"]),
                union=sum(1 for r in pos if r["leantrust"] or r["comparator_model"]),
                leantrust_misses=[(r["k"], r["variant"], r["expect_miss"]) for r in pos if not r["leantrust"]],
                expected_misses=sum(1 for r in pos if r["expect_miss"]),
                configs_used=dict(collections.Counter("anthropic" if "anthropic" in r["config"] else "openai"
                                                      for r in results)))
    json.dump(summ, open(os.path.join(out, "seeded_summary.json"), "w"), indent=1)
    print(json.dumps({k: summ[k] for k in ("recall", "decoy_false_alarms", "leantrust_misses")}, indent=1))


if __name__ == "__main__":
    main()
