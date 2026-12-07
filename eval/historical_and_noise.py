"""(a) The two historical defects (before/after files from the OpenAI git history), checked with the current
configs; (b) alert volume on the clean corpus: leantrust check vs the two grep baselines over each config's
trusted files.

python3 -I eval/historical_and_noise.py <data_root> <results_dir>
Writes historical.json and noise.json. Temp copies only; originals are never modified.
"""
import collections
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tool"))
sys.path.insert(0, HERE)
from leantrust import project as P  # noqa: E402
import corpus_check as CC  # noqa: E402
import run_seeded as RS  # noqa: E402


def historical(data_root):
    hist = os.path.join(data_root, "oai-history")
    cdir = os.path.join(data_root, "openai-math", "lean", "ComparatorChallenges")
    out = []
    for name in ("HarmonicGrowth", "DefocusingNLS"):
        for ver in ("before", "after"):
            tmp = tempfile.mkdtemp(prefix="leantrust-hist-")
            try:
                cfg = json.load(open(os.path.join(cdir, name + ".json")))
                cfg.pop("solution_module", None)
                os.makedirs(os.path.join(tmp, "ComparatorChallenges"))
                shutil.copyfile(os.path.join(hist, "%s.%s.lean" % (name, ver)),
                                os.path.join(tmp, "ComparatorChallenges", name + ".lean"))
                open(os.path.join(tmp, "lakefile.toml"), "w").write('name = "hist"\n')
                cp = os.path.join(tmp, "c.json")
                json.dump(cfg, open(cp, "w"))
                r = P.check_config(cp, tmp)
                fl = [dict(rule=f["cat"], line=f["line"], decl=f["decl"]) for f in r["findings"]
                      if f["level"] in ("flag", "review") and f["cat"] != "config_nanoda_off"]
                out.append(dict(challenge=name, version=ver, flags=fl,
                                info=dict(collections.Counter(f["cat"] for f in r["findings"] if f["level"] == "info"))))
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
    return out


ph_lines = []


def noise(data_root):
    rows = []
    cache = {}
    for c in CC.configs(data_root):
        r = P.check_config(c, None, cache)
        root = r["project_root"]
        g1 = g2 = gph = 0
        for rel in r["trusted_files"]:
            text = open(os.path.join(root, rel), encoding="utf-8", errors="replace").read()
            for ln in text.split("\n"):
                g1 += bool(RS.GREP1.search(ln))
                g2 += bool(RS.GREP2.search(ln))
                if RS.GREP_PH.search(ln):
                    gph += 1
                    ph_lines.append((os.path.relpath(c, data_root), rel, ln.strip()[:160]))
        lv = collections.Counter(f["level"] for f in r["findings"])
        code = [f for f in r["findings"] if f["level"] in ("flag", "review") and f["role"] in ("challenge", "trusted_import")]
        rows.append(dict(config=os.path.relpath(c, data_root), repo="anthropic" if "anthropic" in c else "openai",
                         grep1_lines=g1, grep2_lines=g2, grep_ph_lines=gph, lt_flag=lv.get("flag", 0), lt_review=lv.get("review", 0),
                         lt_code_alerts=len(code),
                         lt_placeholders=sum(1 for f in r["findings"] if f["cat"] == "placeholder")))
    return rows


def main():
    data_root, out = sys.argv[1], sys.argv[2]
    h = historical(data_root)
    json.dump(h, open(os.path.join(out, "historical.json"), "w"), indent=1)
    for x in h:
        print(x["challenge"], x["version"], x["flags"])
    rows = noise(data_root)
    with open(os.path.join(out, "grep_ph_lines.tsv"), "w") as fo:
        fo.write("config\tfile\ttext\n")
        for x in ph_lines:
            fo.write("\t".join(v.replace("\t", " ") for v in x) + "\n")
    tot = {k: sum(r[k] for r in rows) for k in ("grep1_lines", "grep2_lines", "grep_ph_lines", "lt_flag", "lt_review", "lt_code_alerts",
                                                 "lt_placeholders")}
    tot["configs"] = len(rows)
    tot["configs_with_lt_code_alerts"] = sum(1 for r in rows if r["lt_code_alerts"])
    tot["configs_with_grep1"] = sum(1 for r in rows if r["grep1_lines"])
    json.dump(dict(total=tot, rows=rows), open(os.path.join(out, "noise.json"), "w"), indent=1)
    print(tot)


if __name__ == "__main__":
    main()
