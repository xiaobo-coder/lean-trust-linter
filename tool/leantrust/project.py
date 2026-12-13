"""Comparator-config-aware checks (read-only; never runs Lean, Lake or any project script).

check_config(config_path, project_root=None) -> dict(config, project_root, trusted_files, findings)

A comparator config names a challenge module (trusted statements, usually with `sorry` proofs), a solution
module, the theorem and definition names to compare, and the permitted axioms. leantrust resolves the challenge
module and its *local* import closure (the trusted layer; Mathlib and other packages are not resolved), scans
each trusted file, and re-labels findings with the config in mind:
  - a `sorry` proof of a theorem the config names -> `placeholder` (info): this is how challenges are written;
  - a `sorry` proof of a challenge theorem the config does not name -> `unnamed_placeholder` (flag);
  - a `sorry` in a definition named in `definition_names` -> `sorry_in_def_named` (review);
  - an `axiom` whose name is in `permitted_axioms` -> kept, but downgraded to info.
It adds config findings: extra permitted axioms, nanoda off or missing, a trusted base wider than the challenge
file, config names not declared in the challenge file, and checking-weakening options in the lakefile.

use_config=False (CLI --no-config) is an ablation: the config is used only to find the challenge
module, so the files read are the same; no finding is relabeled and no config finding is added. Lakefile options
are still checked. strict=True (CLI --strict-paths) uses the conservative rules of leantrust.rules.
"""
import json
import os
import re

from . import rules as R

STD_AXIOMS = ("propext", "Quot.sound", "Classical.choice")
LAKEFILES = ("lakefile.lean", "lakefile.toml")
SRC_LEAN = re.compile(r'srcDir\s*:=\s*"([^"]+)"')
SRC_TOML = re.compile(r'^\s*srcDir\s*=\s*"([^"]+)"', re.M)
LAKE_WEAK = re.compile(r"(?:-D\s*|`|\")((?:debug|bootstrap)\.[\w.]+)")


def find_project_root(path):
    d = os.path.dirname(os.path.abspath(path))
    while True:
        if any(os.path.exists(os.path.join(d, f)) for f in LAKEFILES):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return os.path.dirname(os.path.abspath(path))
        d = parent


def source_roots(root):
    roots = [root]
    for lf, rx in (("lakefile.lean", SRC_LEAN), ("lakefile.toml", SRC_TOML)):
        p = os.path.join(root, lf)
        if os.path.exists(p):
            with open(p, encoding="utf-8", errors="replace") as fh:
                for m in rx.finditer(fh.read()):
                    r = os.path.normpath(os.path.join(root, m.group(1)))
                    if r not in roots:
                        roots.append(r)
    return roots


def resolve(module, roots):
    rel = module.replace(".", os.sep) + ".lean"
    for r in roots:
        p = os.path.join(r, rel)
        if os.path.isfile(p):
            return os.path.normpath(p)
    return None


