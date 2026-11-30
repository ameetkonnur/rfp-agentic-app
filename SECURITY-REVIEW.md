# Security checks

Two checks were done on this repo in November 2026: a code security review and a dependency check. This page records what was found and what is still open.

## 1. Code security review

An independent AI reviewer read the code with a focus on security. Each finding was then checked by hand in the code.

| # | Severity | File | Lines | Finding | Confidence | Status |
|---|----------|------|-------|---------|------------|--------|
| 1 | 🟠 HIGH | `ingestion/src/ingestion_service/main.py` | 385-396 | `POST /api/backtests` sends text from uploaded files to the AI without the classified-marking check that other routes use. | 8/10 | **Open** |

**Not covered by this review** (a deeper pass is still needed):
- Frontend code
- Fetching of outside feeds (server-side request risks)
- How database queries are built
- Prompt injection through tender text
- Costly endpoints with no sign-in (`/api/evals`, `/api/ingest`)
- Azure role assignments in `infra/`

## 2. Dependency check

Tools: `npm audit` for the web app and `pip-audit` for Python, which checks packages against public advisory databases.

| # | Severity | Package | Before | After | Advisories | Status |
|---|----------|---------|--------|-------|------------|--------|
| 1 | 🟠 HIGH | pypdf | 5.9.0 | 7.0.1 | 103 | **Fixed** |
| 2 | 🟠 HIGH | starlette (with fastapi) | 0.48.0 (fastapi 0.118.0) | 1.10.0 (fastapi 0.162.4) | 12 | **Fixed** |
| 3 | 🟡 MEDIUM | certifi | 2026.7.22 | 2026.10.23 | 2 | **Fixed** |

- The fixed versions are in `ingestion/requirements.txt`. All 76 tests passed on the new versions.
- Web app (`web/`): `npm audit` found 0 problems.
- `pip` in the local dev environment is old, but it is not shipped in the app.

**Not checked:**
- `agents/requirements.txt`: packages are unpinned and use preview versions, so it cannot be audited as written.
- `mockup/`: it has no lockfile, so `npm audit` cannot run.

## Still to do

1. Redeploy the live app so it uses the fixed packages. Until then it still runs the old versions.
2. Add the classified-marking check to `POST /api/backtests`.
3. Pin and audit `agents/requirements.txt`, and add a lockfile for `mockup/`.
4. Run the deeper review on the areas listed above.

## Known limits of the demo

No sign-in, no private network, and the public AI is used for the layer 3 annex. These are accepted for the demo and must be rechecked before production.
