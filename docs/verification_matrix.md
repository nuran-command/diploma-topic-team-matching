# Verification matrix for the December 2026 predefence

This matrix maps the [SRS](requirements.md) to editable design sources, implemented backend APIs, and executable checks. Paths to tests are relative to the repository root. An automated backend result does not establish frontend usability, production TLS, or production latency under load.

## Requirement traceability

| Requirement | Editable diagrams / design | API evidence | pytest evidence | Verification scope |
|---|---|---|---|---|
| FR-01 Authentication and RBAC | [Use cases](diagrams/use_cases.mmd), [system context](diagrams/system_context.mmd), [ER](diagrams/database_er_diagram.mmd) | `POST /api/v1/auth/register`, `/auth/login`; `GET /auth/me`; admin staff/role endpoints | `backend/tests/test_auth.py`, `test_rbac.py`, `test_bootstrap_admin.py`; salted hashes, invalid JWT claims, role matrix, first-admin concurrency | Backend automated |
| FR-02 Profiles and catalogs | [ER](diagrams/database_er_diagram.mmd), [use cases](diagrams/use_cases.mmd) | `GET/PUT /api/v1/profiles/me`; profile directory/detail; skills and interests lists/admin writes | `test_profiles.py`, `test_catalogs.py`; proficiency validation, duplicate associations, privacy, atomic replacement | Backend automated |
| FR-03 Topic catalog | [ER](diagrams/database_er_diagram.mmd), [use cases](diagrams/use_cases.mmd) | `GET/POST /api/v1/topics`; detail/update/archive by ID | `test_topics.py`; strict supervisor ownership, filters, prerequisite levels, archived/allocated restrictions | Backend automated |
| FR-04 Topic recommendations | [Components](diagrams/system_architecture.mmd), [matching specification](matching-spec.md) | `GET /api/v1/recommendations/topics` | `test_matching.py::test_topic_score_hand_calculation_and_proficiency`, `test_weights_contributions_bounds_and_stable_ties`; `test_recommendations.py::test_topic_ranking_pagination_and_quota_exclusion` | Backend automated |
| FR-05 Complementary teammates | [Components](diagrams/system_architecture.mmd), [matching specification](matching-spec.md) | `GET /api/v1/recommendations/teammates` | `test_matching.py::test_teammate_complementarity_and_duplicate_penalty`, `test_team_union_and_maximum_levels`; `test_recommendations.py` assignment filters and incomplete-team context | Backend automated |
| FR-06 Teams and opt-in invitations | [Invitation sequence](diagrams/invitation_sequence.mmd), [team states](diagrams/team_states.mmd), [invitation states](diagrams/workflow_states.mmd) | `/api/v1/teams`, `/teams/me`, `/teams/{id}`; `/teams/{id}/invitations`; `/invitations`, `/{id}/accept`, `/{id}/decline` | `test_workflow.py`; `test_workflow_concurrency.py::test_concurrent_acceptances_for_same_student`, `test_concurrent_acceptances_for_last_place`, `test_concurrent_team_creation_and_acceptance` | PostgreSQL API and concurrency |
| FR-07 Topic application decisions | [Approval sequence](diagrams/approval_sequence.mmd), [application states](diagrams/workflow_states.mmd), [team states](diagrams/team_states.mmd) | `POST /api/v1/teams/{id}/applications`; `GET /applications`, `/{id}`; `POST /{id}/approve`, `/{id}/reject` | `test_workflow.py::test_complete_workflow`, rejection/reapplication and rollback checks; `test_workflow_concurrency.py` submission/acceptance and duplicate submission/approval | PostgreSQL API and concurrency |
| FR-08 Quotas and oversight | [Approval sequence](diagrams/approval_sequence.mmd), [ER](diagrams/database_er_diagram.mmd), [transaction rules](database_design.md) | `/api/v1/admin/supervisors`; `GET/PUT /admin/supervisors/{id}/quota`; `GET /admin/allocations/statistics`; application approval | `test_quotas.py`; `test_workflow_concurrency.py::test_concurrent_approvals_respect_quota_and_topic`, `test_quota_reduction_serializes_with_approval` | Independent connections, confirmed lock waits, aggregate invariants |
| NFR-01 Security and authorization | [Deployment](diagrams/deployment.mmd), [system context](diagrams/system_context.mmd), sequences | JWT Bearer and RBAC on protected APIs; bcrypt; localhost-only Compose port bindings | `test_auth.py`, `test_rbac.py`, ownership/access matrices in profile/topic/workflow tests | Backend security automated; deployed TLS remains unverified by the local HTTP demo |
| NFR-02 Matching performance | [Components](diagrams/system_architecture.mmd), [matching specification](matching-spec.md) | Both recommendation endpoints; batched queries and thread-pool ranking | `test_matching.py::test_500_candidate_ranking_performance`; `test_recommendations.py::test_500_profile_api_performance` | Repeated 500-candidate local measurements below; CRUD 150 ms target and concurrent-load latency have no dedicated benchmark |
| NFR-03 Responsive usability | [Use cases](diagrams/use_cases.mmd); UI layouts in `design/screens/` | Frontend consumes the backend APIs | No backend pytest can verify layout at 375/768/1280/1440 px | Frontend responsibility; viewport/usability verification remains open |
| NFR-04 Explainability | [Components](diagrams/system_architecture.mmd), [matching specification](matching-spec.md) | `explainability` in every recommendation: scores, weights, contributions, skills/interests, roles, gaps, reasons, warnings | `test_matching.py::test_weights_contributions_bounds_and_stable_ties`, `test_empty_profiles_are_finite_and_explained`; API explanation assertions in `test_recommendations.py` | Backend automated; contribution sum tolerance 0.0001 points |

