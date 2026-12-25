# Chapter 4 · Pilot evaluation of topic matching

Use this section after the volunteer sessions. Replace each bracketed prompt with study evidence and keep the student and supervisor results separate. The unit of analysis for phase A is one evaluator assessing one case. Distinguish this pilot's human judgments from the [synthetic benchmark](methodology.md). Follow the [pilot protocol](pilot-protocol.md) and use the private `summary.json` produced by the [analysis command](pilot-cases.md#check-csvs-and-calculate-paired-results).

## Purpose and procedure

The pilot examined whether topics in the multi-criteria top-k received higher suitability ratings than topics from the skills-only ranking (primary comparison) and the seeded random ranking (secondary comparison). It also examined how clear and useful evaluators found the multi-criteria explanations.

The study used six fictional student and team cases, two for each roster size from one to three. The three methods ranked the same eligible topics for each case. The candidate pool comprised available topics whose capacity fit the roster and whose current supervisors had a remaining quota. The evaluation cards contained the union of the three top-k lists. A candidate shared by multiple lists appeared once per evaluator and case. The multi-criteria method used skills, role coverage and research interests. The skills-only method used cosine similarity multiplied by capped prerequisite coverage. The random baseline used the protocol's seeded shuffle.

In phase A, volunteers rated suitability independently on a scale from 0 (unsuitable) to 3 (strong fit). Method labels, ranking positions and computed scores were withheld. After phase A was locked, phase B showed explanations for up to three topics from the multi-criteria ranking. Volunteers rated clarity from 1 (unintelligible) to 5 (very clear) and usefulness from 1 (no help) to 5 (very helpful).

| Study record | Value |
| --- | --- |
| Study and protocol | [`study_id` and `protocol_version`] |
| Backend commit and freeze checksum | [`engine_commit` and `manifest_sha256`] |
| Freeze and phase A lock dates | [Frozen manifest and private session log] |
| Ranking settings | [Weights, top-k and random seed from the frozen manifest] |
| Procedure deviations | [None recorded, or date, affected scope and reason] |

Keep the topic snapshot, exact ranking definitions and pseudonymous assignments with the private freeze. Describe the consent and withdrawal procedure and any relevant familiarity with cases in aggregate.

## Participants and rating coverage

Report unique volunteer counts from the private session log. Define what counted as completion in each phase and record withdrawals according to the agreed procedure. Count evaluator–case blocks separately because some volunteers rated two cases.

| Evaluator role | Invited | Consented | Completed phase A | Completed phase B | Withdrawn |
| --- | ---: | ---: | ---: | ---: | ---: |
| Students | [ ] | [ ] | [ ] | [ ] | [ ] |
| Supervisors | [ ] | [ ] | [ ] | [ ] | [ ] |

| Evaluator role | Assigned blocks | Complete | Incomplete | Unassessable |
| --- | ---: | ---: | ---: | ---: |
| Students | [ ] | [ ] | [ ] | [ ] |
| Supervisors | [ ] | [ ] | [ ] | [ ] |

Use `by_role.<ROLE>.overall` for `assigned_blocks`, `complete_blocks`, `incomplete_blocks` and `unassessable_blocks`. Describe the reasons using `incomplete_reasons`. A block can have both missing rows and blank grades. Use `cases.<case_id>.by_role.<ROLE>` for per-case `missing_rows` and `blank_grades` where helpful. Report cases with zero eligible topics separately. A block contributes to phase A metrics only when all its pooled candidates have a grade.

## Phase A · Suitability of recommended topics

For each complete block, mean relevance@k is the mean of the suitability grades for a method's frozen top-k. Here k is the smaller of five and the number of eligible topics. Compute each difference within the same block, average differences within each case by evaluator role, then give each evaluated case equal weight in that role's overall result. Positive differences favor the multi-criteria ranking. All differences are in points on the 0–3 relevance scale.

| Evaluator role | Cases evaluated / eligible | Multi-criteria mean | Skills-only mean | Random mean | Primary Δ vs skills-only | Secondary Δ vs random |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Students | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |
| Supervisors | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |

Use `by_role.<ROLE>.overall.evaluated_cases` and `eligible_cases` for the denominator column. Read the five metrics from its `metrics` object in this order.

| Column | Metric key |
| --- | --- |
| Multi-criteria mean | `multi_criteria` |
| Skills-only mean | `skills_only` |
| Random mean | `random` |
| Primary Δ vs skills-only | `multi_criteria_minus_skills_only` |
| Secondary Δ vs random | `multi_criteria_minus_random` |

List missing cases from `missing_case_ids` and cases with no eligible topics from `unassessable_case_ids`. Use “unavailable” for a null metric and state the reason. Keep actual zero values as zero.

Repeat the following row for each case and each evaluator role. Read the counts and actual k from `cases.<case_id>` and the role-specific data from `cases.<case_id>.by_role.<ROLE>`. Use a neutral case label in the chapter.

| Case | Roster size | Eligible topics | k | Pooled / shared topics | Evaluator role | Complete / assigned blocks | Primary Δ | Secondary Δ |
| --- | ---: | ---: | ---: | --- | --- | --- | ---: | ---: |
| [ ] | [`member_count`] | [`eligible_count`] | [`k`] | [`pooled_candidate_count` / `shared_candidate_count`] | [ ] | [ ] | [ ] | [ ] |

Summarize results by roster size using `by_role.<ROLE>.by_roster_size` with JSON keys `1`, `2` and `3`.

| Evaluator role | Roster size | Cases evaluated / eligible | Primary Δ | Secondary Δ |
| --- | ---: | --- | ---: | ---: |
| [Repeat for each role and size] | [ ] | [ ] | [ ] | [ ] |

## Phase B · Explanation feedback

Use `by_role.<ROLE>.explanations.clarity` and `by_role.<ROLE>.explanations.usefulness`. The five distribution columns come from `counts`. Copy `rated`, `median` and `missing` for each criterion and role. Report the phase B row coverage from `expected_rows` and `submitted_rows` if relevant. If missingness matters to interpretation, distinguish `missing_rows` from `blank_grades`. Report the median as unavailable when nobody scored the criterion.

| Evaluator role | Criterion | Rated | Median | 1 | 2 | 3 | 4 | 5 | Missing |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Students | Clarity | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |
| Students | Usefulness | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |
| Supervisors | Clarity | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |
| Supervisors | Usefulness | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |

[Summarize favorable and critical themes from the deidentified notes. Identify the role if it can be disclosed safely. Follow the agreed consent procedure for any quotations.]

## Interpretation and limitations

- **Primary comparison.** [For each role, state the difference in scale points and how many cases contributed. Describe a positive, zero, negative or unavailable result as observed. Note any case or roster-size differences that matter.]
- **Secondary comparison.** [Summarize the random comparison with its denominator. Give the skills-only comparison priority when drawing the main conclusion.]
- **Explanations.** [Summarize clarity and usefulness separately. Relate any recurring feedback to a concrete issue in the explanation, such as a prerequisite gap that evaluators found hard to interpret.]
- **Limitations.** [Describe the convenience sample, six fictional cases, missingness, overlap between ranked lists, one random seed, ordinal scales and repeated evaluations by some volunteers. Explain who knew the rankings during preparation and processing. Restrict conclusions to this pilot's cases and participants.]
- **Conclusion.** [In two to four sentences, state what was observed, what remains uncertain and which product or research decision the evidence supports. Keep the deployed system and the synthetic comparison distinct from the human pilot. Keep consent records, raw ratings and identifying notes in private storage.]
