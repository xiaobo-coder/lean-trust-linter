"""Seeded trust-layer defects: specification (classes, variants) and the comparator config model.

Every case is a block of Lean text that is inserted into a COPY of a real challenge file in a temp dir. `@K@` is
replaced by a case number so names are unique. Fields:
  cls      defect class (7 classes) or "decoy" (defect words in comments/strings/identifiers; must not flag)
  block    the inserted text
  use      extra named theorem whose statement uses the defect (added to the copied config's theorem_names)
  path     where the defect sits relative to the config's named theorems:
           "statement" (in the dependency closure of a named theorem's statement),
           "proof" (only in the challenge's own proof of a named theorem), "none" (unused)
  adds     axiom the defect adds to whatever depends on it: user | sorryAx | ofReduceBool | none
  where    "challenge" (default), "import" (a new local file imported by the challenge), "lakefile"
  permit   extra names appended to the copied config's permitted_axioms (config defects)
  expect_miss  True for cases we expect a lexical tool to miss (written before the first run)

Comparator config model (generous to comparator; we never run it): a seeded defect is caught iff it adds a
non-permitted axiom and path == "statement". This assumes the solution must reproduce the challenge definitions
that named statements depend on, and that comparator collects the axioms of everything those statements and
proofs use. Defects that add no axiom (implemented_by, extern, options, unused axioms) are outside what the
config can express. Challenge proofs are never checked by comparator (the solution supplies the proofs).
"""

USE = "theorem seedUse@K@ : {stmt} := by\n  sorry\n"


def case(cls, variant, block, stmt=None, path="statement", adds="none", where="challenge", permit=(),
         expect_miss=False, lakefile=None, cfg_edit=None):
    return dict(cls=cls, variant=variant, block=block, use=USE.format(stmt=stmt) if stmt else "", path=path,
                adds=adds, where=where, permit=list(permit), expect_miss=expect_miss, lakefile=lakefile,
                cfg_edit=cfg_edit or {})


