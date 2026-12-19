# B14 · Integration and mock-mode verification

Run date: 2026-12-19 (Asia/Bangkok)

## Integration changes

- Added the web and mock-AI container builds, pinned web dependencies, and the example-driven Compose setup.
- Corrected mock build contexts, NGINX log mount, and PostgreSQL URLs so all services use the same configured database.
- Routed batch admission through the B05 Outbox Dispatcher; connected test pause/resume to its workers and start it after database initialization.
- Made test reset pause and drain the workers before truncating queue tables. This prevents database deadlocks during reset.
- Added NGINX bearer-key checking and fixed the NGINX template to load in the HTTP configuration context.
- Added ignore rules for local environment files, logs, dependencies, build output, and generated training results.

## Verification

The stack was built and launched from a fresh Compose project/volume (`vocb14test`) because the machine already had an unrelated PostgreSQL volume under the default project name. The project configuration uses the same values as `.env.example`.

| Check | Result |
|---|---|
| `docker compose up -d --build` equivalent, using an isolated fresh project | All five services built and started; PostgreSQL healthy |
| `GET /api/health` | HTTP 200 on first check after startup (about 16 seconds after launch) |
| `POST /api/test/reset` | HTTP 200; verified after worker-drain change |
| 30-line `[[pos:90]]` batch through web API | All 30 `OK` within 1.1 seconds; requests reached both mock upstreams |
| TC-R1 through TC-R4 boundary cases through web API | 19/19 passed, including three priority cases |
| NGINX request without bearer key | HTTP 401 |
| Failover with `mock-ai-1` stopped for 10 seconds | 20/20 items completed without `ERROR`; telemetry showed failed upstream `down` and healthy upstream `up` |
| Rules and business-rule unit tests (B03) | 71/71 passed |
| Dispatcher/outbox unit and DB integration tests (B05) | 17/17 passed |
| Next.js production build and TypeScript check | Passed (Next.js 16.5.3) |
| AI trainer CPU smoke test | Not runnable in this environment: host Python has no `torch` module; B10's earlier 108/108 smoke result is recorded on the shared board |

Upstream addresses shown by this Docker network were `172.19.0.3:8000` and `172.19.0.4:8000`; they are assigned dynamically by Compose. After failover, the down row was `.3` (the stopped `mock-ai-1`) and `.4` remained up. The mock services were restarted after the failover check.

This B14 run verifies the local mock stack. GPU training, vLLM serving, and GPU performance measurements were not part of the mock-mode checks. The optional AI trainer CPU smoke test also could not run here because host Python lacks `torch`.
