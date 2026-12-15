# Directed cyclic transaction experiments

Open **User Study** and choose **Directed transaction cycles: Ethereum / Bytom**
in the ready-made scenarios. Configure graph mode and cycle settings in the
Dataset step, then Review & run. Cycle research appears directly in the study
report; graph-mode controls rerun the study without leaving it. SVG/PNG, CSV,
HTML/PDF and bulk-image exports are available there. Laboratory retains a
separate entry point for independent experiments.

## Data

The supplied file has 9,796 rows and 100 accounts. Columns are sender, receiver,
Unix seconds, raw amount. Six equal-duration observation windows retain every
account, edge direction and every repeated transaction in an `events` attribute.
Edge `weight` is the sum of raw amounts. The source schema does not establish a
verified decimal scale, so amounts are not labelled ETH. No manipulation labels
or external ground truth were supplied. Self-transfers are excluded and counted
in metadata (zero in this file). Communities use the first window only; account
selection uses the complete supplied file and is descriptive, not a held-out
forecast evaluation. First-window community selection is not evidence that the
whole experiment is free from selection leakage.

Rebuild the fixture with:

```sh
.venv/bin/python workbench/scripts/prepare_cycle_dataset.py
```

The raw input is in `realdata/datasets/ethereum_bytom.txt`; its SHA-256 is recorded
in fixture metadata. The application never reads Downloads at runtime.
Legacy fixtures already collapsed to undirected edges cannot recover original
transaction directions: explicitly selecting directed mode gives each stored
edge one deterministic orientation, reported in provenance. Synthetic times
are snapshot indices and are labelled as such.

## Definitions and algorithm

Cycles are simple vertex cycles, with lengths 2–K for directed graphs and 3–K
for undirected graphs. Rotations count once; opposite directed orientations
count separately. The default K is 4, configurable up to 6. Self loops do not
count. Projection merges all observed edges. A deterministic depth-first
search starts at each vertex and visits only higher-ranked vertices before
returning to its start. This avoids duplicate rotations. Undirected reversals
are also deduplicated.

Sequential cycles require at least one rotation whose observed event times
strictly increase, with final minus initial time at most the selected duration
(default one day). For each candidate first event, sorted per-edge event times
are searched greedily by binary search. This returns a feasible earliest
continuation if one exists. Repeated transactions are retained. The count is
of structural cycles with a witness, not all transaction combinations. It does
not require amounts to be equal or prove that identical funds circulated.

Sliding windows use actual event times, with configurable duration (default 60
days) and stride (30 days). Intervals are left-inclusive, right-exclusive;
windows start at the earliest event and continue while their start is within
the observed range. Inactive nodes remain. No-event graphs use supplied
snapshots. The reported metric is the mean of window-normalized counts.

Normalization is **cycle count / (number of nodes + number of unique edges)**.
Enumeration has a 2,000-cycle and 100,000-traversal budget per panel, and at most
64 sliding windows. Limits and truncation are exported. Truncated counts are
lower bounds, and corresponding explanation rows are excluded from valid
analysis. This bounded implementation does not claim exhaustive enumeration of
arbitrary large graphs or cycles longer than K.

## Interventions and interpretation

Positive requests add short cycle-closing transfers; negative requests remove
cycle edges. Up to 12 accepted edits are attempted, with bounded candidate
search. An edit is retained only when it moves the measured normalized target
in the requested direction. Inputs and node sets are preserved; edge count,
transaction volume, degrees, communities' connection counts and other cycle
concepts can change. Strategies assign a global mean transaction amount, a
mean among transactions incident to candidate endpoints, or one observed amount
from an existing cycle. Added events are marked synthetic and placed within
the observation interval. They are hypothetical transfers, not observations.

The requested relative change may be overshot, discretized or unattainable.
Zero-baseline requests target an absolute normalized level; the existing
explainer reports this change in absolute units. No feasible change and wrong
direction are explicit exclusions. Compare actual achieved changes and side
effects, rather than treating the request as achieved. This is a bounded
addition/deletion intervention, not an edge-budget-preserving rewiring or
minimum-flow decomposition algorithm.

Directed density uses n(n−1), clustering uses NetworkX's directed definition,
and centralization uses total in-plus-out degree with twice the undirected
Freeman denominator. Cohesion explicitly uses the weak undirected projection.
Community matrices preserve sender/receiver order. Existing structural
transformations are topology interventions and may create edges without
transaction times; sequential analysis then has no observed witness for those
edges. Use cycle transformations for explicitly timed synthetic transfers.

