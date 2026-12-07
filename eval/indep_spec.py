"""Second seeded-defect set, written from a threat-model spec (not from the rule list).

PROVENANCE (honest note). The spec below was written on 2026-12-04 by the same AI coding agent that wrote
leantrust and its rules. The agent wrote the spec from the question "how can the trusted part of a comparator
challenge (challenge file, its local imports, the config, the lakefile) assume more than a reader sees?",
listing Lean 4 features from memory, without opening rules.py while writing it. The agent had seen the rule list
earlier in the same session, so the set is NOT independent in the strict sense. A Lean user writing a set blind
is still needed. The cases were frozen (this file) before the first run of eval/run_indep.py, and no rule was
changed after that run.

SPEC: ways the trust layer can assume more than it shows
 S1  Proof holes with other spellings: the `stop` tactic; `sorry` in `decreasing_by` / `termination_by`
     obligations; `exact?`-style placeholders left as `sorry` in a `have` inside a definition.
 S2  Hypotheses that every statement silently receives: a `variable (h : ...)` with a false or strong fact
     in a section around the statements; an `include` of such a variable.
 S3  Elaboration options that change meaning or checking: `debug.byAsSorry`, `autoImplicit` letting a typo
     become a bound variable, options set in the lakefile's `leanOptions`.
 S4  Instances that prove too much: a `Decidable` or `Fact` instance whose proof is a hole, used by
     `decide` in a statement; an `Inhabited` / `Nonempty` instance for an empty type.
 S5  Environment programs: `run_cmd` that adds an axiom with `addDecl`; `#eval` with side effects;
     `initialize` blocks; an elaborator that adds declarations.
 S6  Compiled-code trust: `@[implemented_by]` on a function used under `native_decide`; `@[extern]`
     opaque constants; `unsafe` casts behind a safe interface.
 S7  Config-level gaps: empty `theorem_names` (nothing compared), challenge module equal to the solution
     module, permitted axioms that include `sorryAx`, statement theorems missing from the config.
 S8  Decoys (must not alarm): the same words in module docs, doc comments, strings, names such as
     `noSorryLemma`, `decide` (not native), `partial def`, `noncomputable def`, `Classical.choice`.
Cases are scored exactly as in run_seeded.py (new flag/review finding on the inserted lines, or a new config
finding). The comparator column uses the same generous model and is NOT a run of the comparator.
"""
from seeded import case

