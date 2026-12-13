# lean-trust-linter

Artifact for the paper "Configuration-Aware Source Auditing of Lean 4 Proof Challenges" (Xiaobo Chen,
University of Massachusetts Amherst; Danqing Ma, Northeastern University).

`leantrust` is a read-only linter for the trust layer of Lean 4 `comparator` challenges. The comparator checks
that a solution proves exactly the statements of a challenge file, with permitted axioms only. It does not check
the challenge itself. `leantrust` reads the challenge, its local imports, the comparator configuration and the
lakefile as text, and reports constructs that make the trusted statement rest on more than it shows: an `axiom`,
a `sorry` inside a definition, `native_decide`, `implemented_by`, weakening options, unlisted axioms, wide trusted
bases. It never runs Lean, Lake or project scripts.

## Contents

| Path | What it is |
|---|---|
| `tool/` | `leantrust` 1.0.0 (Python 3.9+, standard library only), unit tests, `LICENSE` (Apache-2.0), `NOTICE` |
| `tool/examples/leantrust.yml` | GitHub Actions workflow (check on every pull request, SARIF upload) |
| `tool/examples/.leantrust.json` | allowlist entry for the elaboration-cache-reset idiom |
| `eval/seeded.py` | main seeded-defect specification (7 classes, 56 defects, 16 decoys) and the comparator model |
| `eval/indep_spec.py` | second, spec-based seeded-defect set |
| `eval/*.py`, `eval/run_all.sh` | evaluation scripts |
| `eval/ablation.py` | ablation in one counting unit: grep baselines, `--no-config`, default, allowlist, `--strict-paths` |
| `eval/candidate_trace.py` | lexical dependency trace for the five candidates (no Lean) |
| `eval/ci_demo.py` | worked CI review on two corpus configurations (gate `--fail-on review`) |
| `eval/make_numbers.py` | writes every number and generated table of the paper from `eval/results/` |
| `eval/results/` | per-case outcomes, findings, summaries, alert labels, test log |
| `eval/results/labels_*.tsv`, `grep_ph_labels.tsv` | precision labels (assigned by an AI coder; see below) |
| `eval/results/labels_scan_sample_v010.tsv` | scan sample of the pre-release build (verdicts in `labels_scan_sample_prerelease_verdicts.tsv`) |
| `eval/results/labels_recheck_codex_blind.tsv` | blind re-check by a second AI coder |
| `eval/results/labels_recheck_codex_nonblind.tsv` | non-blind re-check (first labels visible) |
| `eval/results/LABEL-RECHECK-CODEX-BLIND.md` | method and results of the blind re-check |
| `eval/results/codex_recheck_blind/` | exact prompts, items, schemas, answers and analysis of the blind re-check |
| `eval/results/ablation.json`, `ablation_items.tsv`, `ablation_seeded.jsonl` | ablation outputs; the TSV lists every item that `--strict-paths` or `--no-config` adds, with its source line |
| `eval/results/candidate_trace.json`, `candidate_review.tsv` | trace output and the source reading of each candidate (AI assistant, not expert-confirmed) |
| `eval/results/ci_demo/` | JSON and SARIF reports and exit statuses of the worked CI review |
| `eval/results/FREEZE-20261209.sha256` | hashes of the tool, rules and allowlist entry, frozen for later held-out runs |
| `eval/results/pilot_llm_screen_summary.json` | summary metrics of an earlier LLM fidelity-screen pilot cited in the paper |
| `MANIFEST.sha256` | SHA-256 of every file |

## Install and use

```sh
pip install "git+https://github.com/xiaobo-coder/lean-trust-linter@v1.0#subdirectory=tool"
leantrust check comparator*.json                      # config-aware check
leantrust check comparator*.json --format sarif -o leantrust.sarif
leantrust scan path/to/project --min-level flag       # plain scan, no config
leantrust check comparator*.json --strict-paths       # conservative rules (more items)
leantrust check comparator*.json --no-config          # ablation: ignore the config's names and axioms
leantrust rules
```

Or run in place without installing: `cd tool && python3 -m leantrust --help`. See `tool/README.md` for rules,
suppressions, output formats and known gaps.

## Reproduce

### 1. Unit tests and the numbers (no corpus needed)

```sh
cd tool && python3 -I -m unittest discover -s tests -t . && cd ..
mkdir -p out && python3 -I eval/make_numbers.py eval/results out tool
```

`out/numbers.tex`, `out/tab_seeded.tex`, `out/tab_paths.tex` and `out/tab_ablation.tex` hold every number and
generated table of the paper.

### 2. Full evaluation (needs the public corpora)

The corpora are not redistributed. Clone them at the pinned commits into one data folder, and extract the two
historical challenge versions from the OpenAI history:

```sh
D=$PWD/data && mkdir -p $D/oai-history && cd $D
git clone https://github.com/openai/math openai-math
git -C openai-math checkout 3344da59991ed94f9ba711217b29c1d760badfa6
git clone https://github.com/anthropics/formal-math anthropic-formal-math
git -C anthropic-formal-math checkout 6bb031d7ecd6f25331359cd20e5d4333f389da9b
for f in HarmonicGrowth DefocusingNLS; do
  git -C openai-math show adc7f1241b42e322a6451854ab7e4b4c146bf78a:lean/ComparatorChallenges/$f.lean > oai-history/$f.before.lean
  git -C openai-math show 42907c9e999cc00d6abe7a50bfc1023250edd1b9:lean/ComparatorChallenges/$f.lean > oai-history/$f.after.lean
done
cd .. && sh eval/run_all.sh $D
```

Treat the clones as untrusted data: the scripts read them as text and never build or run them; do not run `lake`
in them. `run_all.sh` overwrites `eval/results/` (keep a copy to compare) and writes the numbers and tables to
`out/`. The seeded runs copy challenge files into temporary folders and delete them afterwards. Scan-mode timing depends on the machine and its load. `scan_flags.jsonl` is written in the order in which parallel
workers finish, so its line order, and therefore the random sample in `labels_scan_sample.tsv`, can differ between
runs; the shipped sample is the one that was labeled (keep a copy before running). All other outputs are
deterministic (fixed seeds 20261204 and 20261205). `labels_scan_sample_verdicts.tsv`, `grep_ph_labels.tsv` and the
re-check files are labels, not script outputs, and `run_all.sh` does not change them.

## Labels

No person labeled the alerts. An AI coding assistant (Claude, Anthropic) assigned the precision labels on
2026-12-04; `eval/label_alerts.py` encodes its readings. A second AI coder (GPT-6.1-sol via the Codex CLI,
reasoning effort high), blind to the first labels, re-labeled all 178 items on 2026-12-05/06 and agreed on 176
(verdict kappa 0.92 on the 108 configuration alerts). The two disagreements (wide trusted bases of
isp-hilbert-spaces and vp-vnp) became agreements once the coder saw the README and the Statement.lean and
Challenge.lean headers. A non-blind Codex pass agreed on all 178. An expert reading of the 13 by-design and
candidate alerts is still the most useful check.

## Third-party material

Findings, labels and prompts quote short excerpts (single lines and small source windows) of the two analyzed
repositories, `openai/math` and `anthropics/formal-math`, both under Apache-2.0. No challenge file is
redistributed.

## Cite

See `CITATION.cff`: cite the paper (Xiaobo Chen and Danqing Ma) for the method and results, and the software
(Xiaobo Chen) for `leantrust` itself.

## License

Apache-2.0 (`LICENSE`, `tool/NOTICE`).
