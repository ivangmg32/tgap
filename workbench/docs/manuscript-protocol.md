# Manuscript cycle protocol and evaluation

Choose **User Study → Manuscript protocol: event TGN and cycle explanations**.
All controls remain editable. This is a runnable research protocol, not a claim
that the supplied dataset establishes manipulation or causal effects.

## Versioned definitions

Legacy v2 reproduces previous runs: simple structural cycles, at least one
strict-time witness within the chosen duration, nodes plus unique-pair
normalization, half-open windows retaining inactive nodes, and greedy metric
changes. Existing presets keep this definition.

Manuscript v3 follows the draft's formal non-decreasing timestamp inequality,
including ties, with no sequential duration bound. Sequential cycles count
combinations of individual interaction instances modulo rotation. A dynamic
program counts them without materializing the event Cartesian product. Projection
cycles count simple node cycles in the aggregated graph. Denominators use temporal
interaction counts, as the draft defines its temporal edge set. This interpretation
is explicit because the draft also discusses aggregated digraphs and calls the
sequential definition “strict” in prose. The authors should reconcile these terms.

Windows are closed, have active endpoint nodes, and can count projection or
sequential cycles. Overlapping windows can share boundary events. Empty windows
contribute zero. Limits remain 2,000 structural cycles per panel, 100,000 DFS
visits, 200,000 sequential counting operations per structural cycle and 64
windows. Truncation is recorded and excluded by the validity gate. Window-limited
means cover only reported windows.

The manuscript targets directed graphs. Undirected projection cycles identify
reversals and start at length three. The undirected sequential extension uses
one canonical traversal; it is explicitly an implementation convention and is
not a claim that the manuscript defines this case.

Positive requests attempt ceil(alpha × cycle_budget) synthetic short cycles.
Negative requests attempt ceil(abs(alpha) × observed cycle count) targeted pair
removals, capped by the resource budget. Proposals are retained only when the
normalized concept moves in the intended direction. Requested/applied/capped
counts are exported. Projection removals delete all instances of a selected
pair; window removals retain instances outside the selected window. Positive
projection events use uniform times; sequential event times are ordered; window
edits stay inside the selected window. Original snapshot assignment uses event
time. Amount options are global event mean, incident-neighborhood mean, and
per-edge empirical cycle-template amounts (repeated cyclically when lengths
differ). Missing templates fall back to the global mean. Raw amount units remain
unverified. Event edit costs are separate from unique-edge edit costs.

## Event TGN

This optional model is a real neural temporal graph model: PyG TGNMemory,
16-dimensional GRU memory, 8-dimensional time encoding, directional temporal
graph attention and an ordered link decoder. Undirected readout is symmetric.
Times use milliseconds relative to the source origin; time encodings use days.
Replay uses deterministic 128-event batches; equal-time events have a deterministic
endpoint order. This finite-batch convention should be recorded in experiments.

Training is offline. Three seeds (42,43,44), epoch choices (2,4,8), and validation
AP select the checkpoint; held-out test data never select weights. Refit uses
training plus validation. The same chronological weekly targets and sampled
negative pairs as the lightweight baseline are used. The account cohort is
transductive, having been selected from the complete source. Testing later weeks
observes earlier test-week events as history, without retraining. The web output
uses a fixed positive-pair query set from the first test week and never observes
that week's events. Each prediction resets memory, replays prefix history, and
scores identical queries. Checkpoints are JSON tensors, not executable pickle.

Install the optional CPU runtime in the same environment as the web service:

```bash
python -m pip install 'torch>=2.4,<3' --index-url https://download.pytorch.org/whl/cpu
python -m pip install 'torch_geometric>=2.6,<3'
python workbench/scripts/train_event_tgn.py  # optional reproducible offline refit
```

Without these dependencies, other models still work and the neural option is
unavailable. The bundled checkpoints were trained with CPU PyTorch 2.14.1 and
PyG 2.8.1. Measured predictive AP of the selected neural checkpoint is about
0.690 directed / 0.777 undirected, below the logistic baseline (0.942 / 0.950).
Neural architecture alone does not establish a better model. All quality results
use balanced sampled pair/week examples, not population manipulation labels.

