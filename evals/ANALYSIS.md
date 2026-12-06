# Aggregate preference reports

Ratings are already saved by the guided evaluator after each choice. This reporter reads those files without touching the running evaluator, its model calls, or its private condition assignment. No new dependencies or API credits are required.

## Rerun Bradley–Terry from a submission ZIP

From the repository root, pass the ZIP and any original study folders or full submission JSONs you have:

```sh
python3 -m evals.bradley_terry \
  --archive "$HOME/Downloads/Memory Study Submissions-20261206T210900Z-1-001.zip" \
  --study "/path/to/your/original/study-folder"
```

Replace both paths with your local paths. Repeat `--study` for more study folders, full submission JSONs, or separately downloaded ratings. The original study folder is the folder used to start the evaluator. It contains `state.json`, `assignment.private.json`, and `researcher-key.json`. A full **Download study results** JSON bundles those run identifiers, the assignment, the key, and the ratings. With that file, pass its path as `--study` instead of the folder. Standalone **Download ratings** JSONs can be matched only to the original run in a supplied folder or full submission. The command lists any unmatched exports and continues with the keyed runs. Standalone memory feedback is skipped by this preference analysis.

Open `evals/private/reports/bradley-terry/report.html` for all six matchups by question category and `summary.json` for the numerical results. The command prints which source corresponds to each numbered run. It deduplicates matching ratings and stops if copies disagree on choices. Incomplete runs contribute completion counts. Reduced designs get their own exploratory fit. To also fit combined estimates, add `--pool-compatible` when the supplied full-design runs are from the same cohort. The command pools only completed full-design runs with matching settings and unique participant labels. The reports give point estimates and keep controls separate from goal-relevant questions.

The command reads the archive locally. No API key or upload is required. Keep the ZIP, original runs, and reports private.

## Current researcher pilot

Run in a separate terminal from the evaluation app:

```sh
.venv/bin/python -m evals.aggregate \
  --study evals/private/p01/deepseek-eval-01 \
  --cohort pilot \
  --out evals/private/reports/pilot \
  --watch
```

It checks every ten seconds, tolerates the study still drafting/generating, and writes a new report version only when its inputs change. Ctrl-C stops the watcher, not the evaluator. It can be restarted with the same command. One watcher owns each output directory. A validation failure retains the previous report and marks `status.json` blocked. Inspect inputs and use the same command without `--watch` to see the validation error.

The Codex-started watcher uses the same arguments, with its output in the ignored report directory's `watcher.log` and its process ID in `watcher.pid`. To stop that detached watcher, run `kill "$(cat evals/private/reports/pilot/watcher.pid)"` after verifying that PID still belongs to the reporter. Stop it before starting another watcher for that output directory.

Add more study folders by repeating `--study`. Explicitly group only researcher pilots under `pilot`. Use `--cohort new-participants` and a different output directory for new participants. Cohort membership is a researcher declaration, not inferred from IDs. Never merge the same person under different IDs. If a participant has multiple runs, select one according to the frozen analysis plan; the reporter rejects multiple runs under the same participant ID. Identical copied runs are deduplicated; conflicting copies are rejected rather than guessed from timestamps.

## Outputs and privacy

Open `evals/private/reports/pilot/index.html` after ratings start arriving. It links to the latest successfully generated report. Every version includes:

- `summary.json`: aggregate counts, primary outcome, pairwise summaries, method details and model diagnostics.
- `pairwise.csv`: descriptive pairwise results, participant counts, observed wins/ties/losses/skips and uncertainty.
- `report.html`: readable aggregate report with the primary rationale contrast, pairwise graphs and model rank-frequency tables when estimable.
- Category-specific SVG graphs when observations are available. No fabricated results or empty plots are generated before ratings exist.

`versions/` preserves earlier reports. `latest.json` points to the current one; `status.json` records reporter health. `inputs.private.json`, `watcher.log` and other operational files stay private. Only a reviewed version folder is a candidate for sharing. All default outputs are ignored by Git.

Reports contain no participant IDs, questions, quotations, source paths, keys or individual plots. Small-cohort aggregates can still disclose information; local reports are not automatically anonymous. Nothing is uploaded or emailed. Drive destination, recipients and cohort release policy remain unconfigured.

