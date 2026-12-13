#!/bin/sh
# leantrust evaluation. No model calls, no network, no Lean. Data is read-only and never built or executed.
# usage: sh eval/run_all.sh <data_root>   (data_root holds openai-math/, anthropic-formal-math/, oai-history/)
set -e
B=$(cd "$(dirname "$0")/.." && pwd)
D=${1:?usage: sh eval/run_all.sh <data_root>}
R=$B/eval/results
mkdir -p $R
cd /tmp
python3 -I -m unittest discover -s $B/tool/tests -t $B/tool > $R/tests.log 2>&1
python3 -I $B/eval/corpus_check.py $D $R 4 > $R/corpus_check.log 2>&1
python3 -I $B/eval/run_seeded.py $D $R > $R/run_seeded.log 2>&1
python3 -I $B/eval/run_indep.py $D $R > $R/run_indep.log 2>&1
python3 -I $B/eval/historical_and_noise.py $D $R > $R/historical_and_noise.log 2>&1
python3 -I $B/eval/suppression_demo.py $D $R > $R/suppression_demo.log 2>&1
python3 -I $B/eval/label_alerts.py $D $R > $R/label_alerts.log 2>&1
# ablation (one counting unit), lexical trace of the five candidates, worked CI review
python3 -I $B/eval/ablation.py $D $R > $R/ablation.log 2>&1
python3 -I $B/eval/candidate_trace.py $D $R > $R/candidate_trace.log 2>&1
python3 -I $B/eval/ci_demo.py $D $R > $R/ci_demo.log 2>&1
# labels_scan_sample_verdicts.tsv holds the AI coder's reading of labels_scan_sample.tsv (see the paper)
mkdir -p $B/out
python3 -I $B/eval/make_numbers.py $R $B/out $B/tool > $R/make_numbers.log 2>&1
echo done
