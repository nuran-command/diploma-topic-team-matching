# Backend delivery roadmap

Work remains incremental: audit existing implementations, implement one scope, verify it, and commit it separately. Frontend implementation belongs to Yerasyl; its APIs and integration requirements are coordinated with Nurdan.

| Step | Scope | Status / acceptance |
|---|---|---|
| 1 | Confirmed study programs and teams of 1–3 | Implemented: admin-managed programs, read-only profile program, same-program invitations/membership/recommendations, revalidation at application submission/approval, safe legacy migration and concurrency checks. |
| 2 | Public supervisor profiles | Implemented: authenticated directory/cards, biography, department, shared research-interest tags, available-topic counts and remaining quota. Supervisors edit `/supervisors/me`; administrators retain quota control. Students use existing `GET /topics?supervisor_id=...` and application decisions. |
| 3 | Administrator CSV import | Preview implemented: admin-only raw CSV validation for students/supervisors, existing and in-file email/student-number conflicts, existing program checks, bounded input and batched read-only queries. Confirmation/persistence implemented: same-file/admin/role token, current-data revalidation, atomic account/profile creation and rollback/concurrency tests. Activation implemented: admin-attested identity check, private delivery of 30-minute single-use tokens, digest-only storage and owner password setup. Automated mail/SSO delivery remains outside the local pilot; CSV accepts no passwords and university integration is not assumed. |
| 4 | Team-to-topic recommendations | Implemented: accepted-member-only FORMING team topic ranking, maximum skill levels, interest/assigned-role unions, roster capacity and quota filters, member skill sources, covered/missing roles and weighted explanations. Individual topic ranking remains unchanged; unit/API/500-topic checks verify behavior. |
| 5 | Pilot evaluation | Compare multi-criteria ranking against skill-only and random baselines; collect relevance/explanation feedback from volunteer students and supervisors, report actual results and limitations. |
| Supporting delivery | CI and frontend integration | PostgreSQL migration/tests in GitHub Actions; agree API scenarios with the frontend developer and verify the complete browser workflow. |

Supervisor-owned topic creation/editing/archiving, topic browsing/filtering, public supervisor biographies, student applications and supervisor approval/rejection exist. A student selects an available supervisor's topic by submitting an application; allocation becomes final only after that supervisor approves within quota. Public cards reuse those endpoints rather than providing a second allocation flow.

A conversational assistant is optional after the MVP. Its useful role would be clarifying interests and explaining actual API recommendations; it must not invent topics, remaining quotas or acceptance decisions. Production access, verified university identity, backups and deployment security are addressed before a real AITU pilot rather than assumed from the demo.

The [predefence readiness review](predefence_readiness.md) maps the supplied November 2026 methodology to the current code and available proposal. Supervisor review of accepted applicant members and public profiles is implemented through `GET /applications/{id}/team`, restricted to the application's topic owner. The frontend still needs to connect that view to its application card. Final report, literature and evaluation work should proceed alongside the remaining backend features.
