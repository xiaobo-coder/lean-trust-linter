"""Trust-layer rules for one Lean source text (no Lean, no model). Uses leantrust.lex.

Derived from 2026-12-02-lean-which-theorem/code/trust_scan.py. Changes for the tool release:
`sorryAx`/`admitGoal` terms, `«sorry»` treated as an escaped identifier, custom-syntax commands whose body
contains a trust-relevant term (`macro_hides_term`), `attribute [implemented_by ...]` / `attribute [extern ...]`
commands, and rule metadata for reports.

scan_text(text) -> dict(imports, decls=[...], findings=[...]).

strict=True (CLI --strict-paths) is a conservative mode for constructs that can reach a statement:
`admit` counts in any position, the `stop` tactic counts as a proof hole, `include` commands are reported
(`include_cmd`, review), and `autoImplicit true` is raised from info to review. It was added after the second
seeded set showed these misses; the default rules did not change.
"""
import bisect
import re

from . import lex as L

# rule id -> (default level, short description)
RULES = {
    "axiom_decl": ("flag", "An `axiom` declaration: the kernel accepts its statement without proof."),
    "sorry_in_type": ("flag", "`sorry` inside a declaration's type: the statement itself is a placeholder."),
    "sorry_in_def": ("flag", "`sorry` inside a definition, instance or structure: a hidden assumption in the "
                             "statement layer."),
    "sorry_in_proof": ("flag", "`sorry`/`admit` inside a theorem proof."),
    "sorry_toplevel": ("flag", "`sorry` outside any recognized declaration."),
    "sorry_ax": ("flag", "Explicit `sorryAx` or `admitGoal`: a `sorry` written without the keyword."),
    "macro_hides_term": ("flag", "A macro, notation or elaborator whose body contains `sorry`, `sorryAx`, "
                                 "`native_decide` or `ofReduceBool`: uses of it hide the term."),
    "native_decide": ("flag", "`native_decide` / `decide +native`: trusts the compiler (Lean.ofReduceBool)."),
    "reduce_bool": ("flag", "Explicit `Lean.ofReduceBool`/`ofReduceNat`: trusts compiled evaluation."),
    "trust_compiler": ("flag", "Explicit `Lean.trustCompiler`."),
    "implemented_by": ("flag", "`implemented_by`: compiled code may differ from the kernel definition."),
    "extern": ("flag", "`extern`: compiled code is supplied outside Lean."),
    "unsafe": ("flag", "`unsafe` declaration or term."),
    "opaque_decl": ("flag", "`opaque` constant: the kernel cannot unfold it."),
    "set_option_weakening": ("flag", "An option that weakens or skips checking (`debug.*`, `bootstrap.*`)."),
    "env_meta_cmd": ("review", "A command that runs a metaprogram or modifies the environment."),
    "set_option_review": ("info", "An option worth a look (`allowUnsafeReducibility`, ...)."),
    "set_option_semantic": ("info", "`autoImplicit true`: unbound names become implicit arguments."),
    "custom_syntax": ("info", "Custom syntax, macro, notation or elaborator."),
    "classical_in_def": ("info", "Classical choice inside a definition."),
    "noncomputable": ("info", "`noncomputable` declaration."),
    "import_lean_meta": ("info", "Imports Lean's metaprogramming API."),
    "local_instance_attr": ("info", "Local instance attribute."),
    "include_cmd": ("review", "An `include` command: section variables become hypotheses of later theorems "
                              "(--strict-paths only)."),
    # project/config rules (added by leantrust.project)
    "placeholder": ("info", "`sorry` proof of a theorem that the comparator config names (expected in a challenge)."),
    "sorry_in_def_named": ("review", "`sorry` inside a definition that the config names in `definition_names`."),
    "unnamed_placeholder": ("flag", "`sorry` proof of a challenge theorem that the config does not name."),
    "config_extra_axiom": ("flag", "The config permits an axiom beyond propext, Quot.sound, Classical.choice."),
    "config_nanoda_off": ("info", "The config disables or omits the second, independent kernel check (nanoda)."),
    "config_wide_trusted_base": ("review", "The challenge imports local project files: the trusted base is wider "
                                           "than Mathlib plus the challenge file."),
    "config_missing_name": ("review", "A name in the config is not declared in the challenge file."),
    "config_unresolved": ("flag", "The challenge or solution module of the config was not found."),
    "build_option_weakening": ("flag", "The lakefile passes a checking-weakening option to Lean."),
}
FLAG = {k: v[0] for k, v in RULES.items()}

