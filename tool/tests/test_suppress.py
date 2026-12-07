"""Allowlist and inline suppression."""
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from leantrust import cli  # noqa: E402
from leantrust import suppress as Sup  # noqa: E402
from tests.test_project_cli import ProjectBase, CHALLENGE  # noqa: E402

WIDE = {"rule": "config_wide_trusted_base", "reason": "Proj.Defs reviewed"}
RESET = "run_cmd Lean.modifyEnv fun env => Lean.Meta.auxLemmasExt.setState env {}\n"


class SuppressTests(ProjectBase):
    def run_cli(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(argv)
        return code, buf.getvalue()

    def setUp(self):
        super().setUp()
        self.write("Challenge.lean", CHALLENGE.replace("theorem extra_claim", "theorem main_result2") + RESET)
        with open(self.cfg) as fh:
            cfg = json.load(fh)
        cfg["theorem_names"] = ["Demo.main_result", "Demo.main_result2"]
        self.cfg = self.write_config(cfg)

    def allow(self, entries, name="allow.json"):
        return self.write(name, json.dumps({"version": 1, "allow": entries}))

    def test_review_alert_present_without_allowlist(self):
        code, out = self.run_cli(["check", self.cfg, "--fail-on", "review"])
        self.assertEqual(code, 1)
        self.assertIn("env_meta_cmd", out)

    def test_allowlist_suppresses_by_rule_and_regex(self):
        a = self.allow([{"rule": "env_meta_cmd", "match": r"auxLemmasExt\.setState", "reason": "cache reset"}, WIDE])
        code, out = self.run_cli(["check", self.cfg, "--allowlist", a, "--fail-on", "review"])
        self.assertEqual(code, 0)
        self.assertIn("2 suppressed", out)

    def test_allowlist_regex_must_match(self):
        a = self.allow([{"rule": "env_meta_cmd", "match": "somethingElse", "reason": "x"}, WIDE])
        code, _ = self.run_cli(["check", self.cfg, "--allowlist", a, "--fail-on", "review"])
        self.assertEqual(code, 1)

    def test_allowlist_path_glob(self):
        a = self.allow([{"rule": "env_meta_cmd", "path": "Other/*", "reason": "x"}, WIDE])
        code, _ = self.run_cli(["check", self.cfg, "--allowlist", a, "--fail-on", "review"])
        self.assertEqual(code, 1)

    def test_allowlist_needs_reason(self):
        a = self.allow([{"rule": "env_meta_cmd"}])
        with self.assertRaises(Sup.AllowlistError):
            Sup.load_allowlist(a)
        self.assertEqual(self.run_cli(["check", self.cfg, "--allowlist", a])[0], 2)

    def test_default_allowlist_discovered_at_project_root(self):
        self.allow([{"rule": "env_meta_cmd", "reason": "cache reset"}, WIDE], ".leantrust.json")
        code, _ = self.run_cli(["check", self.cfg, "--fail-on", "review"])
        self.assertEqual(code, 0)

    def test_inline_marker_same_line(self):
        self.write("Challenge.lean", CHALLENGE + "axiom a : False -- leantrust: allow axiom_decl reviewed\n")
        code, out = self.run_cli(["check", self.cfg, "--min-level", "flag", "--show-suppressed"])
        self.assertIn("suppressed: reviewed", out)

    def test_inline_marker_line_above_and_wrong_rule(self):
        self.write("Challenge.lean", CHALLENGE + "-- leantrust: allow sorry_in_def nope\naxiom a : False\n")
        doc = json.loads(self.run_cli(["check", self.cfg, "--format", "json", "--show-suppressed"])[1])
        ax = [f for f in doc["findings"] if f["rule"] == "axiom_decl"][0]
        self.assertNotIn("suppressed", ax)
        self.write("Challenge.lean", CHALLENGE + "-- leantrust: allow axiom_decl,sorry_in_def ok\naxiom a : False\n")
        doc = json.loads(self.run_cli(["check", self.cfg, "--format", "json", "--show-suppressed"])[1])
        ax = [f for f in doc["findings"] if f["rule"] == "axiom_decl"][0]
        self.assertEqual(ax["suppressed"]["kind"], "inSource")

    def test_no_inline_flag(self):
        self.write("Challenge.lean", CHALLENGE + "axiom a : False -- leantrust: allow axiom_decl ok\n")
        self.assertEqual(self.run_cli(["check", self.cfg, "--no-inline"])[0], 1)

    def test_sarif_suppressions(self):
        a = self.allow([{"rule": "env_meta_cmd", "reason": "cache reset"}])
        doc = json.loads(self.run_cli(["check", self.cfg, "--allowlist", a, "--format", "sarif",
                                       "--show-suppressed"])[1])
        res = [r for r in doc["runs"][0]["results"] if r["ruleId"] == "env_meta_cmd"]
        self.assertEqual(res[0]["suppressions"][0], {"kind": "external", "justification": "cache reset"})

    def test_suppressed_hidden_by_default(self):
        a = self.allow([{"rule": "env_meta_cmd", "reason": "cache reset"}])
        doc = json.loads(self.run_cli(["check", self.cfg, "--allowlist", a, "--format", "json"])[1])
        self.assertNotIn("env_meta_cmd", [f["rule"] for f in doc["findings"]])
        self.assertEqual(doc["suppressed"], 1)

    def test_allowlist_file_name_glob_star_rule(self):
        a = self.allow([{"rule": "*", "path": "Challenge.lean", "reason": "all reviewed"}])
        doc = json.loads(self.run_cli(["check", self.cfg, "--allowlist", a, "--format", "json"])[1])
        self.assertFalse([f for f in doc["findings"] if f["file"] == "Challenge.lean"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
