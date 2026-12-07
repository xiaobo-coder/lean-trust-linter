"""leantrust command line.

  leantrust scan PATH...    scan .lean files or directories (all findings, no config)
  leantrust check CONFIG... config-aware check of each comparator config's trusted layer
  leantrust rules           list the rules

Common options: --format text|json|sarif, --output FILE, --min-level info|review|flag,
--fail-on flag|review|never (exit 1 if a finding at or above this level is reported; default flag), --jobs N.
leantrust only reads files as text. It never runs Lean, Lake, or any script of the scanned project.
"""
import argparse
import os
import sys
from multiprocessing import Pool

from . import __version__
from . import project as P
from . import report as Rep
from . import rules as R
from . import suppress as Sup

SKIP_DIRS = {".git", ".lake", "lake-packages", "node_modules", "_site", ".jekyll-cache"}


def lean_files(paths):
    for p in paths:
        if os.path.isfile(p):
            yield p
            continue
        for dp, dns, fns in os.walk(p):
            dns[:] = sorted(d for d in dns if d not in SKIP_DIRS)
            for f in sorted(fns):
                if f.endswith(".lean"):
                    yield os.path.join(dp, f)


def scan_file(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            r = R.scan_text(fh.read())
        return [dict(f, file=path, path=path) for f in r["findings"]], ""
    except Exception as e:  # report and continue
        return [], "%s: %r" % (path, e)


def _parser():
    ap = argparse.ArgumentParser(prog="leantrust", description="Trust-layer linter for Lean 4 challenge files.")
    ap.add_argument("--version", action="version", version="leantrust " + __version__)
    sub = ap.add_subparsers(dest="cmd")
    for name in ("scan", "check"):
        sp = sub.add_parser(name)
        sp.add_argument("inputs", nargs="+")
        sp.add_argument("--format", choices=("text", "json", "sarif"), default="text")
        sp.add_argument("--output", "-o")
        sp.add_argument("--min-level", choices=Rep.LEVELS, default="review")
        sp.add_argument("--fail-on", choices=("flag", "review", "never"), default="flag")
        sp.add_argument("--jobs", "-j", type=int, default=1)
        sp.add_argument("--allowlist", help="JSON allowlist (default in check mode: .leantrust.json at the "
                                            "project root, if present)")
        sp.add_argument("--no-inline", action="store_true", help="ignore inline `-- leantrust: allow` markers")
        sp.add_argument("--show-suppressed", action="store_true")
        if name == "check":
            sp.add_argument("--project-root", help="Lake project root (default: nearest dir with a lakefile)")
    sub.add_parser("rules")
    return ap


def main(argv=None):
    args = _parser().parse_args(argv)
    if args.cmd == "rules":
        for k, (lvl, desc) in R.RULES.items():
            print("%-26s %-6s %s" % (k, lvl, desc))
        return 0
    if args.cmd is None:
        _parser().print_help()
        return 2
    errors = []
    extra = {}
    if args.cmd == "scan":
        files = list(lean_files(args.inputs))
        findings = []
        if args.jobs > 1:
            with Pool(args.jobs) as pool:
                results = pool.map(scan_file, files, chunksize=64)
        else:
            results = map(scan_file, files)
        for fs, err in results:
            findings += fs
            if err:
                errors.append(err)
        extra["files_scanned"] = len(files)
    else:
        findings, cache, checked, roots = [], {}, [], []
        for c in args.inputs:
            r = P.check_config(c, args.project_root, cache)
            findings += r["findings"]
            roots.append(r["project_root"])
            checked.append(dict(config=r["config"], trusted_files=r["trusted_files"]))
        extra["configs"] = checked
    allow, allow_path = [], args.allowlist
    if allow_path is None and args.cmd == "check":
        cands = [os.path.join(r, ".leantrust.json") for r in dict.fromkeys(roots)]
        allow_path = next((p for p in cands if os.path.exists(p)), None)
    if allow_path:
        try:
            allow = Sup.load_allowlist(allow_path)
        except (OSError, ValueError) as e:
            print("leantrust: error: allowlist: %s" % e, file=sys.stderr)
            return 2
        extra["allowlist"] = allow_path
    extra["suppressed"] = Sup.apply(findings, allow, inline=not args.no_inline)
    active = [f for f in findings if not f.get("suppressed")]
    shown = Rep.keep(findings if args.show_suppressed else active, args.min_level)
    if args.format == "json":
        out = Rep.dumps(Rep.to_json(shown, args.cmd, args.inputs, dict(extra, errors=errors)))
    elif args.format == "sarif":
        out = Rep.dumps(Rep.to_sarif(shown))
    else:
        out = Rep.to_text([f for f in shown if not f.get("suppressed")] if not args.show_suppressed else shown,
                          extra["suppressed"])
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(out + "\n")
    else:
        print(out)
    for e in errors:
        print("leantrust: error: " + e, file=sys.stderr)
    if args.fail_on == "never":
        return 0
    return 1 if any(Rep.RANK[f["level"]] >= Rep.RANK[args.fail_on] for f in active) else 0


if __name__ == "__main__":
    sys.exit(main())