## Outputs for the paper

Cycle research includes normalized concept counts, observation-window cycle
trajectories, overlapping sliding-window trajectories, cycle-length counts,
transaction counts and raw volume, reciprocity, strong components (ordinary
components in undirected mode), account in/out degree and amount, strict-time
witnesses, edge-edit cost and a before/after cycle side-effect table. Full JSON
preserves definitions and search limits; Cycle tables CSV exports measurements;
SVG and PNG export each chart. Existing model sensitivity, achieved-change,
local occlusion, temporal response and concept sparsity outputs remain available.
Edge-edit ratio is edit cost and may exceed one; it is not Gummadi sparsity.

These are transparent-model sensitivity experiments. They do not establish
manipulation detection accuracy, ground-truth alignment, TGNN fidelity, or a
causal effect in financial markets. For those research claims, supply labelled
events and a trained directed temporal model, then evaluate held-out prediction
and explanation faithfulness. The supplied manuscript's TODOs and template
comments are reference material, not separate instructions executed by this
implementation.

## User Study entry point

In **User Study**, complete the existing introduction, then choose the ready-made
**Directed transaction cycles: Ethereum / Bytom** scenario. Graph direction and
all cycle settings are editable in the Dataset step. Review & run executes the
actual guided pipeline, including model/concept comparisons. The study report
contains its own Cycle research section with the charts, flow/witness tables,
CSV, SVG and PNG controls. Its HTML/PDF and bulk-image exports include these
figures. Changing graph mode beside a study chart reruns the study and stays in
User Study. Laboratory results and state are separate.

## Verification and method revision 2

Sliding-window comparisons use a fixed half-open observation interval, taken
from the source snapshot ranges or pinned once from event-only inputs. Removing
the earliest/latest events does not move the windows, and empty windows remain.
Inputs without transaction times retain snapshot-based window semantics even
when hypothetical timed edges are added. Undirected sequential cycles check
both traversal orientations and count each structural cycle once.

Search-truncated panel counts are lower bounds. A mean computed from the first
64 windows is a partial-window mean and is **not** a lower bound for all windows.
Both cases exclude a cycle explanation from valid analysis; reports and side
effect tables carry explicit truncation flags. Older saved cycle analyses are
labelled for rerunning with these corrected definitions. Method version 2 is
recorded in JSON.

Money/transaction-volume panels apply only to the supplied transaction dataset.
Other graph fixtures do not acquire financial amounts from degree counts or
synthetic unit weights. Chart-level graph-mode comparisons restore the saved
run's configuration before changing direction, so unsaved edits cannot alter
the comparison's seed, target, request or cycle settings.

Verification commands (from the checkout):

```sh
.venv/bin/python -m pytest -q tests/test_cycles.py
PYTHONPATH=workbench:workbench/tests .venv/bin/python -m pytest -q workbench/tests -o python_files='test_*.py'
# In a separate terminal, launch the isolated test server:
PYTHONPATH=workbench:workbench/tests .venv/bin/python workbench/tests/serve_test_instance.py
.venv/bin/python workbench/tests/guided_cycles_browser_check.py
```

The browser check uses only loopback test fixtures and verifies native study
selection, mode changes, unchanged baseline settings, SVG/PNG and HTML exports,
mobile layout and separation from Laboratory state. It does not write real
participant records or submit an external survey. The `test_*.py` collection
pattern excludes browser-server setup scripts, which seed artificial records
when imported and are not test cases.

## Final transaction-output audit

The transaction scenario now defaults to all six built-in models, three cycle
concepts, request sizes 0.10/0.25/0.50, two transformation-seed repeats, and
matched comparisons. Both intervention directions are measured. Original and
counterfactual sliding-window curves share the original observation interval.
Windows intersecting the observation boundary are marked as partially observed;
a decline there alone does not establish a behavioral change.

Community matrices retain source/target order for directed graphs. Sparse
counts, adaptive ticks and a scrollable exact-value register keep the 82-group
transaction fixture readable. SVG panels export separately in the standalone
HTML/print report. The PDF action opens an A3 landscape print-ready report,
including charts that were collapsed on screen. Financial bars offer linear
and logarithmic scales; exact raw integer amounts remain in tables and CSV.

