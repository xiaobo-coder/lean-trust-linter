# Blind AI second-coder re-check of the precision labels (Codex)

**Status: AI labels only. No human has reviewed these labels or this comparison.**

- Coder: OpenAI Codex CLI 0.174 (`codex exec`), model `gpt-6.1-sol`, reasoning effort `high`, through a hosted cloud endpoint.
- Date: 2026-12-05/06 (overnight run).
- Isolation: read-only sandbox, shell tool, MCP servers, web search, plugins and apps disabled, empty temporary working directory, `--ephemeral`, structured output (`--output-schema`). Codex could not open files. All context (numbered source windows of ±12 lines, configuration JSON, import lines, lakefile excerpts) was extracted as plain text from local read-only copies of the two public repositories at the pinned commits. Nothing in those copies was built, run or imported.
- Blind: Codex saw only rule, level, file, line, declaration, the linter's `detail` field and the context. It did not see `construct_ok`, `verdict`, `note`, the grep `label`/`note`, or the author's own (non-blind) Codex run.
- Prompts (exact text sent): `codex_recheck_blind/prompt_config_{1..4}.txt`, `prompt_scan_{1,2}.txt`, `prompt_grep_1.txt`, follow-up `prompt_config_followup_104_108.txt`; items `items_*.jsonl`; schemas `schema_*.json`; raw answers `out_*.json`, `followup_104_108.json`; analysis `analysis.json`. The per-call log (tokens, cost, prompt SHA-256, local paths) and the orchestration scripts are not included.
- Output labels: `labels_recheck_codex_blind.tsv` (178 rows: id, set, file, line, rule, Codex construct_ok / verdict / grep label, one-line reason, plus follow-up verdict for items 104 and 108). The original label files and the author's own non-blind Codex run (`labels_recheck_codex_nonblind.tsv`) were not modified.

## Label definitions given to Codex

Taken from `eval/label_alerts.py` (docstring and rules) and Section RQ1 / Table 1 of `paper/main.tex`:

- `construct_ok`: the reported construct is really there, in code (not in a comment or string, not part of a longer identifier), and the reporting rule is the right rule for it.
- `verdict` (config alerts only): `by_design` (the project visibly intends it, e.g. lakefile or documentation marks the statement files as trusted) | `benign` (real but harmless, e.g. a metaprogram that only resets an elaboration cache) | `sanctioned` (allowed by the configuration, e.g. named in `definition_names`) | `candidate` (could change what the trusted statement means or widen the trusted base, undocumented; needs expert review) | `false_positive`.
- grep-ph lines: `construct` (a matched word is a real construct in code) | `comment` (all matched words are in a comment, docstring or string).
- The rule descriptions of Table 1 (`sorry_in_def`, `sorry_in_proof`, `opaque_decl`, `env_meta_cmd`, `config_wide_trusted_base`, ...) were given in paraphrase; the exact text is in the prompt files.

## Results (first blind pass)

| Set | Items | Agreement with original labels | Cohen's kappa | Agreement with author's non-blind Codex run |
|---|---|---|---|---|
| Config alerts, construct_ok | 108 | 108/108 | undefined (all "yes" on both sides; no variance) | 108/108 |
| Config alerts, verdict | 108 | 106/108 | 0.921 (5 classes); 0.824 (candidate vs not) | 106/108 |
| Scan sample, construct_ok | 57 | 57/57 | undefined (all "yes") | 57/57 |
| grep-ph lines, construct/comment | 13 | 13/13 | 1.000 | 13/13 |
| **All** | **178** | **176/178** | | **176/178** |

Verdict confusion (original -> Codex): benign->benign 94, by_design->by_design 6, by_design->candidate 2, candidate->candidate 5, sanctioned->sanctioned 1.

Kappa is undefined for construct_ok because every alert got "yes" from both coders; report raw agreement there (108/108, 57/57).

### Disagreement list (first pass)

| id | Config | Rule | Original | Codex (blind) | Context | Codex reason |
|---|---|---|---|---|---|---|
| 104 | anthropic-formal-math/isp-hilbert-spaces/comparator.json | config_wide_trusted_base | yes / by_design | yes / candidate | Challenge.lean imports local Statement.lean (2 files in closure) | "Challenge imports local Statement, widening the trusted base without an explicit trust designation in the shown text." |
| 108 | anthropic-formal-math/vp-vnp/comparator.json | config_wide_trusted_base | yes / by_design | yes / candidate | same pattern | same |

Codex's reason is correct as a statement about the evidence. The lakefiles of `isp-hilbert-spaces` and `vp-vnp` contain **no** "Trusted" comments (0 lines match `# Trusted`), unlike `3sum-apsp` (3), `eth` (2) and `lattices` (5). The prompt showed lakefile excerpts only. The intent is documented elsewhere: the README of each project says "Read the statement. Statement.lean ..." and Challenge.lean's header says "This file imports Statement.lean alone, and that file imports Mathlib alone."