Neural jobs have bounded limits: guided 480 seconds / 460 CPU seconds,
Laboratory 240 / 230, 1,100 MiB monitored RSS and 4 GiB address space. Other job
limits remain unchanged. Detailed figures have a separate 10-second / 128-call
budget and can legitimately report incomplete coverage. No training runs in a
participant request.

## RQ1: explanation evaluation

Four separate diagnostics are available in User Study and JSON/CSV/HTML/PDF:

* **Gummadi-style threshold sparsity** adapts the author's public implementation
  to mean absolute TGAP concept impacts: fraction strictly below raw thresholds
  0, .1, …, 1. Units remain explicit and incompatible units are separated.
  [Primary implementation](https://github.com/agummadi1/Evaluating_Whitebox_XAI/blob/main/4%20Metrics/IG/d7_dnn_4m_ig.py).
* **Max-normalized threshold sparsity** is separately labelled. It is undefined
  for an all-zero response vector. No-op and invalid directions are excluded;
  valid directions are averaged per concept. Sparsity is descriptive, not proof
  of explanation quality.
* **Intensity-holdout response** fits signed sensitivity at the selected request
  size and predicts model changes at other request sizes from achieved changes.
  Repeated achieved changes, invalid rows, no-ops and incompatible units are
  excluded. MAE/RMSE remain in model-output units. Model, graph and seed are
  shared: this is local response extrapolation, not external generalization.
* **Group deletion** compares cumulative ranked edge deletions with a seeded
  random order of the same actually measured edge subset at k=0,1,2,4,8.
  Ranking uses single-edge occlusions, while larger groups test interactions.
  One random order is descriptive, not a significance test. Coverage is shown.

These diagnostics do not replace the static published known-truth reference or
claim a mathematically true attribution for the real dataset. Attribution
variation across separately trained TGN seeds is still unavailable; the seed
table reports predictive quality only.

## RQ2: expert evidence

No manipulation labels are supplied. Download the run's empty label CSV template,
fill 1 for evidence-backed relevant entities, 0 for documented negatives, leave
unknowns blank, and provide an evidence reference. Nodes, whole-history pairs,
and observed pair/snapshot cells are separate units; individual transaction
attribution is not inferred. Templates include request and source hashes.

Only measured occlusion candidates can be uploaded. Labels and evaluation
versions are private to the account and bounded to 60 KB per CSV and 30 versions
per run. Duplicate identities, reverse duplicates in undirected mode, invalid
classes, wrong hashes and unmeasured entities are rejected. Unlabelled entities
are excluded. Both classes are required for AP/ROC AUC. Ties are grouped, so
scores do not depend on entity order.

The evaluation compares actual absolute model occlusion rankings and, separately,
projection-cycle participation rankings on the labelled measured subset.
Projection participation is computed across all enumerated cycles up to the
chosen length, not just the 30 examples. Truncated searches do not support region
metrics. Cycle participation is descriptive, not a TGAP attribution. Per-event or
future-period detection accuracy and causal manipulation claims are unsupported.

Post-hoc annotations have immutable hashes and timestamps. They are exported
separately from original experiment measurements. Delete them using the private
label controls; study withdrawal also deletes them. Previously downloaded files
remain under the downloader's control. Evidence references are user supplied,
not independently verified. Without real labels the interface explicitly reports
that real-world association has not been evaluated.

## Verification on the supplied data

The all-model audit uses all eight concepts, all eight models and both request
directions at 10%, separately in directed and undirected mode: 128 rows per mode.
The local CPU run completed in about 29 / 18 seconds respectively, with no failed
stages and no wrong-direction accepted interventions. Each mode contained 104
valid rows (including 24 explicitly marked no-ops) and 24 excluded rows (16
edge-count infeasible, eight saturated). Excluded or no-op rows are not evidence
of a missing chart or zero sensitivity. Timing depends on hardware and load.
