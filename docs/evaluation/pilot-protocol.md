# Pilot protocol: independent topic-matching judgments

Version: `pilot-v1`, prepared 2026-12-15. Status: protocol and empty collection template only; no participants have been recruited and no ratings or pilot findings are recorded here. This extends the [synthetic comparison](methodology.md), which measured policy-aligned proxies rather than human relevance. It does not change backend weights or require a frontend change.

## Scope and questions

Compare production multi-criteria topic ranking, skills-only ranking and a seeded random baseline for solo students and teams of two/three. Ask whether their first recommendations receive different independent suitability ratings for the same case. Separately ask whether production explanations are understandable and useful. This pilot does not evaluate teammate matching, allocation optimization, production latency, SUS or overall interface usability.

Use controlled, clearly labelled case vignettes with voluntary human judgments. Prefer fictional/composite student profiles and approved deidentified topic descriptions. These are judgments by real volunteers on controlled cases, not observed choices by actual teams. Do not claim that the pilot establishes deployment at AITU, verified competencies or satisfaction of the wider student population.

## Preparation before collecting ratings

1. Agree the procedure and permitted materials with the diploma supervisor. Invite volunteers who can decline or stop without affecting grades or topic allocation. Explain what is collected, how anonymous quotations may be used and how to request withdrawal before aggregation. Do not collect names, emails, student numbers, passwords or tokens in rating files. Keep any necessary consent/contact mapping separately with restricted access, outside Git; remove it after withdrawal handling under the agreed retention plan.
2. Aim for 8–12 student volunteers and 2–4 supervisors as a small convenience pilot, not a statistically powered representative sample. Log actual invited, consenting and completing counts separately. Prepare six fixed cases, two each for team sizes 1, 2 and 3. Each case should receive at least two independent student evaluations and one supervisor evaluation; assign one or two cases per volunteer to meet this coverage without exceeding the agreed workload. Record shortfalls rather than inventing participants or responses.
3. Freeze case profiles, assigned team roles, skills/proficiency and interests; the topic descriptions, prerequisites, roles and capacities; program assumptions; quota/status snapshots; backend commit; dependency versions; weights; top-k=5; and random-ranking seed 42. All profiles in a team must have the same confirmed program. Use different cases from any development/tuning examples, and do not tune weights after seeing these labels. Describe how cases/topics were chosen and record the date of the freeze. Later tuning requires a new held-out study/version.
4. For each case, generate all three rankings over the identical eligible candidate pool: AVAILABLE topics, current supervisor, positive quota snapshot, capacity sufficient for the accepted roster. Apply maximum proficiency and unions of interests/assigned roles as in the production specification. Skills-only uses cosine times capped prerequisite coverage; random uses one deterministic shuffle of topics sorted by ID, with RNG key `pilot-v1:42:{query_id}`. Keep these definitions fixed. Use existing production ranking/baseline functions; the current synthetic runner is not an automatic pilot-packet or survey generator.
5. Retain each algorithm's ordered top min(5, eligible count). Pool their union and deduplicate by topic ID, so a topic recommended by multiple algorithms is rated once per evaluator/case. Assign opaque case/candidate IDs, replacing actual database IDs and supervisor names. Include exactly the same neutral context and topic facts in every card; do not show scores, contributions, recommendation reasons, badges or original ranks in phase A. Each evaluator receives every pooled candidate for their assigned case, in a shuffled order seeded by `cards:pilot-v1:{evaluator_id}:{query_id}`.
6. Store the private frozen manifest outside participant packets: study/version, case and candidate mappings, all three ordered rankings, eligible counts, context sizes, seeds and packet orders. Retain a content hash for the frozen manifest and record the commit producing the rankings. Keep the algorithm mapping hidden from evaluators and from the person checking rating-file completeness until phase A is locked. If organizers are also developers, report that full analyst blinding was not achieved. Do not expose real identifiers in public artifacts.

Before recruitment, the organizers still need to create these case packets, consent instructions and the private manifest. This commit supplies their protocol and CSV schema, not those completed materials or an automated collection service.

## Collection phases and scales

Give everyone the same short instructions and a practice case excluded from analysis. Describe the target skills, learning expectations, roles and interests; ask for an independent judgment of whether the topic is suitable for this case, allowing reasonable skill development. Do not suggest which algorithm should win or supply the expected answer. Evaluators should not discuss ratings until submission. Avoid assigning a volunteer their own identifiable case; log relevant familiarity with a topic as a limitation without storing personal identifiers.

### A: relevance, before seeing explanations

For each pooled candidate, ask: **How suitable is this topic for the described student/team, considering the project goal, declared skills, team roles and research interests?** Record one integer:

| Value | Meaning |
|---|---|
| 0 | Unsuitable: major incompatibility with this case. |
| 1 | Weak fit: substantial gaps or little connection to its goals/interests. |
| 2 | Reasonable fit: feasible with some development or clarification. |
| 3 | Strong fit: well aligned and feasible for this case. |

Allow a blank rating when the evaluator cannot judge; optionally note what information is missing. A blank is missing data, never a zero. Collect and lock all phase A records before any phase B packet is shown. Do not revise suitability scores because an explanation was persuasive; log genuine corrections separately before unblinding.

### B: explanations, after phase A is locked