def _read(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def closure(start, roots, cache, strict=False):
    """Local import closure of `start` (a file path). Unresolved imports are external (Mathlib etc.)."""
    seen, stack = [], [start]
    while stack:
        f = stack.pop()
        if f in seen:
            continue
        seen.append(f)
        if f not in cache:
            cache[f] = R.scan_text(_read(f), strict=strict)
        for im in cache[f]["imports"]:
            g = resolve(im, roots)
            if g is not None and g not in seen:
                stack.append(g)
    return seen


def _named(decl, names):
    return decl in names or any(n.endswith("." + decl) or decl.endswith("." + n) for n in names if decl)


def _finding(rule, file, line, detail="", decl="", kind="", context="", role="", config=""):
    return dict(cat=rule, level=R.FLAG[rule], file=file, line=line, decl=decl, kind=kind, detail=detail,
                context=context, role=role, config=config)


def _strip_comments(text, name):
    """Blank comments (keep strings: options are passed as strings) so line numbers stay the same."""
    blank = lambda m: re.sub(r"[^\n]", " ", m.group(0))  # noqa: E731
    if name.endswith(".lean"):
        text = re.sub(r"/-.*?-/", blank, text, flags=re.S)
        return re.sub(r"--[^\n]*", blank, text)
    return re.sub(r"(?m)^\s*#[^\n]*", blank, text)


def check_config(config_path, project_root=None, cache=None, use_config=True, strict=False):
    cache = {} if cache is None else cache
    if strict:  # strict scans are cached apart from default ones
        cache = cache.setdefault("__strict__", {})
    with open(config_path, encoding="utf-8") as fh:
        cfg = json.load(fh)
    root = os.path.abspath(project_root) if project_root else find_project_root(config_path)
    roots = source_roots(root)
    rel = lambda p: os.path.relpath(p, root)  # noqa: E731
    cfg_rel = rel(os.path.abspath(config_path))
    out = []
    ch = resolve(cfg.get("challenge_module", ""), roots)
    so = resolve(cfg.get("solution_module", ""), roots) if cfg.get("solution_module") else None
    if ch is None:
        out.append(_finding("config_unresolved", cfg_rel, 1, "challenge_module %s" % cfg.get("challenge_module"),
                            config=cfg_rel))
        return dict(config=cfg_rel, project_root=root, trusted_files=[], findings=out, settings=cfg)
    if cfg.get("solution_module") and so is None:
        out.append(_finding("config_unresolved", cfg_rel, 1, "solution_module %s" % cfg.get("solution_module"),
                            config=cfg_rel))
    trusted = closure(ch, roots, cache, strict)
    thm = set(cfg.get("theorem_names", []))
    dfn = set(cfg.get("definition_names", []))
    permitted = set(cfg.get("permitted_axioms", []))
    for f in trusted:
        role = "challenge" if f == ch else "trusted_import"
        for x in cache[f]["findings"]:
            cat, lvl = x["cat"], x["level"]
            if not use_config:
                out.append(dict(x, file=rel(f), path=f, role=role, config=cfg_rel))
                continue
            if role == "challenge" and cat == "sorry_in_proof":
                cat = "placeholder" if _named(x["decl"], thm) else "unnamed_placeholder"
            elif cat == "sorry_in_def" and _named(x["decl"], dfn):
                cat = "sorry_in_def_named"
            if cat != x["cat"]:
                lvl = R.FLAG[cat]
            detail = x["detail"]
            if cat == "axiom_decl":
                if x["decl"] in permitted:
                    lvl, detail = "info", "listed in permitted_axioms"
                else:
                    detail = "not in permitted_axioms: " + detail
            out.append(dict(x, cat=cat, level=lvl, detail=detail, file=rel(f), path=f, role=role, config=cfg_rel))
    extra = sorted(permitted - set(STD_AXIOMS)) if use_config else []
    if extra:
        out.append(_finding("config_extra_axiom", cfg_rel, 1, ", ".join(extra), config=cfg_rel, role="config"))
    if use_config and cfg.get("enable_nanoda") is not True:
        out.append(_finding("config_nanoda_off", cfg_rel, 1,
                            "enable_nanoda = %s" % json.dumps(cfg.get("enable_nanoda", "missing")),
                            config=cfg_rel, role="config"))
    if use_config and len(trusted) > 1:
        out.append(_finding("config_wide_trusted_base", cfg_rel, 1,
                            "%d local files in the trusted closure" % len(trusted), config=cfg_rel, role="config"))
    declared = {d["full"] for d in cache[ch]["decls"]}
    for n in sorted(thm | dfn) if use_config else []:
        if not any(_named(d, {n}) for d in declared):
            out.append(_finding("config_missing_name", cfg_rel, 1, n, config=cfg_rel, role="config"))
    for lf in LAKEFILES:
        p = os.path.join(root, lf)
        if os.path.exists(p):
            text = _strip_comments(_read(p), lf)
            for m in LAKE_WEAK.finditer(text):
                out.append(_finding("build_option_weakening", lf, text.count("\n", 0, m.start()) + 1, m.group(1),
                                    config=cfg_rel, role="build"))
    for x in out:  # absolute source path, used for inline suppressions (config and lakefile findings too)
        x.setdefault("path", os.path.join(root, x["file"]))
    return dict(config=cfg_rel, project_root=root, trusted_files=[rel(f) for f in trusted], findings=out,
                settings=cfg)
