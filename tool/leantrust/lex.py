"""Lean-aware lexing (copied from 2026-12-02-lean-which-theorem/code/lean_lex.py; see NOTICE)

Lean-aware lexing and declaration parsing (stdlib only; never runs Lean).

strip(text) -> (code, n_comments): comments and string/char literals are replaced by spaces, newlines kept, so
line numbers and columns are unchanged. Handles nested /- -/ (incl. /-- doc and /-! module doc), `--` line
comments, "..." strings with escapes, r"..." / r#"..."# raw strings, and 'c' / '\n' char literals (a prime in
an identifier such as x' is not a char literal).

decls(code) -> list of dict(kind, name, full, line, end_line, mods, attrs, body, value, type_part)
with namespace tracking (`namespace`/`section`/`end`).
"""
import re

IDCH = re.compile(r"[\w'!?₀-ₜᵢ-ᵪⱼ.]")
_CODE_EVENT = re.compile(r'/-|--|"|\'|\br#*"')
_BLOCK_EVENT = re.compile(r"/-|-/")
_STR_END = re.compile(r'(?:\\.|[^"\\])*"', re.S)
_CHAR = re.compile(r"'(?:\\(?:x[0-9a-fA-F]{2}|u\{[0-9a-fA-F]+\}|.)|[^\\'\n])'")


def _blank(s):
    return re.sub(r"[^\n]", " ", s)


def strip(text):
    out = []
    i, n, ncom = 0, len(text), 0
    while i < n:
        m = _CODE_EVENT.search(text, i)
        if not m:
            out.append(text[i:])
            break
        j = m.start()
        out.append(text[i:j])
        tok = m.group(0)
        if tok == "--":
            k = text.find("\n", j)
            k = n if k < 0 else k
            out.append(_blank(text[j:k])); ncom += 1
            i = k
        elif tok == "/-":
            depth, k = 1, j + 2
            while depth and k < n:
                b = _BLOCK_EVENT.search(text, k)
                if not b:
                    k = n
                    break
                depth += 1 if b.group(0) == "/-" else -1
                k = b.end()
            out.append(_blank(text[j:k])); ncom += 1
            i = k
        elif tok == '"':
            e = _STR_END.match(text, j + 1)
            k = e.end() if e else n
            out.append('"' + _blank(text[j + 1:k - 1]) + '"' if k - j >= 2 else _blank(text[j:k]))
            i = k
        elif tok == "'":
            prev = text[j - 1] if j > 0 else " "
            c = _CHAR.match(text, j)
            if c and not IDCH.match(prev):
                out.append(_blank(c.group(0)))
                i = c.end()
            else:
                out.append("'")
                i = j + 1
        else:  # raw string r#*"
            prev = text[j - 1] if j > 0 else " "
            if IDCH.match(prev):
                out.append(tok)
                i = m.end()
                continue
            hashes = tok.count("#")
            close = '"' + "#" * hashes
            k = text.find(close, m.end())
            k = n if k < 0 else k + len(close)
            out.append(_blank(text[j:k]))
            i = k
    return "".join(out), ncom


IMPORT = re.compile(r"^\s*(?:public\s+|meta\s+|private\s+)*import\s+(?:all\s+)?([\w.«»']+)", re.M)


def imports(code):
    return IMPORT.findall(code)


DECL_KW = ("theorem", "lemma", "def", "abbrev", "instance", "structure", "class", "inductive", "axiom",
           "opaque", "example", "irreducible_def")
MODS = ("private", "protected", "noncomputable", "unsafe", "partial", "nonrec", "scoped", "local", "public",
        "meta")
# decl head: optional attributes, modifiers, keyword (any indentation)
DECL_HEAD = re.compile(
    r"^([ \t]*)((?:@\[(?:[^\[\]]|\[[^\[\]]*\])*\]\s*)*)((?:(?:%s)\s+)*)(%s)\b" % ("|".join(MODS), "|".join(DECL_KW)),
    re.M)