SORRY = re.compile(r"(?<![\w.'«`])(sorry|admit)(?![\w'!?»])")
SORRY_AX = re.compile(r"(?<![\w'«])(?:Lean\.)?(?:Elab\.(?:Term\.)?)?(sorryAx|admitGoal)(?![\w'»])")
# `admit` is only a tactic in tactic position; as a term it is an ordinary identifier (e.g. a hypothesis name)
ADMIT_TACTIC_BEFORE = re.compile(r"(?:\bby|;|<;>|·|\n)[ \t]*$")
ADMIT_TACTIC_AFTER = re.compile(r"[ \t]*(?:$|\n|;|<;>|\)|\])")


SORRY_STRICT = re.compile(r"(?<![\w.'«`])(sorry|admit|stop)(?![\w'!?»])")
INCLUDE_CMD = re.compile(r"^[ \t]*include\s+\S", re.M)


def _is_sorry(text, m, strict=False):
    if m.group(1) == "sorry" or (strict and m.group(1) == "admit"):
        return True
    if m.group(1) == "stop":  # strict only: `stop` admits the rest of a tactic block
        return bool(ADMIT_TACTIC_BEFORE.search(text[max(0, m.start() - 40):m.start()]))
    return bool(ADMIT_TACTIC_BEFORE.search(text[max(0, m.start() - 40):m.start()])) and \
        bool(ADMIT_TACTIC_AFTER.match(text, m.end()))


ANSWER_SORRY = re.compile(r"answer\s*\(\s*sorry\s*\)")
NATIVE = re.compile(r"(?<![\w.'«])native_decide(?![\w'»])|\bdecide\s*\+\s*native\b|"
                    r"\bdecide\s*\(\s*config\s*:=\s*\{[^}]*native")
REDUCEBOOL = re.compile(r"(?<![\w'«])(?:Lean\.)?(?:ofReduceBool|reduceBool|ofReduceNat)(?![\w'»])")
TRUSTC = re.compile(r"(?<![\w'«])(?:Lean\.)?trustCompiler(?![\w'»])")
IMPL_BY = re.compile(r"\bimplemented_by\b")
EXTERN = re.compile(r"\bextern\b")
ATTR_CMD = re.compile(r"^[ \t]*attribute\s+\[([^\]]*)\]", re.M)
UNSAFE = re.compile(r"(?<![\w.'«])unsafe(?![\w'»])")
SETOPT = re.compile(r"(?<![\w'])set_option\s+([\w.]+)\s+(\S+)")
WEAK_OPTS = re.compile(r"^(debug\.|bootstrap\.|compiler\.check$|interpreter\.prefer_native$)")
REVIEW_OPTS = re.compile(r"^(allowUnsafeReducibility|quotPrecheck|genInjectivity)$")
CUSTOM = re.compile(r"^[ \t]*(?:@\[[^\]]*\]\s*)?(?:(?:scoped|local|private)\s+)*(macro_rules|macro|elab_rules|elab|"
                    r"syntax|notation|infixl|infixr|infix|prefix|postfix|declare_syntax_cat|binder_predicate)\b",
                    re.M)
# commands that run code when the file is elaborated: only at command position (not `.initialize`, «initialize»)
ENVMETA_CMD = re.compile(r"^[ \t]*(?:open\s[^\n]*?\sin\s+)?(?:@\[[^\]]*\]\s*)?(?:(?:private|protected|local|scoped)\s+)*"
                         r"(run_cmd|run_elab|run_meta|#eval|#exit|initialize|builtin_initialize)(?![\w'!?»])", re.M)
# metaprogramming API calls that change the environment (qualified uses such as Lean.modifyEnv count)
ENVMETA_API = re.compile(r"(?<![\w'«])(addDecl|addAndCompile|modifyEnv|setEnv|Environment\.addDeclCore|"
                         r"Kernel\.Environment)(?![\w'»])")
