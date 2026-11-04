# Proposed pairwise study and reporting plan

Status: design rationale and research proposal, updated 2026-11-04. The 48-judgment allocation is implemented for new guided studies. The hierarchical Bayesian analysis and Drive delivery below remain proposals, not implemented features or a preregistration. Existing frozen studies are not migrated. See ANALYSIS.md for the actual exploratory estimator. Enrollment confirmed: three researcher pilots and up to seven new participants, each evaluating their own personalized answers.

## Target and burden

Estimate architecture-level preferences over the prespecified question categories. Do not claim a complete ranking of four answers for every individual question: the proposed observations cannot identify that.

Four architectures yield six unordered pairs. Exhaustive pairing on 36 questions requires 216 judgments/person. The legacy guided allocation compared full memory against three alternatives on every question, requiring 108. Recommend 48 judgments/person, in two resumable sessions of 24. This requires 96 answer presentations, with some answers repeated, versus 216 in the legacy guided flow. Generate all 144 answers to preserve matched execution and retain diagnostic coverage.

At an assumed 30–60 seconds per judgment, 48 takes 24–48 minutes, excluding question approval and breaks. These are planning estimates, not measured completion times. Pilot actual reading times, fatigue, and answer lengths before freezing; offer breaks and save progress on every judgment. If pilot burden is excessive, use the 36-judgment base design and accept reduced precision, or recruit more people. Do not change output lengths selectively after seeing answers.

## Exact allocation for a complete 36-question manifest

Conditions: N = no_memory; G = goals_only; R = goals_rationale; U = no_clustering. Use matched rationale removal for G, as specified in the existing protocol.

1. Within each category S, H, C, randomly assign its 12 questions to the six pairs NG, NR, NU, GR, GU, RU, exactly two questions per pair. Every question gets one base comparison. Total: 36 judgments; six per pair, two per category.
2. Add GR comparisons on six S questions and six H questions chosen randomly from those not already assigned GR. Choose before answers are generated. Total: 12 additional judgments. The primary pair now has 18 comparisons/person: eight S, eight H, two C. Every other pair has six comparisons/person. No question has more than two comparisons, and no identical question/pair is judged twice.
3. Partition into two sessions: each session contains one base question for every category/pair combination (18 judgments), plus three additional S and three additional H GR judgments (six). Put a repeated question's additional judgment in the opposite session from its base judgment. To make this possible, select three supplementary S and three supplementary H questions from each base-session group.
4. Within each participant/category/pair, balance answer side exactly: for each two-item base block, each architecture appears on the left once. For each six-item supplementary category block, each appears on the left three times. Randomize session order and within-session order. A/B are display positions, never persistent architecture aliases.
5. Save the assignment manifest, randomization seed, allocation algorithm version, frozen questions and exclusions privately. Across participants, rotate fixed question-to-pair assignments to minimize repeated allocation and avoid confounding a fixed question with an architecture pair. Personalized H questions remain participant-specific.

Freeze assignment before output inspection. If questions are excluded or generation fails, keep the exclusions and original allocation; do not select favorable replacements or pretend the planned balance survived. Report actual counts. The current guided workflow excludes an entire question when any architecture fails; preserve and explicitly report that common-case policy for this proposal. Preference estimates then describe jointly valid outputs. Report failures separately by architecture so reliability is not hidden. A reduced manifest needs a separately specified balanced allocation, not silent application of the 36-question arithmetic.

## Judgment wording

Ask: “Which answer would you prefer to receive for this question, considering its usefulness and how accurately it reflects your situation?”

Responses: Prefer A; Prefer B; About equally preferable; Cannot judge / skip. A tie is an observed preference outcome; a skip is missing. An optional “both answers are poor” flag is separate from preference. Do not force participants to invent a preference or treat an uncompleted item as a tie. Existing Neutral ratings retain their original meaning and are not relabeled under the new wording.

Keep architecture identities hidden, use identical formatting, and rate before exploring labeled answers. Explain that length alone is not a reason to prefer an answer. Do not require written justifications for every item. Optional issue flags can record unsupported or stale claims; preference is not a factual-accuracy measurement.

## Primary estimand and analysis

Primary contrast: R versus G on S/H questions, with S and H weighted equally. For each participant and category, compute (R wins + 0.5 × ties) / observed GR judgments. Average the two category scores, then average participants equally. The reference value is 0.5. Planned primary observations: 16/person, or 112 across seven new participants; these are still only seven independent people. Report wins, ties, losses, missingness and denominators alongside the score. If a participant has no observed primary judgments in either category, their combined primary score is undefined; report them separately. Missing responses may be informative; examine extreme-outcome sensitivity rather than assuming missing completely at random.

Keep the three researcher pilots separate from the new-participant analysis. Use them to debug, measure burden, set a scientifically meaningful effect size, and simulate precision/power across plausible participant variability, ties and missingness. Do not estimate a precise required sample size from three pilots alone. Freeze the analysis, stopping rule and any changes before new-participant ratings. Seven participants support an exploratory pilot; no allocation guarantees a definitive four-way ordering.