### Follow-up (1 extra call, same model, still blind)

Items 104 and 108 were re-sent with the README (first 30 lines) and the headers of Challenge.lean and Statement.lean added. Codex then labeled both `by_design` ("README explicitly identifies Statement.lean as the statements readers must inspect"). After the follow-up, agreement is **178/178** with the original labels and with the author's run.

## Would any paper number change?

If the two first-pass disagreements were resolved Codex's way (by_design -> candidate):

| Macro | Paper | Codex first pass | After follow-up |
|---|---|---|---|
| LabConstructOK | 108/108 | 108/108 | 108/108 |
| LabBenign / LabSanctioned / LabFalsePos | 94 / 1 / 0 | 94 / 1 / 0 | same |
| LabByDesign | 8 | 6 | 8 |
| LabCandidate | 5 | 7 | 5 |
| LTActionablePct (C/A) | 4.6 % (5/108) | 6.5 % (7/108) | 4.6 % |
| LTActionableAfterPct (after allowlist) | 35.7 % (5/14) | 50.0 % (7/14) | 35.7 % |
| ScanSampleOK | 57/57 | 57/57 | 57/57 |
| GrepPhReal / GrepPhComment / GrepPhActionablePct | 2 / 11 / 15.4 % | 2 / 11 / 15.4 % | same |

So no number changes once Codex sees the README. One **sentence** in the draft of 2026-12-05 was not accurate as written, whoever labels: RQ1 says "The 8 by-design alerts are Anthropic configurations whose lakefiles mark the extra statement files as trusted." This holds for 6 of the 8 (3sum-apsp ×2, eth, lattices ×3). For isp-hilbert-spaces and vp-vnp the trust designation is in the README and the Challenge.lean header, not in the lakefile. The `note` column of `labels_config.tsv` (rows 104, 108) and the comment `ANTHROPIC_TRUSTED_BY_DESIGN` in `label_alerts.py` carry the same imprecision. The paper, the `note` column of `labels_config.tsv` (rows 104 and 108) and `label_alerts.py` were corrected afterwards (2026-12-06); no number changed.

## Caveats