CLASSICAL = re.compile(r"(?<![\w'])Classical\.(choice|choose|epsilon|arbitrary|indefiniteDescription)(?![\w'])")
LOCAL_INST = re.compile(r"^[ \t]*attribute\s+\[(?:local\s+)?instance[^\]]*\]", re.M)
# trust-relevant terms inside the body of a custom-syntax command
HIDDEN_TERM = re.compile(r"(?<![\w'«])(sorry|sorryAx|admitGoal|native_decide|ofReduceBool|ofReduceNat|"
                         r"trustCompiler)(?![\w'»])")

DEF_KINDS = ("def", "abbrev", "instance", "structure", "class", "inductive", "opaque", "irreducible_def")
THM_KINDS = ("theorem", "lemma", "example")
IDENT = re.compile(r"[A-Za-z_À-῿℀-⅏\U0001d400-\U0001d7ff«][\w'!?.«»À-῿₀-₉ᵢ-ᵪ]*")


class _Lines:
    def __init__(self, code):
        self.starts = [0] + [m.end() for m in re.finditer(r"\n", code)]

    def __call__(self, pos):
        return bisect.bisect_right(self.starts, pos)


def _ctx(raw_lines, line, before=1, after=2):
    a = max(1, line - before)
    b = min(len(raw_lines), line + after)
    return "\n".join("%5d| %s" % (k, raw_lines[k - 1].rstrip()[:160]) for k in range(a, b + 1))


def refs_of(text):
    """Identifier tokens (for name-based reachability)."""
    return set(IDENT.findall(text))


def _custom_extents(code, ds):
    """(start, end, keyword) of each custom-syntax command; it ends at the next command or declaration head."""
    bounds = sorted({d["start"] for d in ds} | {m.start() for m in L.CMD0.finditer(code)} | {len(code)})
    out = []
    for m in CUSTOM.finditer(code):
        bi = bisect.bisect_right(bounds, m.start())
        end = bounds[bi] if bi < len(bounds) else len(code)
        out.append((m.start(), end, m.group(1)))
    return out


