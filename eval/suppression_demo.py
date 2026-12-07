"""One allowlist entry for the cache-reset idiom, applied to `leantrust check` on all corpus configs.

python3 -I eval/suppression_demo.py <data_root> <results_dir>
Writes suppression.json (alerts before/after, by rule; every suppressed line text is listed for reading).
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tool"))
sys.path.insert(0, HERE)
from leantrust import project as P  # noqa: E402
from leantrust import suppress as S  # noqa: E402
import corpus_check as CC  # noqa: E402


def main():
    data_root, out = sys.argv[1], sys.argv[2]
    allow = S.load_allowlist(os.path.join(HERE, "allowlist-cache-reset.json"))
    cache, alerts = {}, []
    for c in CC.configs(data_root):
        r = P.check_config(c, None, cache)
        alerts += [f for f in r["findings"] if f["level"] in ("flag", "review")]
    n = S.apply(alerts, allow, inline=True)
    sup = [f for f in alerts if f.get("suppressed")]
    left = [f for f in alerts if not f.get("suppressed")]
    texts = collections.Counter()
    for f in sup:
        with open(f["path"], encoding="utf-8", errors="replace") as fh:
            texts[fh.read().split("\n")[f["line"] - 1].strip()[:140]] += 1
    doc = dict(alerts_before=len(alerts), suppressed=n, alerts_after=len(left),
               suppressed_by_rule=dict(collections.Counter(f["cat"] for f in sup)),
               after_by_rule=dict(collections.Counter(f["cat"] for f in left)),
               env_meta_left=sum(1 for f in left if f["cat"] == "env_meta_cmd"),
               suppressed_line_texts=dict(texts.most_common()))
    json.dump(doc, open(os.path.join(out, "suppression.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in doc.items() if k != "suppressed_line_texts"}, indent=1))


if __name__ == "__main__":
    main()
