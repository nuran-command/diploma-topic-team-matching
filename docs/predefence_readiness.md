# Predefence readiness review

The original review is dated 2026-12-11. The Entra and browser verification evidence below reflects the repository at commit `9ed65eb`.

This review uses the supplied Software Engineering methodology labelled approved by AITU School of Software Engineering, Protocol 5, 10 November 2026, especially sections 2.2–2.5, 3.1–3.2 and chapter 4. It compares repository evidence, the two tracked Word reports and the available `diploma-report-in.docx` proposal dated 1 December. The tracked DOCX files have identical extracted body text and are both Project Proposal & Technical Report snapshots, with substantially the same content as the supplied proposal. This is a content/readiness review, not a pagination or final-format certification of those files. Materials held outside this repository may change the open-item status below.

The work is assessed here as the declared applied diploma project: a working software system with demonstrable engineering contribution by two students. Its folder layout is appropriate; the methodology specifies evidence and deliverables rather than mandatory directory names. Final dates, presentation duration, grading rules and submission forms must be confirmed against the academic calendar and the separate assessment instruction referenced in section 4.3.

## What each checkpoint needs

| Checkpoint | Evidence required by the supplied text | Current project position |
|---|---|---|
| Approbation, September–October | README, team responsibilities, proposal/scope, literature and analog comparisons, initial requirements/acceptance criteria, editable architectural diagrams, prototype materials, evaluation plan, tracker and incremental individual contribution history. | These document categories, a proposal, design material and Git history exist. The actual YouTrack task contents/access and full literature accuracy were not verified in this review. |
| Readiness assessment, December–January | System structure following architecture; documented FR/NFR; design schemas; core functionality and user scenarios/interfaces, or APIs for projects without GUI; intermediate working product and technology justification. | The React application and seeded FastAPI/PostgreSQL stack support an intermediate demonstration across all three roles. A real browser-to-database test covers department provisioning, student team formation and application, supervisor review, and approval within quota. See the verification evidence below. |
| Final predefence and admission | Finished engineering result, achieved objectives, results/analysis, working product, tests and requirement evidence, complete explanatory text, references/appendices/figures/tables, presentation, transparent development history and reproducibility. | Matching, transaction and browser tests provide implementation evidence. Final acceptance still needs product evaluation with users, the final thesis text and presentation, and the agreed deployment checks. |

The methodology does not give a universal code-completion percentage or say that papers alone replace the December working-product demonstration. A full final text and presentation are listed for the final checkpoint, not as the only deliverables for December–January.

## Repository and report alignment

| Area | Evidence already present | Remaining action |
|---|---|---|
| Scope and implementation | FastAPI/PostgreSQL/React architecture, FR-01–FR-08, weighted matching, opt-in teams, approvals, quotas, study programs and supervisor cards follow the proposal's overall product direction. | Keep implemented versus planned behavior explicit in the report. Current matching is deterministic ranking, not a trained model, clustering or global allocation optimizer. |
| Design | Editable System Context, Use Case, Component/Container, Deployment, ER, Sequence and State diagrams; the ER shows the optional unique Entra identity added by migration `0010`. | Incorporate numbered, legible figures and explanations into the thesis, with alternatives, limitations and links to implementation. A diagram export alone does not explain the design decision. |
| Code and tests | Backend CI recorded 701 pytest passes and a successful Alembic check. Browser CI recorded 17 Playwright passes, including three scenarios using the real API and database. See the recorded runs below. | Rehearse the tested role journeys on the stand planned for the predefence and track any additional acceptance scenarios separately. |
| Applicant review | `GET /applications/{id}/team` gives only the topic supervisor the accepted roster, leader/team roles and public profiles; private student fields and outstanding/declined invitations are excluded. | The supervisor application card shows the current roster through this endpoint, as verified by the allocation E2E test. Use the separate `/applications/{id}/snapshot` endpoint when demonstrating the preserved roster and topic requirements at submission. |
| Performance and usefulness | Repeated synthetic 500-profile benchmarks, a 501-topic team benchmark and the 90-row multi-criteria/skills-only/random comparison with CSV and methodology are recorded. | Move the completed synthetic baseline results into chapter 4 and collect independent relevance judgments and real user feedback. The available report plans survey/SUS analysis but contains no resulting dataset or measured user findings. Do not report planned findings as completed. |
| Skills and identity | Students declare their skill levels and administrators confirm their programs. Configured Microsoft Entra sign-in links a tenant/object ID pair to an activated local account. PostgreSQL remains the source of application roles. | Describe skills as self-reported. Confirm first-time linking and repeat sign-in with an authorized AITU test account before claiming university tenant acceptance. |
| Written report | The available DOCX is a proposal with ten numbered sections, a survey design and nine bibliography entries. | Develop the full four-chapter explanatory text. Update "Planned" cells for implemented backend features, current schema/requirements, academic year and official names with the supervisor. Preserve the proposal as an early artifact rather than presenting it as a final thesis. |
| Literature | A draft literature matrix and bibliography exist; spot checks located some cited publications. | Verify every DOI, author/year and claimed method/sample/result against the primary source. Move APA draft references/citations to IEEE, expand to at least 20 actually used sources, respect the 30% internet-source limit, and record the search protocol required by section 2.4. Existence of a DOI does not validate the summary written about it. |
| Tracking and releases | README links to YouTrack; incremental commits and the `prob-period-1` tag exist. | Verify tasks have owner, priority, due date, completion criteria, evidence and status; give the supervisor access. Publish an appropriate later release snapshot when its demonstrated scope is agreed. Significant future changes can use task-linked branches/PRs, as recommended by the methodology. |
| Product documentation | README, Docker startup, API/OpenAPI, demo credentials, dependency constraints, matching specification and verification matrix exist. | Finish user/admin operating instructions, known-limitations summary and third-party dependency/license information. Record who can access the demo and how its scenarios are reproduced. |
| Individual contribution and AI | Backend responsibilities and Git authorship are explicit; frontend responsibilities are assigned separately. | Keep genuine evidence for each student's implementation, testing and decisions. Section 3.2 requires transparent AI-tool use: tool, purpose/stage, dates/version where relevant, verification and the student's own contribution. Each author must explain the included code, formulas and diagrams. |

