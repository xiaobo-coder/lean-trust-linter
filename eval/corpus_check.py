"""Run leantrust on the real corpus (read-only; no Lean, no network).

python3 -I eval/corpus_check.py <data_root> <results_dir> [workers]
1. config mode: `check_config` on every comparator config (436) -> config_findings.jsonl, config_summary.json
2. scan mode: every .lean file of both repos with `workers` processes -> scan_summary.json (counts, timing),
   scan_flags.jsonl (flag/review findings only)
3. single-process throughput on a fixed random sample of files -> in scan_summary.json
"""
import collections
import json
import os
import random
import sys
import time
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tool"))
from leantrust import cli as C  # noqa: E402
from leantrust import project as P  # noqa: E402
from leantrust import rules as R  # noqa: E402


def nopath(f):
    """Drop the absolute local path, so that results do not depend on where the data lives."""
    return {k: v for k, v in f.items() if k != "path"}


def configs(data_root):
    oai = os.path.join(data_root, "openai-math", "lean", "ComparatorChallenges")
    out = []
    for dp, dns, fns in os.walk(oai):
        dns[:] = sorted(d for d in dns if d not in C.SKIP_DIRS)
        out += [os.path.join(dp, f) for f in sorted(fns) if f.endswith(".json")]
    ant = os.path.join(data_root, "anthropic-formal-math")
    for p in sorted(os.listdir(ant)):
        pd = os.path.join(ant, p)
        if os.path.isdir(pd) and not p.startswith("."):
            out += [os.path.join(pd, f) for f in sorted(os.listdir(pd))
                    if f.startswith("comparator") and f.endswith(".json")]
    keep = []
    for c in out:
        try:
            if "challenge_module" in json.load(open(c, encoding="utf-8")):
                keep.append(c)
        except ValueError:
            pass
    return keep


def scan_one(path):
    t = time.perf_counter()
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        r = R.scan_text(text, context=False)
        err = ""
    except Exception as e:
        r, text, err = dict(findings=[]), "", repr(e)
    return path, len(text.encode("utf-8")), time.perf_counter() - t, r["findings"], err


def main():
    data_root, out = sys.argv[1], sys.argv[2]
    nw = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    os.makedirs(out, exist_ok=True)
    repo_of = lambda p: "openai" if "/openai-math/" in p else "anthropic"  # noqa: E731
    # 1. config mode
    cfgs = configs(data_root)
    t0 = time.perf_counter()
    cache = {}
    per_cfg = []
    with open(os.path.join(out, "config_findings.jsonl"), "w") as fo:
        for c in cfgs:
            r = P.check_config(c, None, cache)
            proj = os.path.relpath(r["project_root"], data_root)
            per_cfg.append(dict(config=r["config"], project=proj, repo=repo_of(c), n_trusted=len(r["trusted_files"]),
                                levels=dict(collections.Counter(f["level"] for f in r["findings"])),
                                rules=dict(collections.Counter(f["cat"] for f in r["findings"])),
                                settings={k: r["settings"].get(k) for k in ("enable_nanoda", "permitted_axioms")}))
            for f in r["findings"]:
                fo.write(json.dumps(dict(nopath(f), project=proj, repo=repo_of(c)), ensure_ascii=False) + "\n")
    t_cfg = time.perf_counter() - t0
    json.dump(dict(n_configs=len(cfgs), seconds=t_cfg, n_trusted_files_cached=len(cache), configs=per_cfg),
              open(os.path.join(out, "config_summary.json"), "w"), indent=1)
    print("config mode: %d configs, %.1fs" % (len(cfgs), t_cfg), flush=True)
    # 2. scan mode, whole corpus
    roots = [os.path.join(data_root, "openai-math"), os.path.join(data_root, "anthropic-formal-math")]
    files = list(C.lean_files(roots))
    load_before = os.getloadavg()
    t0 = time.perf_counter()
    counts = collections.Counter()
    nbytes = collections.Counter()
    nfiles = collections.Counter()
    errors = []
    with open(os.path.join(out, "scan_flags.jsonl"), "w") as fo, Pool(nw) as pool:
        for path, nb, _, fs, err in pool.imap_unordered(scan_one, files, chunksize=64):
            repo = repo_of(path)
            nbytes[repo] += nb
            nfiles[repo] += 1
            if err:
                errors.append((os.path.relpath(path, data_root), err))
            for f in fs:
                counts["%s|%s|%s" % (repo, f["cat"], f["level"])] += 1
                if f["level"] in ("flag", "review"):
                    fo.write(json.dumps(dict(nopath(f), repo=repo, file=os.path.relpath(path, data_root)),
                                        ensure_ascii=False) + "\n")
    t_scan = time.perf_counter() - t0
    load_after = os.getloadavg()
    print("scan mode: %d files, %.1fs" % (len(files), t_scan), flush=True)
    # 3. single-process throughput on a sample
    rng = random.Random(20261204)
    sample = rng.sample(files, 5000)
    t0 = time.perf_counter()
    per = [scan_one(p) for p in sample]
    t_one = time.perf_counter() - t0
    times = sorted(x[2] for x in per)
    json.dump(dict(n_files=len(files), files_by_repo=nfiles, bytes_by_repo=nbytes, workers=nw, seconds=t_scan,
                   errors=errors, counts=dict(sorted(counts.items())),
                   single=dict(n=len(sample), seconds=t_one, bytes=sum(x[1] for x in per),
                               median_ms=1000 * times[len(times) // 2], p99_ms=1000 * times[int(len(times) * .99)],
                               max_ms=1000 * times[-1]),
                   cpu_count=os.cpu_count(), loadavg_before=load_before, loadavg_after=load_after),
              open(os.path.join(out, "scan_summary.json"), "w"), indent=1)
    print("single: %d files %.1fs" % (len(sample), t_one))


if __name__ == "__main__":
    main()
