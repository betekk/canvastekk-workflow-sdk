# Release Verification

Compares the HTTP contracts of nodes built from **release-candidate Python wheel and TypeScript tarball contents** against the **supported baseline release assets** (default: the latest published release, e.g. `v1.13.0`), over real loopback HTTP, with safe synthetic inputs and authentication (#339, epic betekk/canvastekk-tracker#4392).

This answers the question matching version numbers cannot: *what changed on the wire between the previous supported package and this one?*

## What it does

1. **Builds the candidate artifacts from source** — `poetry build` (Python wheel) and `npm build` + `npm pack` (TypeScript tarball).
2. **Downloads the baseline release assets** (wheel + published `.sha256` + tarball) and verifies the wheel checksum.
3. **Installs each artifact into isolated environments** (throwaway venvs / npm install directories) and boots synthetic nodes **from the installed artifacts** — the boot handshake fails the leg unless the resolved SDK module lives inside the isolated install (an artifact-origin proof; a leg that would import the source tree is a false green — see [docs/decisions.md](../docs/decisions.md#a-release-verification-leg-proves-it-imported-the-installed-artifact-not-the-source-tree)).
4. **Runs the shared fixture suite** (`fixtures/http-contract-cases.json`, 29 cases) against all four legs — 2 languages × candidate/baseline — in three configurations (each names its node `auth`):
   - `guarded`: central node-token auth with a loopback verifier, production mode, SSRF URL policy enforced;
   - `devmode`: dev mode (auth bypassed by design) so loopback `http://` file inputs download and callback progress pings flow.
   - `appversion`: the `guarded` environment with a deployer-supplied `CANVASTEKK_APP_VERSION` (#380).
5. **Compares** (`compare.py`) and **renders the release report** (`report.py`).

## The report

`release-report.md` / `release-report.json` tie the **exact assets** (filename, sha256, version, source, and the module origin each leg actually served from) to **per-case evidence**, and carry:

- findings (fatal / warning / info) — fatal findings break the check;
- known baseline exceptions with tracker links (none open today: the TypeScript `/hook` exception retired with #427);
- intentional language differences plus any unclassified stable divergences awaiting triage;
- the shared-wire vs Python-only authoring split (`CheckNodeBase`, the streaming check-result reader, and deployment cleanup — deliberately not ported to TypeScript).

## What fails the check

| Finding | Meaning |
|---|---|
| `REGRESSION` | baseline passed a pinned expectation, candidate failed — an incompatible change |
| `EXPECTATION_UNMET` | the pin fails on **both** versions — the fixture pin or baseline assumption is wrong |
| `KNOWN_EXCEPTION_DRIFT` | a case covered by a known exception changed — update the fixture pins and `known_exceptions.json` in the same change |
| `CONTRACT_CHANGE` | both versions pass but a concretely pinned observation moved |
| `NEW_DIVERGENCE` / `CHANGED_DIVERGENCE` | the candidate introduced or altered a Python/TypeScript split on a shared case |
| `LEG_UNAVAILABLE` / `VERSION_STAMP_MISMATCH` | a leg did not serve, or the served `sdk_version` does not match its artifact version (stale-artifact guard) |
| `IMPROVEMENT` (info) | the baseline failed a pin and the candidate passes it: a fix, or a field the baseline release predates |

**Default contract parity (#427).** `manifest-plain-routes` and `manifest-hooked-routes` are shared pins: both languages serve a hook-less node's default contract without `/hook` and a hooked node's with it, and the runner's self-check fails each of them on purpose once per run. A known exception cannot hide a new regression: its pinned values are ordinary fixture pins, every other case still compares independently, and drift in the pinned values themselves fails the check. Retiring one is a fixture-pin + `known_exceptions.json` change in one commit, never a silent pass.

**Exact key sets (#380).** The `body` pin is a subset match, so it cannot see an added key. `body_keys_exact` pins a JSON body's whole key set (order-free) and records the observed set, which makes "no key appeared" provable between releases: `health-probe` pins the four keys of an unconfigured `/health` (`status`, `node_id`, `version`, `checks`), and a candidate that emits a fifth key there is a `REGRESSION`. `health-app-version` runs under `appversion` and pins `app_version` beside the node's own `version`. Against a release that predates the field the baseline fails that pin, which the comparator reports as `IMPROVEMENT` (info, non-fatal); from the first release that carries the field on, both pass and any drift in the value or the key set is a `CONTRACT_CHANGE`.

**Scope boundary (coordination with #340):** this suite deliberately contains no output-limit (`node_output_max_bytes`) parity case — TypeScript output-limit parity is #340's dedicated lane, and the comparison must not rely on that language split. When #340 lands, its own fixtures should document the convergence.

## Running it

```bash
# from the repository root
python3 release-verify/runner.py                       # latest release as baseline
python3 release-verify/runner.py --baseline-tag v1.13.0
python3 release-verify/runner.py --self-check-incompatibility   # also prove the gate fails on an injected incompatibility
# exact pre-built artifacts (the release-lane path — no source build):
python3 release-verify/runner.py \
  --candidate-wheel python/dist/canvastekk_workflow_sdk-<v>-py3-none-any.whl \
  --candidate-tarball typescript/canvastekk-workflow-sdk-<v>.tgz \
  --exclude-tag v<v>   # baseline = previous supported release
```

Requirements: Python 3.12+, Node 24+, `poetry`, `npm`, and `gh` (authenticated) for the baseline download. Exit code `0` only when the verdict is `pass`. Scratch directories are temporary; `--keep-work-dir` preserves logs for debugging.

## CI

Two lanes run the harness, with different candidate provenance:

1. **PR gate** — `.github/workflows/release-verify.yml` runs the comparison on pull requests to `dev` that touch `python/**`, `typescript/**`, `release-verify/**`, or the workflow itself, and on manual dispatch with a `baseline_tag` input. The candidate is built from the PR's source tree. The report lands as a **workflow-run artifact plus the job summary — never as a release asset**.

2. **Release lane** — `.github/workflows/release.yml` (publish job) runs the harness on the **exact candidate wheel and tarball the release is about to publish**: both artifacts are built first, the compatibility gate runs before any asset upload or registry publish, and a failing verdict stops the job — an incompatible candidate cannot reach the release. When the gate passes, the verified `release-report.md` and `release-report.json` are attached to **the same release** alongside the package assets they vouch for, so the results and the intentional language differences ship with the release (#339 acceptance criterion). The baseline resolves to the previously supported release (the tag being published is excluded from latest-release resolution). The attach steps additionally assert the report files exist (`test -f`) before uploading anything — the order guarantee is checkable, not just implied.

## Files

| File | Role |
|---|---|
| `fixtures/http-contract-cases.json` | the shared, language-neutral fixture suite (single source of truth for pinned expectations, including exact key sets) |
| `known_exceptions.json` | known baseline exceptions (tracker refs) + the Python-only authoring feature list |
| `contract_fixtures.py` | fixture loading, request templating, expectation evaluation, pinned-observation capture |
| `compare.py` | candidate-vs-baseline + cross-language comparison, verdict |
| `report.py` | JSON + Markdown report rendering |
| `runner.py` | CLI orchestration: build → download → install → serve → probe → compare → report |
| `nodes/python_handler.py` | synthetic Python node module (runs inside the verification venv) |
| `nodes/ts_handler.mjs` | synthetic TypeScript node entry (runs inside the isolated npm install) |
| `reports/` | committed evidence snapshots from full runs |

Unit tests: `python/tests/test_release_verify.py` (pure logic; no network).
