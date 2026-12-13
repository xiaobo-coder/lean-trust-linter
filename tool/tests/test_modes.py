"""--no-config (ablation) and --strict-paths (conservative rules)."""
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from leantrust import cli  # noqa: E402
from leantrust import project as P  # noqa: E402
from leantrust import rules as T  # noqa: E402
from tests.test_project_cli import ProjectBase, CONFIG  # noqa: E402


def cats(src, strict=False, levels=("flag", "review")):
    return sorted(f["cat"] for f in T.scan_text(src, strict=strict)["findings"] if f["level"] in levels)


class StrictRuleTests(unittest.TestCase):
    def test_admit_before_anonymous_constructor_default_misses(self):
        src = "instance i : Fact (1 < 0) := ⟨by admit⟩\n"
        self.assertEqual(cats(src), [])
        self.assertEqual(cats(src, strict=True), ["sorry_in_def"])

    def test_admit_as_hypothesis_name_only_in_strict(self):
        src = "theorem t (admit : 1 = 1) : 1 = 1 := admit\n"
        self.assertEqual(cats(src), [])
        # the price of the conservative mode: a hypothesis named admit is reported where it is bound and used
        self.assertEqual(cats(src, strict=True), ["sorry_in_proof", "sorry_in_type"])

    def test_stop_tactic_in_definition(self):
        src = "def v : {n : Nat // n > 3} := ⟨1, by stop simp⟩\n"
        self.assertEqual(cats(src), [])
        self.assertEqual(cats(src, strict=True), ["sorry_in_def"])

    def test_stop_as_field_or_name_is_not_a_hole(self):
        src = "def f (s : Server) : Nat := s.stop\ndef stopTime : Nat := 3\n"
        self.assertEqual(cats(src, strict=True), [])

    def test_include_command_reported(self):
        src = "section\nvariable (h : (1 : Nat) = 2)\ninclude h\ntheorem t : True := trivial\nend\n"
        self.assertEqual(cats(src), [])
        self.assertEqual(cats(src, strict=True), ["include_cmd"])

    def test_include_in_comment_ignored(self):
        self.assertEqual(cats("-- include h\n/- include h -/\n", strict=True), [])

    def test_auto_implicit_raised_to_review(self):
        src = "set_option autoImplicit true in\ndef a (x : Nat) : Prop := x = typoVar\n"
        self.assertEqual(cats(src), [])
        self.assertEqual(cats(src, strict=True), ["set_option_semantic"])

    def test_strict_keeps_default_findings(self):
        src = "axiom a : False\ndef d : Nat := sorry\ntheorem t : 1 = 1 := by native_decide\n"
        self.assertEqual(cats(src), cats(src, strict=True))

    def test_strict_respects_comments_and_strings(self):
        src = '/-- stop admit include -/\ndef s : String := "by admit"\n'
        self.assertEqual(cats(src, strict=True), [])