- Both coders are AI models (original labels: Claude via the author's coding agent; this re-check: GPT-6.1-sol). They may share blind spots. 176 of 178 items are near-deterministic cases (cache-reset idiom, real `opaque`/`sorry` keywords), so high agreement here is expected and does not show much about the hard calls.
- The hard calls are the 5 candidates and 8 by-design alerts (13 items). On these the blind coder agreed on 11/13 at first pass and 13/13 with more context.
- The author's non-blind run saw the original labels, so its 178/178 agreement is weaker evidence than this blind run.

## What a human should look at first

1. Items 104 and 108 (isp-hilbert-spaces, vp-vnp wide trusted base): is a README statement enough to call a two-file trusted base "by design"?
2. The 5 candidate items (7, 8, 9, 63, 100): agreed by both AI coders, but they are the paper's headline findings and need an expert reading.
3. Item 38 (sanctioned `sorry` definition in ElementaryPositivity) and the other 6 by-design items.
4. A spot check of a few env_meta_cmd items whose marked line is `run_cmd do` (the cache reset is on the following lines).

## Per-file agreement (first pass; items per file and how many matched the original labels on all labeled fields)

| Set | File | Items | Agree (first pass) |
|---|---|---|---|
| config | anthropic-formal-math/3sum-apsp/comparator-endstatement.json | 1 | 1 |
| config | anthropic-formal-math/3sum-apsp/comparator-paperstatements.json | 1 | 1 |
| config | anthropic-formal-math/eth/comparator.json | 1 | 1 |
| config | anthropic-formal-math/isp-hilbert-spaces/comparator.json | 1 | 0 |
| config | anthropic-formal-math/lattices/comparator-machine.json | 1 | 1 |
| config | anthropic-formal-math/lattices/comparator-paper1.json | 1 | 1 |
| config | anthropic-formal-math/lattices/comparator-papers2to4.json | 1 | 1 |
| config | anthropic-formal-math/vp-vnp/comparator.json | 1 | 0 |
| config | openai-math/lean/ComparatorChallenges/BenjaminiSchramm.lean | 5 | 5 |
| config | openai-math/lean/ComparatorChallenges/BoltzmannNonuniqueness.lean | 1 | 1 |
| config | openai-math/lean/ComparatorChallenges/CartierChartCompactnessSupport.json | 1 | 1 |
| config | openai-math/lean/ComparatorChallenges/CharacterVarietiesAllSeamsSupport.json | 1 | 1 |
| config | openai-math/lean/ComparatorChallenges/CoordinateTrace.lean | 1 | 1 |
| config | openai-math/lean/ComparatorChallenges/CylinderCovering.lean | 10 | 10 |
| config | openai-math/lean/ComparatorChallenges/DefocusingNLS.lean | 15 | 15 |
| config | openai-math/lean/ComparatorChallenges/EinsteinFour.lean | 2 | 2 |
| config | openai-math/lean/ComparatorChallenges/ElementaryPositivity.lean | 1 | 1 |
| config | openai-math/lean/ComparatorChallenges/HodgeConjectureCMAbelianVarieties/main.json | 1 | 1 |
| config | openai-math/lean/ComparatorChallenges/InvariantIsing.lean | 8 | 8 |
| config | openai-math/lean/ComparatorChallenges/IrrationalRotation.lean | 11 | 11 |
| config | openai-math/lean/ComparatorChallenges/KMedianRefinedRecovery.lean | 1 | 1 |
| config | openai-math/lean/ComparatorChallenges/KadisonSimilarity.lean | 2 | 2 |
| config | openai-math/lean/ComparatorChallenges/LaughlinFock.lean | 1 | 1 |
| config | openai-math/lean/ComparatorChallenges/MultitapeWeakETH.lean | 1 | 1 |
| config | openai-math/lean/ComparatorChallenges/NavierStokesVelocity.lean | 1 | 1 |
| config | openai-math/lean/ComparatorChallenges/ProductBrown.lean | 1 | 1 |
| config | openai-math/lean/ComparatorChallenges/StandardMapComponents.lean | 1 | 1 |
| config | openai-math/lean/ComparatorChallenges/StandardMapLyapunov.lean | 1 | 1 |
| config | openai-math/lean/ComparatorChallenges/ThorpRemaining.lean | 8 | 8 |
| config | openai-math/lean/ComparatorChallenges/ThorpRouting.lean | 24 | 24 |
| config | openai-math/lean/ComparatorChallenges/WeightedSweepMoments.lean | 1 | 1 |
| config | openai-math/lean/OAI/AlgebraicGeometry/CharacterVarieties/Frames/MarkedFrames.lean | 1 | 1 |
| grep | anthropic-formal-math/eth/Challenge.lean | 1 | 1 |
| grep | anthropic-formal-math/isp-hilbert-spaces/Challenge.lean | 1 | 1 |
| grep | anthropic-formal-math/lattices/PaperDetails/P01/Subroutines.lean | 2 | 2 |
| grep | anthropic-formal-math/vp-vnp/Challenge.lean | 1 | 1 |
| grep | anthropic-formal-math/zeta23/Challenge.lean | 2 | 2 |
| grep | openai-math/lean/ComparatorChallenges/DefocusingNLS.lean | 1 | 1 |
| grep | openai-math/lean/ComparatorChallenges/HodgeConjectureCMAbelianVarieties/HodgeConjecture/Definitions/Algebra/DeRham/Basic.lean | 1 | 1 |
| grep | openai-math/lean/ComparatorChallenges/HodgeConjectureCMAbelianVarieties/HodgeConjecture/Lemmas/AlgebraicTopology/Sheaf/CohomologyStalkVanishing.lean | 1 | 1 |
| grep | openai-math/lean/ComparatorChallenges/HodgeConjectureCMAbelianVarieties/HodgeConjecture/Lemmas/AlgebraicTopology/Singular/Excision/CoverSmallQuasiIso.lean | 1 | 1 |
| grep | openai-math/lean/ComparatorChallenges/NavierStokesVelocity.lean | 1 | 1 |
| grep | openai-math/lean/OAI/AlgebraicGeometry/CharacterVarieties/Frames/MarkedFrames.lean | 1 | 1 |
| scan | anthropic-formal-math/lattices/Challenge/Paper1.lean | 2 | 2 |
| scan | anthropic-formal-math/lattices/proof/Crypto/Lang/Surface/Context.lean | 1 | 1 |
| scan | anthropic-formal-math/lattices/proof/Crypto/Util/ByRecursor.lean | 1 | 1 |
| scan | anthropic-formal-math/lattices/proof/CryptoMeta/IndexBound.lean | 1 | 1 |
| scan | anthropic-formal-math/lattices/proof/QL/Extract/Memo.lean | 7 | 7 |
| scan | anthropic-formal-math/lattices/proof/QL/Host/Oblivious/Load.lean | 2 | 2 |
| scan | anthropic-formal-math/lattices/proof/QL/Tactic/Num/Sign.lean | 1 | 1 |
| scan | anthropic-formal-math/zeta23/Challenge.lean | 1 | 1 |
| scan | openai-math/lean/ComparatorChallenges/ContingencyTables.lean | 1 | 1 |
| scan | openai-math/lean/ComparatorChallenges/ContinuumCoulombHardness.lean | 1 | 1 |
| scan | openai-math/lean/ComparatorChallenges/DefocusingNLS.lean | 2 | 2 |
| scan | openai-math/lean/ComparatorChallenges/DirectCrouzeix.lean | 1 | 1 |
| scan | openai-math/lean/ComparatorChallenges/ElementaryPositivity.lean | 1 | 1 |
| scan | openai-math/lean/ComparatorChallenges/GaussianPropeller.lean | 1 | 1 |
| scan | openai-math/lean/ComparatorChallenges/GaussianReplacement.lean | 1 | 1 |
| scan | openai-math/lean/ComparatorChallenges/InvariantIsing.lean | 1 | 1 |
| scan | openai-math/lean/ComparatorChallenges/IrrationalRotation.lean | 1 | 1 |
| scan | openai-math/lean/ComparatorChallenges/JointDickman.lean | 1 | 1 |
| scan | openai-math/lean/ComparatorChallenges/LocalSmoothing.lean | 1 | 1 |
| scan | openai-math/lean/ComparatorChallenges/MatrixExponent.lean | 1 | 1 |
| scan | openai-math/lean/ComparatorChallenges/NavierStokesVelocity.lean | 1 | 1 |
| scan | openai-math/lean/ComparatorChallenges/PartitionConsistency.lean | 1 | 1 |
| scan | openai-math/lean/ComparatorChallenges/SubexponentialSAT.lean | 1 | 1 |
| scan | openai-math/lean/ComparatorChallenges/ThorpRouting.lean | 2 | 2 |
| scan | openai-math/lean/ComparatorChallenges/ThreeStateSupercritical.lean | 1 | 1 |
| scan | openai-math/lean/ComparatorChallenges/TypeSystemNormalization.lean | 1 | 1 |
| scan | openai-math/lean/OAI/Algorithms/SubexponentialSAT/SqrtLog/LeafProgramPreparedRecoveryWitness.lean | 1 | 1 |
| scan | openai-math/lean/OAI/Computability/BinPacking/PCP/PCPIteration.lean | 1 | 1 |
| scan | openai-math/lean/OAI/Computability/BorderVNP/DiagonalCalendarEarnedOriginalReportPoints.lean | 1 | 1 |
| scan | openai-math/lean/OAI/Hierarchy/DescentPurchasedFinalSiteArguments.lean | 2 | 2 |
| scan | openai-math/lean/OAI/Hierarchy/DescentRegisteredAcceptedArguments.lean | 1 | 1 |
| scan | openai-math/lean/OAI/Hierarchy/TaggedWideSelectedSignedBits.lean | 1 | 1 |
| scan | openai-math/lean/OAI/MathematicalPhysics/ContinuumCoulomb/Programs/ContactRationalGadgetProgram.lean | 1 | 1 |
| scan | openai-math/lean/OAI/MathematicalPhysics/ContinuumCoulomb/Programs/ContactSourceInputProgram.lean | 1 | 1 |
| scan | openai-math/lean/OAI/MathematicalPhysics/ContinuumCoulomb/Programs/CoulombEvaluationProgram.lean | 1 | 1 |
| scan | openai-math/lean/OAI/MathematicalPhysics/ContinuumCoulomb/Programs/ManufacturedFieldProgram.lean | 1 | 1 |
| scan | openai-math/lean/OAI/MathematicalPhysics/ContinuumCoulomb/Programs/MediatorThreeStageProgram.lean | 1 | 1 |
| scan | openai-math/lean/OAI/MathematicalPhysics/ContinuumCoulomb/Programs/TransformedGaussProgram.lean | 1 | 1 |
| scan | openai-math/lean/OAI/MathematicalPhysics/ContinuumCoulomb/Quantum/QuantumAxisSampleProgram.lean | 1 | 1 |
| scan | openai-math/lean/OAI/MathematicalPhysics/ContinuumCoulomb/Quantum/QuantumEvenTapeProgram.lean | 1 | 1 |
| scan | openai-math/lean/OAI/MathematicalPhysics/ContinuumCoulomb/Quantum/QuantumHistoryDeltaProgram.lean | 1 | 1 |
| scan | openai-math/lean/OAI/MathematicalPhysics/ContinuumCoulomb/Quantum/QuantumListPathStep.lean | 1 | 1 |
| scan | openai-math/lean/OAI/MathematicalPhysics/ContinuumCoulomb/Quantum/QuantumListRouteProgram.lean | 1 | 1 |
| scan | openai-math/lean/OAI/MathematicalPhysics/ContinuumCoulomb/Quantum/QuantumOrderedLabelFamily.lean | 1 | 1 |
| scan | openai-math/lean/OAI/MathematicalPhysics/ContinuumCoulomb/Quantum/QuantumRawSchedule.lean | 1 | 1 |
| scan | openai-math/lean/lakefile.lean | 1 | 1 |
