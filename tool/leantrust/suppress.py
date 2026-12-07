"""Suppression: reviewed findings can be allowed by an allowlist file or by an inline marker.

Allowlist file (JSON, e.g. `.leantrust.json` at the project root):
  {"version": 1,
   "allow": [{"rule": "env_meta_cmd", "match": "auxLemmasExt\\\\.setState", "path": "ComparatorChallenges/*",
              "reason": "cache reset; adds no declaration"}]}
  rule   rule id, or "*" for any rule (required)
  match  regex searched in the finding's source line and the next WINDOW lines (optional; default: any line)
  path   fnmatch glob on the reported file path (optional)
  reason why this is acceptable (required; it is copied into the report)

Inline marker (in a Lean comment on the finding's line or on the line above):
  -- leantrust: allow env_meta_cmd cache reset, adds no declaration
  -- leantrust: allow sorry_in_def,axiom_decl reviewed 2026-12-04

Suppressed findings do not count for --fail-on and are hidden unless --show-suppressed is given. JSON reports
carry `suppressed`, SARIF reports carry `suppressions` (kind inSource or external).
"""
import fnmatch
import json
import os
import re

WINDOW = 2
INLINE = re.compile(r"--\s*leantrust:\s*allow\s+([\w*,]+)\s*(.*)$")


class AllowlistError(ValueError):
    pass


def load_allowlist(path):
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    entries = doc.get("allow", []) if isinstance(doc, dict) else []
    out = []
    for i, e in enumerate(entries):
        if not isinstance(e, dict) or not e.get("rule") or not e.get("reason"):
            raise AllowlistError("%s: entry %d needs 'rule' and 'reason'" % (path, i))
        out.append(dict(rule=e["rule"], match=re.compile(e["match"]) if e.get("match") else None,
                        path=e.get("path"), reason=e["reason"], index=i))
    return out


class _Lines:
    def __init__(self):
        self.cache = {}

    def get(self, path):
        if path not in self.cache:
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    self.cache[path] = fh.read().split("\n")
            except OSError:
                self.cache[path] = []
        return self.cache[path]


def apply(findings, allowlist=(), inline=True):
    """Mark findings in place with f['suppressed'] = {kind, justification}; return the number suppressed."""
    lines = _Lines()
    n = 0
    for f in findings:
        path = f.get("path") or f.get("file", "")
        src = lines.get(path) if path and os.path.exists(path) else []
        ln = int(f.get("line", 0))
        sup = None
        if inline and src and ln >= 1:
            for k in (ln - 1, ln - 2):  # the finding's line, then the line above
                if 0 <= k < len(src):
                    m = INLINE.search(src[k])
                    if m and (f["cat"] in m.group(1).split(",") or "*" in m.group(1).split(",")):
                        sup = dict(kind="inSource", justification=m.group(2).strip() or "inline allow")
                        break
        if sup is None:
            text = "\n".join(src[ln - 1:ln + WINDOW]) if src and ln >= 1 else ""
            for e in allowlist:
                if e["rule"] not in ("*", f["cat"]):
                    continue
                if e["path"] and not fnmatch.fnmatch(f.get("file", ""), e["path"]):
                    continue
                if e["match"] is not None and not e["match"].search(text):
                    continue
                sup = dict(kind="external", justification=e["reason"], entry=e["index"])
                break
        if sup is not None:
            f["suppressed"] = sup
            n += 1
    return n
