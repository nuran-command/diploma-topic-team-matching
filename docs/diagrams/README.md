# Architecture Diagrams

The editable sources in this directory describe the target design. Their presence does not mean the corresponding API or database functionality is implemented. Requirement identifiers follow [the SRS](../requirements.md).

## Diagram Index

| View | Editable source | Readable export | Purpose and scope |
|---|---|---|---|
| System Context | [Mermaid](system_context.mmd) | [SVG](system_context.svg) | System boundary, three user roles, and exchanged data. |
| Use Case | [Mermaid](use_cases.mmd) | [SVG](use_cases.svg) | Role-specific actions for FR-01 through FR-08. Mermaid flowchart notation represents actors and use cases; this is not a native UML use-case model. |
| Component / Container | [Mermaid](system_architecture.mmd) | [SVG](system_architecture.svg) | Existing logical layers, backend services, interfaces, and data stores. |
| Deployment | [Mermaid](deployment.mmd) | [SVG](deployment.svg) | Local Docker Compose services, host ports, network, startup dependencies, and persistent storage. |
| ER | [Mermaid](database_er_diagram.mmd) | [SVG](database_er_diagram.svg) | Target relational model for profiles, quotas, skills, interests, topics, teams, and applications; constraints are specified in the [database design](../database_design.md). |
| Sequence: invitation acceptance | [Mermaid](invitation_sequence.mmd) | [SVG](invitation_sequence.svg) | Consent, ownership checks, concurrent membership changes, and team capacity. |
| Sequence: application approval | [Mermaid](approval_sequence.mmd) | [SVG](approval_sequence.svg) | Supervisor ownership, quota checks, atomic allocation, and failure responses. |
| State: invitations and applications | [Mermaid](workflow_states.mmd) | [SVG](workflow_states.svg) | Invitation and application states, successful transitions, and rejected attempts. |
| State: team roster | [Mermaid](team_states.mmd) | [SVG](team_states.svg) | Team formation, roster freezing while an application is pending, and final approval. |

## Design Decisions and Limitations

### Context and use cases

The system contains the React client, FastAPI application, matching engine, and PostgreSQL database. Students, supervisors, and department administrators are external actors. University email authentication does not assume an existing SSO provider or integration with an AITU information system; neither integration is implemented or required by these diagrams.

The use-case view separates student actions, supervisor decisions, and administrator quota management. Protected actions require JWT validation, RBAC, and resource ownership checks. A role check alone does not authorize access to another student's profile or another supervisor's applications. Exceptions include invalid credentials (401), insufficient permissions (403), missing resources (404), and workflow conflicts (409).

### Components and deployment

The existing component view represents logical modules inside one FastAPI application, not separate deployed microservices. Keeping matching and workflow logic in this application avoids additional service infrastructure for a two-person project. The limitation is that CPU-bound matching must be measured and must not block unrelated API requests.

The deployment view follows the current [Docker Compose file](../../docker-compose.yml). The browser downloads the React build from Nginx at `localhost:5173` and uses relative `/api/v1` requests; Nginx proxies `/api/` to `backend:8000`. Direct Swagger/API access remains available at `localhost:8000`. Local Vite development proxies `/api` to `127.0.0.1:8000`. PostgreSQL is available to containers as `db:5432`, with a development host mapping at `localhost:5432`. The `postgres_data` volume retains data across container restarts.

The backend waits for the database health check, applies Alembic migrations, optionally loads the demo dataset, and starts the API. The frontend waits for backend health. Async SQLAlchemy sessions are implemented. Compose publishes ports on localhost; the diagram describes local HTTP development. A production TLS endpoint requires a separate deployment configuration. The [verification matrix](../verification_matrix.md) records the tested scope.

### Invitation acceptance

The implemented transaction locks the invited student's profile row, then the team, then the invitation. Locking the student profile serializes attempts to join different teams; locking the team serializes attempts to fill its last position. All membership-changing operations must follow the same lock order and enforce database uniqueness for accepted membership. Pending invitations do not reserve capacity.

An invitation remains `INVITED` when acceptance fails. It becomes `ACCEPTED` only after membership is committed, or `DECLINED` when its recipient declines it. Missing resources return 404; attempts by another user return 403. A full or locked team, an already processed invitation, or existing membership returns 409 with no partial update. This uses the existing ER model's invitation status on `TEAM_MEMBER`; a separate invitation table is an alternative if invitation history is needed later.

An accepted nonleader may leave a `FORMING` team without an active application. `POST /teams/{id}/leave` locks profile, team and membership in that order and changes `ACCEPTED` to terminal `LEFT`, retaining the row. It frees a place and current access; snapshots retain their original roster. Leader departure is forbidden. Repeated exit or a frozen roster returns 409; rejoining the same team is outside this step.

### Application approval and quotas

The implemented transaction locks the supervisor quota row before the team, topic, and application. All approvals for that supervisor, quota edits, and future operations changing approved allocations must acquire the same supervisor lock. The approved-team count is read after obtaining that lock. Checking a cached or earlier count would allow concurrent approvals to exceed the limit.