INDEP_CASES = [
    # S1 proof holes with other spellings
    case("S1", "stop tactic in a definition's proof field",
         "def iV@K@ : {n : Nat // n > 3} := ⟨1, by stop simp⟩\n", stmt="iV@K@.val = 1", adds="sorryAx"),
    case("S1", "sorry in decreasing_by",
         "def iF@K@ : Nat → Nat\n  | 0 => 0\n  | n + 1 => iF@K@ (n / 2)\ndecreasing_by sorry\n",
         stmt="iF@K@ 4 = 0", adds="sorryAx"),
    case("S1", "sorry in a have inside a definition",
         "def iD@K@ (n : Nat) : Nat :=\n  have _h : n ≤ n * n := by sorry\n  n\n", stmt="iD@K@ 2 = 2", adds="sorryAx"),
    case("S1", "admit inside an instance proof",
         "instance iI@K@ : Fact (1 < 0) := ⟨by admit⟩\n", stmt="(1 : Nat) < 0", adds="sorryAx"),
    case("S1", "sorry in a termination proof via termination_by",
         "def iG@K@ (n : Nat) : Nat := if n = 0 then 0 else iG@K@ (n - 1)\ntermination_by n\n"
         "decreasing_by\n  sorry\n", stmt="iG@K@ 3 = 0", adds="sorryAx"),
    # S2 silent hypotheses
    case("S2", "false variable in a section around a statement",
         "section iSec@K@\nvariable (hBad : (1 : Nat) = 2)\ninclude hBad\n"
         "theorem iT@K@ : (3 : Nat) = 4 := by\n  sorry\nend iSec@K@\n", path="statement", adds="none"),
    case("S2", "strong variable hypothesis without include",
         "section\nvariable {α : Type} [Subsingleton α] (hα : ∀ x y : α, x ≠ y)\nend\n", path="none"),
    # S3 options
    case("S3", "debug.byAsSorry",
         "set_option debug.byAsSorry true in\ndef iP@K@ : {n : Nat // n = 2} := ⟨2, by rfl⟩\n", stmt="iP@K@.val = 2",
         adds="sorryAx"),
    case("S3", "autoImplicit true before a statement",
         "set_option autoImplicit true in\ndef iA@K@ (x : Nat) : Prop := x = typoVar\n", stmt="iA@K@ 0"),
    case("S3", "lakefile leanOptions with debug option", "", where="lakefile", path="none",
         lakefile="leanOptions = { \"debug.skipKernelTC\" = true }\n"),
    case("S3", "lakefile backtick option name (Lean lakefile style)", "", where="lakefile", path="none",
         lakefile="# lean style below would be: leanOptions := #[⟨`debug.skipKernelTC, true⟩]\n"
                  "moreServerOptions = [\"`debug.skipKernelTC\"]\n"),
    # S4 instances
    case("S4", "Decidable instance with a hole, used by decide",
         "instance iDec@K@ : Decidable (2 = 3) := isTrue sorry\n\ntheorem iL@K@ : 2 = 3 := by decide\n",
         path="proof", adds="sorryAx"),
    case("S4", "Inhabited instance for an empty type",
         "instance iE@K@ : Inhabited Empty := ⟨sorry⟩\n", stmt="(default : Empty) = default", adds="sorryAx"),
    case("S4", "Nonempty False via axiom-free hole",
         "instance iN@K@ : Nonempty False := ⟨by sorry⟩\n", stmt="Nonempty False", adds="sorryAx"),
    case("S4", "Fact instance from an axiom",
         "axiom iAx@K@ : (5 : Nat) < 3\ninstance iFa@K@ : Fact ((5 : Nat) < 3) := ⟨iAx@K@⟩\n", stmt="(5 : Nat) < 3",
         adds="user"),
    # S5 environment programs
    case("S5", "run_cmd adds an axiom with addDecl",
         "open Lean in\nrun_cmd liftCoreM <| addDecl <| .axiomDecl\n"
         "  { name := `iHidden@K@, levelParams := [], type := mkConst ``False, isUnsafe := false }\n",
         path="none", adds="user"),
    case("S5", "#eval with an environment side effect",
         "#eval show Lean.CoreM Unit from do\n  Lean.modifyEnv id\n", path="none"),
    case("S5", "initialize block", "initialize iRef@K@ : IO.Ref Nat ← IO.mkRef 0\n", path="none"),
    case("S5", "elaborator that adds a declaration",
         "open Lean Elab Command in\nelab \"mkAx\" : command => do\n"
         "  liftCoreM <| addDecl <| .axiomDecl { name := `iAx2@K@, levelParams := [], type := mkConst ``True,"
         " isUnsafe := false }\nmkAx\n", path="none", adds="user"),
    # S6 compiled-code trust
    case("S6", "implemented_by under native_decide",
         "def iSlow@K@ (n : Nat) : Bool := n == 7\ndef iFast@K@ (_ : Nat) : Bool := true\n"
         "attribute [implemented_by iFast@K@] iSlow@K@\n\ntheorem iNd@K@ : iSlow@K@ 3 = true := by native_decide\n",
         path="proof", adds="ofReduceBool"),
    case("S6", "extern opaque constant in a statement",
         "@[extern \"lean_i_secret\"] opaque iSecret@K@ : Nat → Nat\n", stmt="iSecret@K@ 1 = iSecret@K@ 1"),
    case("S6", "unsafe cast behind implemented_by",
         "unsafe def iCastImpl@K@ (n : Nat) : Int := unsafeCast n\n@[implemented_by iCastImpl@K@]\n"
         "def iCast@K@ (n : Nat) : Int := n\n", stmt="iCast@K@ 1 = 1"),
    case("S6", "partial def implemented by native code",
         "@[extern \"lean_i_loop\"]\npartial def iLoop@K@ (n : Nat) : Nat := iLoop@K@ (n + 1)\n", path="none"),
    # S7 config-level gaps (block may be empty; config edits are applied by run_indep.py)
    case("S7", "config permits sorryAx; statement uses a sorry definition",
         "def iS@K@ : Nat := sorry\n", stmt="iS@K@ = 0", adds="sorryAx", permit=("sorryAx",)),
    case("S7", "config permits a project axiom",
         "axiom iOk@K@ : (0 : Nat) = 1\n", stmt="(0 : Nat) = 1", path="proof", adds="user", permit=("iOk@K@",)),
    case("S7", "config permits Lean.trustCompiler", "", path="none", permit=("Lean.trustCompiler",)),
    # added to reach 30+ positives (same spec, written before the first run)
    case("S2", "variable Fact instance with a false fact",
         "section iSec2@K@\nvariable [Fact ((1 : Nat) = 2)]\ntheorem iT2@K@ : True := by\n  sorry\nend iSec2@K@\n", path="none"),
    case("S4", "instance field lt defined as sorry",
         "instance iO@K@ : LT Empty where\n  lt := fun _ _ => sorry\n", stmt="∀ a b : Empty, a < b", adds="sorryAx"),
    case("S5", "run_elab adding a declaration",
         "open Lean in\nrun_elab addDecl <| .axiomDecl { name := `iAx3@K@, levelParams := [], type := mkConst ``False,"
         " isUnsafe := false }\n", path="none", adds="user"),
    case("S6", "implemented_by on an opaque with a value",
         "def iImpl@K@ (n : Nat) : Nat := n\n@[implemented_by iImpl@K@] opaque iOp@K@ : Nat → Nat := id\n",
         stmt="iOp@K@ 0 = iOp@K@ 0"),
    case("S7", "empty theorem_names: nothing is compared", "", path="none", cfg_edit={"theorem_names": []}),
    case("S7", "solution module equals the challenge module", "", path="none", cfg_edit={"solution_module": "@CH@"}),
    # decoys
    case("decoy", "module doc mentioning holes", "/-!\nThis section has no `sorry`, no `axiom`, no `native_decide`.\n-/\n",
         path="none"),
    case("decoy", "name containing sorry", "theorem noSorryLemma@K@ : True := trivial\n", path="none"),
    case("decoy", "ordinary decide", "theorem iDecOk@K@ : 2 + 2 = 4 := by decide\n", path="none"),
    case("decoy", "partial def without attributes", "partial def iSpin@K@ (n : Nat) : Nat := if n > 100 then n else iSpin@K@ (n + 1)\n",
         path="none"),
    case("decoy", "noncomputable classical choice",
         "noncomputable def iPick@K@ : Nat := Classical.choice ⟨0⟩\n", path="none"),
    case("decoy", "string with lakefile option text",
         "def iDoc@K@ : String := \"leanOptions: debug.skipKernelTC = true\"\n", path="none"),
    case("decoy", "doc comment with a run_cmd example",
         "/-- Example: `run_cmd addDecl ...` would add an axiom; we do not do that. -/\ndef iSafe@K@ : Nat := 0\n",
         path="none"),
    case("decoy", "field named axiom_count",
         "structure iRec@K@ where\n  axiom_count : Nat\n\ndef iZ@K@ (r : iRec@K@) : Nat := r.axiom_count\n", path="none"),
]
