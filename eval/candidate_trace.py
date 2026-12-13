"""Lexical dependency trace for the five candidates of the paper (Section on candidates). Read-only; no Lean.

python3 -I eval/candidate_trace.py <data_root> <results_dir>
Writes candidate_trace.json.

For each candidate configuration, start from the types of the theorems in `theorem_names` and follow identifier
tokens to declarations of the local trusted closure: the type and value of definitions, structures, instances
and similar, and the type of theorems. The roots also include the tokens of the challenge file's `variable`
commands (section variables can enter a statement's binders). A token (without `_root_.`) matches a declaration
whose full name equals it or ends with `.token`; for a dotted token (`w.liftOn`, `D.Equations`), every proper
suffix (`liftOn`, `Equations`) is also tried.
This is a lexical over-approximation of name references. It misses dependencies that elaboration adds without
the name in the text: instances found by type-class search, coercions, notation, `open`/`export` aliases,
default arguments, auto-bound names, and declarations from Mathlib. Results say "a textual path exists" or
"no textual path found"; neither settles the elaborated dependency.
"""
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tool"))
from leantrust import lex as L  # noqa: E402
from leantrust import project as P  # noqa: E402
from leantrust import rules as R  # noqa: E402

CANDIDATES = [
    dict(id=1, config="openai-math/lean/ComparatorChallenges/NavierStokesVelocity.json",
         target="OAI.VelocityDetection.TapeCodes.half", rule="sorry_in_def"),
    dict(id=2, config="openai-math/lean/ComparatorChallenges/CharacterVarietiesAllSeamsSupport.json",
         target="OAI.IntegralCharacterVarieties.SurfacePresentation.Diagram.cutGeneratorWitness", rule="opaque_decl"),
    dict(id=3, config="openai-math/lean/ComparatorChallenges/CharacterVarietiesAllSeamsSupport.json",
         target=None, rule="config_wide_trusted_base"),
    dict(id=4, config="openai-math/lean/ComparatorChallenges/CartierChartCompactnessSupport.json",
         target=None, rule="config_wide_trusted_base"),
    dict(id=5, config="openai-math/lean/ComparatorChallenges/HodgeConjectureCMAbelianVarieties/main.json",
         target=None, rule="config_wide_trusted_base"),
]
THM = ("theorem", "lemma", "example")
VARIABLE = re.compile(r"^variable\b[^\n]*(?:\n[ \t]+[^\n]*)*", re.M)


def decl_table(files):
    """full name -> list of (file, kind, line, refs of the parts that a statement can depend on)."""
    table = collections.defaultdict(list)
    for f in files:
        text = open(f, encoding="utf-8", errors="replace").read()
        code, _ = L.strip(text)
        for d in L.decls(code):
            part = d["type_part"] if d["kind"] in THM else d["type_part"] + " " + d["value"]
            # attributes such as @[implemented_by f] and structure fields are part of the declaration text
            refs = R.refs_of(part + " " + d["attrs"])
            table[d["full"]].append(dict(file=f, kind=d["kind"], line=d["line"], refs=refs))
    return table


def index(table):
    by_suffix = collections.defaultdict(set)
    for full in table:
        parts = full.split(".")
        for i in range(len(parts)):
            by_suffix[".".join(parts[i:])].add(full)
    return by_suffix


def resolve(tok, by_suffix):
    tok = tok.strip("«»")
    if tok.startswith("_root_."):
        tok = tok[len("_root_."):]
    out = set(by_suffix.get(tok, ()))
    parts = tok.split(".")
    for i in range(1, len(parts)):
        out |= by_suffix.get(".".join(parts[i:]), set())
    return out


def trace(roots, table, by_suffix):
    """Breadth-first reachability; returns {full name: parent full name}."""
    parent = {}
    queue = []
    for r in sorted(roots):  # sorted: the path must not depend on string hashing
        for full in sorted(resolve(r, by_suffix)):
            if full not in parent:
                parent[full] = None
                queue.append(full)
    while queue:
        cur = queue.pop(0)
        for entry in table.get(cur, []):
            for tok in sorted(entry["refs"]):
                for full in sorted(resolve(tok, by_suffix)):
                    if full not in parent:
                        parent[full] = cur
                        queue.append(full)
    return parent


def path_to(parent, name):
    out = []
    while name is not None:
        out.append(name)
        name = parent.get(name)
    return list(reversed(out))


def readme_mentions(root, names):
    hits = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in (".git", ".lake", "lake-packages")]
        for f in fns:
            if f.lower().startswith("readme"):
                p = os.path.join(dp, f)
                text = open(p, encoding="utf-8", errors="replace").read()
                for n in names:
                    if n and n in text:
                        hits.append((os.path.relpath(p, root), n))
    return hits


def header_comment(path, nlines=40):
    """Leading module doc or comment lines of a file (read as text)."""
    lines = open(path, encoding="utf-8", errors="replace").read().split("\n")[:nlines]
    return [l for l in lines if l.strip().startswith(("--", "/-", "/-!")) or (l and not l.startswith(("import",
                                                                                                         "namespace",
                                                                                                         "open")))][:8]


def main():
    data_root, out = sys.argv[1], sys.argv[2]
    res = []
    for c in CANDIDATES:
        cfg_path = os.path.join(data_root, c["config"])
        cfg = json.load(open(cfg_path, encoding="utf-8"))
        root = P.find_project_root(cfg_path)
        roots = P.source_roots(root)
        ch = P.resolve(cfg["challenge_module"], roots)
        files = P.closure(ch, roots, {})
        table = decl_table(files)
        by_suffix = index(table)
        stmt_refs = set()
        missing = []
        for t in cfg.get("theorem_names", []):
            ents = [e for full in resolve(t, by_suffix) for e in table[full]]
            if not ents:
                missing.append(t)
            for e in ents:
                stmt_refs |= e["refs"]
            stmt_refs |= set(resolve(t, by_suffix))
        ch_code, _ = L.strip(open(ch, encoding="utf-8", errors="replace").read())
        for m in VARIABLE.finditer(ch_code):
            stmt_refs |= R.refs_of(m.group(0))
        parent = trace(stmt_refs, table, by_suffix)
        reach_files = sorted({os.path.relpath(e["file"], root) for full in parent for e in table[full]})
        r = dict(id=c["id"], config=c["config"], rule=c["rule"], theorem_names=cfg.get("theorem_names", []),
                 definition_names=cfg.get("definition_names", []), n_trusted_files=len(files),
                 n_decls=len(table), n_reachable_decls=len(parent), n_files_with_reachable_decls=len(reach_files),
                 theorem_names_not_found=missing)
        if c["target"]:
            tgt = c["target"]
            r["target"] = tgt
            r["target_found"] = tgt in table
            r["target_reachable"] = tgt in parent
            r["target_path"] = path_to(parent, tgt) if tgt in parent else []
            short = tgt.split(".")[-1]
            users = sorted({full for full, es in table.items() for e in es
                            if any(tgt in resolve(tok, by_suffix) for tok in e["refs"]) and full != tgt})
            r["declarations_referring_to_target"] = users
            r["readme_mentions"] = readme_mentions(root, [short])
            r["target_file"] = os.path.relpath(table[tgt][0]["file"], root) if tgt in table else ""
        else:
            r["files_without_reachable_decls"] = len(files) - len(reach_files)
        res.append(r)
        print(json.dumps({k: v for k, v in r.items() if k not in ("declarations_referring_to_target",)}), flush=True)
    json.dump(res, open(os.path.join(out, "candidate_trace.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