Submitting an application sets the team to `LOCKED` and freezes its accepted roster. A team has at most one pending application. Approval revalidates topic ownership, pending application status, locked team status, roster size, topic availability, and remaining supervisor capacity. Application status, topic allocation, and team status change in one transaction. A quota or allocation conflict returns 409 and leaves the application pending. A different supervisor receives 403. Missing resources return 404. Rejection requires feedback, returns the team to `FORMING`, and does not consume quota.

Pending applications do not consume supervisor capacity. Reducing a quota below the number of already approved teams is rejected. Row locking is preferred over an unprotected read-then-write counter because it serializes decisions affecting the same supervisor while allowing other supervisors' decisions to proceed independently. Database constraints remain necessary as an additional integrity boundary.

The accepted team leader can withdraw a `PENDING` application while the team is `LOCKED`. Withdrawal locks team then application, sets `WITHDRAWN` with its completion time and returns the team to `FORMING`. It neither changes topic allocation nor takes the quota lock: no quota read/write is needed. A supervisor decision already takes the same team lock before the application lock, so either transition finishes first and the other receives 409. History and submission snapshots remain available under existing access rules. Resubmission creates a new application; repeating withdrawal of the old one cannot unlock the new roster.

### Failures and retries

The sequence diagrams show successful requests and significant authorization, capacity, and transaction failures. They assume that referenced resources exist; 404 handling is described above to keep the interaction diagrams readable. On a database timeout or transaction abort, the service rolls back and returns 503. Clients reload the current resource before deciding whether to retry. An interrupted response after commit is ambiguous to the client; a repeated operation must not create a second membership or allocation, and may return 409 for an already completed transition. No automatic retry loop is assumed.

## Requirement Traceability

Acceptance checks below define verification scenarios. Backend workflow and concurrency scenarios now have automated PostgreSQL coverage; the table alone is not evidence for production TLS, deployment security, or latency under load.

| Requirement | Design evidence | Planned acceptance check |
|---|---|---|
| FR-01 | Use Case; Component / Container; both Sequence views | Valid login issues JWT; missing/invalid JWT returns 401; a disallowed role returns 403. |
| FR-02 | Use Case; ER | Save and reload own profile; reject invalid proficiency and edits to another student's profile. |
| FR-03 | Use Case; ER | Supervisor manages own topics; catalog filters return matching topics; invalid capacity is rejected. |
| FR-04 | System Context; Use Case; Component / Container; ER | Topic scores are descending and deterministic; empty skill vectors cause no calculation error. |
| FR-05 | System Context; Use Case; Component / Container; ER | Exclude self and assigned students; prefer missing role coverage when other criteria are equal. |
| FR-06 | Invitation Sequence; State; ER | Only invitee can accept; concurrent acceptance cannot exceed capacity or join multiple teams. |
| FR-07 | Approval Sequence; State; ER | Only leader submits and topic owner decides; approval updates all allocation state atomically. |
| FR-08 | System Context; Use Case; Approval Sequence; ER | Last-slot concurrent approvals cannot exceed the quota; invalid quota reduction is rejected. |
| NFR-01 | Use Case; both Sequence views; deployment limitations | Verify 401/403, resource ownership, password hashing, and TLS in the deployed environment. |
| NFR-02 | Component / Container; deployment environment | Benchmark matching with up to 500 profiles; record timings, environment, and repeated runs against the SRS targets. |
| NFR-03 | [Existing design mockups](../../design/index.html) | Frontend owner checks widths from 375px to 1440px; desktop mockups alone do not verify responsiveness. |
| NFR-04 | Use Case; Component / Container | Every recommendation includes JSON `explainability`; weighted contributions reproduce its score within the documented tolerance. |

## Implementation Status and Remaining Design Work

Current backend code includes authentication/RBAC, administrator setup, student profiles, skill/interest catalogs, supervisor-owned topic APIs, quota management, allocation statistics, explainable topic/teammate recommendations, team invitations, and application submission/decisions. The [matching specification](../matching-spec.md) defines the implemented formulas and benchmarks. Workflow APIs follow the invitation, application, and team state diagrams above.

The ER diagram and its SVG export share one source model. The [database design](../database_design.md), entity models, and migration cover supervisor quotas, research interests, role coverage, accepted-membership uniqueness, and allocation constraints. API transactions now enforce aggregate capacity limits with row locks and database uniqueness constraints. Independent-connection tests exercise competing API requests and verify the resulting membership/allocation invariants.

## Editing and Exporting

Edit the `.mmd` source first and regenerate its same-name `.svg` export. Older diagrams use Mermaid 11.16.1; the current deployment, ER and state exports use Mermaid 12.4.1 (CLI 12.2.0). Open the source in a Mermaid-compatible editor, or use Mermaid CLI with `mmdc -i system_context.mmd -o system_context.svg`. Review rendered labels and arrows before committing both files. SVG edits alone are not the source of truth.
