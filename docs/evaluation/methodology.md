# Synthetic matching comparison v1

This offline experiment compares topic ranking for one-person and two/three-person accepted contexts. It does not evaluate teammate recommendations, database latency, global allocation, student satisfaction or the usefulness of actual university topics. No real personal data, database or university integration is used.

## Reproduce

From `backend/`, with the existing dependencies installed:

```bash
python -m app.evaluate_matching --seeds 13 42 2026 --queries 10 --topics 100 --top-k 5 --output-dir ../docs/evaluation
```

The output directory is created; `results.csv`, `summary.csv` and `metadata.json` are overwritten. Use another directory to preserve an earlier run. Ranking and metric results reproduce with the same parameters/code/Python environment; elapsed times depend on hardware/load and will differ. No global random state is modified. Parameters are bounded and duplicate seeds are rejected. Metadata records the runner version, environment, parameters and timing boundary.

## Data and protocol

There are three independent seeded datasets, ten queries per seed, 100 generated topics per query and top-k=5: 30 contexts, 90 query/algorithm rows. Context size cycles 1, 2, 3 (four solo and three each of two/three-person contexts per seed). Each context member independently receives a uniformly selected development role, 0–6 distinct skills from 12 with levels 1–5, and 0–3 interests from eight. Topics have 1–4 distinct prerequisites with minimum levels 1–5, 1–3 roles, 1–3 interests and capacity 1–3. AVAILABLE is sampled with probability 4/5, otherwise ARCHIVED; remaining supervisor capacity is 0–3. Supervisors are synthetic per-topic snapshots rather than a simulated shared allocation process.

For each query, all three algorithms receive exactly the same candidate list: AVAILABLE, positive supervisor quota and sufficient topic capacity. Skills are aggregated by maximum proficiency, roles and interests by union, with FULLSTACK expansion. Synthetic assigned team roles equal member preferred roles in this experiment. Dataset RNG uses `dataset:{seed}:{query_id}`; random-ranking RNG uses a separate `ranking:{seed}:{query_id}` stream. Topic IDs are unique and generated in ascending order. No algorithm receives privileged ground truth.

- `multi_criteria`: calls the production team-topic engine, including its explanations, using the existing 60/15/25 skill/role/interest weights and stable score/ID tie breaking. A single-member context uses the same criteria as individual topic ranking.
- `skills_only`: cosine similarity multiplied by mean capped prerequisite proficiency coverage, rounded to four decimal percent points, descending with topic ID ties. It ignores roles/interests in ordering.
- `random`: seeded uniform shuffle of the common candidate list; no scores or preferences are used.

No weights are tuned on these data. Missing prerequisites are recommendation gaps, not additional eligibility filters. Selection takes min(k, candidate count); an empty pool gives an empty list and zero metric values, explicitly recorded by candidate/selected counts.

## Metrics and CSV

Each selected topic is measured independently of its returned explanation: skill coverage is mean(min(team skill / prerequisite minimum, 1)); role coverage is the fraction of required expanded roles covered; interest overlap is Jaccard similarity. Empty requirements produce zero, matching the existing policy. These values range 0–1, and each query reports their unweighted mean over selected topics. They are policy-aligned descriptive proxies, not relevance labels, precision, NDCG or verified competencies. They share criteria with the objective, so they cannot independently validate the objective itself.

`results.csv` records seed, query ID, member count, algorithm, candidate count, requested/selected k, ordered topic IDs (JSON in a CSV cell), three metric means and elapsed milliseconds. `summary.csv` groups by seed, algorithm and member count and averages query metrics/time equally. Group sizes differ because of the size cycle: use raw query rows for an overall mean rather than an unweighted mean of summary groups.

Timing covers ranking all eligible candidates, excluding generation, eligibility filtering, metric computation, CSV writing, network and database work. Production explanations are included for multi-criteria only; this measures the current implementations, not equally optimized algorithm kernels. Each query/algorithm is timed once in fixed algorithm order without warm-up or confidence intervals. Timing is diagnostic and does not establish an API SLA or a statistical speed comparison. Random ranking has one shuffle per query; results may vary with additional random repetitions/seeds.

## Recorded run, 2026-12-13

The committed CSV files contain actual execution output, with no empty candidate pools. Overall means across 30 queries per algorithm:

| Algorithm | Skill coverage | Role coverage | Interest overlap | Ranking ms |
|---|---:|---:|---:|---:|
| Multi-criteria | 0.692546 | 0.648889 | 0.245905 | 1.750797 |
| Skills only | 0.728259 | 0.511111 | 0.154127 | 0.502018 |
| Random | 0.359213 | 0.503333 | 0.126389 | 0.029710 |

On this small synthetic sample, skills-only favors proficiency coverage, while multi-criteria trades some of it for higher role coverage and interest overlap. These observations describe this generator and fixed policy. They do not prove that the multi-criteria weights are optimal or that real students prefer its recommendations. The next pilot work remains: define consented data collection and independent relevance judgments, compare paired results on held-out cases with uncertainty, and collect explanation/usability feedback from volunteer students and supervisors. Synthetic numbers must be labelled as such in chapter 4 and presentations.
