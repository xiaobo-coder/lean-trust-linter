"""Report writers: text, JSON (leantrust schema 1) and SARIF 2.1.0."""
import collections
import json

from . import __version__
from . import rules as R

LEVELS = ("info", "review", "flag")
SARIF_LEVEL = {"flag": "error", "review": "warning", "info": "note"}
RANK = {lvl: i for i, lvl in enumerate(LEVELS)}


def keep(findings, min_level):
    return [f for f in findings if RANK[f["level"]] >= RANK[min_level]]


def message(f):
    desc = R.RULES[f["cat"]][1]
    where = " Declaration: `%s`." % f["decl"] if f.get("decl") else ""
    det = " Detail: %s." % f["detail"].rstrip(".") if f.get("detail") else ""
    return "%s%s%s" % (desc, where, det)


def summary(findings):
    return dict(by_level=dict(collections.Counter(f["level"] for f in findings)),
                by_rule=dict(sorted(collections.Counter(f["cat"] for f in findings).items())))


def to_json(findings, mode, inputs, extra=None):
    doc = dict(schema="leantrust-report/1", tool=dict(name="leantrust", version=__version__), mode=mode,
               inputs=inputs, summary=summary(findings),
               findings=[dict(rule=f["cat"], level=f["level"], message=message(f), file=f.get("file", ""),
                              line=f["line"], decl=f.get("decl", ""), kind=f.get("kind", ""),
                              detail=f.get("detail", ""), role=f.get("role", ""), config=f.get("config", ""),
                              context=f.get("context", ""),
                              **({"suppressed": f["suppressed"]} if f.get("suppressed") else {})) for f in findings])
    if extra:
        doc.update(extra)
    return doc


def to_sarif(findings):
    used = sorted({f["cat"] for f in findings})
    rules = [dict(id=r, shortDescription=dict(text=R.RULES[r][1]),
                  defaultConfiguration=dict(level=SARIF_LEVEL[R.RULES[r][0]])) for r in used]
    index = {r: i for i, r in enumerate(used)}
    results = []
    for f in findings:
        res = dict(ruleId=f["cat"], ruleIndex=index[f["cat"]], level=SARIF_LEVEL[f["level"]],
                   message=dict(text=message(f)),
                   locations=[dict(physicalLocation=dict(artifactLocation=dict(uri=f.get("file", "")),
                                                         region=dict(startLine=max(1, int(f["line"])))))])
        if f.get("suppressed"):
            res["suppressions"] = [dict(kind=f["suppressed"]["kind"], justification=f["suppressed"]["justification"])]
        props = {k: f[k] for k in ("decl", "role", "config") if f.get(k)}
        if props:
            res["properties"] = props
        results.append(res)
    return {"$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0",
            "runs": [dict(tool=dict(driver=dict(name="leantrust", version=__version__,
                                                informationUri="https://github.com/xiaobo-coder/lean-trust-linter",
                                                rules=rules)), results=results)]}


def to_text(findings, suppressed=0):
    lines = []
    for f in findings:
        sup = " (suppressed: %s)" % f["suppressed"]["justification"] if f.get("suppressed") else ""
        lines.append("%s:%s: %s [%s] %s%s" % (f.get("file", ""), f["line"], f["level"], f["cat"], message(f), sup))
    s = summary(findings)["by_level"]
    tail = ", %d suppressed" % suppressed if suppressed else ""
    lines.append("leantrust: %d flag, %d review, %d info%s" % (s.get("flag", 0), s.get("review", 0), s.get("info", 0),
                                                              tail))
    return "\n".join(lines)


def dumps(doc):
    return json.dumps(doc, indent=1, ensure_ascii=False, sort_keys=False)
