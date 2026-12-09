# Pilot results: pooled Bradley–Terry (Davidson) fit, 7 runs

Generated 2026-12-08 from pilot study submissions. Exploratory pilot analysis. Participant codes and identities are removed; runs are numbered arbitrarily.

## Inputs

| Run | Design | Judgments | Verified | Answer prompt |
|---|---|---|---|---|
| Run 1 | full-48 | 48 | **no** | unknown (no settings fingerprint) |
| Run 2 | full-48 | 45 | **no** | unknown (no settings fingerprint) |
| Run 3 | full-48 | 45 | yes | new (100–150 words; fingerprint d3266e00) |
| Run 4 | full-48 | 48 | **no** | unknown (no settings fingerprint) |
| Run 5 | full-48 | 48 | yes | old (~300 words; fingerprint f2d77edf) |
| Run 6 | reduced-exploratory | 27 | yes | new (100–150 words) |
| Run 7 | reduced-exploratory | 33 | yes | new (100–150 words) |

Total: 7 runs, 294 judgments. Memory-feedback files contain no preference judgments and are not part of this fit.

**Method.** Davidson extension of Bradley–Terry with a position (A/B) effect and tie parameter, fitted per category (S, H, C) with the repo's `evals.statistics.fit`; S/H estimates average the S and H fits equally. Strengths are centered (sum 0). 95% intervals: 1,000 bootstrap resamples of whole runs (seed 731). Each run is treated as a separate participant. Pairwise preferences average both answer orders and count ties as half a win.

## Goal and history questions (S/H) — primary

Bootstrap resamples estimable: 1000/1000.

| Rank | Condition | Strength | 95% interval | P(ranked 1st) |
|---|---|---|---|---|
| 1 | No clustering | +1.07 | [+0.65, +1.78] | 98% |
| 2 | Goals + rationales | +0.33 | [+0.09, +0.64] | 2% |
| 3 | Goals only | +0.22 | [-0.11, +0.51] | 0% |
| 4 | No memory | -1.62 | [-1.93, -1.46] | 0% |

| Comparison | P(first preferred) | 95% interval |
|---|---|---|
| No memory vs Goals only | 19% | [13%, 27%] |
| No memory vs Goals + rationales | 19% | [13%, 23%] |
| No memory vs No clustering | 13% | [7%, 18%] |
| Goals only vs Goals + rationales | 47% | [40%, 54%] |
| Goals only vs No clustering | 33% | [21%, 45%] |
| Goals + rationales vs No clustering | 35% | [21%, 48%] |

## Control questions (C)

Bootstrap resamples estimable: 1000/1000.

| Rank | Condition | Strength | 95% interval | P(ranked 1st) |
|---|---|---|---|---|
| 1 | Goals + rationales | +0.47 | [+0.21, +1.02] | 79% |
| 2 | No memory | +0.02 | [-0.80, +0.91] | 17% |
| 3 | No clustering | -0.23 | [-1.17, +0.36] | 2% |
| 4 | Goals only | -0.26 | [-1.26, +0.39] | 2% |

| Comparison | P(first preferred) | 95% interval |
|---|---|---|
| No memory vs Goals only | 53% | [35%, 68%] |
| No memory vs Goals + rationales | 45% | [33%, 54%] |
| No memory vs No clustering | 53% | [36%, 64%] |
| Goals only vs Goals + rationales | 42% | [33%, 50%] |
| Goals only vs No clustering | 50% | [39%, 62%] |
| Goals + rationales vs No clustering | 58% | [50%, 66%] |

## Per-run estimates (each run fitted alone)

Goals + rationales vs goals only on S/H; observed = participant score (ties = 0.5), fitted = Davidson model.

| Run | Design | Judgments | Skips | Observed | Fitted |
|---|---|---|---|---|---|
| Run 1 (unverified) | full-48 | 48 | 1 | 56% | 51% |
| Run 2 (unverified) | full-48 | 45 | 0 | 38% | 44% |
| Run 3 | full-48 | 45 | 0 | 70% | 61% |
| Run 4 (unverified) | full-48 | 48 | 4 | 58% | 60% |
| Run 5 | full-48 | 48 | 0 | 44% | 45% |
| Run 6 | reduced-exploratory | 27 | 0 | 75% | 76% |
| Run 7 | reduced-exploratory | 33 | 0 | 25% | 47% |

Per-run strength scores and every matchup are in the private analysis outputs (`evals.bradley_terry` report).

## Summary

- Any memory vs no memory: memory preferred 81%–87%; all intervals well above 50%.
- **Primary contrast** (goals + rationales vs goals only): 53% for rationales, 95% interval [46%, 60%] — includes 50%, not significant.
- No clustering ranked first in 98% of resamples and beat both clustered conditions with intervals above 50%.
- Controls: no condition clearly better; memory does not hurt generic questions.

## Caveats

- Exploratory pilot; 7 runs, each treated as an independent participant.
- Three runs are **unverified**: rebuilt from blinded ratings + researcher key without `assignment.private.json`; the key is structurally consistent but cannot be tied to the run by hash.
- Answer prompts differ: Run 5 used the earlier ~300-word prompt; Runs 3, 6 and 7 share the newer 100–150-word setup (fingerprint d3266e00); the prompt for the three unverified runs is unknown (one predates the prompt change).
- Two runs use the reduced exploratory design (27 and 33 comparisons).
- Participant codes were reused across some runs; runs were matched by run ID, not by participant code.
- No-clustering uses one fewer model call and selects from all records, so it is not a cost-identical ablation.