def scan_text(text, want_refs=False, context=True, strict=False):
    code, _ = L.strip(text)
    sorry_rx = SORRY_STRICT if strict else SORRY
    raw = text.split("\n")
    line_of = _Lines(code)
    ds = L.decls(code)
    findings = []

    def add(cat, line, decl=None, detail=""):
        lvl = "review" if strict and cat == "set_option_semantic" else FLAG[cat]
        show = context and (lvl in ("flag", "review") or (cat == "custom_syntax" and detail in (
            "macro", "macro_rules", "elab", "elab_rules", "syntax")))
        findings.append(dict(cat=cat, level=lvl, line=line, decl=(decl or {}).get("full", ""),
                             kind=(decl or {}).get("kind", ""), detail=detail,
                             context=_ctx(raw, line) if show else ""))

    customs = _custom_extents(code, ds)

    def in_custom(pos):
        return any(a <= pos < b for a, b, _ in customs)

    covered = []
    for d in ds:
        covered.append((d["start"], d["end"]))
        if d["kind"] == "axiom":
            add("axiom_decl", d["line"], d, d["type_part"].strip()[:200].replace("\n", " "))
        if d["kind"] == "opaque":
            add("opaque_decl", d["line"], d, "has value" if d["value"].strip() else "no value")
        if "unsafe" in d["mods"]:
            add("unsafe", d["line"], d, "unsafe modifier")
        if "noncomputable" in d["mods"]:
            add("noncomputable", d["line"], d)
        if IMPL_BY.search(d["attrs"]):
            add("implemented_by", d["line"], d, d["attrs"].strip()[:120])
        if EXTERN.search(d["attrs"]):
            add("extern", d["line"], d, d["attrs"].strip()[:120])
        body = d["body"]
        off = d["start"]
        tp_off = len(body) - len(d["type_part"]) - len(d["value"])
        for sm in sorry_rx.finditer(body):
            if not _is_sorry(body, sm, strict):
                continue
            if ANSWER_SORRY.search(body[max(0, sm.start() - 12):sm.end() + 2]):
                continue
            in_type = tp_off <= sm.start() < tp_off + len(d["type_part"])
            if in_type and d["kind"] not in ("structure", "class", "inductive"):
                cat = "sorry_in_type"
            elif d["kind"] in DEF_KINDS:
                cat = "sorry_in_def"
            else:
                cat = "sorry_in_proof"
            add(cat, line_of(off + sm.start()), d, sm.group(1))
        if d["kind"] in DEF_KINDS:
            for cm in CLASSICAL.finditer(body):
                add("classical_in_def", line_of(off + cm.start()), d, "Classical." + cm.group(1))
        if want_refs:
            d["refs"] = refs_of(d["type_part"] + " " + d["value"])
    # whole-file probes
    for rx, cat in ((NATIVE, "native_decide"), (REDUCEBOOL, "reduce_bool"), (TRUSTC, "trust_compiler"),
                    (SORRY_AX, "sorry_ax")):
        for mm in rx.finditer(code):
            if cat != "native_decide" and in_custom(mm.start()):
                continue  # reported once as macro_hides_term
            add(cat, line_of(mm.start()), _decl_at(ds, mm.start()), mm.group(0))
    for am in ATTR_CMD.finditer(code):
        inner = am.group(1)
        if IMPL_BY.search(inner):
            add("implemented_by", line_of(am.start()), None, am.group(0).strip()[:120])
        if EXTERN.search(inner):
            add("extern", line_of(am.start()), None, am.group(0).strip()[:120])
    for mm in UNSAFE.finditer(code):
        d = _decl_at(ds, mm.start())
        if d is not None and "unsafe" in d["mods"] and mm.start() < d["start"] + len(d["attrs"]) + 40:
            continue  # already reported as modifier
        add("unsafe", line_of(mm.start()), d, "unsafe term/block")
    for mm in SETOPT.finditer(code):
        opt = mm.group(1)
        if WEAK_OPTS.match(opt):
            add("set_option_weakening", line_of(mm.start()), _decl_at(ds, mm.start()), "%s %s" % (opt, mm.group(2)))
        elif REVIEW_OPTS.match(opt):
            add("set_option_review", line_of(mm.start()), _decl_at(ds, mm.start()), "%s %s" % (opt, mm.group(2)))
        elif opt in ("autoImplicit", "relaxedAutoImplicit") and mm.group(2) == "true":
            add("set_option_semantic", line_of(mm.start()), _decl_at(ds, mm.start()), "%s %s" % (opt, mm.group(2)))
    for a, b, kw in customs:
        add("custom_syntax", line_of(a), _decl_at(ds, a), kw)
        hm = HIDDEN_TERM.search(code, a, b)
        if hm:
            add("macro_hides_term", line_of(a), _decl_at(ds, a), "%s body contains %s" % (kw, hm.group(1)))
    for rx in (ENVMETA_CMD, ENVMETA_API):
        for mm in rx.finditer(code):
            add("env_meta_cmd", line_of(mm.start(1)), _decl_at(ds, mm.start(1)), mm.group(1))
    if strict:
        for mm in INCLUDE_CMD.finditer(code):
            add("include_cmd", line_of(mm.start()), _decl_at(ds, mm.start()), mm.group(0).strip()[:80])
    for mm in LOCAL_INST.finditer(code):
        add("local_instance_attr", line_of(mm.start()), None, mm.group(0).strip()[:80])
    imps = L.imports(code)
    for im in imps:
        if im == "Lean" or im.startswith("Lean.") or im.startswith("Qq") or im.startswith("Mathlib.Tactic.Linter"):
            add("import_lean_meta", 1, None, im)
            break
    # sorry outside recognized declarations (not inside a custom-syntax body, reported above)
    for sm in sorry_rx.finditer(code):
        if not _is_sorry(code, sm, strict) or in_custom(sm.start()):
            continue
        if not any(a <= sm.start() < b for a, b in covered):
            add("sorry_toplevel", line_of(sm.start()), None, sm.group(1))
    decl_out = [dict(kind=d["kind"], full=d["full"], name=d["name"], line=d["line"], end_line=d["end_line"],
                     attrs=d["attrs"].strip()[:200], **({"refs": d["refs"]} if want_refs else {})) for d in ds]
    # one finding per rule and line (e.g. `run_cmd ... modifyEnv` on one line is one env_meta_cmd finding)
    seen, uniq = set(), []
    for f in findings:
        key = (f["cat"], f["line"])
        if key not in seen:
            seen.add(key)
            uniq.append(f)
    findings = sorted(uniq, key=lambda f: (f["line"], f["cat"]))
    return dict(imports=imps, decls=decl_out, findings=findings)


def _decl_at(ds, pos):
    for d in ds:
        if d["start"] <= pos < d["end"]:
            return d
    return None
