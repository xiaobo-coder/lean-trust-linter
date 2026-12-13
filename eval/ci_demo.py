"""Worked CI review: the gate of tool/examples/leantrust.yml run locally on corpus configurations (no network).

python3 -I eval/ci_demo.py <data_root> <results_dir>
Writes ci_demo/: one SARIF and one JSON report per step, and steps.json (command, exit status, counts).
Absolute paths are replaced by <data> and <artifact>. Read-only; no Lean.

Gate policy for the demo: --fail-on review (review alerts also block the merge).
  step 1  DefocusingNLS.json, no allowlist                    -> review alerts for the cache-reset idiom: fail
  step 2  DefocusingNLS.json, allowlist entry with a reason    -> all suppressed, reasons kept in SARIF: pass
  step 3  NavierStokesVelocity.json, same allowlist            -> flag `sorry_in_def` (a candidate): fail
"""
import io
import json
import os
import sys
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ART, "tool"))
from leantrust import cli  # noqa: E402

CDIR = os.path.join("openai-math", "lean", "ComparatorChallenges")
STEPS = [
    ("1-no-allowlist", "DefocusingNLS.json", False),
    ("2-allowlist", "DefocusingNLS.json", True),
    ("3-allowlist-other-config", "NavierStokesVelocity.json", True),
]


def scrub(text, data_root):
    return text.replace(os.path.abspath(data_root), "<data>").replace(ART, "<artifact>")


def main():
    data_root, out = sys.argv[1], sys.argv[2]
    d = os.path.join(out, "ci_demo")
    os.makedirs(d, exist_ok=True)
    allow = os.path.join(ART, "tool", "examples", ".leantrust.json")
    steps = []
    for name, cfg, use_allow in STEPS:
        cfg_path = os.path.join(os.path.abspath(data_root), CDIR, cfg)
        res = {}
        for fmt in ("sarif", "json"):
            argv = ["check", cfg_path, "--format", fmt, "--fail-on", "review", "--show-suppressed"]
            if use_allow:
                argv += ["--allowlist", allow]
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = cli.main(argv)
            text = scrub(buf.getvalue(), data_root)
            with open(os.path.join(d, "%s.%s" % (name, fmt)), "w", encoding="utf-8") as fo:
                fo.write(text)
            res[fmt] = (code, text, argv)
        doc = json.loads(res["json"][1])
        sar = json.loads(res["sarif"][1])["runs"][0]["results"]
        assert res["json"][0] == res["sarif"][0]
        active = [f for f in doc["findings"] if not f.get("suppressed")]
        steps.append(dict(step=name, config=cfg, allowlist=use_allow,
                          command="leantrust " + scrub(" ".join(res["sarif"][2]), data_root),
                          exit_status=res["sarif"][0], verdict="fail" if res["sarif"][0] else "pass",
                          findings=len(doc["findings"]), suppressed=doc["suppressed"],
                          active_by_rule=dict(sorted(__import__("collections").Counter(
                              f["rule"] for f in active).items())),
                          sarif_results=len(sar),
                          sarif_suppressions=sum(1 for r in sar if r.get("suppressions")),
                          suppression_reasons=sorted({r["suppressions"][0]["justification"] for r in sar
                                                      if r.get("suppressions")})))
        print(json.dumps(steps[-1]), flush=True)
    json.dump(steps, open(os.path.join(d, "steps.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
