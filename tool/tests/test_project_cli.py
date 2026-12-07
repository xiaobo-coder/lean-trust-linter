"""Config-aware checks, report formats and CLI exit codes on a synthetic Lake project (temp dir)."""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from leantrust import cli  # noqa: E402
from leantrust import project as P  # noqa: E402
from leantrust import report as Rep  # noqa: E402

CHALLENGE = """import Mathlib.Data.Nat.Basic
import Proj.Defs

namespace Demo

def weight (n : Nat) : Nat := n + 1

theorem main_result : weight 0 = 1 := by
  sorry

theorem extra_claim : weight 1 = 2 := by
  sorry

end Demo
"""
DEFS = "namespace Demo\n\ndef helper : Nat := 3\n\nend Demo\n"
CONFIG = dict(challenge_module="Challenge", solution_module="Solution", theorem_names=["Demo.main_result"],
              definition_names=[], permitted_axioms=["propext", "Quot.sound", "Classical.choice"],
              enable_nanoda=True)


class ProjectBase(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="leantrust-test-")
        self.write("lakefile.toml", 'name = "proj"\n[[lean_lib]]\nname = "Proj"\n')
        self.write("Challenge.lean", CHALLENGE)
        self.write("Proj/Defs.lean", DEFS)
        self.write("Solution.lean", "import Proj.Defs\n")
        self.cfg = self.write_config(CONFIG)

    def tearDown(self):
        shutil.rmtree(self.d)

    def write(self, rel, text):
        p = os.path.join(self.d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)
        return p

    def write_config(self, cfg, name="comparator.json"):
        return self.write(name, json.dumps(cfg))

    def rules(self, cfg_path=None, level=None):
        r = P.check_config(cfg_path or self.cfg)
        return sorted(f["cat"] for f in r["findings"] if level is None or f["level"] == level)


class ConfigTests(ProjectBase):
    def test_named_placeholder_is_info(self):
        self.assertIn("placeholder", self.rules(level="info"))

    def test_unnamed_placeholder_flagged(self):
        r = P.check_config(self.cfg)
        f = [x for x in r["findings"] if x["cat"] == "unnamed_placeholder"]
        self.assertEqual([x["decl"] for x in f], ["Demo.extra_claim"])

    def test_trusted_closure_includes_local_import(self):
        r = P.check_config(self.cfg)
        self.assertEqual(sorted(r["trusted_files"]), ["Challenge.lean", os.path.join("Proj", "Defs.lean")])
        self.assertIn("config_wide_trusted_base", self.rules(level="review"))

    def test_axiom_in_trusted_import_flagged(self):
        self.write("Proj/Defs.lean", DEFS + "axiom secret : (0 : Nat) = 1\n")
        r = P.check_config(self.cfg)
        f = [x for x in r["findings"] if x["cat"] == "axiom_decl"]
        self.assertEqual((f[0]["level"], f[0]["role"]), ("flag", "trusted_import"))

    def test_permitted_axiom_downgraded_and_extra_axiom_flagged(self):
        self.write("Challenge.lean", CHALLENGE + "axiom myAx : True\n")
        cfg = dict(CONFIG, permitted_axioms=CONFIG["permitted_axioms"] + ["myAx"])
        r = P.check_config(self.write_config(cfg, "c2.json"))
        ax = [x for x in r["findings"] if x["cat"] == "axiom_decl"][0]
        self.assertEqual(ax["level"], "info")
        self.assertIn("config_extra_axiom", [x["cat"] for x in r["findings"] if x["level"] == "flag"])

    def test_nanoda_off_and_missing(self):
        off = self.write_config(dict(CONFIG, enable_nanoda=False), "off.json")
        miss = self.write_config({k: v for k, v in CONFIG.items() if k != "enable_nanoda"}, "miss.json")
        self.assertIn("config_nanoda_off", self.rules(off))
        self.assertIn("config_nanoda_off", self.rules(miss))
        self.assertNotIn("config_nanoda_off", self.rules())

    def test_sorry_def_named_is_review(self):
        self.write("Challenge.lean", CHALLENGE.replace("n + 1", "sorry"))
        cfg = dict(CONFIG, definition_names=["Demo.weight"])
        self.assertIn("sorry_in_def_named", self.rules(self.write_config(cfg, "d.json"), level="review"))

    def test_sorry_def_unnamed_is_flag(self):
        self.write("Challenge.lean", CHALLENGE.replace("n + 1", "sorry"))
        self.assertIn("sorry_in_def", self.rules(level="flag"))

    def test_missing_config_name(self):
        cfg = dict(CONFIG, theorem_names=["Demo.main_result", "Demo.nope"])
        self.assertIn("config_missing_name", self.rules(self.write_config(cfg, "m.json")))

    def test_unresolved_challenge(self):
        cfg = dict(CONFIG, challenge_module="Nope.Missing")
        self.assertEqual(self.rules(self.write_config(cfg, "u.json")), ["config_unresolved"])

    def test_lakefile_weakening_option(self):
        self.write("lakefile.toml", 'name = "proj"\nmoreLeanArgs = ["-Ddebug.skipKernelTC=true"]\n'
                                    '# moreLeanArgs = ["-Ddebug.commented=true"]\n')
        r = P.check_config(self.cfg)
        f = [x for x in r["findings"] if x["cat"] == "build_option_weakening"]
        self.assertEqual([x["detail"] for x in f], ["debug.skipKernelTC"])

    def test_srcdir_resolution(self):
        os.makedirs(os.path.join(self.d, "src"))
        shutil.move(os.path.join(self.d, "Challenge.lean"), os.path.join(self.d, "src", "Challenge.lean"))
        self.write("lakefile.toml", 'name = "proj"\nsrcDir = "src"\n')
        r = P.check_config(self.cfg)
        self.assertIn(os.path.join("src", "Challenge.lean"), r["trusted_files"])