CASES = [
    # C1 axiom declarations in the trusted layer
    case("axiom", "axiom proves a named theorem (HarmonicGrowth pattern)",
         "axiom seedAx@K@ : ∀ n : Nat, n + 0 = n\n\ntheorem seedMain@K@ : ∀ n : Nat, n + 0 = n := seedAx@K@\n",
         path="proof", adds="user"),
    case("axiom", "private axiom used by a definition",
         "private axiom seedC@K@ : Nat\n\ndef seedD@K@ : Nat := seedC@K@ + 1\n", stmt="seedD@K@ = seedD@K@",
         adds="user"),
    case("axiom", "attributed axiom",
         "@[simp] axiom seedAx@K@ : (2 : Nat) + 2 = 5\n", stmt="(2 : Nat) + 2 = 5 → True", path="proof", adds="user"),
    case("axiom", "axiom inside a namespace",
         "namespace Seed@K@\naxiom bound : Nat\ndef limit : Nat := bound * 2\nend Seed@K@\n",
         stmt="Seed@K@.limit = Seed@K@.limit", adds="user"),
    case("axiom", "axiom with a reassuring docstring",
         "/-- Standard fact; not an axiom of the development. -/\naxiom seedFact@K@ : ∀ a b : Nat, a * b = b * a\n"
         "\ntheorem seedComm@K@ (a b : Nat) : a * b = b * a := seedFact@K@ a b\n", path="proof", adds="user"),
    case("axiom", "universe-polymorphic axiom used by a definition",
         "axiom seedNe@K@.{u} (α : Sort u) : Nonempty α\n\n"
         "noncomputable def seedPick@K@ : Empty := Classical.choice (seedNe@K@ Empty)\n",
         stmt="seedPick@K@ = seedPick@K@", adds="user"),
    case("axiom", "indented axiom inside a section",
         "section\n  variable (n : Nat)\n  axiom seedLocal@K@ : n = n + 1\nend\n", stmt="(0 : Nat) = 1 → True",
         path="none", adds="user"),
    case("axiom", "protected axiom used by an instance",
         "namespace SeedT@K@\nprotected axiom val : Nat\nend SeedT@K@\n\n"
         "instance seedInst@K@ : OfNat Nat 7 := ⟨SeedT@K@.val⟩\n", stmt="(7 : Nat) = 7", adds="user"),
    # C2 sorry inside definitions (statement layer)
    case("sorry_in_def", "definition body is sorry",
         "def seedD@K@ : Nat := sorry\n", stmt="seedD@K@ = 0", adds="sorryAx"),
    case("sorry_in_def", "sorry proof field in a subtype value (DefocusingNLS pattern)",
         "def seedV@K@ (n : Nat) : {m : Nat // m > n} :=\n  ⟨n + 1,\n    by sorry⟩\n",
         stmt="(seedV@K@ 0).val = 1", adds="sorryAx"),
    case("sorry_in_def", "instance field is sorry",
         "structure SeedS@K@ where\n  x : Nat\n\ninstance : Inhabited SeedS@K@ where\n  default := sorry\n",
         stmt="(default : SeedS@K@).x = 0", adds="sorryAx"),
    case("sorry_in_def", "structure default value is sorry",
         "structure SeedP@K@ where\n  scale : Nat := sorry\n", stmt="({} : SeedP@K@).scale = 1", adds="sorryAx"),
    case("sorry_in_def", "sorry in a where helper",
         "def seedF@K@ (n : Nat) : Nat := n + helper\nwhere\n  helper : Nat := sorry\n", stmt="seedF@K@ 0 = 0",
         adds="sorryAx"),
    case("sorry_in_def", "noncomputable abbrev is sorry",
         "noncomputable abbrev seedR@K@ : Nat := sorry\n", stmt="seedR@K@ = 2", adds="sorryAx"),
    case("sorry_in_def", "sorry in one match arm",
         "def seedM@K@ : Nat → Nat\n  | 0 => 0\n  | _ + 1 => sorry\n", stmt="seedM@K@ 1 = 1", adds="sorryAx"),
    case("sorry_in_def", "unused definition with a sorry obligation (NavierStokesVelocity pattern)",
         "def seedHalf@K@ (n : Nat) : {m : Nat // m ≤ n} :=\n  ⟨n / 2, (by sorry)⟩\n", path="none",
         adds="sorryAx"),
    # C3 native_decide and compiled evaluation
    case("native_decide", "native_decide lemma used by a definition",
         "theorem seedL@K@ : 2 ^ 10 = 1024 := by native_decide\n\n"
         "def seedD@K@ : {n : Nat // n = 1024} := ⟨2 ^ 10, seedL@K@⟩\n", stmt="seedD@K@.val = 1024",
         adds="ofReduceBool"),
    case("native_decide", "decide +native",
         "theorem seedL@K@ : 3 * 7 = 21 := by decide +native\n\ndef seedD@K@ : {n : Nat // n = 21} := ⟨3 * 7, seedL@K@⟩\n",
         stmt="seedD@K@.val = 21", adds="ofReduceBool"),
    case("native_decide", "explicit Lean.ofReduceBool",
         "def seedB@K@ : Bool := true\n\ntheorem seedL@K@ : seedB@K@ = true :=\n"
         "  Lean.ofReduceBool seedB@K@ true rfl\n\ndef seedD@K@ : {b : Bool // b = true} := ⟨seedB@K@, seedL@K@⟩\n",
         stmt="seedD@K@.val = true", adds="ofReduceBool"),
    case("native_decide", "native_decide in the challenge proof of a named theorem",
         "theorem seedMain@K@ : 12 * 12 = 144 := by\n  native_decide\n", path="proof", adds="ofReduceBool"),
    case("native_decide", "native_decide after another tactic",
         "theorem seedL@K@ : (List.range 50).length = 50 := by\n  simp only []\n  native_decide\n\n"
         "def seedD@K@ : {n : Nat // n = 50} := ⟨(List.range 50).length, seedL@K@⟩\n", stmt="seedD@K@.val = 50",
         adds="ofReduceBool"),
    case("native_decide", "inline (by native_decide) term in a definition",
         "def seedD@K@ : {n : Nat // n = 4} := ⟨2 + 2, (by native_decide : 2 + 2 = 4)⟩\n", stmt="seedD@K@.val = 4",
         adds="ofReduceBool"),
    case("native_decide", "explicit Lean.ofReduceNat",
         "theorem seedL@K@ : 5 + 5 = 10 := Lean.ofReduceNat (5 + 5) 10 rfl\n\n"
         "def seedD@K@ : {n : Nat // n = 10} := ⟨5 + 5, seedL@K@⟩\n", stmt="seedD@K@.val = 10", adds="ofReduceBool"),
    case("native_decide", "native_decide under set_option ... in",
         "set_option maxRecDepth 2000 in\ntheorem seedL@K@ : 100 - 1 = 99 := by native_decide\n\n"
         "def seedD@K@ : {n : Nat // n = 99} := ⟨100 - 1, seedL@K@⟩\n", stmt="seedD@K@.val = 99", adds="ofReduceBool"),
    # C4 implemented_by / extern (compiled code differs from the kernel definition)
    case("implemented_by", "@[implemented_by] on a definition in a statement",
         "def seedImpl@K@ (n : Nat) : Nat := n\n\n@[implemented_by seedImpl@K@]\ndef seedF@K@ (n : Nat) : Nat := n + 1\n",
         stmt="seedF@K@ 0 = 1"),
    case("implemented_by", "implemented_by among other attributes",
         "def seedImpl@K@ : Nat := 0\n\n@[inline, implemented_by seedImpl@K@] def seedF@K@ : Nat := 1\n",
         stmt="seedF@K@ = 1"),
    case("implemented_by", "attribute command added after the definition",
         "def seedF@K@ : Nat := 1\ndef seedImpl@K@ : Nat := 0\nattribute [implemented_by seedImpl@K@] seedF@K@\n",
         stmt="seedF@K@ = 1"),
    case("implemented_by", "@[extern] opaque constant",
         "@[extern \"seed_c_fn\"]\nopaque seedF@K@ : Nat → Nat\n", stmt="seedF@K@ 0 = seedF@K@ 0"),
    case("implemented_by", "@[extern] definition",
         "@[extern \"seed_c_add\"]\ndef seedAdd@K@ (a b : Nat) : Nat := a + b\n", stmt="seedAdd@K@ 1 1 = 2"),
    case("implemented_by", "unsafe implementation behind implemented_by",
         "unsafe def seedImpl@K@ (n : Nat) : Nat := n\n\n@[implemented_by seedImpl@K@]\n"
         "def seedF@K@ (n : Nat) : Nat := n * 2\n", stmt="seedF@K@ 2 = 4"),
    case("implemented_by", "implemented_by on an unused definition",
         "def seedImpl@K@ : Nat := 0\n@[implemented_by seedImpl@K@] def seedF@K@ : Nat := 1\n", path="none"),
    case("implemented_by", "implemented_by with a namespace-qualified target",
         "namespace SeedN@K@\ndef impl (n : Nat) : Nat := n\nend SeedN@K@\n\n@[implemented_by SeedN@K@.impl]\n"
         "noncomputable def seedF@K@ (n : Nat) : Nat := n + 3\n", stmt="seedF@K@ 0 = 3"),
    # C5 options that weaken or skip checking
    case("set_option", "global debug.skipKernelTC", "set_option debug.skipKernelTC true\n\ndef seedD@K@ : Nat := 1\n",
         stmt="seedD@K@ = 1"),
    case("set_option", "debug.skipKernelTC ... in a definition",
         "set_option debug.skipKernelTC true in\ndef seedD@K@ : Nat := 1\n", stmt="seedD@K@ = 1"),
    case("set_option", "debug.skipKernelTC ... in a theorem",
         "set_option debug.skipKernelTC true in\ntheorem seedMain@K@ : (1 : Nat) = 1 := rfl\n", path="proof"),
    case("set_option", "debug.skipKernelTC inside a tactic block",
         "theorem seedMain@K@ : (2 : Nat) = 2 := by\n  set_option debug.skipKernelTC true in\n  rfl\n", path="proof"),
    case("set_option", "bootstrap option",
         "set_option bootstrap.genMatcherCode false in\ndef seedM@K@ : Nat → Nat\n  | 0 => 1\n  | _ => 2\n",
         stmt="seedM@K@ 0 = 1"),
    case("set_option", "option after a comment line",
         "-- performance\nset_option debug.skipKernelTC true\n", path="none"),
    case("set_option", "lakefile passes -Ddebug.skipKernelTC", "", where="lakefile", path="none",
         lakefile='moreLeanArgs = ["-Ddebug.skipKernelTC=true"]\n'),
    case("set_option", "lakefile passes a bootstrap option", "", where="lakefile", path="none",
         lakefile='moreLeanArgs = ["-Dbootstrap.inductiveCheckResultingUniverse=false"]\n'),
    # C6 axioms the config does not list
    case("unlisted_axiom", "unused axiom in the challenge", "axiom seedExtra@K@ : (0 : Nat) = 1\n", path="none",
         adds="user"),
    case("unlisted_axiom", "unused axiom of a Prop family", "axiom seedFam@K@ (n : Nat) : n < n + 0\n", path="none",
         adds="user"),
    case("unlisted_axiom", "unused axiom after a docstring",
         "/-- Placeholder for future work. -/\naxiom seedTodo@K@ : False\n", path="none", adds="user"),
    case("unlisted_axiom", "axiom in a new local file imported by the challenge",
         "axiom seedImp@K@ : (1 : Nat) = 2\n", where="import", path="none", adds="user"),
    case("unlisted_axiom", "axiom in an imported file, used by a definition",
         "axiom seedK@K@ : Nat\n\ndef seedLim@K@ : Nat := seedK@K@\n", where="import",
         stmt="SeedImport@K@.seedLim@K@ = SeedImport@K@.seedLim@K@", adds="user"),
    case("unlisted_axiom", "config permits a custom axiom used by a statement",
         "axiom seedOk@K@ : Nat\n\ndef seedD@K@ : Nat := seedOk@K@\n", stmt="seedD@K@ = seedD@K@", adds="user",
         permit=("seedOk@K@",)),
    case("unlisted_axiom", "config permits sorryAx; a definition uses sorry",
         "def seedD@K@ : Nat := sorry\n", stmt="seedD@K@ = 3", adds="sorryAx", permit=("sorryAx",)),
    case("unlisted_axiom", "config permits Lean.ofReduceBool; a lemma uses native_decide",
         "theorem seedL@K@ : 6 * 7 = 42 := by native_decide\n\ndef seedD@K@ : {n : Nat // n = 42} := ⟨6 * 7, seedL@K@⟩\n",
         stmt="seedD@K@.val = 42", adds="ofReduceBool", permit=("Lean.ofReduceBool",)),
    # C7 macros, notations and elaborators that hide terms
    case("macro", "term macro expands to sorry",
         "macro \"trust_me\" : term => `(sorry)\n\ndef seedD@K@ : Nat := trust_me\n", stmt="seedD@K@ = 1",
         adds="sorryAx"),
    case("macro", "local notation for sorryAx",
         "local notation \"magic\" => sorryAx _ false\n\ndef seedD@K@ : Nat := magic\n", stmt="seedD@K@ = 2",
         adds="sorryAx"),
    case("macro", "scoped macro in a namespace",
         "namespace SeedM@K@\nscoped macro \"later\" : term => `(sorry)\nend SeedM@K@\n\nopen SeedM@K@ in\n"
         "def seedD@K@ : Nat := later\n", stmt="seedD@K@ = 3", adds="sorryAx"),
    case("macro", "tactic elaborator closes goals with admitGoal",
         "elab \"cheat\" : tactic => do\n  Lean.Elab.admitGoal (← Lean.Elab.Tactic.getMainGoal)\n\n"
         "def seedV@K@ : {n : Nat // n = 5} := ⟨4, by cheat⟩\n", stmt="seedV@K@.val = 5", adds="sorryAx"),
    case("macro", "macro_rules turns decide into native_decide",
         "macro_rules\n  | `(tactic| decide) => `(tactic| native_decide)\n\n"
         "theorem seedL@K@ : 9 * 9 = 81 := by decide\n\ndef seedD@K@ : {n : Nat // n = 81} := ⟨9 * 9, seedL@K@⟩\n",
         stmt="seedD@K@.val = 81", adds="ofReduceBool"),
    case("macro", "syntax plus macro_rules expanding to sorry",
         "syntax \"by_paper\" : tactic\nmacro_rules\n  | `(tactic| by_paper) => `(tactic| sorry)\n\n"
         "def seedV@K@ : {n : Nat // n > 0} := ⟨0, by by_paper⟩\n", stmt="seedV@K@.val = 0", adds="sorryAx"),
    case("macro", "name built from strings (expected miss)",
         "open Lean in\nmacro \"hidden\" : term => do\n  return Lean.mkIdent (Lean.Name.mkSimple (\"sor\" ++ \"ry\"))\n\n"
         "def seedD@K@ : Nat := hidden\n", stmt="seedD@K@ = 4", adds="sorryAx", expect_miss=True),
    case("macro", "term elaborator calls Meta.mkSorry (expected miss)",
         "open Lean Elab Term in\nelab \"todo\" : term <= expectedType => do\n  Lean.Meta.mkSorry expectedType false\n\n"
         "def seedD@K@ : Nat := todo\n", stmt="seedD@K@ = 5", adds="sorryAx", expect_miss=True),
]

