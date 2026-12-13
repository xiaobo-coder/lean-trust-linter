# leantrust

A trust-layer linter for Lean 4 comparator challenges.

A comparator challenge has three parts: a *challenge* module that states the theorems (with `sorry` proofs), a
*solution* module that proves them, and a JSON config that names the theorems, the definitions and the permitted
axioms. The Lean `comparator` checks that the solution proves exactly the challenge statements, using only the
permitted axioms. It does not check the challenge itself. If the challenge file declares an `axiom`, hides a
`sorry` inside a definition, or switches off kernel checking, a reader who trusts "the statement" trusts more
than they think.

leantrust reads the challenge and its local imports as text and reports these trust-layer constructs. It never
runs Lean, Lake, or any script of the project, so it is safe on untrusted repositories and fast enough for CI
(about 196k files in under ten minutes on a shared laptop; milliseconds per comparator config).

## Install

Python 3.9 or later, standard library only.

```sh
pip install .            # or run in place: python3 -m leantrust ...
```

## Use

```sh
# config-aware check of one or more comparator configs (recommended)
leantrust check ComparatorChallenges/MyResult.json
leantrust check comparator*.json --format sarif -o leantrust.sarif

# plain scan of files or directories (no config; every finding)
leantrust scan path/to/project --min-level flag

leantrust rules          # list all rules and levels
```

Options: `--format text|json|sarif`, `--output FILE`, `--min-level info|review|flag` (default `review`),
`--fail-on flag|review|never` (default `flag`; exit status 1 if such a finding exists), `--jobs N` (scan mode),
`--project-root DIR` (check mode; default: the nearest directory with a lakefile).

Two further modes (added for the revised paper):

- `--strict-paths` (scan and check): a conservative mode for constructs that can reach a statement. `admit`
  counts in any position, the `stop` tactic counts as a proof hole, `include` commands are reported
  (`include_cmd`, review), and `autoImplicit true` is raised from info to review. It costs more review items;
  the paper reports the cost on the evaluated corpus.
- `--no-config` (check): an ablation. The config is used only to find the challenge module, so the same files are
  read, but no finding is relabeled (every `sorry` and `axiom` stays a flag) and no config finding is added.
  Lakefile options are still checked. Use it to see what the config reading contributes, not for CI.

The default rules did not change when these modes were added.

## What it reports

Levels: `flag` (a trust-layer construct that needs a reason), `review` (worth a look), `info` (context).

| Rule | Level | Meaning |
|---|---|---|
| `axiom_decl` | flag | an `axiom` (info if the config permits it) |
| `sorry_in_def`, `sorry_in_type`, `sorry_toplevel` | flag | `sorry` in a definition, a type, or outside declarations |
| `sorry_ax` | flag | `sorryAx` / `admitGoal` written explicitly |
| `macro_hides_term` | flag | a macro, notation or elaborator whose body contains `sorry`, `sorryAx`, `native_decide`, `ofReduceBool` |
| `native_decide`, `reduce_bool`, `trust_compiler` | flag | trust in compiled evaluation |
| `implemented_by`, `extern`, `unsafe`, `opaque_decl` | flag | compiled code or constants the kernel cannot see into |
| `set_option_weakening`, `build_option_weakening` | flag | `debug.*` / `bootstrap.*` options, in source or the lakefile |
| `unnamed_placeholder` | flag | a `sorry` proof of a challenge theorem the config does not name |
| `config_extra_axiom` | flag | the config permits more than `propext`, `Quot.sound`, `Classical.choice` |
| `sorry_in_def_named` | review | a `sorry` definition the config names in `definition_names` |
| `env_meta_cmd` | review | `run_cmd`, `modifyEnv`, `addDecl`, ... |
| `config_wide_trusted_base` | review | the challenge imports local project files |
| `config_missing_name` | review | a config name that the challenge does not declare |
| `placeholder` | info | the expected `sorry` proof of a named theorem |
| `config_nanoda_off` | info | the second, independent kernel check is off or missing |

Comments (nested `/- -/`, doc comments, `--`), strings (with escapes, raw strings, interpolated strings) and
character literals are blanked before matching; line numbers are kept. `admit` counts only in tactic position,
and `«sorry»`, `x.sorry_bound`, `Foo.native_decide` are identifiers.

## Suppressions

Reviewed, acceptable findings can be allowed, with a reason that is kept in the report:

```json
{"version": 1,
 "allow": [{"rule": "env_meta_cmd",
            "match": "Lean\\.Meta\\.auxLemmasExt\\.(setState|modifyState)",
            "path": "ComparatorChallenges/*",
            "reason": "elaboration cache reset; adds no declaration"}]}
```

Put this in `.leantrust.json` at the project root (found automatically in check mode) or pass `--allowlist FILE`.
`match` is a regular expression searched in the finding's line and the next two lines; `path` is a glob.
Inline: `-- leantrust: allow axiom_decl <reason>` on the finding's line or the line above. Suppressed findings
do not fail the build; `--show-suppressed` lists them; SARIF records them under `suppressions`.

## CI

`examples/leantrust.yml` is a GitHub Actions workflow that runs `leantrust check` on every pull request, fails on
flag-level findings, and uploads the SARIF report to code scanning. `examples/.leantrust.json` is the allowlist
entry for the cache-reset idiom.

## Reports

`--format json` writes `leantrust-report/1`: tool, mode, inputs, summary (counts by level and rule) and one
record per finding (`rule`, `level`, `message`, `file`, `line`, `decl`, `role`, `config`, `context`).
`--format sarif` writes SARIF 2.1.0 for code-scanning dashboards (`flag` = error, `review` = warning,
`info` = note).

## Limits

leantrust is lexical. It does not elaborate Lean, so it cannot see terms that a macro or elaborator builds at
run time (for example a name assembled from strings, or `Meta.mkSorry`). It resolves only local imports, so
Mathlib and other packages are not scanned, and it does not compute which declarations a theorem actually uses.
Known gaps of the default mode: the `stop` tactic, `admit` directly before `⟩`, `autoImplicit` (info only),
hypotheses added with `variable` (`--strict-paths` covers the first three and `include`), and configuration gaps that need meaning (empty `theorem_names`, a solution module equal to
the challenge module). Treat its output as a review list for the trusted layer, next to comparator, not instead of it.

## Tests

```sh
python3 -I -m unittest discover -s tests -t .
```

## License

Apache-2.0.