CSV exports include window counts, cycle lengths and witnesses, intervention
side effects and counterfactual windows, account flows, transaction timelines,
occlusion measurements, original/transformed trajectories, matched pairs and
community flows. Original immutable graph measurements and already computed
interventions are reused within a run; unknown mutable graph inputs are always
remeasured.

The exhaustive loopback audit runs directed/undirected interpretations crossed
with the three primary cycle concepts, checks every rendered chart's geometry,
exports SVG/PNG/CSV/JSON/HTML and optionally PDF, exercises all scale selectors
and verifies a fully expanded report at 390px mobile width:

```sh
.venv/bin/python workbench/tests/transaction_outputs_browser_check.py --pdf
```

Unavailable panels retain their explicit prerequisites (for example a trained
model, a known concept oracle, or a graph-size sweep); they are not replaced
with fabricated measurements. Financial flows and structural cycles do not
supply fraud labels or establish manipulation.

Audit outcome: 152 web tests and 27 subtests passed; the portable CLI installer
suite passed all 13 tests. Six full experiment configurations produced 189 chart
canvases in total, with zero invalid coordinates, out-of-bounds SVG elements or
JavaScript exceptions in the exhaustive browser audit. Expanded reports fit a
390px viewport. The source copy was byte-identical to the supplied dataset and
all 9,796 events were retained; exact aggregate incoming and outgoing integer
amounts matched the raw source. Model/concept matrices and primary rows were
identical before and after the caching optimization. These checks cover this
fixture and tested settings, not every possible custom transformation or input.

## Large-amount cohesion regression

Cohesion is the algebraic connectivity of the **unweighted weak topology**.
Both the core metric and the guided exact solver explicitly ignore edge amount
weights. Raw transaction amounts are not conductances. Previously the default
NetworkX weight selection accidentally fed large integer transaction amounts
into the Laplacian. When another concept connected a snapshot, SciPy rejected
an object-typed sparse matrix, failing the entire model/concept comparison
stage and blocking its dependent charts. The corrected definition is independent
of the amount unit; original exact amounts and events remain intact.

Regression coverage includes a connected four-node path with unequal amounts
above 64-bit integer range, its known analytical connectivity, both graph modes,
core/guided agreement, disconnected input and preservation of original attributes.
The browser audit supports all eight primary concepts against all six models,
three request sizes, both intervention directions, seed repeats and matched
comparisons in both graph modes:

```sh
.venv/bin/python workbench/tests/transaction_outputs_browser_check.py --all-concepts
PYTHONPATH=workbench .venv/bin/python workbench/tests/transaction_models_check.py --output /tmp/tgap-model-audit
PYTHONPATH=workbench .venv/bin/python workbench/tests/transaction_models_browser_check.py --results /tmp/tgap-model-audit
```

Saved failed experiments retain their original recorded errors. After updating
the application, rerun their configurations to obtain newly computed reports.

Final regression outcome: all 96 concept/model/mode combinations completed their
main and local numerical analyses. All eight Laboratory tabs rendered for every
combination (768 tab views) without JavaScript exceptions, invalid SVG numbers
or mobile overflow. Sixteen complete User Study runs (each of the eight primary
concepts in both modes) each produced all 288 model/concept/request/direction
rows, with no stage errors. All 510 chart canvases passed SVG bounds checks
and SVG/PNG export checks; CSV/JSON/HTML exports and fully expanded 390px mobile
reports passed. Both previously blocked comparison charts were available.

In each mode, 234 matrix rows passed the validity gate and 54 were explicitly
excluded for edge-count infeasibility, saturation or wrong direction. No-ops
remain labelled separately. These are intervention limitations, not calculation
failures. The trained-model/oracle/fixed-cohort prerequisites still apply.

The full web-plus-metric suite passed 162 tests and 27 subtests; 55 targeted core
tests passed. Six cycle primary explanations were numerically unchanged by the
cohesion fix. Representative directed/undirected print reports were generated
and checked, including the formerly blocked validity grid.

A separately pretrained, lightweight logistic transaction model is now optional
in User Study and Laboratory. See [learned-transactions.md](learned-transactions.md)
for its frozen forecast origin, chronological holdout, sampled-link evaluation
and limits. It uses a common pre-test history for all compared models and does
not establish TGNN fidelity or fraud detection accuracy.
