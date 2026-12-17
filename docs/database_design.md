# Database Design

This document specifies the PostgreSQL model for FR-01 through FR-08. The [editable ER diagram](diagrams/database_er_diagram.mmd) and its [SVG export](diagrams/database_er_diagram.svg) describe the same schema. SQLAlchemy models and migrations implement the 16 tables and database constraints below. Authentication/RBAC, student and supervisor profiles, catalogs, supervisor-owned topics, quota updates, allocation statistics, matching, and team/application workflows are implemented.

## Entities and Relationships

| Entity | Responsibility and keys |
|---|---|
| `USER` | Account, email, password hash, access role, and nullable activation digest/expiry. `id` is the primary key; email is unique ignoring case. |
| `STUDY_PROGRAM` | Administrator-managed educational program with a unique uppercase code and name. |
| `STUDENT_PROFILE` | Confirmed program (`program_id`, nullable for legacy/unconfirmed records), student identity, development role, optional GPA/bio/methodology preferences. `user_id` and `student_id` are each unique; `user_id` references `USER.id`. A user has zero or one student profile. |
| `SUPERVISOR_PROFILE` | Supervisor quota, optional public department and biography. `user_id` is both the primary key and a foreign key to `USER.id`; `max_teams` limits approved teams, not topics or pending applications. A user has zero or one supervisor profile. |
| `SUPERVISOR_INTEREST` | Research interests using the shared catalog. `(supervisor_id, interest_id)` is the composite primary key; both references use restrictive deletion. |
| `SKILL` | Shared technical-skill taxonomy with a unique name and a category. |
| `STUDENT_SKILL` | Self-declared proficiency in a skill. `profile_id` references `STUDENT_PROFILE.id`; `skill_id` references `SKILL.id`. Each profile/skill pair is unique. |
| `INTEREST` | Shared research-domain and interest taxonomy with a unique name. |
| `STUDENT_INTEREST` | Many-to-many profile/interest relation. Both foreign keys form the composite primary key. |
| `TOPIC` | Supervisor-owned topic, description, expected deliverables, maximum team size, and availability. `supervisor_id` references `SUPERVISOR_PROFILE.user_id`. |
| `TOPIC_PREREQUISITE` | Required skill and minimum proficiency. Each topic/skill pair is unique. |
| `TOPIC_INTEREST` | Many-to-many topic/interest relation. Both foreign keys form the composite primary key. |
| `TOPIC_ROLE` | Desired development-role coverage for a topic. `(topic_id, role)` is the composite primary key; `topic_id` references `TOPIC.id`. |
| `TEAM` | Team name, leader, maximum team size, status, and creation time. `leader_id` references `STUDENT_PROFILE.id`. |
| `TEAM_MEMBER` | Team invitation and membership record. Each team/profile pair is unique. Only `ACCEPTED` records count as membership; pending invitations do not reserve a place. |
| `APPLICATION` | Team application for a topic, justification, decision feedback, and submission/decision times. `team_id` and `topic_id` reference their respective entities. Rejected submissions remain as history. |

The original core entities and integer primary keys are retained. Supervisor quotas, shared interests, topic roles, and missing workflow fields extend that model. There is one role per account: `STUDENT`, `SUPERVISOR`, or `DEPARTMENT_ADMIN`. Profile creation and topic management must verify the account role; foreign keys alone cannot enforce that a referenced account has the right role. Department administrators use `USER` without a separate profile table. Migration `0002` renames the legacy `ADMIN` value while preserving account identifiers and password hashes.

Development roles use the existing labels `FRONTEND`, `BACKEND`, `FULLSTACK`, `ML`, and `MOBILE`. `ML` represents the ML/Data role named in the requirements. `STUDENT_PROFILE.primary_role`, `TEAM_MEMBER.role_in_team`, and `TOPIC_ROLE.role` use the same role vocabulary. The team role is selected when membership is created and is not silently changed when a student edits their profile.

Skill proficiency and research interests use shared catalogs so matching compares the same dimensions across profiles and topics. Preferences about development methodologies remain optional descriptive text; they are not a numeric matching criterion. GPA and biography are optional and are not assumed to influence recommendation scores. The older SVG-only fields `verified` and `years_exp` are excluded because no competency-verification workflow is specified.

## Database Constraints

Diagram fields are required unless stated otherwise. GPA, biography, and methodology preferences are optional. Application feedback is optional except for a rejection; `decided_at` is null while an application is pending and required after a decision or withdrawal. PostgreSQL timestamps use time zone information; the API serializes them in UTC.

