# Matching specification v1

FR-04, FR-05, NFR-02 and NFR-04 use deterministic, transparent weighted ranking. These initial engineering weights are fixed policy parameters, not learned probabilities or a claim of experimentally optimal allocation. GPA, biography and methodology text do not affect scores. Recommendations never create teams, submit applications or reserve capacity.

## Topic ranking

Only AVAILABLE topics owned by a current SUPERVISOR with remaining quota greater than zero are candidates. Remaining quota is `max_teams - approved applications`, bounded below by zero; pending applications do not consume it. Capacity is a hard eligibility criterion, not a popularity bonus. It is a read-time snapshot; the application approval transaction rechecks it under a quota lock.

Let x contain student proficiency and y contain topic minimum proficiency on the union of skill IDs (missing values are zero). Dividing levels by five is optional because it cancels in cosine. Define:

- `cosine = dot(x,y) / (norm(x) * norm(y))`, or zero for either zero vector.
- `coverage = mean(min(x[k]/y[k], 1))` over prerequisites, or zero if none exist.
- `skill = cosine * coverage`. Coverage prevents a level-1 profile receiving full skill credit for a level-5 prerequisite on the same axis. Prerequisites remain recommendation criteria, not an application eligibility decision; gaps are explicitly returned.
- `interest = |student interests ∩ topic interests| / |student interests ∪ topic interests|`, or zero for an empty union.
- `role = |student capabilities ∩ required capabilities| / |required capabilities|`, or zero if no roles are declared.
- `score = 100 * (0.60 * skill + 0.25 * interest + 0.15 * role)`.

FULLSTACK expands to FRONTEND and BACKEND on both sides; ML denotes Data/ML. MOBILE and ML each cover their own capability. One student's role need not cover every project role. Common skills are listed separately from prerequisite gaps (including insufficient proficiency).

## Team topic ranking (`team-v1`)

`GET /api/v1/recommendations/teams/{team_id}/topics` ranks topics for the current accepted roster. The caller must be an accepted student member; pending/declined invitees and other students cannot read this context (403). A missing team returns 404. Only FORMING teams qualify (409 otherwise); solo and full teams of 1–3 members are supported. All accepted members must be current students from the same confirmed program, including an accepted leader. The team row is held with a shared lock while reading/ranking, preventing workflow membership/settings changes during that request. Profile data and quotas are current reads, not historical submission snapshots or reserved capacity.

For each skill ID, `x[k] = max(member proficiency[k])`; absent values are zero. Interests are the union of accepted members' interest IDs. Capabilities are the union of accepted `role_in_team` values, expanding FULLSTACK as above; profile preferred roles do not override assigned team roles. Duplicate skills/roles/interests are not summed. Apply the individual topic cosine/coverage, role-coverage and Jaccard formulas with the same 0.60/0.15/0.25 weights. Extra unrelated skills/interests can reduce cosine/Jaccard; a team score is not guaranteed to exceed every individual score. Missing prerequisite levels remain explained gaps rather than hard application restrictions.

Eligibility also requires `topic.max_team_size >= accepted roster size`, AVAILABLE status, a current supervisor and positive remaining quota. Filters run before ranking/pagination. The response adds `team_id` and sorted `member_user_ids`. Each item has explanation version `team-v1`, the existing criteria/weights/contributions/matched tags/gaps/reasons/warnings, `covered_roles` (required capabilities covered), `missing_roles` and `skill_sources`. Each source identifies a topic prerequisite's skill ID, the maximum declared proficiency and sorted user IDs achieving that maximum, including ties; insufficient levels are still sources and also appear in prerequisite gaps. Members with no skills produce an incomplete-data warning. Public profiles and private student data are not embedded.

Individual `/recommendations/topics` keeps its v1 contract and individual profile context. Both APIs share the scoring implementation. Team ranking is read-only and cannot submit applications, alter the roster or consume quota. Approval still rechecks capacity and availability transactionally. CPU ranking runs in the thread pool; association queries are batched.

## Team candidate preview

`GET /api/v1/recommendations/teams/{team_id}/topics/{topic_id}/candidate-preview` accepts a required `candidate_user_id` and an optional `role_in_team`. Accepted members of a FORMING team can compare its current roster with a projection that includes one candidate for the selected topic. Separate comparisons let the caller consider different candidates for the same topic.

`skill_requirements` lists the topic prerequisites with `min_proficiency`, `before_proficiency`, `after_proficiency`, `met_before` and `met_after`. Proficiency uses the highest declared level in each roster, with zero for a missing skill. `role_coverage_before` and `role_coverage_after` each contain covered and missing required capabilities, and `newly_covered_roles` shows which requirements the candidate adds. Accepted members use assigned roles. FULLSTACK expands to Frontend and Backend. The candidate uses the requested role or their primary role. When an invitation is pending for this team, its recorded role applies.

