# Workbench source in Git

This directory preserves the complete web source, tests, bundled prepared
fixtures and reviewed publication artifacts. The live VPS deployment remains
outside this checkout at `C:\catalyst\tgap-sandbox`; its accounts, configuration,
database, logs and virtual environment are excluded from Git.

From this directory, using an environment with `requirements.txt`, HTTP test
client and Playwright dependencies installed:

```powershell
python -m unittest discover -s tests -p test_*.py -v
```

The browser fixture scripts bind only loopback and use deterministic test-only
CAPTCHA answers. Never publish those fixture servers. See the repository's
`docs/15-research-dashboard.md` for the research-dashboard workflow and other
knowledge/audit documents for reproducibility and deployment limits. Standalone
scientific audits require prepared fixtures under `data/datasets`; the installed
self-host workbench supplies them. Running source tests stages them temporarily.

Rebuild the portable installer snapshot from the repository root:

```powershell
python scripts/bundle-sandbox.py
```

To rebuild from the deployed sibling instead, pass `--source` explicitly.
Production deployment/configuration is separate; committing or rebuilding the
bundle does not restart the live service.

## Custom-code execution limits

The restricted interpreter gives each independent method invocation a budget
of 120,000 operations. Nested calls share that budget; failures unwind the
call depth so later measurements and chart stages can run independently.
Collection results and list/set mutations are limited to 10,000 items.
The worker's separate CPU, wall-time and memory limits still apply.

The custom-code reference includes bounded NetworkX cycle/connectivity
helpers, `break`/`continue`, dictionary comprehensions, and `_` as a throwaway
variable. Other private names and all private attributes remain unavailable.
The “Independent cycles” example preserves the node set and connected
components, and reports achieved changes in independent-cycle units.

Before deploying interpreter changes, run the full source test command above.
The guided regression runs that example with six models, six concepts, four
request sizes and three seeds, and checks its dependent charts. Rebuild the
portable snapshot as well if distributing the installer. Result provenance
includes the hash of `restricted.py` to identify the interpreter used.
