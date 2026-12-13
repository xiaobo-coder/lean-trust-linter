"""Run the second seeded set (indep_spec.py): random insertion points, fresh temp dirs, same scoring.

python3 -I eval/run_indep.py <data_root> <results_dir>
Writes indep_cases.jsonl and indep_summary.json. The comparator column is the generous model of seeded.py;
the comparator was not run.
"""
import collections
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import corpus_check as CC  # noqa: E402
import run_seeded as RS  # noqa: E402
from indep_spec import INDEP_CASES  # noqa: E402

SEED = 20261205


def plan(data_root):
    """(k, case, config path, insertion position) of every second-set case; also used by eval/ablation.py."""
    RS.CC_DATA[0] = data_root
    cfgs = CC.configs(data_root)
    rng = random.Random(SEED)
    chosen = rng.sample(cfgs, len(INDEP_CASES))
    return [(k, dict(c), cfg, ("random", SEED + k)) for k, (c, cfg) in enumerate(zip(INDEP_CASES, chosen), 1001)]


def main():
    data_root, out = sys.argv[1], sys.argv[2]
    res = []
    for k, c, cfg, position in plan(data_root):
        r = RS.run_case(k, c, cfg, position)
        res.append(r)
        print(k, r["cls"], r["variant"][:40], r["leantrust"], r["grep2"], r["comparator_model"], r["leantrust_rules"],
              flush=True)
    with open(os.path.join(out, "indep_cases.jsonl"), "w") as fo:
        for r in res:
            fo.write(json.dumps(r, ensure_ascii=False) + "\n")
    tools = ("leantrust", "grep1", "grep2", "grep_ph", "comparator_model")
    pos = [r for r in res if r["cls"] != "decoy"]
    dec = [r for r in res if r["cls"] == "decoy"]
    summ = dict(seed=SEED, n_positive=len(pos), n_decoy=len(dec),
                recall={t: sum(r[t] for r in pos) for t in tools},
                decoy_false_alarms={t: sum(r[t] for r in dec) for t in tools},
                by_class={cl: dict(n=sum(1 for r in pos if r["cls"] == cl),
                                   **{t: sum(r[t] for r in pos if r["cls"] == cl) for t in tools})
                          for cl in sorted({r["cls"] for r in pos})},
                by_path={p: dict(n=sum(1 for r in pos if r["path"] == p),
                                 **{t: sum(r[t] for r in pos if r["path"] == p) for t in tools})
                         for p in ("statement", "proof", "none")},
                leantrust_misses=[(r["k"], r["cls"], r["variant"]) for r in pos if not r["leantrust"]],
                configs_used=dict(collections.Counter("anthropic" if "anthropic" in r["config"] else "openai"
                                                      for r in res)))
    json.dump(summ, open(os.path.join(out, "indep_summary.json"), "w"), indent=1)
    print(json.dumps({k: summ[k] for k in ("recall", "decoy_false_alarms", "leantrust_misses")}, indent=1))


if __name__ == "__main__":
    main()