## Demo reproducibility checks

`backend/app/seed.py` creates 14 accounts (one admin, three supervisors, ten students), 6 topics, 2 teams, an INVITED record, and a PENDING application. `backend/tests/test_seed.py` checks every demo login, salted hashes, repeated and concurrent seeding, preservation of an approved application/edited quota, refusal to seed an existing user database, and atomic rollback after failure.

Compose uses a project-scoped PostgreSQL volume. The backend waits for PostgreSQL, runs `alembic upgrade head`, optionally runs `python -m app.seed --if-enabled`, then starts Uvicorn. The frontend waits for the backend health check. `.env.example` enables demo seeding; Compose defaults it off when the variable is absent. Published demo credentials are for this local stand only. Set `DEMO_SEED_ENABLED=false` for an existing user database.

The README contains the exact launch commands, account table, and demonstration sequence. Initial seeding is atomic; reruns preserve accounts, passwords and workflow decisions. The script does not reset a modified demonstration.

Final verification on 2026-12-06: **382 tests passed** in 76.67 seconds inside the backend image against a separate PostgreSQL test database. A clean Compose build/start completed; PostgreSQL and backend became healthy and the existing frontend built and served HTTP 200. HTTP checks verified `/health`, Swagger `/docs`, `/openapi.json`, all 14 demo logins and their roles, recommendation responses, the pending invitation/application, and administrator statistics. Startup and a subsequent seed run preserved the populated volume. Alembic reported `0002 (head)` and no new upgrade operations. The test run retains one existing Starlette TestClient/httpx deprecation warning.

## Matching benchmark for Chapter 4

Verification run on 2026-12-06 inside the final backend image: Apple M1 host with 8 GiB RAM; Docker 29.10.1 / Compose v5.8.1, Linux 7.0.14-linuxkit aarch64, 8 CPUs and 4,106,539,008 bytes of RAM visible to Docker. Python 3.11.18, FastAPI 0.165.2, SQLAlchemy 2.1.10, asyncpg 0.32.0, PostgreSQL 16.16. Python dependency versions are constrained by `backend/requirements.lock`. Timers use `perf_counter`; each test repeats three times and asserts that the maximum is below 3.0 seconds. The earlier host-Python run remains recorded in [matching specification](matching-spec.md#local-verification-2026-12-04).

| Check | Dataset and measured boundary | Run 1, s | Run 2, s | Run 3, s | Maximum, s |
|---|---|---:|---:|---:|---:|
| Pure teammate engine | One context + 500 candidates; 22 skills and 8 interests per profile, varying proficiency; scoring, explanation creation and sorting all candidates | 0.0758 | 0.0210 | 0.0205 | 0.0758 |
| Teammate API | One context + 500 candidates; 2 skills and 2 interests each; ASGI authentication, 7 SQL reads, ranking all 500 and serializing the top 100 | 0.0432 | 0.0339 | 0.0334 | 0.0432 |

Fixture creation, migrations, startup and external HTTP network latency are excluded. The richer pure-engine case and database-backed API case measure different boundaries. These checks establish local compliance for the specified 500-candidate calculation, not throughput under concurrent production load or recommendation quality. Weights are engineering policy values; no trained-model accuracy claim follows from these timings.

Reproduce from `backend/` against a migrated, dedicated PostgreSQL database ending in `_test`:

```bash
TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/diploma_backend_test pytest tests/test_matching.py tests/test_recommendations.py -q -s
```

For the full backend suite use the same environment with `pytest -q`. Without `TEST_DATABASE_URL`, PostgreSQL integration checks are skipped and cannot be reported as passing database verification.
