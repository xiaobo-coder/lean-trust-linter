"""Unit tests for lean_lex / trust_scan on synthetic Lean snippets. Run from tool/: python3 -I -m unittest discover -s tests -t ."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from leantrust import lex as L  # noqa: E402
from leantrust import rules as T  # noqa: E402


def cats(src):
    return sorted(f["cat"] for f in T.scan_text(src)["findings"] if f["level"] == "flag")


class LexTests(unittest.TestCase):
    def test_line_comment(self):
        self.assertEqual(cats("theorem t : True := trivial -- sorry here\n"), [])

    def test_block_comment(self):
        self.assertEqual(cats("/- sorry axiom foo : False -/\ntheorem t : True := trivial\n"), [])

    def test_nested_block_comment(self):
        src = "/- outer /- inner sorry -/ still comment sorry -/\ndef f : Nat := 1\n"
        self.assertEqual(cats(src), [])

    def test_nested_unbalanced_naive_fails(self):
        # a naive non-nested regex would end at the first -/ and expose 'sorry'
        src = "/- a /- b -/ sorry -/\ndef f : Nat := 1\n"
        self.assertEqual(cats(src), [])

    def test_doc_comment(self):
        src = "/-- This uses `sorry` and `native_decide`. -/\ntheorem t : 1 = 1 := rfl\n/-! module sorry -/\n"
        self.assertEqual(cats(src), [])

    def test_string(self):
        src = 'def s : String := "sorry -- /- axiom"\ndef t : String := "esc \\" sorry"\n'
        self.assertEqual(cats(src), [])

    def test_raw_string(self):
        src = 'def s : String := r#"has "sorry" inside"#\n'
        self.assertEqual(cats(src), [])

    def test_char_literal_quote(self):
        src = "def c : Char := '\"'\ndef d : Nat := sorry\n"
        self.assertEqual(cats(src), ["sorry_in_def"])

    def test_prime_identifier(self):
        src = "theorem h' (x' : Nat) : x' = x' := by\n  sorry\n"
        self.assertEqual(cats(src), ["sorry_in_proof"])

    def test_line_numbers_preserved(self):
        src = "/- a\nb\n-/\ndef f : Nat := sorry\n"
        f = T.scan_text(src)["findings"][0]
        self.assertEqual(f["line"], 4)

    def test_comment_marker_in_string(self):
        src = 'def s : String := "/-"\ndef g : Nat := sorry\n'
        self.assertEqual(cats(src), ["sorry_in_def"])


class CategoryTests(unittest.TestCase):
    def test_axiom(self):
        r = T.scan_text("namespace A\naxiom claim : ∀ n : Nat, n = n\nend A\n")
        f = [x for x in r["findings"] if x["cat"] == "axiom_decl"][0]
        self.assertEqual(f["decl"], "A.claim")

    def test_sorry_def_vs_proof(self):
        src = "def f (n : Nat) : Nat :=\n  sorry\ntheorem t : f 0 = 0 := by\n  sorry\n"
        self.assertEqual(cats(src), ["sorry_in_def", "sorry_in_proof"])

    def test_sorry_instance_and_structure(self):
        src = ("instance : Inhabited Foo where\n  default := sorry\n"
               "structure S where\n  x : Nat := sorry\n")
        self.assertEqual(cats(src), ["sorry_in_def", "sorry_in_def"])

    def test_sorry_in_type(self):
        src = "theorem t : (sorry : Prop) := by\n  trivial\n"
        self.assertEqual(cats(src), ["sorry_in_type"])

    def test_answer_sorry_excluded(self):
        self.assertEqual(cats("theorem t : answer(sorry) = 3 := by\n  rfl\n"), [])

    def test_admit(self):
        self.assertEqual(cats("lemma l : 1 = 1 := by\n  admit\n"), ["sorry_in_proof"])

    def test_admit_as_identifier(self):
        src = "theorem t (admit : P) : Q admit := by\n  exact f admit\ndef admit (x : Nat) : Nat := x\n"
        self.assertEqual(cats(src), [])

    def test_admit_tactic_variants(self):
        src = "lemma a : P := by admit\nlemma b : P := by\n  constructor <;> admit\n"
        self.assertEqual(cats(src), ["sorry_in_proof", "sorry_in_proof"])

    def test_sorry_like_identifiers(self):
        self.assertEqual(cats("theorem t : sorryFree = 1 := by\n  exact h.sorry_x\n"), [])

    def test_native_decide(self):
        self.assertIn("native_decide", cats("theorem t : 2 + 2 = 4 := by native_decide\n"))

    def test_reduce_bool(self):
        self.assertIn("reduce_bool", cats("theorem t : x := Lean.ofReduceBool a b h\n"))

    def test_impl_extern_unsafe_opaque(self):
        src = ("@[implemented_by fooImpl]\ndef foo : Nat := 1\n"
               "@[extern \"c_bar\"]\nopaque bar : Nat → Nat\n"
               "unsafe def baz : Nat := 0\n")
        c = cats(src)
        for k in ("implemented_by", "extern", "opaque_decl", "unsafe"):
            self.assertIn(k, c)
        self.assertEqual(c.count("unsafe"), 1)

    def test_set_option(self):
        c = cats("set_option debug.skipKernelTC true\nset_option maxRecDepth 4000\nset_option Elab.async false\n"
                 "theorem t : True := trivial\n")
        self.assertEqual(c, ["set_option_weakening"])

    def test_set_option_in_proof_does_not_cut_body(self):
        src = "theorem t : True := by\n  set_option maxHeartbeats 400000 in\n  sorry\n"
        r = T.scan_text(src)
        self.assertEqual([f["cat"] for f in r["findings"] if f["level"] == "flag"], ["sorry_in_proof"])
        self.assertEqual(r["findings"][0]["decl"], "t")

    def test_custom_syntax_info(self):
        r = T.scan_text("macro \"mytac\" : tactic => `(tactic| sorry)\n")
        c = [f["cat"] for f in r["findings"]]
        self.assertIn("custom_syntax", c)

    def test_env_meta(self):
        r = T.scan_text("run_cmd do\n  pure ()\n")
        self.assertIn("env_meta_cmd", [f["cat"] for f in r["findings"]])

    def test_namespace_tracking(self):
        r = T.scan_text("namespace A\nnamespace B\ndef x := 1\nend B\ndef y := 2\nend A\ndef z := 3\n")
        self.assertEqual([d["full"] for d in r["decls"]], ["A.B.x", "A.y", "z"])

    def test_universe_params_name(self):
        r = T.scan_text("namespace A\ntheorem one_sample.{u} (x : Type u) : True := by\n  sorry\n")
        self.assertEqual(r["decls"][0]["full"], "A.one_sample")

    def test_classical_info(self):
        r = T.scan_text("noncomputable def pick (h : Nonempty α) : α := Classical.choice h\n")
        c = sorted(f["cat"] for f in r["findings"])
        self.assertEqual(c, ["classical_in_def", "noncomputable"])

    def test_attribute_line_prefix(self):
        r = T.scan_text("@[simp]\ntheorem t : True := by\n  sorry\n")
        self.assertEqual(r["decls"][0]["full"], "t")

    def test_imports(self):
        r = T.scan_text("import Mathlib.Data.Nat\nimport Foo.Bar -- c\n/- import Nope -/\n")
        self.assertEqual(r["imports"], ["Mathlib.Data.Nat", "Foo.Bar"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
