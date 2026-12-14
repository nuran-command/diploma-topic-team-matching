# Backend demonstration runbook

This checks the real FastAPI HTTP server and PostgreSQL, without starting or changing the frontend. Use a disposable Compose project and database. This is not a browser end-to-end test and does not certify the Nginx/Vite proxy or responsive UI.

## Start a disposable seeded stand

Copy `.env.example` to a private temporary env file, for example `/tmp/diploma-demo.env`. Set a generated `SECRET_KEY` (`openssl rand -hex 32`), keep `DEMO_SEED_ENABLED=true`, and choose free ports such as `BACKEND_PORT=58083`, `POSTGRES_PORT=55483`. Do not use an existing university or personal database. The project name below creates its own volume; no frontend service is requested.

From the repository root:

```bash
docker compose --env-file /tmp/diploma-demo.env -p diploma-backend-demo up --build -d --wait db backend
docker compose --env-file /tmp/diploma-demo.env -p diploma-backend-demo ps
docker compose --env-file /tmp/diploma-demo.env -p diploma-backend-demo exec -T backend python -m alembic current
docker compose --env-file /tmp/diploma-demo.env -p diploma-backend-demo exec -T backend python -m alembic check
docker compose --env-file /tmp/diploma-demo.env -p diploma-backend-demo exec -T backend python -m app.demo_check --allow-demo-writes
```

The check runs inside backend and reaches Uvicorn at `127.0.0.1:8000`. From a host environment with backend dependencies installed, `python -m app.demo_check --base-url http://127.0.0.1:58083 --allow-demo-writes` is the equivalent command from `backend/`.

The command requires the known seeded demo administrator and web-supervisor credentials from README. Those fixed credentials are for a local demonstration only. Each run creates three newly imported accounts, one topic, a two-person team and two applications, retaining them for inspection. Unique suffixes avoid collisions. The randomly generated owner password and activation/JWT tokens remain in memory and are not printed. This is a mutating check, not a health probe; omitting `--allow-demo-writes` exits before network calls. It is not idempotent and does not clean up its own records.

## Demonstration stages

| Stage | Evidence and expected result |
|---|---|
| Readiness | `/health`, `/docs`, `/openapi.json` return 200; Compose reports database/backend healthy. |
| Managed entry | Seed admin logs in; valid public registration is rejected with 403 by default. |
| CSV | Admin previews/imports one supervisor and two same-program students; successful repeat confirmation returns 409. |
| Activation | Imported users cannot log in before activation; admin attests identity for these synthetic accounts, issues one-time codes; owners set passwords and log in. Token replay returns 400. No real identity check or external messages are performed. |
| Profiles and topic | Students fill skill levels/interests and retain confirmed SE affiliation. Supervisor gets quota 1 and creates a topic with prerequisites, roles and interests. |
| Team | First student creates team; second receives and accepts an invitation with assigned Frontend role. |
| Matching | Individual endpoint responds; team endpoint includes the new topic with score 100 and no missing required roles. |
| Application review | Leader submits; owner supervisor sees two accepted members. A foreign supervisor gets 403; locked team edits get 409. |
| Decisions | Supervisor rejects with feedback; leader resubmits; supervisor approves. Repeated approval returns 409. |
| Allocation | Topic becomes ALLOCATED, team APPROVED, quota reports one approved/zero remaining. Lowering the limit below the allocation returns 409. |

Output is a small JSON success summary with created team/topic/application/supervisor IDs. Any unexpected status or failed state check makes the command exit nonzero. The check does not simulate concurrent requests; those invariants are covered by existing independent-connection pytest tests.

## Persistence and repeatability

Rerun `python -m app.seed` through `compose exec`, then restart backend and wait for healthy. Inspect the printed IDs in the disposable database. The automated check intentionally does not retain its generated passwords, so its newly activated accounts are not intended for later manual login; for an interactive Swagger demonstration, follow the stages above manually and choose your own owner passwords. Existing demo/imported records and APPROVED state must remain intact. Another `demo_check` run creates a fresh independent scenario.

To stop the stand while retaining records:

```bash
docker compose --env-file /tmp/diploma-demo.env -p diploma-backend-demo down
```

To discard only this disposable project's data, use the same project/env arguments with `down --volumes`. Never substitute another project name when deleting its volume. Keep the private env file outside Git.

## Verified execution, 2026-12-14

Project `diploma-backend-audit-20261214` used a fresh project volume and host ports 58083/55483. The current backend Dockerfile built successfully (dependency layers reused Docker cache); PostgreSQL and backend became healthy. Startup applied migrations through 0005 and seeded 14 demo accounts. `alembic check` reported no new upgrade operations. The real HTTP check passed and returned team 3, topic 7, final application 3 and supervisor 15. IDs are evidence of this disposable run, not constants to use in another database.

After the scenario the database had 17 users, three teams and three applications, with application 3 APPROVED and supervisor 15 limit 1. Repeated seeding and a backend restart preserved this snapshot. Frontend was not started, rebuilt or modified. Browser-to-real-backend integration and real-user usefulness remain separate verification tasks.