| Entity | Planned database enforcement |
|---|---|
| `USER` | Case-insensitive unique index on email; check that email is trimmed and nonempty; allowed account-role values. The API normalizes email before storage and login. |
| `STUDENT_PROFILE` | Unique `user_id`; unique, nonempty `student_id`; allowed development-role values. |
| `SUPERVISOR_PROFILE` | Primary/foreign key `user_id`; `CHECK (max_teams >= 0)`. New supervisors start with zero capacity until an administrator sets their quota. |
| `SKILL`, `INTEREST` | Case-insensitive unique names; names are trimmed and nonempty. Catalog identifiers remain stable when labels change. |
| `STUDENT_SKILL` | Unique `(profile_id, skill_id)`; `CHECK (proficiency_level BETWEEN 1 AND 5)`. A missing skill row represents no declared proficiency. |
| `TOPIC_PREREQUISITE` | Unique `(topic_id, skill_id)`; `CHECK (min_proficiency BETWEEN 1 AND 5)`. |
| `STUDENT_INTEREST`, `TOPIC_INTEREST` | Composite primary keys reject duplicate selections; foreign keys reject unknown catalogs or owners. |
| `TOPIC_ROLE` | Composite primary key rejects duplicate desired roles; values come from the development-role vocabulary. |
| `TOPIC`, `TEAM` | `CHECK (max_team_size BETWEEN 1 AND 3)` and nonempty title/name; allowed status values. Default capacity is 3; a solo student is a valid team. |
| `TEAM_MEMBER` | Unique `(team_id, profile_id)`; partial unique index on `profile_id` where `invitation_status = 'ACCEPTED'`; allowed invitation and development-role values. |
| `APPLICATION` | Partial unique index on `(team_id, topic_id)` where status is `PENDING` or `APPROVED`; a partial unique index on `team_id` where status is `PENDING`; separate partial unique indexes on `team_id` and `topic_id` where status is `APPROVED`. Justification is nonempty. A rejection requires nonempty feedback. |
| `APPLICATION` timestamps | `PENDING` requires no decision time; `APPROVED`, `REJECTED` and `WITHDRAWN` require `decided_at >= submitted_at`. |

The ER `UK` markers identify individually unique columns; composite and partial uniqueness is defined in this table, not by marking every participating column as individually unique. For email and catalog names, the marker represents case-insensitive uniqueness implemented by a functional index.

Accepted-membership uniqueness prevents a student from belonging to two teams while allowing pending invitations from different teams. Application indexes ensure one approved topic per team and one approved team per topic. A rejected or withdrawn team/topic pair may be submitted again as a new application; an existing pending or approved pair cannot be duplicated.

## Transactional Invariants

Foreign keys and row-level checks cannot count accepted team members or compare a supervisor's approved-team count with a quota stored in another row. These rules require an API transaction with a shared locking protocol, plus the database uniqueness constraints above. The target isolation level is PostgreSQL `READ COMMITTED`; dependent reads occur after obtaining the coordinating lock so a waiting transaction sees the preceding commit.

| Operation | Lock order and required checks |
|---|---|
| Create team | Lock the leader's `STUDENT_PROFILE` row; verify a confirmed program and no accepted membership. Insert the team and its leader's `ACCEPTED` membership in one transaction. |
| Send or accept invitation | Lock the invited student's profile, then `TEAM`, then the existing `TEAM_MEMBER` invitation if present. Sending verifies that the sender is the team leader and the team is `FORMING`. Acceptance verifies the recipient, `INVITED` status, a `FORMING` team, no existing membership, and available team capacity. |
| Decline invitation | Lock the recipient's profile, then team, then invitation. Verify the recipient and `INVITED` status before setting `DECLINED`. |
| Leave team | Lock the student's profile, then team, then membership. Verify an accepted nonleader, `FORMING` team and no `PENDING`/`APPROVED` application; set membership to `LEFT` without deleting it. |
| Submit application | Lock `TEAM`, then `TOPIC`. Verify the caller is the accepted leader, the team is `FORMING`, the topic is `AVAILABLE`, and the accepted roster is nonempty and within both maximum sizes. Insert a `PENDING` application and set the team to `LOCKED` atomically. |
| Approve application | Lock `SUPERVISOR_PROFILE`, then `TEAM`, then `TOPIC`, then `APPLICATION`. Verify topic ownership, pending application, `LOCKED` team, valid accepted roster, available topic, and approved-team count below quota. Set application to `APPROVED`, topic to `ALLOCATED`, and team to `APPROVED` atomically. |
| Reject application | Lock `SUPERVISOR_PROFILE`, then `TEAM`, then `TOPIC`, then `APPLICATION`. Verify ownership, pending status, and `LOCKED` team; save `REJECTED`, nonempty feedback, and decision time, and return the team to `FORMING` atomically. |
| Withdraw application | Lock `TEAM`, then `APPLICATION`. Verify the accepted leader, `PENDING` application and `LOCKED` team. Set `WITHDRAWN` with completion time and return the team to `FORMING` atomically; preserve snapshot and topic/quota state. |
| Change quota | Lock `SUPERVISOR_PROFILE`; count its approved teams after obtaining the lock. Reject a negative quota or one below the current approved-team count. |