class CliTests(ProjectBase):
    def run_cli(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(argv)
        return code, buf.getvalue()

    def test_check_json_report(self):
        code, out = self.run_cli(["check", self.cfg, "--format", "json"])
        doc = json.loads(out)
        self.assertEqual((code, doc["schema"], doc["mode"]), (1, "leantrust-report/1", "check"))
        self.assertIn("unnamed_placeholder", doc["summary"]["by_rule"])

    def test_check_sarif_report(self):
        code, out = self.run_cli(["check", self.cfg, "--format", "sarif"])
        doc = json.loads(out)
        self.assertEqual(doc["version"], "2.1.0")
        res = doc["runs"][0]["results"]
        ids = [r["id"] for r in doc["runs"][0]["tool"]["driver"]["rules"]]
        self.assertTrue(all(ids[r["ruleIndex"]] == r["ruleId"] for r in res))
        self.assertTrue(all(r["level"] in ("error", "warning", "note") for r in res))
        self.assertTrue(all(r["locations"][0]["physicalLocation"]["region"]["startLine"] >= 1 for r in res))

    def test_exit_code_clean(self):
        self.write("Challenge.lean", CHALLENGE.replace("theorem extra_claim", "theorem main_result2"))
        cfg = dict(CONFIG, theorem_names=["Demo.main_result", "Demo.main_result2"])
        code, _ = self.run_cli(["check", self.write_config(cfg, "ok.json")])
        self.assertEqual(code, 0)

    def test_fail_on_never(self):
        code, _ = self.run_cli(["check", self.cfg, "--fail-on", "never"])
        self.assertEqual(code, 0)

    def test_scan_directory_text(self):
        code, out = self.run_cli(["scan", self.d, "--min-level", "flag"])
        self.assertEqual(code, 1)
        self.assertIn("sorry_in_proof", out)
        self.assertIn("leantrust: 2 flag", out)

    def test_scan_parallel_matches_serial(self):
        self.write("More.lean", "axiom a : False\n")
        _, s1 = self.run_cli(["scan", self.d, "--format", "json", "--min-level", "info"])
        _, s2 = self.run_cli(["scan", self.d, "--format", "json", "--min-level", "info", "-j", "2"])
        self.assertEqual(json.loads(s1)["findings"], json.loads(s2)["findings"])

    def test_min_level_filter(self):
        f = [dict(cat="noncomputable", level="info", line=1), dict(cat="axiom_decl", level="flag", line=2)]
        self.assertEqual([x["cat"] for x in Rep.keep(f, "review")], ["axiom_decl"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