For eligibility the candidate must have an active student account, a profile in the same confirmed program and no accepted membership or team leadership. The projected roster must fit both size limits. The topic must be available with an active supervisor and positive remaining quota. The route returns 401 for missing credentials, 403 for users outside the accepted roster or another account role, 404 for a missing team/topic or a missing caller or eligible candidate profile, 409 for eligibility conflicts and 422 for malformed input. Eligibility conflicts include closed invitations and roles that disagree with an existing pending invitation.

The preview holds a shared lock on the team row while reading the accepted roster. It reads current profiles, topic requirements and quota. Invitations and applications follow the existing workflow and recheck eligibility when submitted.

## Teammate ranking

Without a team, context is the requesting student. If the student is an accepted member or leader of a team, use that team's accepted roster plus its leader, counting each profile once. Only FORMING teams with a free place receive recommendations (otherwise 409). Team roles use accepted `role_in_team`; a leader without an accepted roster entry uses their profile role. Invitations do not count as membership. Conflicting existing team contexts return 409.

Candidates must be current students with profiles and the same administrator-confirmed study program as the caller, excluding the caller, any accepted team member and any team leader. A missing confirmed program returns 409 before teammate ranking; individual topic discovery remains available. Pending invitations do not reserve students. Context skill levels are the maximum per skill; context interests and capabilities are unions.

- `skill = sum(max(candidate[k] - context[k], 0)) / sum(candidate[k])`, or zero for a candidate without skills. This rewards new skills and stronger levels while discounting redundancy.
- Let C be candidate capabilities, B context capabilities, `new = |C - B| / |C|`, `duplicate = |C ∩ B| / |C|`.
- `role = max(0, new - 0.25 * duplicate)`. A missing Frontend or ML role scores above a duplicate Backend role when other criteria are equal. A Fullstack candidate partly duplicating Backend receives 0.375, while a wholly new role receives 1.
- `interest` uses Jaccard similarity against the context interest union.
- `score = 100 * (0.40 * skill + 0.40 * role + 0.20 * interest)`.

This is local candidate ranking, not a global assignment optimizer. It does not prescribe an unrelated ML/Mobile role to every team or impose team formation decisions.

## API and explanation contract

Student-only `GET /api/v1/recommendations/topics` and `/teammates` accept `offset >= 0` and `limit` from 1 to 100 (default 20). A missing own profile returns 404; missing authentication returns 401 and other roles receive 403. No email, student number or GPA is exposed. Topic recommendations use the individual profile; teammate responses identify the automatically selected context team.

Each item contains `score` and `explainability` with version, criterion scores in percent, weights, weighted point contributions, matched skills/interests, newly covered roles, prerequisite gaps, reasons and warnings. Contributions are rounded to four decimals; total is their sum rounded to four decimals (tolerance 0.0001 points). Ranking uses this returned score descending, then topic ID or candidate user ID ascending, making ties reproducible. Empty criteria score zero without weight redistribution, and warnings explain incomplete data. An empty page returns a valid empty list and total zero.

Database reads are batched, without per-candidate queries. CPU ranking runs outside the ASGI event loop. Tests check hand-computed scores, level sensitivity, role balance, eligibility, privacy, stable ties, pagination, empty data, and repeated timings for 500 candidates. Benchmark boundaries and measured environment/results are recorded after verification; this is a local performance check, not a production SLA.

## Local verification, 2026-12-04

Environment: Apple M1, 8 GiB RAM, macOS 15.0.1 arm64, Python 3.11.5, FastAPI 0.165.0, SQLAlchemy 2.0.58, asyncpg 0.32.0, PostgreSQL 16.16 in a separate Docker container. Existing migrations were applied to an isolated `_test` database; `alembic check` reported no schema changes. Full backend suite: 311 passed.

| Check | Dataset and timed boundary | Three runs (seconds) |
|---|---|---|
| Pure engine | One context profile and 500 candidates, 22 skills and 8 interests each, varying proficiency; scoring, explanations and sorting all candidates | 0.0197, 0.0215, 0.0207 |
| Teammate API | One context and 500 candidates, 2 skills and 2 interests each; in-process ASGI request including authentication, 7 SQL reads, worker-thread ranking of all 500 and serialization of the top 100 | 0.0687, 0.0819, 0.1694 |

Fixture insertion, migration, startup and external network latency are outside the timers. Each check repeats three times and asserts the maximum is below 3.0 seconds. The small catalog API case tests query batching; the richer pure-engine case tests computation. These measurements do not establish latency under concurrent production load or the separate CRUD latency target. Reproduce from `backend/` with the documented test database using `pytest tests/test_matching.py tests/test_recommendations.py -q -s`.
