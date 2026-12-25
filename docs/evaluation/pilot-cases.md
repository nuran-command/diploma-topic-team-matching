# Pilot cases and session setup

The [pilot protocol](pilot-protocol.md) governs the study. [Case source](pilot-cases.json) contains six fictional contexts and a separate catalog of 15 fictional topics. The profiles and topic descriptions were written for this pilot.

| Context | Program | Size | What it presents |
| --- | --- | ---: | --- |
| Solo API developer | SE | 1 | Strong API skills, limited Docker proficiency and an interest in privacy |
| Solo accessibility developer | IT | 1 | Strong accessibility skills, with cross-role topics still available |
| Pair building student tools | SE | 2 | Complementary frontend/backend skills and overlapping research interests |
| Pair building forecasting tools | CS | 2 | Complementary data/backend skills with an assigned ML role |
| Trio building an accessible mobile service | IT | 3 | Mobile and backend skills plus Fullstack role coverage |
| Trio building explainable data tools | CS | 3 | ML, frontend and backend roles with explainability and privacy interests |

Each roster has one confirmed fictional program. Team size removes two solo-only and two options capped at two students from larger pools. One additional topic each represents an exhausted quota, an inactive supervisor and an archived topic. The resulting eligible pools have 12, 10 and 8 topics for sizes 1, 2 and 3. Deliberate soft differences in prerequisites, role coverage and interests give raters room to disagree about suitability. Volunteers supply the relevance labels.

## Freeze and hand out packets

Generate a study once from a clean checkout. Run this at the repository root with the backend's locked Python dependencies installed in your environment. Use a new output directory in a private location outside the repository.

```bash
PYTHONPATH=backend python -m app.prepare_pilot \
  --commit "$(git rev-parse HEAD)" \
  --output "$HOME/pilot-matching-session"
```

The standalone generator reads the fictional snapshot and calls the existing production and baseline rankers. It creates a restricted output directory containing a private manifest with the source checksum, engine commit, dependency versions, weights, seeds, eligible pools, rank lists, mappings and evaluator orders. Verify it from the output directory with `shasum -a 256 -c manifest.sha256`. Preserve a restricted copy of the freeze and keep using that copy for this study. A fresh run creates a new study ID and candidate codes.

1. Confirm the consent and withdrawal instructions and storage/retention plan with the diploma supervisor before inviting anyone. The [phase A guide](pilot-phase-a.md) contains a practice case. Replace missing volunteer assignments within the same evaluator role where feasible and record actual coverage and any deviations privately. A packet slot only reserves work for a volunteer.
2. Assign one folder under `phase-a/` per consenting volunteer, `S01`–`S09` to students and `V01`–`V03` to supervisors. Each case gets two student slots and one supervisor slot. Give each volunteer only their own `packet.md` and `ratings.csv`. Keep the manifest, other packets and frozen mappings out of participant materials.
3. Collect the phase A CSVs privately. The person checking files should see the issued blank phase A CSVs and returned CSVs. Check IDs, role, duplicates, scale and missingness against the issued rows and lock phase A before sending any phase B packet. Keep the lock date and corrections separately.
4. Give returning volunteers their matching folder under `phase-b/`. Validate phase B rows against their phase A rows, even when an A rating is blank. Check coverage and analyze results according to the protocol once collection is complete.

The Markdown handouts and CSVs are in English. Organizer-only files, personalized packets and completed ratings stay outside Git. The repository stores the fictional source and instructions. The pilot has yet to collect human ratings.

## Check CSVs and calculate paired results

Run the commands below from the repository root. Keep the original issued CSVs, returned CSVs and report in private storage. The validation command takes the original blank forms and the returned files. It can run before the evaluator codes are joined to any rankings.

```bash
PYTHONPATH=backend python -m app.analyze_pilot validate \
  --issued "$HOME/pilot-matching-session"/phase-a/*/ratings.csv \
  --ratings "$HOME/pilot-returns"/phase-a/*.csv
```

The check prints submission and missingness counts. A CSV error stops the check with its file and line where available. Resolve errors against the original files. For a subsequent check, pass both phases' issued forms and both phases' returned files to the same command. A phase B rating needs the corresponding recorded phase A row, even when its grade is blank. Keep grades and notes blank in the original forms. Use ordinary sentences for optional notes. The validator flags formula-like prefixes. Review notes for identifying information privately and keep correction and withdrawal records separately.

After locking phase A and collecting phase B, run the analysis with the original manifest and checksum in the same folder. Enter each reviewed return once. Use the retained dataset after any withdrawals.

```bash
PYTHONPATH=backend python -m app.analyze_pilot analyze \
  --manifest "$HOME/pilot-matching-session/manifest.json" \
  --ratings "$HOME/pilot-returns"/phase-a/*.csv "$HOME/pilot-returns"/phase-b/*.csv \
  --output "$HOME/pilot-returns/summary.json"
```

The command verifies the frozen manifest checksum and the issued assignments before writing a new JSON report outside Git. It includes case coverage, eligible and pooled topic counts, mean relevance@k for all three rankers, both paired differences, and explanation distributions and medians. `cases` stores per-case results by role. `by_role` stores equal-weight case averages overall and by team size. The report distinguishes absent rows from blank grades, and both reason counts can apply to one incomplete block. Cases with zero eligible topics appear separately from cases with missing ratings. Empty summaries have `null` metrics. Notes and evaluator IDs stay in the private input files.

Supply recruitment and withdrawal counts and summarize deidentified comments separately when reporting the pilot. The automated report uses descriptive metrics from the [protocol](pilot-protocol.md).

Use the [Chapter 4 report template](pilot-report-template.md) to transfer results from the JSON report and session log.
