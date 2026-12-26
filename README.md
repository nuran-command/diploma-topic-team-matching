# Development of an Intelligent Web System for Selecting Diploma Project Topic and Forming Students Teams

[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?style=flat-square&logo=fastapi)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/Frontend-React%2018-61DAFB?style=flat-square&logo=react)](https://react.dev/)
[![PostgreSQL](https://img.shields.io/badge/Database-PostgreSQL%2016-336791?style=flat-square&logo=postgresql)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Container-Docker%20Compose-2496ED?style=flat-square&logo=docker)](https://www.docker.com/)

---

## 1. Project Overview & Problem Statement
- **Project Title:** Development of an Intelligent Web System for Selecting Diploma Project Topic and Forming Students Teams
- **Brief Description:** A centralized, intelligent web platform designed to automate and optimize the allocation of academic thesis topics and the assembly of balanced student project teams using multi-criteria matching and ranking algorithms at Astana IT University (AITU).
- **Problem Statement:** The current diploma topic assignment and team selection processes in higher education rely predominantly on disconnected manual workflows (spreadsheets, paper applications, informal group chats). This leads to:
  1. Competency mismatches between students, selected project topics, and teammates.
  2. Severe administrative overhead for thesis supervisors and department deans manually reviewing submissions.
  3. Skill imbalance within student teams (e.g., teams lacking a backend developer or ML specialist).
  4. Workload distribution bottlenecks where popular supervisors are overloaded while topics overlap or duplicate.
- **Target Users:**
  - **Students:** Browse catalogued topics, declare skill/role profiles, discover matching thesis topics, and find complementary teammates.
  - **Thesis Supervisors (Faculty):** Propose project topics with explicit technical prerequisites, review candidate teams, and approve final rosters.
  - **Dean's Office & Department Administration:** Oversee quotas, manage university-wide topic distributions, and monitor supervisor workloads.
- **Aim:** To design, implement, and evaluate an intelligent web platform that automates topic discovery and balanced, role-based student team formation using profile-matching algorithms.

---

## 2. Team Members & Supervisor
- **Team Members:**
  - **Nurdan Zhanabaev** (Group: SE-2402) – *Backend Developer & System Architect*: System Architecture, Relational Database Modeling, API Development, Explainable Matching, Containerization and Backend Verification.
  - **Yerasyl Gaziz** (Group: SE-2411) – *Frontend Developer & UI/UX*: UI/UX Prototyping, Client-Side Implementation (React), API Client Integration, Responsive Layouts, Client Validation & Usability Testing.
- **Supervisor:** Nurtas K. Nadirov

---

## 3. Scope & Development Status
- **Project Scope:**
  - **In-Scope:**
    - Role-Based Access Control (RBAC) for Students, Supervisors, and Department Administrators.
    - Diploma topic catalog management with capacity constraints and prerequisite filters.
    - Multi-criteria matching engine to recommend topics based on student competencies and interests.
    - Automated and assisted student team formation based on complementary technical skill sets (e.g., Frontend, Backend, ML/Data, Mobile).
    - Application submission and approval pipeline between student groups and supervisors.
    - Task tracking, automated API test suites, and academic documentation.
  - **Out-of-Scope:**
    - Native mobile applications (system is desktop and mobile web responsive).
    - Code execution or plagiarism detection environments for thesis files.
- **Current Development Status:** Database models, migrations, JWT/RBAC, student profiles, skill/interest catalogs, topic APIs, supervisor quotas, and allocation statistics are implemented. Matching, team/application workflows, and administrator-confirmed study programs are implemented. Teams contain 1–3 accepted students from the same program. Microsoft Entra sign-in is available for linked department accounts when configured. Browser CI exercises the core allocation workflow against FastAPI and PostgreSQL. Pilot evaluation remains open. See the [readiness review](docs/predefence_readiness.md).

---

## 4. Proposed Technology Stack
- **Frontend:** React, JavaScript, Vite, CSS, Fetch API, Playwright
- **Backend:** Python (FastAPI), Pydantic v2, SQLAlchemy, Uvicorn
- **Database:** PostgreSQL 16 (Relational schema for student profiles, technical skills, topics, and team memberships)
- **Intelligent Engine:** Deterministic cosine similarity and weighted multi-criteria ranking implemented in Python
- **DevOps & Tooling:** Docker, Docker Compose, Git (GitHub), YouTrack (Agile Task Board), Postman, Pytest

---

## 5. Requirements Specification

### 5.1 Functional Requirements (FR)
- **FR-01 (Authentication & RBAC):** The system shall authenticate users via university credentials and enforce Role-Based Access Control for Students, Thesis Supervisors, and Department Administrators.
- **FR-02 (Student Profile & Skill Inventory):** Students shall create and maintain profiles declaring their technical competencies, proficiency ratings, preferred development roles (Frontend, Backend, Fullstack, ML/Data, Mobile), and research track interests.
- **FR-03 (Topic Creation & Catalog Management):** Supervisors shall propose diploma project topics with structured parameters: title, problem scope, expected deliverables, maximum student team capacity (1–3 students), and mandatory prerequisite skill tags.
- **FR-04 (Intelligent Topic Recommendation):** The system shall compute and rank recommended topics for each student using multi-criteria vector similarity matching against declared competencies and project interests.
- **FR-05 (Complementary Teammate Matching):** Unassigned students shall receive teammate recommendations designed to maximize complementary role coverage and minimize skill redundancy.
- **FR-06 (Team Assembly & Opt-In Workflow):** Students shall be able to create teams, dispatch mutual invitations, track invitation statuses, and join approved rosters.
- **FR-07 (Topic Application & Approval Pipeline):** Assembled teams shall submit formal project applications for selected topics; supervisors can review candidate resumes, approve rosters, or reject with feedback.
- **FR-08 (Department Oversight & Quota Enforcement):** Department administrators shall monitor cohort-wide allocation statistics, set advisor capacity limits, and resolve stranded student allocations.

### 5.2 Non-Functional Requirements (NFR)
- **NFR-01 (Security & Authorization):** All protected API endpoints shall enforce JWT Bearer validation and RBAC authorization with standard HTTP 401/403 responses.
- **NFR-02 (Performance & Latency):** Algorithmic matching computations across cohorts of up to 500 candidate profiles shall execute in $\le 3.0$ seconds.
- **NFR-03 (Responsive User Experience):** Frontend interfaces shall render responsively across mobile, tablet, and desktop viewports (375px to 1440px) without layout breakage.
- **NFR-04 (Algorithmic Explainability):** All recommendation scores shall provide transparent, human-readable match rationale indicating which criteria and skill tags contributed to the recommendation.

*Full specification available in [docs/requirements.md](docs/requirements.md).*

---

## 6. System Architecture

```text
+-------------------------------------------------------------+
|                        Client Layer                         |
|  [Student Dashboard]   [Supervisor Portal]   [Admin Console] |
|              (React.js + Tailwind CSS + Axios)              |
+------------------------------+------------------------------+
                               | HTTPS / REST API (OpenAPI v3)
+------------------------------v------------------------------+
|                      Application Layer                      |
|                      (FastAPI Backend)                      |
|  +--------------------+  +-------------------------------+  |
|  | Auth & RBAC Module |  | Topic Catalog Service         |  |
|  +--------------------+  +-------------------------------+  |
|  +--------------------+  +-------------------------------+  |
|  | Profile Service    |  | Team Workflow Service         |  |
|  +--------------------+  +-------------------------------+  |
|  +-------------------------------------------------------+  |
|  |           Intelligent Multi-Criteria Engine           |  |
|  |   - Weighted Role Balancing  - Cosine Skill Vector    |  |
|  +-------------------------------------------------------+  |
+------------------------------+------------------------------+
                               | Async ORM (SQLAlchemy / asyncpg)
+------------------------------v------------------------------+
|                         Data Layer                          |
|             (PostgreSQL Relational Database)                |
|  [Users & Roles]  [Skills Matrix]  [Topics]  [Applications] |
+-------------------------------------------------------------+
```

Visual diagrams:
- [Diagram index, design notes, and requirement traceability](docs/diagrams/README.md)
- [Editable Architecture Diagram (.mmd)](docs/diagrams/system_architecture.mmd)
- [Readable Vector Architecture (.svg)](docs/diagrams/system_architecture.svg)
- [Database ER Diagram (.mmd)](docs/diagrams/database_er_diagram.mmd)
- [Readable Database ER Diagram (.svg)](docs/diagrams/database_er_diagram.svg)
- [Database constraints and transaction design](docs/database_design.md)
- [Predefence readiness and report alignment review](docs/predefence_readiness.md)

---

## 7. Setup, Execution, and Testing Instructions

### 7.1 Prerequisites
- **Python:** 3.11+ (backend container uses Python 3.11)
- **Node.js:** 18.x or higher & `npm`
- **Docker & Docker Compose:** *(optional, for one-command containerized run)*

---

### 7.2 Quick Start with Docker (Recommended)
Prepare the environment for PostgreSQL, FastAPI, and the React client:

```bash
git clone https://github.com/nuran-command/diploma-topic-team-matching.git
cd diploma-topic-team-matching
cp .env.example .env
openssl rand -hex 32
```

Set `SECRET_KEY` in `.env` to the generated value, then start the services:

```bash
docker compose up --build -d --wait
```

- **Frontend Client:** [http://localhost:5173](http://localhost:5173)
- **Backend API:** [http://localhost:8000](http://localhost:8000)
- **Interactive API Documentation (Swagger UI):** [http://localhost:8000/docs](http://localhost:8000/docs)
- **PostgreSQL Database:** `localhost:5432` (db: `diploma_matching_db`)

The backend waits for PostgreSQL, applies Alembic migrations, loads demo data when `DEMO_SEED_ENABLED=true`, then starts the API. The frontend waits for backend health. `.env.example` enables the demo; without that variable Compose skips demo seeding. Python package versions used by the demo build are constrained by `backend/requirements.lock`. Ports bind to localhost and can be changed with `POSTGRES_PORT`, `BACKEND_PORT`, and `FRONTEND_PORT`.

Check readiness and rerun the seed:

```bash
docker compose ps
curl http://localhost:8000/health
docker compose exec backend python -m app.seed
```

Initial seeding requires an empty user database and commits the complete dataset in one transaction. Existing catalogs are reused by case-insensitive name; missing demo catalog entries are added without changing existing entries. Repeated runs preserve accounts, passwords, quota edits, invitations and application decisions. They do not reset the demonstration. For an existing user database set `DEMO_SEED_ENABLED=false`; use a separate fresh Compose project for demo data:

```bash
POSTGRES_PORT=55432 BACKEND_PORT=58000 FRONTEND_PORT=55173 docker compose -p diploma-demo up --build -d --wait
```

The project name isolates its volume; stop it with `docker compose -p diploma-demo down`. Normal `down` keeps data for the next demonstration.

#### Demo accounts

These fictional accounts are created only by the demo seed. Their public passwords are for the local demonstration stand.

| Login | Password | Role / demo purpose |
|---|---|---|
| `demo.admin@astanait.edu.kz` | `DemoAdmin2026!` | Department admin; quotas and allocation statistics |
| `demo.supervisor.web@astanait.edu.kz` | `DemoTeacher2026!` | Supervisor; quota 2; web topics |
| `demo.supervisor.data@astanait.edu.kz` | `DemoTeacher2026!` | Supervisor; quota 3; pending learning-analytics application |
| `demo.supervisor.systems@astanait.edu.kz` | `DemoTeacher2026!` | Supervisor; quota 1; security and IoT topics |
| `demo.student.backend@astanait.edu.kz` | `DemoStudent2026!` | Backend; leader of Demo Web Research |
| `demo.student.frontend@astanait.edu.kz` | `DemoStudent2026!` | Frontend; accepted Web Research member |
| `demo.student.ml@astanait.edu.kz` | `DemoStudent2026!` | Data/ML; pending Web Research invitation |
| `demo.student.fullstack@astanait.edu.kz` | `DemoStudent2026!` | Fullstack; solo, recommendation demonstration |
| `demo.student.mobile@astanait.edu.kz` | `DemoStudent2026!` | Mobile; solo, IoT interests |
| `demo.student.data@astanait.edu.kz` | `DemoStudent2026!` | Data/ML; leader of locked Demo Learning Analytics |
| `demo.student.api@astanait.edu.kz` | `DemoStudent2026!` | Backend; solo, security interests |
| `demo.student.ui@astanait.edu.kz` | `DemoStudent2026!` | Frontend; accepted Learning Analytics member |
| `demo.student.platform@astanait.edu.kz` | `DemoStudent2026!` | Fullstack; solo, platform/IoT interests |
| `demo.student.research@astanait.edu.kz` | `DemoStudent2026!` | Data/ML; solo, AI/data-science interests |

Demonstration order in [Swagger](http://localhost:8000/docs):

1. Call `POST /api/v1/auth/login`, copy `access_token`, and enter it in **Authorize**. Switch accounts by replacing the token.
2. As `demo.student.fullstack`, show `/profiles/me`, `/topics`, and both `/recommendations` endpoints with criterion contributions and reasons.
3. As `demo.student.ml`, list `/invitations?status=INVITED`, take the returned invitation ID and accept it. Web Research now has three accepted members; its backend leader can submit it to the matching-system topic using IDs returned by `/teams/me` and `/topics`.
4. As `demo.supervisor.data`, list `/applications?status=PENDING`; approve the preloaded learning-analytics application or reject it with feedback. Show the corresponding team and topic state changes using authorized accounts.
5. As `demo.admin`, show `/admin/supervisors` and `/admin/allocations/statistics`. A repeated approval returns 409 and does not allocate twice.

The expanded [backend demonstration runbook](docs/backend_demo.md) covers CSV import, activation, a two-person team, team recommendations, applicant review, rejection/resubmission and approval against the real HTTP API. It also provides a repeatable `python -m app.demo_check --allow-demo-writes` command for a disposable seeded stand. Each run adds demo records; it is not a read-only health check.

All resource IDs are discovered through the API; the seed does not assume sequence counters start at one. The [verification matrix](docs/verification_matrix.md) maps FR/NFR requirements to diagrams, endpoints, tests, and benchmark results for Chapter 4.

To stop all services:
```bash
docker compose down
```

---

#### PostgreSQL backup and restore

Use `backend/scripts/postgres_backup.py` to create a custom archive from the Compose database and restore it into a fresh `_test` database. The [backup and restore runbook](docs/postgres_backup.md) contains the commands and verification queries.

### 7.3 Manual Local Setup

#### Backend Setup & Execution
```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt -c requirements.lock
cp .env.example .env
openssl rand -hex 32
```

Set `SECRET_KEY` in `backend/.env` to the generated value. The API refuses to start without a signing key; known placeholder keys and keys shorter than 32 bytes are rejected.

#### Matching API

Students with a profile can call `GET /api/v1/recommendations/topics` and `GET /api/v1/recommendations/teammates` using a Bearer token. Both return ranked `items`, `total`, `offset`, and `limit` (default 20, maximum 100). Teammate results also identify the automatically detected context `team_id`, or null for a solo student.

Each result includes a 0–100 `score` and structured `explainability`: criterion scores, weights, contributions, matched skills/interests, role coverage, prerequisite gaps, reasons, and incomplete-profile warnings. Topic candidates exclude unavailable topics and supervisors with exhausted quotas. Teammates exclude accepted team members and team leaders; incomplete FORMING teams use their roster's skills and roles. These read-only recommendations do not reserve places. Allocation is committed through the team/application workflow below.

See [matching specification](docs/matching-spec.md) for formulas, role semantics, rounding, eligibility, and measured performance. Other account roles receive 403, missing authentication returns 401, a missing student profile returns 404, and a full/closed team receives 409 for teammate matching.

#### Database Connection & Migrations

The backend uses async SQLAlchemy with `asyncpg`. From the repository root, start PostgreSQL:

```bash
docker compose up -d db
```

From `backend/`, with the virtual environment activated:

```bash
alembic current
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

`DATABASE_URL` uses `postgresql+asyncpg://`. Local Python commands connect to `localhost:5432`; the backend container connects to `db:5432`. Migration 0001 creates the original 14 tables; 0003 adds the study-program catalog and enforces capacities of 1–3. `python -m app.seed` is optional for manual setup and requires an empty user database on its first run; skip it when working with existing users.

- API: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/health`

#### Confirmed Study Programs

`GET /api/v1/programs` lists study programs for authenticated users. Only a department administrator can `POST /api/v1/programs`, `PUT /api/v1/programs/{id}`, or `PUT /api/v1/admin/students/{user_id}/program` with `{"program_id": id}`. Program writes accept `code` and `name`; codes are normalized to uppercase and unique. Students cannot assign or change their own program through profile updates. Profile responses include a read-only `program` object; team responses derive it from the leader's confirmed program.

A student needs a confirmed program before creating/joining a team or requesting teammate recommendations (409 otherwise). Every accepted member must have the leader's program. Cross-program invitations/acceptance are rejected, and teammate recommendations exclude other or unconfirmed programs. Applications revalidate the whole accepted roster on submission and approval. Team/topic maximum sizes must be integers from 1 to 3; a single-student team can submit and receive approval.

An administrator can correct an unassigned student's program, but cannot change an accepted team member's already confirmed program. Program assignments use profile → team locks, shared with invitation acceptance. Legacy null programs can be confirmed initially when they agree with all known team members, including while an existing application is pending. Migration 0003 does not infer programs from names, emails or group numbers; it stops if existing capacities/rosters exceed three so those records can be reviewed without silent modification. Downgrading to 0002 requires resolving capacities of one, which the old schema does not support.

Fresh demo data includes sample SE, CS and IT programs (example labels, not an authoritative AITU registry). Both demo teams and the outstanding invitation remain within one program. Rerunning seed after an upgrade preserves existing records and does not auto-confirm legacy student programs; use the administrator assignment endpoint for those profiles.

#### Supervisor Directory and Public Profiles

Authenticated students and staff can use `GET /api/v1/supervisors` and `GET /api/v1/supervisors/{user_id}` to read a supervisor's name, department, biography, research interests, available-topic count and current quota snapshot. The directory accepts `q` (literal name/department search), repeated `interest_ids` (AND), `has_capacity`, `offset` and `limit` (default 20, maximum 100), ordered by supervisor user ID. Public responses exclude emails, password hashes and pending-application counts. Here public means visible to authenticated users.

Only supervisors can `GET/PUT /api/v1/supervisors/me`. A write replaces `department`, `bio` and `interest_ids`; omitted text fields become null and omitted interests become empty. Text is trimmed; blank text becomes null. Duplicate/unknown interests, oversized text, and attempts to change ownership, role or quota return 422. Department administrators retain exclusive quota management. Profile edits and quota edits share the supervisor-row lock to avoid overwriting concurrent changes.

To choose a supervisor's topic, first read their card, then call the existing `GET /api/v1/topics?supervisor_id={user_id}`. An accepted team leader submits a topic application; that topic's supervisor approves or rejects it through the existing workflow. Viewing or choosing a card does not reserve a topic or bypass quotas. Fresh demo data includes supervisor biographies/departments/interests; existing demo records are preserved and can be edited through `/supervisors/me` after migration 0004.

#### Authentication API

| Method and path | Request | Result |
|---|---|---|
| `POST /api/v1/auth/register` | JSON `email`, `password`, `full_name` | Disabled by default (403); when explicitly enabled: student account (201), duplicate email (409), invalid input (422). |
| `POST /api/v1/auth/login` | JSON `email`, `password` | JWT `access_token` and `token_type: bearer`; invalid credentials (401), rate limit reached (429). |
| `GET /api/v1/auth/me` | `Authorization: Bearer <access_token>` | Current account; missing, invalid, or expired token (401). |

Self-registration is disabled by default (`ALLOW_SELF_REGISTRATION=false`): valid registration requests return 403 and users enter through department import and activation. If enabled explicitly in the backend process environment, registration creates only a `STUDENT`; the payload cannot assign a role. The current Compose environment does not forward this optional flag from the root `.env`. Emails are normalized to lowercase. `UNIVERSITY_EMAIL_DOMAINS` is a JSON list of allowed registration domains, defaulting to `["astanait.edu.kz"]`. The domain list controls registration eligibility. For sign-in with a university Microsoft account, configure [Microsoft Entra ID](#university-sign-in-with-microsoft-entra-id) and link it to an activated department account.

Passwords use salted bcrypt hashes and require at least 8 characters and at most 72 UTF-8 bytes, without truncation. Hashing and verification run outside the API event loop. Passwords and hashes are excluded from responses. JWT validation checks HS256 signature, issuer, audience, access-token type, subject, issuance time, and expiry, then loads the current account from PostgreSQL. Access tokens expire after 60 minutes by default, configurable through `ACCESS_TOKEN_EXPIRE_MINUTES`.

#### Authentication rate limits

Migration `0011` adds short-lived counters shared by all API workers using the same PostgreSQL database. A limit opens a 60-second window on its first eligible request. Once a bucket is full, the API returns 429 with `Retry-After` in seconds and `Cache-Control: no-store`. Requests rejected by password or token verification still count. Budget checks happen before password hashing or calls to Microsoft.

| Request | Requests per 60 seconds |
|---|---|
| `POST /auth/login` | 60 per client address and 8 per normalized email |
| `POST /auth/entra/start`, `/exchange`, `/link` | 60 per client address for each endpoint. Link shares the login budget of 8 per email. |
| `POST /auth/reset-password` | 30 per client address |
| `POST /admin/users/{id}/password-reset` | 20 per administrator. The existing 60-second cooldown per target account also applies. |

Keys are derived with HMAC and the application signing key. The counter table holds no raw email, IP or recovery token. Requests remove expired entries in small batches. A shared PostgreSQL counter keeps parallel requests within the same budget.

Client address comes from the ASGI connection. The Compose backend disables forwarded headers, so users behind the same Nginx instance share client-address budgets and keep their separate email budgets. Configure forwarded addresses only when deploying behind explicitly trusted proxies that replace incoming forwarding headers. Upstream traffic limits can complement these API limits. [OWASP login throttling](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html#login-throttling).

#### Roles and Administrator Setup

The three roles are `STUDENT`, `SUPERVISOR`, and `DEPARTMENT_ADMIN`. Run `alembic upgrade head` before using the updated API; revision `0002` renames existing `ADMIN` accounts without resetting their passwords. `Student`, `Supervisor`, and `DepartmentAdmin` dependencies enforce exact roles. `require_roles(...)` supports an explicit list of allowed roles; administrators do not automatically bypass another role's guard. Missing or invalid credentials return 401, and a valid account with a disallowed role receives 403.

Create the first department administrator from `backend/`, or through `docker compose exec backend`:

```bash
python -m app.bootstrap_admin --email admin@astanait.edu.kz --name "Department Administrator"
```

The script prompts for a password and confirmation without placing them in command arguments. It refuses to run if any department administrator already exists or if the email belongs to an existing account. It does not promote an existing student or reset an existing password. It is an explicit local command, not a public endpoint or an automatic startup action.

After login, use the administrator's Bearer token:

| Method and path | Request | Result |
|---|---|---|
| `POST /api/v1/admin/users` | JSON `email`, `password`, `full_name`, `role` (`SUPERVISOR` or `DEPARTMENT_ADMIN`) | Staff account (201); duplicate email (409). |
| `PATCH /api/v1/admin/users/{user_id}/role` | JSON `role` using one of the three role values | Updated account (200); missing account (404); unsafe transition (409). |

Only `DEPARTMENT_ADMIN` can use these endpoints. Creating or assigning `SUPERVISOR` creates its quota record with zero capacity. Role assignment does not create student profiles or change topics: promotion of an account with an existing student profile is rejected, and a supervisor owning topics cannot be demoted. Unused supervisor quota records are removed when that user leaves the supervisor role. Administrators cannot change their own role, except for a no-op assignment, and the last administrator cannot be demoted.

Bootstrap and role management share a PostgreSQL transaction lock. The acting administrator's role is checked again after the lock is acquired. This prevents concurrent bootstrap duplication or two administrators revoking each other's access based on stale permissions. Subsequent requests use the current database role, so revocation also applies to already issued JWTs.

#### Account deactivation

Apply migration `0012`. An active department administrator calls `POST /api/v1/admin/users/{user_id}/deactivate` with a Bearer token and an empty body. The 200 response contains `user_id` and `deactivated_at`. Repeating the request returns the original timestamp. Administrators cannot deactivate themselves (409). Other roles receive 403, and a missing account returns 404.

Deactivation records the timestamp, advances the account's JWT version and clears outstanding activation and password-reset tokens in one transaction. Subsequent requests using the account's JWT receive 401. Password login and Entra sign-in or linking stop working for that account. The department administrator's identity and permissions are checked again under the role-management lock, shared with role changes and other deactivations.

The database keeps the account ID, role, password hash and stored Entra identity. Team membership, topics, quotas, applications and immutable submission snapshots remain available to their authorized readers. Deactivation leaves the team and allocation workflow states as recorded. Existing accounts begin with a null `deactivated_at` on upgrade. Alembic refuses to remove this field while any deactivated accounts exist so a downgrade cannot silently restore access.

#### Administrator audit log

Migration `0013` adds a PostgreSQL audit log. A current department administrator reads it through `GET /api/v1/admin/audit-log`. Filter by `action` and/or `actor_id`. The results are ordered by descending event ID. The default page contains up to 50 entries, with a maximum of 100. Pass `next_before_id` as `before_id` on the next request. Each entry contains `id`, `actor_id`, `action`, `target_user_id`, `details` and `created_at`.

| Action | Recorded details |
|---|---|
| `ROLE_CHANGED` | Target account and previous/new role. |
| `QUOTA_CHANGED` | Target supervisor account and previous/new team limit. |
| `CSV_IMPORTED` | One event per confirmed batch with its role and imported account count. |
| `PASSWORD_RESET_ISSUED` | Target account for the administrator's issuance or reissuance. |
| `ACCOUNT_DEACTIVATED` | Target account for the first deactivation. |

Each event commits with its administrative change. Previews, failed requests, unchanged roles or quotas and repeat deactivations leave the log unchanged. The password reset event records issuance by the administrator. Its metadata excludes the password, recovery token and token hash. The log also excludes JWTs, request headers, CSV content and personal profile data. The API offers read access only. Earlier changes remain outside the log, which starts at migration `0013`. Downgrade requires an empty audit table. [OWASP logging guidance](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html#data-to-exclude).

#### Administrator CSV Preview and Confirmation

`POST /api/v1/admin/imports/preview?role=STUDENT` or `?role=SUPERVISOR` accepts a raw CSV body with `Content-Type: text/csv`. Only `DEPARTMENT_ADMIN` has access; missing credentials return 401 and other roles return 403. This endpoint only previews new records: it never creates accounts, assigns programs, updates existing records or stores uploaded files. Confirmation persists the entire validated batch through the separate endpoint below; imported accounts are activated through the administrator-issued flow below.

Use comma-separated UTF-8 CSV (an optional BOM is supported), with case-sensitive header names in any order. For students, all five columns are required:

```csv
email,full_name,student_id,program_code,primary_role
student.new@astanait.edu.kz,Student Example,SE-2402-99,SE,BACKEND
```

For supervisors, `email` and `full_name` are required; `department` is optional and blank means null:

```csv
email,full_name,department
supervisor.new@astanait.edu.kz,Supervisor Example,Software Engineering
```

Emails must use an allowed university domain and are normalized to lowercase. Names and identifiers are trimmed; program codes are normalized to uppercase and must already exist in `/api/v1/programs`. Student numbers are case-sensitive, matching the database constraint. Student development roles use `FRONTEND`, `BACKEND`, `FULLSTACK`, `ML` or `MOBILE`. Supervisor identity is checked by email; there is no university staff-ID integration. Headers for passwords, account roles, quotas and other unsupported fields are rejected.

The response contains `role`, `total_rows`, `valid_rows`, `invalid_rows`, `can_import`, `persisted: false`, `confirmation_token` and `rows`. Each row contains its ending physical `row_number` (including the header and quoted multiline fields), normalized `data` or null if field validation failed, `valid` and structured `errors` with `field`, `code` and `message`. All occurrences of duplicate emails/student numbers are flagged, including conflicts with existing accounts/profiles; existing records are never treated as updates. Blank physical lines are ignored. Row-level validation errors return 200 so the administrator can inspect the entire preview; `can_import` is true only when every record passes this preview and does not reserve identifiers or guarantee a later import.

Limits are 1 MiB per request, 500 nonblank records and the CSV parser's 131072-character field limit. Oversized requests/record counts return 413; unsupported content types return 415; missing/invalid role, invalid UTF-8, null bytes, malformed CSV, unsupported/missing/duplicate headers and empty files return 422. Wrong record column counts are reported as row errors. Database lookups are batched rather than performed per row. Examples must use synthetic data until an approved pilot supplies authorized records.

```bash
curl -X POST 'http://localhost:8000/api/v1/admin/imports/preview?role=STUDENT' \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H 'Content-Type: text/csv' \
  --data-binary @students.csv
```

After a valid preview, send the exact same CSV bytes and role to `POST /api/v1/admin/imports/confirm?role=STUDENT` (or `SUPERVISOR`) with the same administrator Bearer token and `X-Import-Preview-Token: <confirmation_token>`. The confirmation token expires after 15 minutes and binds the file digest, role and administrator; invalid previews have no token. It is not a login token. Editing the file, changing the role/administrator or expiry requires another preview. No uploaded file or preview token is stored in the database.

```bash
curl -X POST 'http://localhost:8000/api/v1/admin/imports/confirm?role=STUDENT' \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "X-Import-Preview-Token: $IMPORT_PREVIEW_TOKEN" \
  -H 'Content-Type: text/csv' \
  --data-binary @students.csv
```

Confirmation repeats field/domain/duplicate/program checks against current data, rechecks administrator rights under the existing role-management transaction lock, and holds shared program-row locks until commit. It creates all accounts and profiles in one PostgreSQL transaction. Existing accounts are never updated or promoted. Students receive the CSV student number, development role and administrator-confirmed program; supervisors receive their department and zero quota. A successful response is 201 with `role`, `imported_rows`, `persisted: true`, `activation_required: true` and `users` containing account IDs and public account metadata, without password hashes or login tokens.

Imported accounts initially have an unusable password marker: login fails until activation, and public registration cannot claim their existing email. The activation flow below lets the verified owner set a password; demo accounts retain their existing login workflow.

A stale/mismatched/expired preview, a new duplicate or a concurrent uniqueness conflict returns 409 with no partial import. Revalidation failures include a fresh error preview under `detail.preview`; database integrity conflicts use the shared transaction handler's generic 409 response. Repeating a successful confirmation returns 409 because the records already exist. Missing/oversized confirmation headers or invalid roles return 422; both routes share CSV content-type and size limits. Revoked administrator rights return 403; database failures return 503 and roll back the batch. After any conflict or uncertain response, preview again rather than assuming that earlier preview results still hold.

#### Topic Recommendations for a Team

An accepted student member calls `GET /api/v1/recommendations/teams/{team_id}/topics?offset=0&limit=20`. It supports FORMING teams of 1–3 students from the same administrator-confirmed program, including teams already at their size limit. Authentication is required (401); other roles, outsiders and pending invitees receive 403; missing teams return 404, invalid IDs/pagination 422, and locked/approved or inconsistent rosters 409.

Team ranking uses maximum proficiency per skill, the union of research interests and accepted `role_in_team` capabilities (FULLSTACK expands to Frontend/Backend). The same weighted topic formula applies: 60% skills, 15% required-role coverage, 25% interests. AVAILABLE topics must fit the accepted roster and have supervisor quota left. Adding unrelated skills/interests can lower similarity; scores are explained recommendations rather than acceptance guarantees.

The paginated response includes `team_id`, accepted `member_user_ids` and items with `team-v1` explanations: criterion scores, weights/contributions, matched skills/interests, prerequisite gaps, covered/missing required roles and `skill_sources` showing which members provide each prerequisite's best proficiency. Pending/declined invitations do not contribute. Empty skill/interest data is handled with zero criteria and warnings. No private student fields or full student profiles are returned.

This read-only API holds the team row with a shared lock during the request, uses batched reads and ranks in a worker thread. Profile/quota data is current; places are not reserved. Individual `/recommendations/topics` remains unchanged. See [matching specification](docs/matching-spec.md) for formulas and limitations.

#### Team Candidate Preview

An accepted student member can call `GET /api/v1/recommendations/teams/{team_id}/topics/{topic_id}/candidate-preview?candidate_user_id={user_id}`. The response compares proficiency against each topic prerequisite and shows covered, newly covered and missing roles. Add `role_in_team` to try a role other than the candidate's primary role. A pending invitation supplies its recorded role.

The preview requires a FORMING team with space under both the team and topic limits, an available topic with quota, and a candidate with an active student profile in the same confirmed program who is outside any team. It reads the accepted roster and includes the candidate only in the projected scenario. See the [matching specification](docs/matching-spec.md#team-candidate-preview) for the response and status codes.

#### Imported Account Activation

Apply migration `0005` before using activation (Compose startup runs Alembic automatically). Existing accounts, roles and password hashes remain unchanged. Activation is initial password setup for pending imported students/supervisors; it cannot reset an active account or activate a department administrator.

1. The department administrator checks the owner's identity and control of the intended delivery channel using the approved pilot procedure, then calls `POST /api/v1/admin/users/{user_id}/activation` with their Bearer token and JSON `{"identity_confirmed": true}`. Omitted, false or non-boolean confirmation is rejected. This is the administrator's attestation, not an automated university identity or mailbox check.
2. The response contains `user_id`, an opaque `activation_token` and `expires_at`. Deliver that token only to the verified account owner through a private channel. Tokens contain 256 random bits and expire in 30 minutes; a new issuance invalidates the previous token. The database stores only a unique SHA-256 digest and expiry. Token responses carry `Cache-Control: no-store`. Do not commit tokens, place them in URLs or copy them into shared logs/screenshots. The administrator delivers activation tokens manually. Microsoft Entra sign-in is available after the local account is activated and linked.
3. The owner calls `POST /api/v1/auth/activate` with JSON `{"token": "<activation_token>", "password": "<new_password>"}`. No Bearer token, email, account ID or role is supplied. Use HTTPS outside the localhost demo. Password validation matches registration: 8–72 characters and at most 72 UTF-8 bytes, then salted bcrypt hashing.
4. Success returns 204 with no body or login token. The password and token consumption commit together; the token digest/expiry are cleared. The owner can then use normal `/auth/login`. Concurrent use of one token permits exactly one successful activation. A failed transaction preserves the previous password/token state.

Only `DEPARTMENT_ADMIN` can issue/reissue tokens (401 without credentials, 403 for other/revoked roles). Missing accounts return 404; active/non-imported accounts return 409. Unknown, expired, superseded or consumed activation tokens share a generic 400 response. Invalid payloads return 422; transaction failures return 503. Actual account-role changes revoke outstanding activation tokens; same-role no-op assignments do not. Administrator rights are rechecked under the existing role-management lock, and issuance/activation serialize on the target user row. Activation leaves student profiles, confirmed programs, supervisor quotas and roles unchanged. This flow does not provide password reset for active accounts.

#### Active Account Password Recovery

Apply migration `0009` (Compose runs Alembic automatically). After verifying the owner's identity and private delivery channel, a department administrator calls `POST /api/v1/admin/users/{user_id}/password-reset` with `{"identity_confirmed": true}`. The response contains `user_id`, a one-time `reset_token` and `expires_at`. Deliver the token privately to that owner. This administrator-assisted pilot flow supports active accounts of all three roles; pending imports continue to use activation. SMTP and automatic mailbox verification are not configured.

The owner calls `POST /api/v1/auth/reset-password` with `{"token": "<reset_token>", "password": "<new_password>"}` without a JWT. Tokens expire in 30 minutes; only their SHA-256 digests are stored. Reissuance invalidates the previous token and has a persistent 60-second per-account cooldown (429 with `Retry-After`). Success returns 204, consumes the token and revokes all older JWTs for that account atomically. Log in normally with the new password. Profiles, programs, roles and allocations remain unchanged. Both successful responses use `Cache-Control: no-store`.

Unknown, expired, superseded or consumed tokens share a generic 400 error. Role changes revoke pending recovery tokens. Full validation, delivery, concurrency and downgrade rules are in [password recovery](docs/password_recovery.md). Frontend integration remains separate.

#### Student Profiles and Skill/Interest Catalogs

| Method and path | Access | Result |
|---|---|---|
| `GET /api/v1/skills`, `GET /api/v1/interests` | Any authenticated account | Lists with stable item IDs. |
| `POST /api/v1/skills`, `POST /api/v1/interests` | `DEPARTMENT_ADMIN` | Create an item (201). |
| `PUT /api/v1/skills/{item_id}`, `PUT /api/v1/interests/{item_id}` | `DEPARTMENT_ADMIN` | Update its name/category while preserving its ID (200). |
| `DELETE /api/v1/skills/{item_id}`, `DELETE /api/v1/interests/{item_id}` | `DEPARTMENT_ADMIN` | Delete an unused item (204); referenced items return 409. |
| `GET /api/v1/profiles/me` | `STUDENT` | Own profile, including student number and optional GPA; 404 until it is filled. |
| `PUT /api/v1/profiles/me` | `STUDENT` | Create or fully replace own profile (200). |
| `GET /api/v1/profiles` | Any authenticated account | Public profile page with `items`, `total`, `offset`, and `limit`. |
| `GET /api/v1/profiles/{user_id}` | Any authenticated account | A student's public profile by account ID; 404 if absent. |

Catalog writes accept `name`; skills also require `category`. Names are trimmed and unique ignoring case. Unknown items return 404, invalid input returns 422, and duplicate names return 409. On startup, the API seeds 22 basic IT skills and 8 research interests, independently for each completely empty catalog. Existing or partially filled catalogs remain unchanged. Concurrent startup is safe. Apply migrations before starting the API.

Example `PUT /api/v1/profiles/me` body, using IDs returned by the catalogs:

```json
{
  "student_id": "SE-2402-01",
  "primary_role": "BACKEND",
  "bio": "Interested in educational web systems",
  "skills": [{"skill_id": 1, "proficiency": 4}],
  "interest_ids": [1]
}
```

Development roles are `FRONTEND`, `BACKEND`, `FULLSTACK`, `ML` (Data/ML), and `MOBILE`. Proficiency must be an integer from 1 to 5. Duplicate skills/interests and unknown catalog IDs return 422. A student number already used by another profile returns 409. `PUT` replaces the skill and interest lists atomically; omitted lists become empty. Optional own-profile fields are `gpa` and `preferred_methodologies`. Account ownership comes from the JWT; the body cannot select a different user.

Directory responses include names, roles, bios, skills with proficiency, and interests. They exclude email, student number, GPA, and credentials. The directory supports `primary_role`, `offset` (default 0), and `limit` (default 20, maximum 100); profiles are ordered by account ID. Supervisors and administrators may browse public profiles but cannot use the student-only own-profile routes. Role changes and concurrent profile creation use the same account row lock to preserve role/profile consistency.

#### Diploma Topics and Supervisor Quotas

| Method and path | Access | Result |
|---|---|---|
| `GET /api/v1/topics` | Any authenticated account | Filtered, paginated topic catalog. |
| `GET /api/v1/topics/{topic_id}` | Any authenticated account | Topic details and current supervisor capacity. |
| `POST /api/v1/topics` | `SUPERVISOR` | Create own topic (201). |
| `PUT /api/v1/topics/{topic_id}` | Owning `SUPERVISOR` | Fully replace an available topic (200). |
| `POST /api/v1/topics/{topic_id}/archive` | Owning `SUPERVISOR` | Archive a topic while preserving its history (200). |
| `GET /api/v1/admin/supervisors` | `DEPARTMENT_ADMIN` | Supervisor limits, approved-team counts, remaining capacity, pending applications, and topic counts. |
| `GET /api/v1/admin/supervisors/{supervisor_id}/quota` | `DEPARTMENT_ADMIN` | One supervisor's quota and workload. |
| `PUT /api/v1/admin/supervisors/{supervisor_id}/quota` | `DEPARTMENT_ADMIN` | Set JSON `max_teams` to a nonnegative integer. |
| `GET /api/v1/admin/allocations/statistics` | `DEPARTMENT_ADMIN` | Cohort, topic, team, application, and capacity totals. |

Example topic body using IDs from the catalogs:

```json
{
  "title": "Intelligent diploma platform",
  "description": "A system for topic selection and team formation",
  "expected_deliverables": "Web application, API and evaluation",
  "max_team_size": 3,
  "prerequisites": [{"skill_id": 1, "min_proficiency": 3}],
  "required_roles": ["BACKEND", "FRONTEND"],
  "interest_ids": [1]
}
```

Prerequisite levels are integers from 1 to 5, team capacity is from 1 to 3, and required roles use the existing development-role enum. Duplicate prerequisites, roles, or interests and unknown catalog IDs return 422. `PUT` replaces all associations atomically; omitted lists become empty. The supervisor ID comes from the authenticated account. Payloads cannot change ownership or set allocation status. Students and administrators cannot write topics; a different supervisor receives 403. Archived topics cannot be edited, and allocated topics cannot be edited or archived (409). Repeated archiving is idempotent.

Catalog filters are `q` (literal keyword search in title/description), `supervisor_id`, `status` (default `AVAILABLE`), `skill_ids`, `required_roles`, and `interest_ids`. Repeat list parameters to require every supplied skill, role, or interest; filters combine with AND. Pagination uses `offset` and `limit` (default 20, maximum 100), ordered by topic ID. Archived and allocated topics remain readable by explicit status filter or detail URL.

Each topic's `supervisor` object includes `supervisor_id`, `full_name`, `max_teams`, `approved_teams`, and `remaining_teams`. Only `APPROVED` applications consume capacity. Topic creation and pending/rejected applications leave the used count unchanged. A supervisor may propose topics while their quota is zero. Quota updates and allocation decisions share the supervisor quota row lock and re-count approved applications after acquiring it; reducing the limit below that count returns 409.

Statistics are calculated in one database statement. `total_students` includes student accounts without profiles. `students_in_teams` counts accepted memberships; pending invitations do not count. `allocated_students` counts distinct accepted members of teams with approved applications. `unallocated_students` includes everyone without a final approved allocation. Topic counts use their stored statuses. Supervisor capacity totals sum each supervisor's remaining slots; zero-quota supervisors have no capacity and are counted as at capacity. Historical rejected applications do not inflate approved-team or topic counts.

#### Teams, Invitations and Topic Applications

All requests require a Bearer token. Team and invitation endpoints are student-only; creation requires a student profile. Team members may read their team and its applications. Only the accepted leader edits team settings, invites students, submits or withdraws an application. Supervisors see and decide applications for their own topics. Administrators have no automatic membership or decision permissions.

| Method and path | JSON body | Result |
|---|---|---|
| `POST /api/v1/teams` | `name`, optional `max_team_size` (default 3, range 1–3) | 201; team and leader's accepted membership created together. |
| `GET /api/v1/teams/me` | — | Current team; 404 when unassigned. |
| `GET /api/v1/teams/{id}` | — | Team settings and invitation/membership records, visible to its members. |
| `PUT /api/v1/teams/{id}` | `name`, `max_team_size` | Replace settings while FORMING; capacity cannot be below the accepted roster. |
| `POST /api/v1/teams/{id}/leave` | — | Accepted nonleader leaves a FORMING team; 200 with the retained membership record in LEFT status. |
| `POST /api/v1/teams/{id}/invitations` | `user_id`, optional `role_in_team` (default recipient's profile role) | 201; invitation to another unassigned student. |
| `GET /api/v1/invitations` | — | Own invitation/membership records; optional `status`, `offset`, `limit`. |
| `POST /api/v1/invitations/{id}/accept` | — | Recipient accepts if still unassigned and team is FORMING with a free place. |
| `POST /api/v1/invitations/{id}/decline` | — | Recipient declines a pending invitation without changing the accepted roster. |
| `POST /api/v1/teams/{id}/applications` | `topic_id`, `justification` | 201; new PENDING application and LOCKED team in one transaction. |
| `GET /api/v1/applications` | — | Own team's applications or supervised-topic applications; optional `status`, `offset`, `limit`. |
| `GET /api/v1/applications/{id}` | — | Accessible application and decision history. |
| `GET /api/v1/applications/{id}/team` | — | Topic supervisor only: accepted roster, leader, team roles and public student profiles. |
| `GET /api/v1/applications/{id}/snapshot` | — | Owning supervisor or current accepted team member: immutable submission data, or `snapshot: null` when none was recorded. |
| `POST /api/v1/applications/{id}/approve` | `{}` or `feedback` | Owning supervisor approves, allocates topic, finalizes team atomically. |
| `POST /api/v1/applications/{id}/reject` | Nonempty `feedback` | Owning supervisor rejects and returns team to FORMING. |
| `POST /api/v1/applications/{id}/withdraw` | — | Accepted team leader withdraws a PENDING application; 200 with WITHDRAWN status and team returned to FORMING. |

Pending invitations do not reserve a student or place. Invitations become ACCEPTED or DECLINED; an accepted nonleader can later become LEFT. DECLINED and LEFT are terminal; duplicate invitations to the same team return 409. A team may have only one pending application. Submission and approval validate a nonempty accepted student roster including its leader against both current team and topic capacities, as defined in [database design](docs/database_design.md). Pending applications consume no supervisor quota. Approval locks quota → team → topic → application and checks the approved count after locking. Another approval for the same topic or beyond quota returns 409, leaving the losing application pending and its team locked; its supervisor can reject it with feedback.

Migration `0007` permits LEFT membership records. Leaving requires an accepted membership, a FORMING team and no PENDING/APPROVED application. Leaders, outsiders and pending/declined invitees receive 403; locked/approved teams or a repeated exit return 409. Missing credentials return 401, a missing team 404 and an invalid ID 422. The transaction locks student profile → team → membership, serializing departure with joining another team and application submission. Departure frees capacity, removes current team/application/recommendation access and permits creating or joining another team. The original membership remains visible in invitation history (`status=LEFT`); old application snapshots stay unchanged. Rejoining the same team and leader transfer require separate workflows.

For applicant review, the owning supervisor calls `GET /api/v1/applications/{id}/team`. Authorization uses the application's topic owner before loading member profiles. Other supervisors, students and administrators receive 403; missing credentials return 401 and a missing application returns 404. The response contains application/team identifiers, team name/status/capacity, `leader_user_id`, and `members` with `is_leader`, `role_in_team` and the existing public `profile` (program, name, preferred role, bio, methodologies, skills/proficiency and interests). Pending and declined invitations, email, GPA, student numbers and password hashes are excluded. General team endpoints retain student-only access.

`roster_source` is `current`: accepted membership and profile data are read at request time, not from a historical submission snapshot. Membership stays frozen while PENDING or APPROVED; profiles remain editable. After rejection or withdrawal, the accepted roster may change, so reopening that application's team view shows the current roster. The endpoint is read-only and does not change allocation states or quota. Profile associations are loaded in batches.

Migration `0006` adds an immutable submission snapshot to each new API application and freshly seeded demo application. `GET /api/v1/applications/{id}/snapshot` returns `application_id` and `snapshot` with version `v1`, database `captured_at`, the accepted roster/public profiles and the topic requirements as read during submission. Snapshot capture uses one PostgreSQL SELECT under its statement snapshot; it commits atomically with the application and roster lock. It stores no email, student number, GPA, password data, quota, matching score or decision. Scores and quotas remain current computed data.

Only users already authorized to read that application can read its snapshot: current accepted team students and the topic owner; other authenticated roles/users receive 403, missing credentials 401 and missing applications 404. Old/imported/manual records without a snapshot return 200 with `snapshot: null`; no current data is fabricated as historical data. Resubmission creates a new independent snapshot. Later profile/catalog/topic edits and application decisions do not modify the old JSON. PostgreSQL rejects replacement/clearing of the stored snapshot and reassignment of its team/topic IDs. Existing `/applications/{id}` and `/team` contracts retain their live-data behavior.

Migration `0008` adds WITHDRAWN and extends `decided_at` to record withdrawal time. `POST /api/v1/applications/{id}/withdraw` requires the accepted leader, a PENDING application and its LOCKED team. It preserves the application, justification and submission snapshot, changes no topic allocation or supervisor quota, and returns the team to FORMING in one transaction. Missing credentials return 401; other roles, ordinary members, invitees and outsiders 403; a missing application 404; an invalid ID 422; a completed application, repeated withdrawal or inconsistent team state 409. Team → application locks serialize withdrawal with supervisor decisions, roster changes and resubmission. The first valid transition commits; a later conflicting transition receives 409. A retry for an old withdrawn application cannot unlock a newly submitted application.

Team membership stays frozen during review and after approval. Rejected and withdrawn applications remain in history; their team can accept outstanding invitations, allow ordinary members to leave and submit a new application, including to the same available topic. Filter `/applications?status=WITHDRAWN` to read withdrawn history using the existing team/topic-owner access rules. Archived topics cannot receive new applications or approval, but their pending applications can still be rejected or withdrawn. Leader-initiated member removal, leadership transfer, and reopening approved allocations remain outside this workflow. Demo seeding is available through the Quick Start above.

Lists return `items`, `total`, `offset` and `limit` (default 20, maximum 100), ordered by record ID. Missing credentials return 401, forbidden roles/ownership 403, missing resources 404, invalid payloads 422, and state/capacity conflicts 409. A database transaction failure rolls back the mutation and returns 503; reload the resource before retrying. Repeated decisions may return 409 and never create duplicate membership or allocation.

#### Frontend Setup & Execution
```bash
# Open a new terminal and navigate to frontend directory
cd frontend

# Install npm dependencies
npm install

# Start Vite development server
npm run dev
```
- Client application will be running at: `http://localhost:5173`

---

### 7.4 Running Automated Tests

#### Synthetic Matching Evaluation

From `backend/`, run `python -m app.evaluate_matching --output-dir ../docs/evaluation` to compare production multi-criteria topic ranking with skills-only and seeded random baselines. No database is used. The command writes per-query `results.csv`, grouped `summary.csv` and environment/parameter metadata; existing output files are replaced. Ranking/metrics reproduce for fixed seeds; timings vary. The [methodology and recorded results](docs/evaluation/methodology.md) explain the generator, eligibility, metric definitions and limitations. These are synthetic policy checks, not real-user relevance or satisfaction findings. Unit tests verify formulas, baseline ordering, reproducibility, common eligibility, parameter validation and CSV export.

#### Pilot Evaluation Preparation

The [pilot protocol](docs/evaluation/pilot-protocol.md) defines blinded independent topic-suitability judgments, a separate explanation-feedback phase, paired comparisons and data-handling rules. The [empty CSV template](docs/evaluation/pilot-ratings-template.csv) contains only the header. Copy it outside Git for collection; no real ratings have been collected or analyzed by this step. The [case setup guide](docs/evaluation/pilot-cases.md) covers the six fictional cases, the private frozen mapping and separate handouts for both phases. The [validation and analysis commands](docs/evaluation/pilot-cases.md#check-csvs-and-calculate-paired-results) check returned CSVs and compute the paired report after collection. The [Chapter 4 report template](docs/evaluation/pilot-report-template.md) maps the JSON fields to the results tables. The next step is to run the sessions with volunteers. This is separate from the completed synthetic comparison and does not require frontend changes.

#### Backend CI

[Backend CI](.github/workflows/backend.yml) runs on pushes changing `backend/**` or its workflow file, pull requests to `main` with those changes, and manual **Run workflow** in GitHub Actions. The job uses Ubuntu 24.04, Python 3.11 and a fresh PostgreSQL 16 service with a health check and a database ending in `_test`.

It installs dependencies from `requirements.txt` with `requirements.lock` constraints, runs `pip check`, applies `alembic upgrade head`, checks model/migration consistency with `alembic check`, then runs the complete `pytest -q -ra` suite. Both database URLs point to the isolated service so PostgreSQL integration tests execute. Its published database password/signing key are CI-only dummy values; no deployment secrets or project database are used. Actions are pinned to commit SHAs (checkout v7.0.1 and setup-python v7.1.0), repository permission is read-only, and checkout does not retain credentials. The job has a 15-minute timeout and cancels older runs for the same ref. Frontend build/testing remains separate.

#### Backend Automated Tests
Automated tests are written using `pytest` and FastAPI's `TestClient` (HTTPX):

```bash
cd backend
# Make sure virtualenv is activated and dependencies are installed
pytest -v
```

Smoke tests check the root and health endpoints.

Database and authentication endpoint tests require a separate PostgreSQL database whose name ends in `_test`. Apply the migration to that database first:

```bash
docker compose exec db createdb -U postgres diploma_matching_test
docker compose run --rm -e DATABASE_URL=postgresql+asyncpg://postgres:postgres@db:5432/diploma_matching_test backend alembic upgrade head
docker compose run --rm -e TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@db:5432/diploma_matching_test backend python -m pytest -q
```

The database and endpoint tests share PostgreSQL fixtures and roll back their inserted records. Concurrent checks use independent connections in temporary schemas that they remove afterwards. Topic tests cover ownership, filters, associations, and statuses; quota/statistics tests cover approved, pending, and rejected applications. Workflow tests exercise the full API scenario, rejection/reapplication, locked rosters, ownership, and rollback after simulated database failures. Concurrency tests confirm PostgreSQL lock waits before releasing competing requests, covering one student/two teams, the last team place, submission versus acceptance, duplicate submission/approval, topic uniqueness, and quota edits racing with approval. Matching tests check hand-calculated scores, complementarity, empty profiles, eligibility, explanations, and repeated 500-candidate timings. Run `pytest tests/test_matching.py tests/test_recommendations.py -s` to see timings. Without `TEST_DATABASE_URL`, integration tests are skipped; smoke, pure matching, and configuration checks still run. Tests use a dedicated signing key.

#### DC — Diploma Connect

Open the [editable Figma prototype](https://www.figma.com/design/V6QzCMHVZXtygwqhlHIbJo?node-id=2-2) or [offline design viewer](design/README.md). In the app, students start in Topics and supervisors start in Applications. Overview shows current recommendations or the pending queue and available capacity. Open your profile from the bottom of the sidebar.

#### University sign-in with Microsoft Entra ID

The existing activation and password flow stays available. For Microsoft sign-in, register a **single-tenant Web application** in the university tenant. Use a Web redirect URI equal to the frontend root, including the final slash. For local development use `http://localhost:5173/`. Use HTTPS in deployment. Leave implicit grant disabled.

Configure `ENTRA_TENANT_ID`, `ENTRA_CLIENT_ID`, `ENTRA_CLIENT_SECRET` (the secret value) and `ENTRA_REDIRECT_URI` in the backend environment. Never commit secrets or expose them through Vite. Run `python -m alembic upgrade head` before starting the API. Compose applies migrations on startup. Without the four settings, the Microsoft button explains how to use the password form.

The flow uses OpenID Connect authorization code exchange with PKCE. Migration `0010` adds a nullable, unique `users.entra_identity` field. The server stores the validated tenant ID and object ID as `<tenant_id>:<object_id>`. The first link requires the local password. Later sign-ins match that stored identity and issue the application's JWT using the linked local account. Application roles come from PostgreSQL. The browser discards the authorization fragment and uses the application's usual in-memory session.

For acceptance testing, sign in once with an activated test account, confirm the link, sign out and repeat the Microsoft flow. Verify the same role opens without another local password prompt. Backend and browser tests simulate Microsoft responses. Sign-in with an authorized test account in the AITU tenant is still a separate acceptance check. See Microsoft's [authorization code flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow) and [claims validation](https://learn.microsoft.com/en-us/entra/identity-platform/claims-validation).

#### Frontend build and browser tests

Run the build and isolated browser checks from the repository root with Node.js 22.

```bash
cd frontend
npm ci
npm run build
npx playwright install chromium
npm test
```

Three Playwright tests use the real FastAPI and PostgreSQL stack through the Vite proxy when `LOCAL_DEMO_TEST=1`. Two exercise account activation. The [allocation scenario](frontend/tests/allocation.spec.js) covers department provisioning, topic management, student profiles, solo and team recommendations, invitation acceptance, application submission and supervisor roster review. It checks that approval fails at zero quota and succeeds after capacity is restored. The remaining browser tests use simulated API responses, including the Entra callback and account linking.

To run the full suite in PowerShell, first install the dependencies and browser as above. From the repository root in a fresh shell, use a disposable Compose project with ports 8000 and 55438 free. The cleanup command removes only that project's test volume.

```powershell
$project = "browser-" + [guid]::NewGuid().ToString("N")
$env:SECRET_KEY = node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"
$env:POSTGRES_PORT = "55438"
$env:BACKEND_PORT = "8000"
$env:DEMO_SEED_ENABLED = "true"
try {
    docker compose -p $project up --build --wait --wait-timeout 180 backend
    if ($LASTEXITCODE -ne 0) { throw "Test API did not start" }
    $env:LOCAL_DEMO_TEST = "1"
    npm.cmd --prefix frontend test -- --workers=1
    if ($LASTEXITCODE -ne 0) { throw "Browser tests failed" }
} finally {
    Remove-Item Env:LOCAL_DEMO_TEST -ErrorAction SilentlyContinue
    docker compose -p $project down --volumes
}
```

The [frontend workflow](.github/workflows/frontend.yml) builds the frontend and starts a seeded API with a fresh Compose database. All 17 Playwright tests passed on commit `9ed65eb`. [GitHub Actions run](https://github.com/nuran-command/diploma-topic-team-matching/actions/runs/50390456021).

---

## 8. Repository Structure

Representative tracked structure

```text
.
├── docker-compose.yml
├── .env.example
├── LICENSE
├── README.md
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   │   ├── base.py
│   │   │   ├── entities.py
│   │   │   └── enums.py
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── bootstrap_admin.py
│   │   ├── seed.py
│   │   └── main.py
│   ├── alembic/versions/
│   ├── tests/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── requirements.lock
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   └── main.jsx
│   ├── Dockerfile
│   └── package.json
├── design/
│   ├── index.html
│   ├── tokens.json
│   └── screens/
└── docs/
    ├── Diploma_Project_Proposal_and_Report_with_Survey.docx
    ├── diploma-report1.docx
    ├── requirements.md
    ├── architecture_decisions.md
    ├── database_design.md
    ├── matching-spec.md
    ├── verification_matrix.md
    ├── predefence_readiness.md
    ├── backend_roadmap.md
    ├── literature_review.md
    └── diagrams/  (editable .mmd sources and .svg exports)
```

### Repository Pillars
1. **Source Code:** Application code organized by component in `backend/app/` (FastAPI core, models, api, services) and `frontend/src/` (React workspaces for students, supervisors and department administrators).
2. **Documentation:** Academic and system documentation in `docs/` (`Diploma_Project_Proposal_and_Report_with_Survey.docx`, `literature_review.md`, `requirements.md`, `architecture_decisions.md`).
3. **Diagrams:** System and database diagrams in `docs/diagrams/` with both editable source files (`.mmd`) and readable vector exports (`.svg`).
4. **Tests:** Automated `pytest` checks in `backend/tests/` cover mathematical scoring, PostgreSQL/API integration, authorization, concurrency and demo data.
5. **Configuration:** Dependency specifications (`requirements.txt`, `package.json`), environment templates (`.env.example`), and container manifests (`docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`).

---

## 9. Links & Project Deliverables
- **YouTrack Project Board:** [View Agile Board (AITU DIP)](https://diplomaygnz.youtrack.cloud/projects/DIP)
- **GitHub Repository:** [nuran-command/diploma-topic-team-matching](https://github.com/nuran-command/diploma-topic-team-matching)
- **Project Release Tag:** [prob-period-1 Release](https://github.com/nuran-command/diploma-topic-team-matching/releases/tag/prob-period-1)
- **Project Proposal & Survey Report:** [docs/Diploma_Project_Proposal_and_Report_with_Survey.docx](docs/Diploma_Project_Proposal_and_Report_with_Survey.docx)
- **Literature Review & Comparisons:** [docs/literature_review.md](docs/literature_review.md)
- **Requirements Specification:** [docs/requirements.md](docs/requirements.md)
- **Architectural Decision Records (ADR):** [docs/architecture_decisions.md](docs/architecture_decisions.md)
- **Architecture Diagram (Editable):** [docs/diagrams/system_architecture.mmd](docs/diagrams/system_architecture.mmd)
- **Architecture Diagram (Export):** [docs/diagrams/system_architecture.svg](docs/diagrams/system_architecture.svg)
- **Database ER Diagram (Editable):** [docs/diagrams/database_er_diagram.mmd](docs/diagrams/database_er_diagram.mmd)
- **Database ER Diagram (Export):** [docs/diagrams/database_er_diagram.svg](docs/diagrams/database_er_diagram.svg)