All membership changes take the student profile lock before the team lock. Approval and quota updates use the same supervisor profile row as their coordination point. Team capacity edits take the team lock, require `FORMING` status, and cannot reduce the maximum below its accepted-member count. Changes to an available topic's capacity take its topic lock; approval checks the current value. Code must not acquire these locks in the reverse order. When an operation needs multiple rows of the same kind, lock them in ascending primary-key order.

A team leader must have an `ACCEPTED` membership in that team. Every team has one leader; pending, declined or departed membership records do not satisfy this rule. Team creation ensures the leader and membership exist together. Only ordinary members may leave. Leadership transfer and leader-initiated member removal remain outside this workflow; future implementations must preserve leader membership and use the same locking protocol.

`FORMING` teams can receive accepted members and allow ordinary members to leave. Submitting an application freezes the roster as `LOCKED`; no membership can be accepted or left in a locked or approved team. A team submits one pending application at a time, enforced by both the team transaction and a partial unique index. After rejection or leader withdrawal it returns to `FORMING`, can change its roster within capacity, and can apply again. Successful approval makes both the roster and allocation final for that workflow.

Quota counts are derived from `APPROVED` applications joined to topics through `supervisor_id`; no separate mutable allocation counter is stored. Supervisor ownership cannot be reassigned during the initial workflow. Pending applications consume no quota. A rejected decision consumes no quota. A topic or team already allocated to another approved application returns a conflict.

Archived topics reject new applications and approval; existing pending applications remain available to their supervisor for rejection with feedback or their accepted team leader for withdrawal. An allocated topic cannot be archived or reopened in the initial workflow. Changing an approved allocation later requires an explicit administrative workflow that takes the supervisor lock and updates all affected records atomically.