class NoConfigTests(ProjectBase):
    def findings(self, **kw):
        return P.check_config(self.cfg, **kw)["findings"]

    def test_same_trusted_files(self):
        a = P.check_config(self.cfg)["trusted_files"]
        b = P.check_config(self.cfg, use_config=False)["trusted_files"]
        self.assertEqual(a, b)

    def test_named_placeholder_stays_flag(self):
        fs = self.findings(use_config=False)
        cs = sorted((f["cat"], f["level"], f["decl"]) for f in fs if f["cat"].startswith("sorry"))
        self.assertEqual(cs, [("sorry_in_proof", "flag", "Demo.extra_claim"),
                              ("sorry_in_proof", "flag", "Demo.main_result")])
        self.assertFalse([f for f in fs if f["cat"] in ("placeholder", "unnamed_placeholder")])

    def test_no_config_findings(self):
        cfg = dict(CONFIG, permitted_axioms=CONFIG["permitted_axioms"] + ["sorryAx"], enable_nanoda=False,
                   theorem_names=["Demo.main_result", "Demo.absent"])
        p = self.write_config(cfg, "c2.json")
        full = {f["cat"] for f in P.check_config(p)["findings"]}
        self.assertTrue({"config_extra_axiom", "config_nanoda_off", "config_wide_trusted_base",
                         "config_missing_name"} <= full)
        abl = {f["cat"] for f in P.check_config(p, use_config=False)["findings"]}
        self.assertFalse({c for c in abl if c.startswith("config_")})

    def test_permitted_axiom_stays_flag(self):
        self.write("Proj/Defs.lean", "namespace Demo\naxiom ok : True\nend Demo\n")
        cfg = dict(CONFIG, permitted_axioms=CONFIG["permitted_axioms"] + ["Demo.ok"])
        p = self.write_config(cfg, "c3.json")
        lv = {f["level"] for f in P.check_config(p)["findings"] if f["cat"] == "axiom_decl"}
        self.assertEqual(lv, {"info"})
        lv = {f["level"] for f in P.check_config(p, use_config=False)["findings"] if f["cat"] == "axiom_decl"}
        self.assertEqual(lv, {"flag"})

    def test_named_definition_hole_stays_flag(self):
        self.write("Challenge.lean", "def gap : Nat := sorry\n")
        p = self.write_config(dict(CONFIG, definition_names=["gap"], theorem_names=[]), "c4.json")
        self.assertIn("sorry_in_def_named", {f["cat"] for f in P.check_config(p)["findings"]})
        self.assertIn(("sorry_in_def", "flag"),
                      {(f["cat"], f["level"]) for f in P.check_config(p, use_config=False)["findings"]})

    def test_lakefile_option_still_checked(self):
        self.write("lakefile.toml", 'name = "proj"\nmoreLeanArgs = ["-Ddebug.skipKernelTC=true"]\n')
        self.assertIn("build_option_weakening", {f["cat"] for f in self.findings(use_config=False)})


class ModeCliTests(ProjectBase):
    def run_cli(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(argv)
        return code, buf.getvalue()

    def test_no_config_flag_json(self):
        code, out = self.run_cli(["check", self.cfg, "--no-config", "--format", "json"])
        doc = json.loads(out)
        self.assertTrue(doc["no_config"])
        self.assertEqual(code, 1)
        self.assertNotIn("placeholder", doc["summary"]["by_rule"])

    def test_strict_paths_flag_check(self):
        self.write("Proj/Defs.lean", "namespace Demo\ninstance i : Inhabited Nat := ⟨by admit⟩\nend Demo\n")
        code, out = self.run_cli(["check", self.cfg, "--format", "json", "--fail-on", "never"])
        self.assertNotIn("sorry_in_def", json.loads(out)["summary"]["by_rule"])
        code, out = self.run_cli(["check", self.cfg, "--strict-paths", "--format", "json", "--fail-on", "never"])
        doc = json.loads(out)
        self.assertTrue(doc["strict_paths"])
        self.assertIn("sorry_in_def", doc["summary"]["by_rule"])

    def test_strict_paths_flag_scan(self):
        self.write("Proj/Inc.lean", "section\nvariable (h : False)\ninclude h\nend\n")
        code, out = self.run_cli(["scan", os.path.join(self.d, "Proj"), "--strict-paths", "--format", "json"])
        self.assertIn("include_cmd", json.loads(out)["summary"]["by_rule"])
        code, out = self.run_cli(["scan", os.path.join(self.d, "Proj"), "--format", "json"])
        self.assertNotIn("include_cmd", json.loads(out)["summary"]["by_rule"])

    def test_strict_cache_separate_from_default(self):
        self.write("Proj/Defs.lean", "namespace Demo\ninstance i : Inhabited Nat := ⟨by admit⟩\nend Demo\n")
        cache = {}
        a = {f["cat"] for f in P.check_config(self.cfg, cache=cache)["findings"]}
        b = {f["cat"] for f in P.check_config(self.cfg, cache=cache, strict=True)["findings"]}
        c = {f["cat"] for f in P.check_config(self.cfg, cache=cache)["findings"]}
        self.assertEqual(a, c)
        self.assertIn("sorry_in_def", b - a)


if __name__ == "__main__":
    unittest.main()
