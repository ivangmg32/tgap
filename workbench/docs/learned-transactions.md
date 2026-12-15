# Lightweight learned temporal transaction predictor

In **User Study**, select **Learned transaction predictor: fast cycle explanations**.
The model is also selectable in **Model & target** for Ethereum / Bytom and in
Laboratory. It uses the same TGAP transformations, validity gates, graph-mode
switching and exports as the analytical models. Application analysis's rolling
forecast panels retain their analytical models; they are not compatible with
this checkpoint's fixed forecast origin.

This is L2-regularized logistic regression on 13 temporal graph features, **not
a neural TGN**. It is a fast learned baseline for the same link-prediction task;
no equivalence to TGN accuracy or representation capacity has been demonstrated.
There is no training in participant requests and no PyTorch/GPU dependency.

## Prediction and time boundary

The scalar output is the mean sampled-link score for the same 42 observed
transfer pairs in the first held-out forecast week. Both the learned weights
and these queries remain frozen before/after every intervention. This is a
retrospective explanation of held-out observed links, not a population-calibrated
fraud probability or a live guarantee of future transactions.

Forecast origin is 2018-03-21 07:31:10 UTC (Unix 1521617470). Only 6,100 original
events strictly before this origin enter any input graph. The 3,696 later events
are withheld. When the learned model participates in a guided comparison, **all
compared models** receive this same history prefix. Earlier snapshot targets
are rejected because they would precede the checkpoint's training period.
The full source fixture remains byte-identical; analytical-only runs still use
all 9,796 events.

Directed and undirected checkpoints are trained separately. Undirected features
are symmetric in endpoint order. Source account selection uses the full supplied
file, so this is a fixed-cohort, transductive protocol, not an inductive discovery
benchmark. No manipulation labels are available.

## Features and training

Features are pair/reverse frequency, sender/receiver activity, distinct partners,
pair/reverse recency, log raw incoming/outgoing volume, closing two-/three-step
simple paths, and recent strictly ordered two-step closing paths. A closing path
runs from a candidate destination back to its source. Ordered-path features use
a fixed 24-hour history; recency decays over seven days. These model settings
remain fixed when the explainer's cycle settings change. Amount features use
log scaling; stored source integers are never rescaled or rewritten.

Events are divided into non-overlapping seven-day forecast windows. Features
are extracted strictly before each window, and labels indicate whether a pair
transacts in the following week. Complete forecast windows are split by time
at 70%/85%, not by shuffling event rows. L2 strength is selected from 0.1/1/10/100
using validation AP, then coefficients/scaling are refit on train+validation.
The test weeks remain held out. Partial final target weeks are omitted.

Each positive pair/week has one negative. Negatives mix historical inactive
pairs (up to half the negative sample) and uniformly sampled inactive pairs;
negatives do not occur in that target week. Scores reflect this case-control
sampling protocol. Absence of a transaction is not evidence of fraud.

The held-out test contains 502 pair/week examples (251 positive, 251 negative)
over six weeks. Measured values on the supplied data:

| Mode | Learned AUC | Learned AP | Recency AP | Without path features AP |
|---|---:|---:|---:|---:|
| Directed | 0.94235 | 0.94232 | 0.93808 | 0.95303 |
| Undirected | 0.95106 | 0.95025 | 0.93165 | 0.94745 |

Path features do not universally improve performance: removing them improved
directed AP in this test. Coefficients and TGAP responses do not prove a causal
financial role for cycles. A controlled comparison with TGN, multiple data
samples and repeated negative-sampling seeds is still needed for stronger
model-quality claims.

## Counterfactual assumptions and outputs

Cycle interventions carry explicit synthetic event times. Topology-only
interventions can introduce untimed edges; for model features those edges get
one assumed event at their snapshot midpoint (before the forecast origin).
This assumption is exported and is not an observed transaction. Original timed
events are preserved. Removing a node's history leaves the future query set
fixed; affected features become empty rather than silently dropping a query.

The report contains held-out AUC/AP, simple recurrence/recency/path baselines,
the model without path features, frozen standardized coefficients, the forecast
origin, query pairs and checkpoint/source SHA256. CSV exports include
`trained_protocol`, `model_evaluation` and `model_coefficients`; JSON contains
the full protocol. SVG/PNG, standalone HTML/print and bulk-image export include
the new evaluation figure. Coefficients are not causal importance values.

Reproduce training and checks from the checkout:

```sh
OPENBLAS_NUM_THREADS=1 .venv/bin/python workbench/scripts/train_transaction_predictor.py
.venv/bin/python -m pytest -q tests/test_transaction_predictor.py
PYTHONPATH=workbench:workbench/tests .venv/bin/python -m pytest -q workbench/tests/test_learned_transaction.py
# Start the isolated loopback fixture in another terminal:
PYTHONPATH=workbench:workbench/tests .venv/bin/python workbench/tests/serve_test_instance.py
.venv/bin/python workbench/tests/learned_transaction_browser_check.py
.venv/bin/python workbench/tests/learned_transaction_browser_check.py --full --output /tmp/tgap-learned-full
```

The training script writes small JSON checkpoints under `fixtures/models/`.
Coefficients and evaluation are reproducible; floating-point roundoff across
numerical-library/hardware versions should be accounted for when comparing a
retrained checkpoint. Model inference is stateless and deterministic for a
fixed checkpoint and graph history.

## Local performance and integration audit

On the development CPU, a complete prediction including feature extraction
averaged approximately 14 ms (directed) / 25 ms (undirected) across 25 calls.
The ordinary guided preset completed in 8.7 / 31.6 seconds in the recorded
runs. A seven-model, eight-concept comparison with three request sizes, both
intervention directions, seed repeats and matched comparisons completed in
61.2 / 89.5 seconds and produced 336 rows per graph mode. These are local
measurements, not a latency guarantee for the deployed server or a TGN speed
comparison. Most full-study time remains in counterfactual graph search.

The full web/new-model suite passed 163 tests and 27 subtests; 33 focused core
metric/cycle/predictor tests passed. Browser checks covered directed and
undirected User Study reports, all seven models and eight concepts, SVG/PNG,
CSV/JSON/HTML exports, chart bounds, mobile width and every Laboratory result
tab. New-model training occurs offline and is excluded from all web requests.
