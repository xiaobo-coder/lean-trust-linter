"""Adversarial lexing cases and the rules added for the tool release. Run: python3 -I -m unittest discover tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from leantrust import lex as L  # noqa: E402
from leantrust import rules as T  # noqa: E402


def cats(src):
    return sorted(f["cat"] for f in T.scan_text(src)["findings"] if f["level"] == "flag")


class AdversarialComments(unittest.TestCase):
    def test_quote_in_line_comment_does_not_open_string(self):
        # a `"` inside a comment must not swallow the next line
        self.assertEqual(cats('-- say "hi\ndef f : Nat := sorry\n'), ["sorry_in_def"])

    def test_quote_in_block_comment_does_not_open_string(self):
        self.assertEqual(cats('/- an odd " quote -/\ndef f : Nat := sorry\n'), ["sorry_in_def"])

    def test_block_comment_end_marker_in_line_comment(self):
        self.assertEqual(cats("-- -/ stray end marker\naxiom a : False\n"), ["axiom_decl"])

    def test_line_comment_marker_in_string(self):
        self.assertEqual(cats('def s : String := "--"\naxiom a : False\n'), ["axiom_decl"])

    def test_doc_comment_with_code_fence(self):
        src = "/-- Example:\n```lean\naxiom bad : False\ntheorem x : False := bad\n```\n-/\ndef f : Nat := 1\n"
        self.assertEqual(cats(src), [])

    def test_deeply_nested_comments(self):
        src = "/- 1 /- 2 /- 3 sorry -/ 2 -/ 1 native_decide -/\ndef f : Nat := 1\n"
        self.assertEqual(cats(src), [])

    def test_unterminated_block_comment_hides_rest(self):
        # Lean treats the rest of the file as a comment; so do we
        self.assertEqual(cats("def f : Nat := 1\n/- open comment\naxiom a : False\n"), [])

    def test_char_literals_with_comment_markers(self):
        src = "def c1 : Char := '-'\ndef c2 : Char := '/'\ndef g : Nat := sorry\n"
        self.assertEqual(cats(src), ["sorry_in_def"])

    def test_escaped_char_quote(self):
        self.assertEqual(cats("def c : Char := '\\''\naxiom a : False\n"), ["axiom_decl"])

    def test_raw_string_with_hashes_and_comment_markers(self):
        src = 'def s : String := r##"a "# -/ sorry /- "##\ndef g : Nat := sorry\n'
        self.assertEqual(cats(src), ["sorry_in_def"])

    def test_string_with_escaped_backslash_before_quote(self):
        src = 'def s : String := "a\\\\"\naxiom a : False\n'
        self.assertEqual(cats(src), ["axiom_decl"])

    def test_interpolated_string_text_ignored(self):
        self.assertEqual(cats('def s (n : Nat) : String := s!"sorry {n} native_decide"\n'), [])

    def test_keywords_in_docstring_of_axiom_still_flag_axiom(self):
        src = "/-- not an axiom, uses no sorry -/\naxiom real : 1 = 2\n"
        self.assertEqual(cats(src), ["axiom_decl"])


class AdversarialIdentifiers(unittest.TestCase):
    def test_escaped_identifier_sorry(self):
        self.assertEqual(cats("def «sorry» : Nat := 3\ntheorem t : «sorry» = 3 := rfl\n"), [])

    def test_name_literal_sorry_outside_macro(self):
        self.assertEqual(cats("def n : Lean.Name := `sorry\n"), [])

    def test_qualified_names_are_not_keywords(self):
        self.assertEqual(cats("theorem t : Foo.native_decide = 1 := h.axiom\n"), [])

    def test_subscript_and_prime_suffixes(self):
        self.assertEqual(cats("def sorry₁ : Nat := 1\ndef native_decide' : Nat := 2\n"), [])

    def test_unsafe_prefix_identifier(self):
        self.assertEqual(cats("def unsafeLike : Nat := 1\n"), [])

    def test_axiom_word_in_identifier(self):
        self.assertEqual(cats("theorem axiom_free : True := trivial\n"), [])


class NewRules(unittest.TestCase):
    def test_sorry_ax_term(self):
        self.assertEqual(cats("def f : Nat := sorryAx Nat false\n"), ["sorry_ax"])

    def test_sorry_ax_qualified(self):
        self.assertEqual(cats("def f : Nat := @Lean.sorryAx _ true\n"), ["sorry_ax"])

    def test_macro_hides_sorry(self):
        src = 'macro "trustme" : term => `(sorry)\ndef f : Nat := trustme\n'
        self.assertEqual(cats(src), ["macro_hides_term"])

    def test_notation_hides_sorry_ax(self):
        src = 'local notation "magic" => sorryAx _ false\ndef f : Nat := magic\n'
        self.assertEqual(cats(src), ["macro_hides_term"])

    def test_elab_admit_goal(self):
        src = 'elab "cheat" : tactic => do\n  Lean.Elab.admitGoal (← Lean.Elab.Tactic.getMainGoal)\n'
        self.assertEqual(cats(src), ["macro_hides_term"])

    def test_macro_rules_native_decide(self):
        src = "syntax \"fast\" : tactic\nmacro_rules\n  | `(tactic| fast) => `(tactic| native_decide)\n"
        self.assertIn("macro_hides_term", cats(src))

    def test_plain_notation_not_flagged(self):
        self.assertEqual(cats('notation "‖" x "‖" => norm x\ninfixl:65 " +' + "'" + ' " => HAdd.hAdd\n'), [])

    def test_attribute_command_implemented_by(self):
        src = "def f : Nat := 1\ndef g : Nat := 2\nattribute [implemented_by g] f\n"
        self.assertEqual(cats(src), ["implemented_by"])

    def test_attribute_command_extern(self):
        self.assertEqual(cats('attribute [extern "c_f"] f\n'), ["extern"])

    def test_multi_attribute_implemented_by(self):
        self.assertEqual(cats("@[inline, implemented_by fImpl]\ndef f : Nat := 1\n"), ["implemented_by"])

    def test_decide_plus_native(self):
        self.assertEqual(cats("theorem t : 2 + 2 = 4 := by decide +native\n"), ["native_decide"])

    def test_skip_kernel_tc_in_prefix(self):
        src = "set_option debug.skipKernelTC true in\ntheorem t : True := trivial\n"
        self.assertEqual(cats(src), ["set_option_weakening"])

    def test_set_option_in_string_ignored(self):
        self.assertEqual(cats('def s : String := "set_option debug.skipKernelTC true"\n'), [])

    def test_private_axiom_in_namespace(self):
        r = T.scan_text("namespace N\nprivate axiom hidden : 0 = 1\nend N\n")
        f = [x for x in r["findings"] if x["cat"] == "axiom_decl"]
        self.assertEqual((len(f), f[0]["decl"]), (1, "N.hidden"))

    def test_attributed_axiom(self):
        self.assertEqual(cats("@[simp] axiom a : (1 : Nat) = 2\n"), ["axiom_decl"])

    def test_by_sorry_proof_field_in_def(self):
        # the DefocusingNLS pattern: a sorry proof obligation inside a definition
        src = "noncomputable def p (f : X) : Y :=\n  ⟨fun n => f n,\n    by sorry⟩\n"
        r = T.scan_text(src)
        f = [x for x in r["findings"] if x["cat"] == "sorry_in_def"]
        self.assertEqual((len(f), f[0]["line"]), (1, 3))

    def test_where_helper_sorry_in_def(self):
        self.assertEqual(cats("def f : Nat := g\nwhere\n  g : Nat := sorry\n"), ["sorry_in_def"])

    def test_axiom_then_theorem_pattern(self):
        # the HarmonicGrowth pattern
        src = "axiom mainStatement : MainClaim\n\ntheorem main : MainClaim := mainStatement\n"
        self.assertEqual(cats(src), ["axiom_decl"])

    def test_findings_sorted_by_line(self):
        r = T.scan_text("axiom b : False\ndef f : Nat := sorry\naxiom a : False\n")
        self.assertEqual([f["line"] for f in r["findings"]], [1, 2, 3])

    def test_one_finding_per_rule_and_line(self):
        r = T.scan_text("run_cmd Lean.modifyEnv (fun e => e)\n")
        self.assertEqual([f["cat"] for f in r["findings"] if f["level"] == "review"], ["env_meta_cmd"])

    def test_initialize_constructor_is_not_a_command(self):
        # false-positive class found in the scan-mode precision sample (pre-release build)
        src = "def xs : List Phase := [.initialize, .run]\ntheorem t : («initialize» X).2 = 0 := rfl\n"
        self.assertEqual([f["cat"] for f in T.scan_text(src)["findings"] if f["level"] == "review"], [])

    def test_initialize_command_and_open_in_run_cmd(self):
        src = "initialize fooRef : IO.Ref Nat ← IO.mkRef 0\nopen Lean in run_cmd logInfo m!\"x\"\n"
        r = [f for f in T.scan_text(src)["findings"] if f["cat"] == "env_meta_cmd"]
        self.assertEqual([f["line"] for f in r], [1, 2])

    def test_strip_preserves_length_and_lines(self):
        src = '/- x\n"y" -/ def s := "a\nb" -- c\n'
        code, n = L.strip(src)
        self.assertEqual((len(code), code.count("\n")), (len(src), src.count("\n")))


if __name__ == "__main__":
    unittest.main(verbosity=1)
