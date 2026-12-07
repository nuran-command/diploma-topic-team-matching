# System Requirements Specification (SRS)

## 1. Introduction & Objectives
The purpose of the **Intelligent Web System for Selecting Diploma Project Topic and Forming Students Teams** is to automate and streamline academic thesis assignments at Astana IT University (AITU).

---

## 2. User Roles & Personas

| Role | Primary Responsibilities | Core System Actions |
|---|---|---|
| **Student** | Select thesis topics, find complementary teammates, submit applications | Build skill profile, browse topic recommendations, send/accept team invites, apply for topics |
| **Thesis Supervisor** | Formulate topics, define prerequisites, review candidate teams | Propose thesis topics, review team applications, accept/reject rosters, manage capacity |
| **Department Admin (Dean's Office)** | Oversee quotas, manage deadlines, monitor cohort progress | Set supervisor quotas, monitor cohort allocation %, resolve unassigned students |

---

## 3. Functional Requirements (FR)

The identifiers below follow the README and project report. These requirements describe target behavior; acceptance criteria do not imply that a feature is already implemented.

### FR-01: Authentication & RBAC
- System shall provide JWT-based user authentication supporting student and staff university emails.
- Role-Based Access Control (RBAC) shall restrict route access according to assigned role (`STUDENT`, `SUPERVISOR`, `DEPARTMENT_ADMIN`).
- Passwords shall be stored using salted bcrypt hashes.
- **Acceptance:** Valid credentials issue a JWT; invalid credentials are rejected. Missing or invalid tokens return HTTP 401 on protected routes, and authenticated users without permission receive HTTP 403.

### FR-02: Student Profile & Skill Inventory
- A department administrator confirms each student's educational program from an approved roster. Students cannot change that field through their own profile API.
- Students shall define and update their technical profile including primary role (Frontend, Backend, Fullstack, ML/Data, Mobile), secondary skills, and proficiency ratings (1–5).
- Students shall specify academic interests, research tracks, and preferred development methodologies.
- System shall maintain a standardized taxonomy of software engineering and data science skills.
- **Acceptance:** Students can save and retrieve their own profiles. Proficiency ratings outside 1–5 and unknown skill identifiers are rejected; students cannot modify another student's profile.

### FR-03: Topic Creation & Catalog Management
- Supervisors shall create, edit, and archive thesis topics with titles, descriptions, expected deliverables, and prerequisite skills.
- Each topic shall define an explicit maximum team size (typically 2 to 3 students).
- Topic catalog shall support keyword search, supervisor filtering, and prerequisite tag matching.
- **Acceptance:** Supervisors can manage their own topics; students cannot create or edit topics. Saved prerequisites and team capacity are returned by the catalog, and search results satisfy the supplied filters.

### FR-04: Intelligent Topic Recommendation
- The engine shall rank topics using multi-criteria scoring that includes cosine similarity between student competency vectors and topic requirement vectors, research interests, and role alignment.
- **Acceptance:** Recommendations are ordered by descending score and include the explanation defined in NFR-04. Identical inputs and scoring parameters produce identical rankings, including a stable order for tied scores; empty skill vectors do not cause a calculation error.

### FR-05: Complementary Teammate Matching
- Candidates must have the requesting student's confirmed study program; unconfirmed programs cannot receive teammate recommendations.
- The engine shall recommend complementary teammates to unassigned students, prioritizing missing Frontend, Backend, and ML/Data roles while considering shared interests and skill redundancy.
- **Acceptance:** Recommendations exclude the requesting student and students already assigned to a team. For otherwise equal candidates, a candidate covering a missing role ranks above one duplicating an existing role; each result includes the explanation defined in NFR-04.

### FR-06: Team Assembly & Opt-In Workflow
- Accepted teams contain 1–3 students from the same confirmed educational program. A solo student is a valid team. Pending invitations do not count toward this size.
- Students shall be able to initiate teams, send direct invitations to peers, and accept or decline invitations.
- Pending invitations shall not count as accepted team members or reserve a team position.
- **Acceptance:** Only the invited student can accept or decline an invitation. Acceptance cannot exceed team capacity or create membership in multiple teams, including when requests are processed concurrently.

### FR-07: Topic Application & Approval Pipeline
- Submission and approval revalidate that the accepted roster contains 1–3 students from the leader's confirmed program and fits the topic's current capacity.
- Assembled teams shall submit formal applications to an available topic along with project justification.
- The topic's supervisor shall approve or reject team applications, with rejections providing constructive textual feedback.
- Topics with approved applications shall transition to `ALLOCATED` status.
- **Acceptance:** Only the team leader can submit its application, and only the topic's supervisor can decide it. Approval validates team size, topic availability, and the quota defined in FR-08; failed approval leaves the application, topic, and allocation unchanged.

### FR-08: Department Oversight & Quota Enforcement
- Department administrators shall set supervisor team limits and monitor cohort allocation statistics, including unassigned students and remaining supervisor capacity.
- The API shall enforce supervisor quotas when approving applications. Pending applications shall not consume approved-team capacity.
- **Acceptance:** Only administrators can change supervisor limits. Concurrent approvals cannot exceed a supervisor's limit; an approval exceeding capacity returns HTTP 409 without a partial allocation. A limit cannot be reduced below the current number of approved teams.

---

## 4. Non-Functional Requirements (NFR)

- **NFR-01 (Security & Authorization):** All passwords shall be stored with salt and bcrypt. Deployed environments shall use TLS/HTTPS; local development may use HTTP. All protected endpoints shall enforce JWT Bearer validation and RBAC, returning HTTP 401 for missing or invalid credentials and HTTP 403 for insufficient permissions.
- **NFR-02 (Performance & Latency):** Algorithmic matching for a cohort of up to 500 candidate profiles shall complete in $\le 3.0$ seconds. Typical CRUD queries shall target API response times under $150$ ms. Verification shall record the dataset, hardware, software versions, timing boundaries, and repeated-run results.
- **NFR-03 (Usability & Responsiveness):** User interfaces shall adapt to viewport widths from 375px to 1440px, including tablet 768px and desktop 1280px, without horizontal scrolling or layout breakage.
- **NFR-04 (Algorithmic Explainability):** Every topic and teammate recommendation shall return a score and an `explainability` object in JSON with human-readable reasons and a breakdown of scoring criteria, weights, contributions, matched skills, and relevant role coverage. The reported contributions shall reproduce the final score within the documented rounding tolerance.

### Supporting Reliability & Observability Constraints
- Database operations affecting memberships, application decisions, topic allocation, and supervisor quotas shall use ACID transactions with concurrency controls that preserve the limits in FR-06 to FR-08.
- Structured logging shall cover API requests without recording passwords or tokens; a health check shall be available at `/health`.