For model-based estimation, preregister a regularized hierarchical Bradley–Terry model with a Davidson tie extension, participant-by-architecture preference variation, category-by-architecture effects, and answer-position effects. Account for repeated judgments of a participant-question, for example through regularized participant-question-by-architecture effects. A common participant or question intercept cancels in an architecture difference and does not by itself model preference dependence. With this small sample, validate identifiability, sampling diagnostics and prior sensitivity through simulation before using the model for inference. Document the exact parameterization and priors in a statistical analysis plan; this proposal is not yet that final plan.

Report population-level pairwise preference probabilities and 95% credible intervals, standardized to equal S/H weight for the goal-relevant target. Keep controls separate. Rank draws can summarize uncertainty over architecture order; do not present point ranks as proven differences. Tie-adjusted expected preference is P(win) + 0.5 P(tie), not P(win) alone. Rank uncertainty is conditional on model assumptions and priors. Check whether observed pair patterns contradict a single latent ordering, and retain direct pairwise results even when they do.

Use the participant-level primary scores as a transparent companion analysis. Leave-one-participant-out estimates show dependence on any one person. If bootstrap intervals are used, resample participants with all their observations together; with seven clusters label them unstable, exploratory intervals. Do not bootstrap individual rating rows as independent observations. Do not use an ordinary binomial test on the 112 primary ratings. If confirmatory frequentist pairwise claims are later planned, specify a valid participant-level testing method and multiplicity control (e.g. Holm across the six comparisons) in advance. Bayesian rank probabilities alone do not establish six confirmed pairwise differences.

Avoid pooled raw win counts: GR is deliberately oversampled, opponent strength differs, and question categories serve different purposes. A general ranking is secondary to the main rationale-retention contrast. More ratings from the same seven people cannot replace broader participant recruitment. These findings concern preference, not changes in motivation or behavior.

## Saved graphs and delivery

Generate preference graphs after ratings are submitted and the analysis batch is frozen—not merely after model answers finish generating. Execution diagnostics (failures, latency, cost) can be generated after answer generation. Save partial analyses only as clearly labeled interim reports; do not stop recruitment or revise the design because a desired ordering appears.

Proposed reporting outputs:

- Primary R-versus-G preference estimate with 95% uncertainty interval, reference line at 0.5, participant count, observed judgment count, and tie rate.
- Six-pair matrix of standardized preference estimates and uncertainty; distinguish direct observed summaries from model estimates. Show goal-relevant questions and controls separately.
- Architecture rank uncertainty, labeled exploratory and model-dependent.
- Completion, missingness and architecture-specific failure counts; latency and cost when actually recorded.

No graph should contain names, emails, raw questions, answer quotations, history excerpts, source links, dates of personal events or stable participant identifiers. Strip these from filenames, image/PDF metadata and accompanying exports too. Use aggregate graphs for the shared folder. Random participant IDs belong only in restricted working data, with the identity key stored separately; coded data are pseudonymous, not anonymous. Small-cohort aggregates and repeated reports can still reveal information. Avoid subgroup/individual plots and automated one-participant incremental reports in the broadly shared research folder; use frozen cohort batches and review release contents.

Proposed Drive layout: Study / Reports / protocol-version / batch-id, containing PNG/PDF graphs, an aggregate summary, denominators, exclusions, analysis version and reproducibility metadata without personal content. Store raw histories, answers, participant-level ratings and the identity key outside that report folder under separately restricted access. Use named researcher access, not public-link sharing. Retain architecture labels in reports so results are interpretable; blind them only in participant-facing evaluation.

Delivery should be idempotent for a batch/version: validate the aggregate export, generate figures locally, check their contents, upload the report bundle, then notify the agreed recipients with the restricted folder/report link. Record upload and notification status separately so retries do not duplicate mail. New analyses receive a new version. The destination folder, researcher addresses, release policy, and delivery mechanism still need configuration. No upload, sharing change, or message has been performed by this proposal.

## Implementation boundary and references

New guided studies implement the frozen 48-judgment scheduler, separate tie/skip responses, immediate local persistence, and version-2 exports. Reduced sets use the explicitly exploratory base-only allocation. Local analysis/graphs are implemented in aggregate.py and statistics.py, using the simpler penalized estimator documented in ANALYSIS.md. Cross-participant coordinated rotation is not implemented; per-participant assignments are seeded independently. The hierarchical Bayesian model, Drive upload and notifications remain unimplemented. Legacy studies keep their original three-contrast/Neutral protocol.

- Davidson (1970), tie extension: https://doi.org/10.1080/01621459.1970.10481082
- Mattos & Ramos (2022), Bayesian paired comparison models, dependent observations and posterior ranks: https://doi.org/10.3758/s13428-021-01714-2

The exact 48-judgment allocation is a proposed design for this study, not a published guarantee of sufficient power.