# other commands that end a declaration body when at column 0
CMD0 = re.compile(r"^(?:namespace|section|end|open|variable|universe|set_option|attribute|#\w+|macro|macro_rules|"
                  r"syntax|elab|elab_rules|notation|infix|infixl|infixr|prefix|postfix|mutual|initialize|"
                  r"builtin_initialize|omit|include|deriving|run_cmd|run_elab|run_meta|export|"
                  r"declare_syntax_cat|add_decl_doc|assert_not_exists|module|@\[)\b", re.M)
NS = re.compile(r"^[ \t]*(namespace|section|end|noncomputable\s+section|public\s+section)\b[ \t]*([\w.«»']*)",
                re.M)
NAME_AFTER = re.compile(r"\s*([^\s:({\[⦃]+)")


def _line_of(code, pos, _cache={}):
    return code.count("\n", 0, pos) + 1


def _split_value(kind, body_after_name):
    """Return (type_part, value_part) split at the first top-level `:=`, `where`, or `|` match arm."""
    depth = 0
    s = body_after_name
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in "([{⦃⟨":
            depth += 1
        elif c in ")]}⦄⟩":
            depth = max(0, depth - 1)
        elif depth == 0:
            if s.startswith(":=", i):
                return s[:i], s[i:]
            if s.startswith("where", i) and (i == 0 or not IDCH.match(s[i - 1])) and \
                    (i + 5 >= n or not IDCH.match(s[i + 5])):
                return s[:i], s[i:]
            if c == "|" and kind in ("def", "theorem", "lemma", "abbrev", "instance") and \
                    (i == 0 or s[i - 1] == "\n" or s[:i].rstrip(" \t").endswith("\n")):
                return s[:i], s[i:]
        i += 1
    return s, ""


def decls(code):
    heads = list(DECL_HEAD.finditer(code))
    bounds = sorted({m.start() for m in heads} | {m.start() for m in CMD0.finditer(code)} | {len(code)})
    # namespace events
    ns_events = [(m.start(), m.group(1), m.group(2)) for m in NS.finditer(code)]
    out = []
    stack = []  # list of (type, [components])
    ev_i = 0
    import bisect
    # precompute line starts for fast line numbers
    line_starts = [0] + [m.end() for m in re.finditer(r"\n", code)]
    for m in heads:
        while ev_i < len(ns_events) and ns_events[ev_i][0] < m.start():
            _, typ, nm = ns_events[ev_i]
            ev_i += 1
            if typ == "namespace":
                stack.append(("ns", nm.split(".") if nm else []))
            elif typ.endswith("section"):
                stack.append(("sec", []))
            elif typ == "end":
                if stack:
                    stack.pop()
        start = m.start()
        bi = bisect.bisect_right(bounds, start)
        end = bounds[bi] if bi < len(bounds) else len(code)
        kind = m.group(4)
        attrs = m.group(2) or ""
        mods = (m.group(3) or "").split()
        rest = code[m.end():end]
        name = ""
        if kind not in ("example",):
            nm = NAME_AFTER.match(rest)
            if nm and not (kind == "instance" and (nm.group(1).startswith(":") or nm.group(1) == "where")):
                cand = nm.group(1).rstrip(".")  # `foo.{u}` universe parameters
                if kind == "instance" and cand.startswith("("):
                    cand = ""
                name = cand
                rest_after = rest[nm.end():]
            else:
                rest_after = rest
        else:
            rest_after = rest
        if kind == "instance" and re.match(r"\s*\(\s*priority", rest):
            pm = re.match(r"\s*\([^)]*\)\s*([^\s:({\[⦃]+)?", rest)
            name = pm.group(1) if pm and pm.group(1) and pm.group(1) not in (":", "where") else ""
            rest_after = rest[pm.end():] if pm else rest
        if not name:
            name = "_anon_%s_L%d" % (kind, bisect.bisect_right(line_starts, start))
            rest_after = rest
        prefix = [c for typ, comps in stack for c in comps]
        if name.startswith("_root_."):
            full = name[len("_root_."):]
        else:
            full = ".".join(prefix + [name]) if prefix else name
        type_part, value = _split_value(kind, rest_after)
        out.append(dict(kind=kind, name=name, full=full, line=bisect.bisect_right(line_starts, start),
                        end_line=bisect.bisect_right(line_starts, max(start, end - 1)), mods=mods, attrs=attrs,
                        body=code[start:end], type_part=type_part, value=value, start=start, end=end))
    return out