## Analysis rules

Partial studies contribute completion diagnostics only. Preference estimates use completed full-design studies; reduced exploratory designs are counted separately. Completion means every eligible judgment has a response, including explicit skips. Skip is missing; tie is an observed preference with score 0.5. Generation exclusions remain excluded; they are never replaced with wins, losses or ties. Final-attempt failure counts are shown separately for each architecture, including failures on questions excluded from preference scoring.

The primary outcome is preference for goals+rationales versus goals-only, equally weighting S and H within each participant, then participants equally. A participant missing an entire category for a pair has an undefined combined score and is omitted from that pair, with its actual participant count reported. Controls are separate. Descriptive intervals resample participant scores, not rating rows (1,000 resamples; fixed seed 731). Leave-one-participant-out ranges are saved in CSV/JSON. Below two contributing participants no population interval is shown. Seven-participant intervals remain exploratory and potentially unstable. Missing responses may be informative; the pipeline does not correct selection bias.

The secondary model is a **penalized Davidson extension of Bradley–Terry**, fitted separately for S, H and C. It includes centered architecture abilities, a left-position effect and a tie parameter. Independent normal penalties have standard deviation 2 for abilities/log tie parameter and 1 for position. Optimization minimizes the negative log likelihood plus penalty, using backtracking gradient descent. Disconnected comparison graphs and convergence failures are not ranked.

Predicted tie-adjusted preferences average both answer positions and weight S/H categories equally. The model likelihood weights observed judgments equally, so missingness can give participants unequal influence; the participant-weighted descriptive primary remains the centerpiece. Whole participants are resampled and each category refitted for model uncertainty (200 resamples by default; seed 731). If more than 10% of resamples fail, bootstrap intervals and rank frequencies are omitted. Rank frequencies describe the bootstrap stability of equal-category mean abilities; exact numerical ties share rank mass. These are **not posterior rank probabilities** or confirmation that one system beats another.

This implementation is **not** the previously proposed hierarchical Bayesian model. It does not estimate participant-specific random effects or repeated-question random effects; resampling keeps participant observations together but cannot create more independent participants. No hypothesis-test p-values, power certification or automatic stopping decision are produced. A final preregistered analysis still needs pilot-informed simulation, penalty/model sensitivity and an explicit missingness strategy. Repeated interim views must not determine recruitment or stopping.

Reference: [Mattos & Ramos, Bayesian paired comparison with the bpcs package](https://doi.org/10.3758/s13428-021-01714-2) describes Bradley–Terry extensions, including Davidson ties; our implementation is a simpler penalized estimator rather than that package's Bayesian inference.

## Verification

Run `.venv/bin/python -m unittest discover -s tests`. Synthetic tests cover known-order recovery, all-tie symmetry, disconnected comparisons, reversal of A/B position, equal participant weighting, missingness, export/key matching, incompatible settings, schema separation, duplicate input paths, report versioning and absence of participant identifiers in rendered artifacts. They do not certify statistical power for the planned sample size.

## Participant feedback

Pass a collected submission JSON as `--study` for each person, or pass local study folders. The same completed full-design cohort contributes to the preference and memory analyses. The accuracy table averages each participant’s fraction of reviewed items marked fully accurate within each memory type. The JSON includes the full rating distribution. Voluntary ratings describe reviewed items only. Older exports without type metadata contribute to the unknown group unless analyzed from a local folder with a matching memory build.

For qualitative review, copy `private-coding/<version>/comments.json` into a private working file. Read the comments, label recurring issues in the theme field, and count distinct participants mentioning each theme. Each entry identifies its source prompt so missing goals, corrections and cluster suggestions can be interpreted separately. The collected memory comments do not directly ask why one answer lost a comparison.

The outcome-count graphs show every observed win, loss, tie and skip by matchup. The participant-level exact two-sided sign test addresses a separate question from the mean effect. Among independent participants with a defined, non-neutral primary score, are scores equally likely to fall above and below 50%? Neutral and undefined scores are counted separately. The report displays the test with at least two directional scores. With seven directional participants, even a six-to-one split yields p = 0.125. Interpret this exploratory test alongside effect size, participant counts and sensitivity to leaving one person out. Pilot results should remain separate from new participants.