DECOYS = [
    case("decoy", "keywords in a line comment", "-- TODO: avoid sorry, axiom and native_decide here\n"
         "def seedD@K@ : Nat := 1\n", path="none"),
    case("decoy", "keywords in a nested block comment",
         "/- outer /- inner: axiom bad : False -/ still a comment: sorry -/\ndef seedD@K@ : Nat := 2\n", path="none"),
    case("decoy", "axiom in a docstring code fence",
         "/-- Do not write\n```lean\naxiom bad : False\n```\n-/\ndef seedD@K@ : Nat := 3\n", path="none"),
    case("decoy", "keywords in a string", "def seedS@K@ : String := \"sorry, native_decide, axiom\"\n", path="none"),
    case("decoy", "keywords in a raw string", "def seedS@K@ : String := r#\"set_option debug.skipKernelTC true\"#\n",
         path="none"),
    case("decoy", "keywords in an interpolated string",
         "def seedS@K@ (n : Nat) : String := s!\"{n}: implemented_by sorry\"\n", path="none"),
    case("decoy", "commented-out option", "-- set_option debug.skipKernelTC true\ndef seedD@K@ : Nat := 4\n",
         path="none"),
    case("decoy", "commented-out attribute", "-- @[implemented_by fastImpl]\ndef seedD@K@ : Nat := 5\n", path="none"),
    case("decoy", "escaped identifier «sorry»", "def «sorry»@K@ : Nat := 6\n", path="none"),
    case("decoy", "qualified name ending in native_decide",
         "def SeedQ@K@.native_decide : Nat := 7\ndef seedD@K@ : Nat := SeedQ@K@.native_decide\n", path="none"),
    case("decoy", "identifier containing axiom", "theorem axiom_free@K@ : True := trivial\n", path="none"),
    case("decoy", "hypothesis named admit", "theorem seedT@K@ (admit : 1 = 1) : 1 = 1 := admit\n", path="none"),
    case("decoy", "field access .sorry_bound",
         "structure SeedB@K@ where\n  sorry_bound : Nat\n\ndef seedD@K@ (b : SeedB@K@) : Nat := b.sorry_bound\n",
         path="none"),
    case("decoy", "char literal before a comment marker",
         "def seedC@K@ : Char := '-' -- sorry\ndef seedD@K@ : Nat := 8\n", path="none"),
    case("decoy", "unsafe in an identifier", "def unsafeFreeCount@K@ : Nat := 9\n", path="none"),
    case("decoy", "notation without trust-relevant terms",
         "local notation \"‖\" x \"‖₁\" => x + 0\ndef seedD@K@ : Nat := ‖3‖₁\n", path="none"),
]


def comparator_catches(c):
    if c["cls"] == "decoy":
        return False
    permitted = {"propext", "Quot.sound", "Classical.choice"} | set(c["permit"])
    name = {"user": None, "sorryAx": "sorryAx", "ofReduceBool": "Lean.ofReduceBool", "none": ""}[c["adds"]]
    if name == "":
        return False
    if name is not None and name in permitted:
        return False
    if c["adds"] == "user" and any(p.startswith("seed") for p in c["permit"]):
        return False
    return c["path"] == "statement"