No state change is committed after a failed capacity, quota, ownership, or status check. A repeated acceptance or approval cannot create another membership or allocation. API conflict and retry behavior follows the [sequence design notes](diagrams/README.md#failures-and-retries).

## Confirmed Study Programs

Migration 0003 adds `STUDY_PROGRAM(id, code, name)` and nullable `STUDENT_PROFILE.program_id` with a restrictive foreign key and lookup index. Codes are trimmed uppercase strings and unique; names are nonempty. Only department administrators assign programs. Student profile writes cannot modify the field. A team's program is derived from its leader instead of duplicating it in another database column.

Creation requires the leader's confirmed program. Sending/accepting invitations checks the recipient against that program and verifies that the existing accepted roster is consistent. Submission and approval revalidate all accepted profiles, including the leader, and the 1–3 size bound. Recommendation queries filter out other and unconfirmed programs before scoring. Pending invitations neither confirm a program nor reserve membership.

Program assignment locks the administrator account for a current-role check, then the target profile, then affected teams in ascending ID order. This shares the profile → team order with acceptance. Changing a confirmed accepted member's program returns 409; first-time confirmation of legacy null values is allowed only if it agrees with every known member/leader program. Remaining null values block further membership/allocation until confirmed. Program identifiers remain stable when administrators rename catalog labels.

The migration preserves existing profiles with null programs; it does not infer educational affiliation. Existing limits or accepted rosters above three abort the migration before schema changes rather than silently shrinking teams. The demo seed assigns sample SE/CS/IT programs only when creating fresh fictional data. Existing demo profiles can be confirmed through the admin endpoint after migration.

## Public Supervisor Profiles

Migration 0004 adds nullable department/biography fields and the `SUPERVISOR_INTEREST` association with a reverse interest index. Existing quotas, topics and applications are preserved. Directory/card reads include only accounts currently having the SUPERVISOR role and expose no credentials or private pending-application statistics. Interests are loaded in one batch; public quota fields reuse the approved-application aggregation.

Only the owner edits public metadata. The service locks the current user account for a role check, then the supervisor row for update, validates interest IDs and atomically replaces associations. Quota/approval operations coordinate on the same supervisor row; biography writes never assign quota values. Removing an unused supervisor role explicitly deletes its interest associations before deleting the supervisor profile; shared catalog rows remain. Supervisors owning topics still cannot change role under the existing policy.

## Referential Integrity and Deletion

Deleting a profile's skill/interest selection or a topic's prerequisite/interest/role selection removes only that association row. Referenced catalog entries, users, profiles, teams, topics, and applications use restrictive foreign-key deletion in the initial model. Topics are archived instead of deleting allocation history. Account deactivation or erasure requires a separate policy; it is not inferred from an unrestricted cascade.

## Query Indexes

In addition to primary and unique indexes, plan indexes for `TOPIC(supervisor_id, status)`, `TEAM(leader_id)`, `TEAM_MEMBER(team_id, invitation_status)`, `APPLICATION(topic_id, status)`, and `APPLICATION(team_id, status)`. These support catalogs, accepted-roster checks, pending reviews, and quota aggregation. Index the reverse side of taxonomy associations (`skill_id` and `interest_id`) for candidate filtering; composite primary keys already cover owner-first interest lookups. Actual query plans and latency must be checked against the Stage 2 and matching datasets rather than assuming an index proves NFR-02.

## Verification Plan

Database constraint checks run against a migrated PostgreSQL test database. Backend tests cover authentication, RBAC, profiles, catalogs, topics, quota updates, allocation statistics, matching, and the team/invitation/application workflow. API concurrency tests use independent database connections in temporary schemas, hold coordinating rows, confirm requests are waiting on PostgreSQL locks, and then release them. They check student membership, final-slot capacity, submission/acceptance serialization, duplicate submission/approval, topic allocation, and approval racing with a quota reduction in either order. Simulated database failures verify rollback after partial team creation and after flushing all three allocation state changes.

| Requirement | Database and API scenarios |
|---|---|
| FR-01, FR-02 | Duplicate email with different casing is rejected; one profile per student; unknown skill IDs and proficiency outside 1–5 are rejected; profile ownership is enforced. |
| FR-03, FR-04, FR-05 | Interests, prerequisite skills, and desired roles round-trip through their shared catalogs without duplicate associations. |
| FR-06 | Leader membership is created atomically; concurrent invitations to two teams allow at most one acceptance; competing acceptances for the last place cannot overfill a team. |
| FR-07 | Duplicate active applications are rejected; only the owning supervisor approves/rejects; only the accepted leader withdraws pending applications; approved team/topic uniqueness holds; rejected/withdrawn applications remain in history and permit a later submission. |
| FR-08 | Two concurrent approvals for one remaining supervisor slot produce one approval and one conflict; simultaneous quota reduction cannot invalidate an approved allocation. |
| Supporting reliability constraints | A failure before commit leaves no partial membership or allocation; locked rosters cannot change; database errors roll back the entire operation. |

Concurrency checks must use independent database connections against PostgreSQL, including approvals, quota edits, and final-slot membership acceptance. SQLite or sequential request tests do not establish these locking guarantees.

## Imported account activation

Migration `0005` adds nullable `USER.activation_token_hash` (64-character SHA-256 hex digest, unique) and `activation_expires_at` (timezone-aware timestamp). The pair must be both null or both non-null. Existing users retain their identifiers, roles and password hashes; both new fields initialize null. There is no stored raw token or default imported password. Pending imported accounts retain the unusable password marker until the owner completes activation.

Only a current department administrator may issue a token after explicitly attesting the owner's identity check. Issuance reuses the role-management transaction lock, rechecks privileges, locks the target account and replaces the token digest/expiry. Only pending imported student/supervisor accounts qualify. Public activation finds the account by token digest and locks that row, validates expiry and pending state, then updates the salted bcrypt password and clears both token fields in one transaction. Replays, concurrent redemption and superseded tokens cannot overwrite the activated password. Account-role changes clear pending activation fields. Existing profiles, programs and quotas are untouched.

The raw 256-bit token is returned once per issuance for administrator-managed private delivery; it expires after 30 minutes. This manual identity/delivery procedure is not mailbox verification or AITU SSO. A rollback preserves the prior token/password state. Migration downgrade removes token fields and outstanding activations while preserving accounts and password hashes; unactivated imports need newly issued tokens after re-upgrade.

## Application submission snapshots

Migration `0006` adds nullable JSONB `APPLICATION.submission_snapshot`. Existing records retain null; no backfill reconstructs unknown historical state. The API and fresh demo seed capture version v1, database statement time, team name/capacity/leader, accepted members with public profiles (program, skills/levels, assigned/preferred roles and interests), and topic title/description/deliverables/capacity/prerequisites/roles/interests. Pending/declined invitations and private student fields are excluded. Dynamic quotas, scores and decisions are not part of the snapshot.

One SELECT builds the entire JSON under a PostgreSQL statement-level MVCC snapshot. The existing team/topic locks serialize application submission with membership and topic-workflow changes. Profile/catalog edits may continue concurrently, but the single capture statement sees one committed database view rather than mixing separate association queries. The validated JSON and application insert commit together; any capture/insert failure rolls back submission. Existing profile-write locking is preserved, without adding an inverted profile/team lock order.

The database trigger `application_snapshot_immutable` rejects changes to snapshot JSON (including null-to-value backfill) and team/topic reassignment of snapshotted applications. Decision/status/feedback updates remain permitted. The new read-only snapshot endpoint uses application ownership/membership authorization; no public directory or frontend access is broadened. Rejection followed by resubmission produces a separate application/snapshot. Current roster/profile endpoints remain current views. The snapshot is historical declared data, not verified competencies or an immutable log of all actions. Downgrade removes the trigger/function/JSON column and therefore discards stored snapshots while preserving applications.

## Ordinary member departure

Migration `0007` extends the `TEAM_MEMBER.invitation_status` check with `LEFT`. Existing values, row identifiers and the partial unique index for accepted membership are preserved. Only accepted members count toward capacity or current membership. A departed student can create or join another team, but the existing unique `(team_id, profile_id)` retains the original row and prevents re-invitation to the same team. `DECLINED` and `LEFT` are terminal in this workflow.

Departure requires an accepted nonleader, a `FORMING` team and no pending or approved application, checked after the team lock. Submission uses that same team lock; accepting another team's invitation uses the same student profile lock. Concurrent operations therefore observe one committed order. Rejection permits later departure; previous submission snapshots retain the former member, while current application/team access requires current accepted membership. Downgrade to `0006` refuses while any `LEFT` row exists, preserving history rather than silently rewriting or deleting departed memberships.

## Pending application withdrawal

Migration `0008` widens `APPLICATION.status` from VARCHAR(8) to VARCHAR(9) and updates its allowed-value and completion-time checks for `WITHDRAWN`. Existing applications and the active/approved partial indexes remain unchanged. `decided_at` records completion time for either a supervisor decision or leader withdrawal; status distinguishes the actor and outcome. Withdrawal does not fabricate supervisor feedback or alter the submission snapshot.

The transaction takes the team lock before the application lock, matching their relative order in supervisor decisions. It acquires no quota/topic lock because it neither allocates nor releases an approved place. After locking, both `PENDING` and `LOCKED` must still hold. A completed decision or repeated withdrawal returns 409; in particular a stale withdrawal cannot unlock a later application. Withdrawal remains possible with an archived topic or exhausted quota. A later submission creates a distinct snapshot. Downgrade to `0007` refuses while WITHDRAWN records exist rather than rewriting history; otherwise it restores the previous checks and column width.


## Active account password recovery

Migration `0009` adds unique nullable `USER.password_reset_token_hash` (SHA-256), nullable timezone-aware `password_reset_expires_at`/`password_reset_issued_at` and nonnegative integer `auth_version` defaulting to zero. Digest/expiry are paired; a stored digest requires an issuance time and later expiry. Existing accounts retain their passwords and roles. The last issuance time remains after consumption to enforce the 60-second cooldown. Full API/delivery/error notes are in [password recovery](password_recovery.md).

An administrator attests the owner's identity and privately delivers a 30-minute token. Issuance rechecks the administrator under the role-management lock before locking the target user. Completion locks that user, replaces the bcrypt password, consumes the token and increments the JWT version atomically. Actual role changes clear pending reset digest/expiry. Old JWTs are rejected after reset, including legacy JWTs without `ver` (treated as zero); unrelated accounts are unaffected. Existing profile, allocation and activation workflows retain their purpose. Downgrade refuses if any version is above zero so it cannot silently restore revoked sessions.