Show the production multi-criteria explanation for the same case on its top min(3, eligible count) candidates, in a separately shuffled order with key `explanations:pilot-v1:{evaluator_id}:{query_id}`. Preserve the actual explanation content (covered/missing roles, proficiency gaps, criterion contributions and warnings); replace identifiers consistently without altering its meaning. These candidates must already have been presented in phase A and have locked phase-A rows; a missing relevance grade remains missing even if the evaluator can assess the explanation. Do not show the other algorithm labels or their ranks. The explanation may reveal the method, so describe blinding as phase-A algorithm/rank blinding rather than complete double blinding.

Ask independently, each on an integer 1–5 scale:

- **Clarity:** Can you understand why this topic was recommended? 1 = not understandable; 2 = mostly unclear; 3 = partly understandable; 4 = mostly clear; 5 = very clear.
- **Usefulness:** Does the explanation help you decide whether the topic is suitable and what to clarify/develop? 1 = no help; 2 = little help; 3 = some help; 4 = helpful; 5 = very helpful.

An evaluator may leave either blank if unable to judge. Optional notes can identify confusing statements or missing information, without personal data. This phase evaluates only production explanations; it is not a comparison against nonexistent baseline explanations, a validated SUS score, or evidence that an explanation is objectively correct.

## CSV contract

Copy [pilot-ratings-template.csv](pilot-ratings-template.csv) to a private collection folder outside the repository. It contains exactly one header row and zero ratings. Use UTF-8, comma separation and standard CSV quoting for commas/newlines in notes. Use blank cells for missing values; do not enter `N/A`, zero for missing, spreadsheet formulas or identifiers copied from university records. Prefix choices for IDs are examples of format only; there are no example responses in the template.

| Column | Rule |
|---|---|
| `protocol_version` | Required, exactly `pilot-v1`. |
| `study_id` | Required opaque study code; the same frozen study for paired comparisons. |
| `evaluator_id` | Required pseudonymous code, stable across phases/cases; no name or email. |
| `evaluator_role` | Required `STUDENT` or `SUPERVISOR`, referring to evaluator background. |
| `query_id` | Required opaque frozen case code, mapped to roster size in the private manifest. |
| `candidate_id` | Required opaque topic code valid for that case; no algorithm membership encoded in the code. |
| `phase` | Required `relevance` or `explanation`. |
| `relevance` | Phase relevance: integer 0–3 or blank if missing. Phase explanation: blank. |
| `explanation_clarity` | Phase explanation: integer 1–5 or blank. Phase relevance: blank. |
| `explanation_usefulness` | Phase explanation: integer 1–5 or blank. Phase relevance: blank. |
| `notes` | Optional plain text without identifying information. |

The unique key is `(study_id, evaluator_id, query_id, candidate_id, phase)`. Resolve duplicates against the original submission; never silently average duplicates. Require one role per evaluator and manifest membership for every case/candidate. An explanation row must refer to that evaluator's already recorded relevance-phase candidate. Check integer scales, required IDs, phase-specific blank columns and frozen-manifest joins before analysis. A blank rating row may document an assigned but unanswered card; count it as missing. Retain corrections/withdrawals in a private audit record. There is no implemented CSV importer or analysis script in this step.

## Prespecified descriptive analysis

For an evaluator/case/algorithm, let m=min(5, eligible count) and compute mean relevance@k as the sum of the m phase-A grades on that algorithm's frozen ordered list divided by m. Its range is 0–3. A shared candidate contributes its same independent grade to each applicable ranking; do not duplicate collection rows for algorithm membership. Explanations cannot supply relevance labels.

Primary comparison: within the same evaluator and case, subtract skills-only mean relevance from multi-criteria mean relevance. Secondary comparison: multi-criteria minus random. Only use evaluator/case blocks with all pooled phase-A candidates graded so all three lists are complete; report the number and reasons for incomplete blocks. Cases with no eligible topics are not assessable, not zero-relevance cases. Report candidate counts and actual m when fewer than five topics qualify. Do not impute missing grades.

First average paired differences across evaluators within each case, separately for student and supervisor raters. Then macro-average across cases with complete paired data, separately by evaluator role; also show individual case differences, counts and results by roster size where available. Report missing cases and the evaluated denominator. Do not pool supervisor and student rows into a single unqualified average, or treat individual topic ratings as independent trials. The same evaluator may judge multiple cases, creating dependence.

For phase B, describe clarity/usefulness distributions and missing counts by evaluator role; report medians and counts for each scale value. Summarize deidentified comments with both favorable and critical themes. Report overlapping candidates, convenience recruitment, developer involvement, small sample, one random seed, ordinal ratings and dependence as limitations. With six cases, emphasize descriptive paired results; make no population significance, causal, optimal-weight or power claim. No pass/fail threshold is imposed after seeing results. A nonpositive difference is a valid finding.

## Reporting and completion

Record protocol version/freeze hash, backend commit, exact candidate snapshots/ranking definitions, recruitment and completion counts, assignments and missingness, rubric, actual paired results and explanation feedback. Keep the synthetic CSV results separate from human ratings. Do not publish raw consent/contact mappings or identifying notes; share deidentified aggregates only after the agreed participant/supervisor review.

Pilot execution remains open until packets are frozen, voluntary collection is completed and real ratings are checked/analyzed. No production deployment, frontend integration, automatic email distribution, statistical analysis implementation or new API is included here. Any deviation from this protocol must be dated, justified and disclosed before interpreting the affected results.