## Recorded verification

- Backend CI on `27d21b4` recorded **701 passed** with one warning after applying migrations and running Alembic's model consistency check. [Backend CI run](https://github.com/nuran-command/diploma-topic-team-matching/actions/runs/50274375680).
- Browser CI on `9ed65eb` recorded **17 passed**. Three tests used a disposable seeded FastAPI/PostgreSQL stack, covering two activation scenarios and the allocation journey. The allocation test checks topic discovery, team recommendations, invitation acceptance, supervisor roster review, a blocked approval at zero quota and a successful approval after the quota is restored. [Browser CI run](https://github.com/nuran-command/diploma-topic-team-matching/actions/runs/50390456021).
- The Entra backend tests simulate Microsoft token and key responses. Browser tests simulate the Entra endpoints for account linking and password fallback. Acceptance with the AITU tenant still requires a configured app registration and an authorized test account. [Setup and acceptance steps](../README.md#university-sign-in-with-microsoft-entra-id).

## Final explanatory text

Section 2.2 lists three-language annotations (Kazakh, Russian, English), introduction, chapter 1 analytical review, chapter 2 methodology/SRS/design/test plan, chapter 3 product implementation/infrastructure, chapter 4 testing/quality evaluation/discussion, conclusion, references and appendices. Results must support the stated objectives and acknowledge limitations.

Section 3.1 specifies the approved university LaTeX/TeX template. For a diploma project it recommends 40–50 pages excluding appendices; it lists A4, Times New Roman 14 pt, single spacing and the university margins. Apply the approved template rather than treating the existing Word proposal as the final-format source. Figures/tables/formulas need numbers, meaningful captions and discussion in the text. Long listings and extended experiment materials belong in appendices.

The current nine APA entries are not yet a final compliant bibliography. The minimum 20 sources, IEEE style and limit of 30% internet sources come from section 2.2; the literature-search protocol comes from section 2.4. Full bibliographic and substantive verification remains work, even for publications found in a metadata lookup.

Existence spot checks included the publisher's [ResearchConnect paper](https://advanced.onlinelibrary.wiley.com/doi/full/10.1002/aisy.202501399) and the author's [Composing Team Compositions paper](https://emhastings.github.io/files/composing.pdf). These checks do not certify the full bibliography or the proposal's descriptions of those studies.

## Next actions

1. Rehearse the verified student, supervisor and department journeys on the predefence stand. Once the tenant configuration is available, verify first-time Entra linking and repeat sign-in using an authorized test account.
2. Update the progress report to reflect implemented backend features and new program/team rules; include current diagrams and actual test/benchmark evidence.
3. Verify and extend literature, prepare an IEEE bibliography and obtain the approved LaTeX template.
4. Run the evaluation promised by the proposal: define baselines, data/selection procedure, metrics, repetitions, user-feedback procedure and limitations; publish only collected results.
5. Review tracker, individual contributions, AI-use disclosure and final submission/calendar details with the supervisor.

The 1–3-person and same-program constraints were supplied as project-specific rules by the team. The supplied methodology permits individual/team diploma projects but does not itself establish those numerical/program restrictions. A real AITU integration or deployment is not claimed by the standalone demo.
