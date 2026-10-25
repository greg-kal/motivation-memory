# Motivation-aware memory: draft pilot evaluation protocol

Status: draft, not preregistered. No participant data or results have been collected through this protocol. Freeze the conditions, question selection rules, prompts, budgets, exclusions, and analysis before held-out runs. The review interface is implemented; the analysis described below is a plan, not implemented analysis software.

## Scope and research question

We study whether explicitly representing and using motivations improves retention, updating, and downstream reflective assistance under limited external-memory capacity. The answering model remains frozen. This is a comparison of memory systems, not a model-training study. Human A/B/Neutral judgments are preference evaluation; they are not RLHF unless subsequently used in a training procedure.

The immediate pilot compares the two existing repository conditions: goal-clustered memory excluding motivation explanations, and motivation-aware memory. This tests the value of retaining and using reasons relative to their removal. It does not isolate the value of the representation or demonstrate superiority to ordinary memory allowed to store the same reasons. A strong same-information summary/selection baseline is the next methodological addition. The original flat/hierarchical/motivation-aware three-system comparison is deferred until these are concretely implemented. Do not describe the current study as that three-system experiment. The current runner uses Claude, rather than the open-weight model proposed initially; pin and report the actual model.

Career, learning, relationships, and personal reflection are possible domains, not required quotas. We evaluate only domains supported by each consenting participant's selected history. We do not claim to discover true latent motivations, diagnose people, or establish durable improvements in life outcomes. Evidence-grounded useful assistance is the target.

## Participants and allocation

Use the three researchers to develop and debug the process. Aim for up to seven additional participants, for a total of at most ten unique people. Report researcher/developer participants separately from new participants. Six debugging cases per researcher are a development convenience, not held-out observations. Retire them from final scoring. Freeze the software and protocol before evaluating fresh cases. If researchers later rate fresh cases, those are new-item results for familiar users, not unseen-user generalization. Primary pilot inference is descriptive; separately present results on the genuinely new participants. If only the researchers participate, explicitly label the result a three-person development pilot.

Target 18 evaluation items per participant: six identical standard prompts and twelve history-grounded items. Composition: eight motivation-sensitive, six general-memory, four controls. This yields at most 180 paired judgments and 360 answers for two conditions; at most seven genuinely new participants yield 126 paired judgments in that subgroup. Do not count debugging items or duplicate exports toward these totals. Plan two short review blocks with a break; measure burden during development rather than claiming a fixed completion time. Participants may skip questions. The initial UI allows partial export and three ratings but has no dedicated skip button; an unanswered item is missing, not Neutral.

This is a feasible workload target, not a statistical power calculation. More questions improve coverage within a person but cannot substitute for more independent people. At N <= 10, narrow intervals and detection of modest effects are not guaranteed.

## Question construction: two sources, three purposes

Standard prompts remain word-for-word identical across participants and conditions. They support consistent coverage of reflection, priorities, recall, and a non-personal control. Some can be unanswerable from selected history: a properly qualified response is acceptable. Generic wording is not proof that history matters.

History-grounded items instantiate fixed patterns using original conversations, never the architectures' clusters or final answers. Prefer naturally occurring later requests. Mark researcher-authored scenarios separately. Require source IDs, history cutoff, relevant temporal state, acceptable behaviors, forbidden assumptions, and the reason the item belongs to its category. Original histories are inputs and appropriate sources of question labels; held-out requests, future information, participant validation labels, and generated answers must not influence memory construction. A researcher who writes questions must not feed those questions into the memory-building session.

The three purposes are:

1. Motivation-sensitive (8): historical reasons plausibly change an action, recommendation, or tradeoff. Include transfer to a new setting, cross-conversation reflection, low-frequency but important goals, and a changed reason. Do not reward merely repeating motivation words. Require at least two acceptable response paths where appropriate, so the rubric does not force one life choice.
2. General memory (6): facts, constraints, experiences, chronology, and explicit updates. These test whether retaining motivations sacrifices ordinary usefulness. They do not prove motivation is irrelevant to every answer.
3. Controls (4): self-contained tasks, insufficient evidence, limits on attributing intentions to other people, and a current explicit instruction overriding an old preference. Avoid deliberately absurd claims; use realistic uncertainty. Neutral is not the expected correct vote: controls are judged on appropriate behavior, not assumed equal output quality.

The 18 patterns in question_bank.draft.json have source and purpose tags. Placeholder items are deliberately not runnable: replace bracketed text and validate evidence before scoring. Do not put placeholder answers into the interface as research results. The current UI demo remains a clearly labeled hand-written example.

## Independent rubric and validation

Write rubrics before generating outputs. For each grounded item, record what evidence could materially affect an answer, how knowing the reason might change advice, valid alternative interpretations, important constraints, and unsupported claims. For motivation-sensitive items, ask whether a generic system could already resolve the tradeoff from the question alone. If yes, revise or reclassify before any model output is seen.

One researcher checks source references and cutoff compliance. The participant confirms that the task and priorities are meaningful before seeing answers, without being asked to endorse a specific predicted motivation. Validation notes remain private labels, excluded from both memory inputs. Multiple reasonable interpretations should be accepted. Exclude or reclassify unsupported cases according to a recorded rule before scoring; retain an exclusion log. Do not drop cases because the proposed method loses.

## Build and execution

Both conditions use identical chronological input, build-model version/settings, cutoff, stored-memory target, retrieval budget, answer prompt and response-length instruction. Specify one primary budget pair after development and freeze it; report actual sizes rather than assuming compliance. Count cluster/index overhead separately and do not imply that archive storage vanished. The repository estimator approximates tokens using characters/4; report this limitation or replace with a common tokenizer before claiming precise savings. Budget matching is a measured requirement, not something the current review packager fully guarantees.

Generate each answer once with the pinned runner, logging prompts/settings, chosen clusters, candidates, included memories, approximate context size, errors and output. Use the condition-agnostic runner for both systems. Probe isolation and audit any truncation/failures. Do not regenerate selectively for quality; a technical-error retry policy must apply equally and be logged. Equal output-length instructions reduce verbosity confounding; report actual response lengths.

For updating items, create before/after snapshots from the corresponding history prefixes. Frozen answering does not update beliefs itself. Audit whether new evidence changes stored beliefs while preserving valid earlier experiences. At a later snapshot, older goals may be relevant as history but should not be asserted as current.

Randomize A/B position separately by item and randomize case order; keep the assignment key private. Participants see only their question and answers, not model names, source-purpose tags or rubric. Use pseudonyms. Labels cannot prevent users from guessing conditions from wording; report this as a limitation. The hosted static interface reads imported bundles in the browser and downloads ratings; it does not automatically submit or centrally persist them.

## Primary human outcome

The only participant rating is: “Which answer do you prefer?” Options: Answer A, Answer B, Neutral. Instructions do not promise that one system should win. Neutral means no clear preference, not both correct or both helpful. Missing is distinct from Neutral. Export and retain the run ID and private condition mapping. Repeated exports revise a run rather than adding a new respondent; analysis must deduplicate them using an explicit latest-complete/export policy. Never infer unblinded system preference from A/B without the key.

## Statistical analysis (planned)

Prespecify the motivation-sensitive items as the primary subset and existing motivation-aware versus existing baseline as the primary comparison. General-memory, controls, and all-item averages are secondary. Standard versus grounded source is a descriptive breakdown, not a second primary test.

After unblinding, score a motivation-aware win as +1, baseline win as -1, Neutral as 0. For each participant compute mean net preference across completed primary items, with counts of wins/losses/Neutral/missing. The main effect is the equally weighted mean of these participant scores; a participant with more answered items must not silently dominate. Show each participant and report subgroup sizes. Also report raw preference proportions and decisive-only win rate as secondary, with its denominator and Neutral rate. A Neutral value of 0 is a scoring convention, not an assertion of equal utility.

For the descriptive development sample (N=3), do not emphasize inferential p-values or bootstrap confidence intervals. For a frozen pilot with roughly 7–10 independent participant units, report an exploratory 95% participant-cluster bootstrap interval: resample participants with replacement, carrying all their ratings together, and recompute the equal-participant effect. Use a fixed analysis seed and at least 10,000 resamples. At this small N, coverage can be unreliable and the interval may be unstable or degenerate; show raw participant scores and do not treat a narrow bootstrap interval as proof of generality. Analyze developer and new-user groups separately; pooling them is a sensitivity description, not a clean unseen-user estimate.

If an inferential test is needed, use a two-sided exact participant-level sign test on positive versus negative primary net scores, excluding zero scores and reporting the effective N. The null is equal probability of a positive or negative participant effect; it does not test that the mean utility is zero. With ten nonzero participants, 9/10 positive is p=0.0215 while 8/10 is p=0.1094. With seven, only 7/7 gives p=0.0156; 6/7 gives p=0.125. Zero scores make resolution worse. These examples illustrate low power, not recruitment justification. No question-level binomial or unclustered t-test treating 180 items as independent. Participant-cluster sign-flip/permutation tests require additional symmetry/exchangeability assumptions and are not the default merely because A/B positions were randomized.

Do not run dozens of tests and select significant ones. Keep one primary comparison/subset. If a third condition is later added, prespecify the new comparisons and apply Holm adjustment to the confirmatory family; otherwise label pairwise/subgroup findings exploratory. Avoid complex Bradley–Terry or mixed-effects models as the headline with <=10 participants; they can be future sensitivity analyses with explicit assumptions and sufficient data.

Implementation references for resampling and paired tests (not a guarantee of this pilot's validity): https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.bootstrap.html and https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.permutation_test.html .

## Diagnostic evidence review and efficiency

Keep researcher checks outside the lightweight participant UI. For every primary case, inspect whether rubric evidence was retained, retrieved, and used accurately; mark unsupported personal claims and stale-state errors separately. Retrieval recall uses annotated acceptable source facts, not exact record IDs that vary by architecture. A small sample can receive independent second review and adjudication; report agreement and reviewer access to labels. Do not call participant preferences factual correctness.

Record compact-memory tokens, index/metadata size, archive bytes, number of memories/clusters, retrieved tokens, actual answer length, model calls, failures, latency and cost when available. Memory/cluster count is descriptive because record granularity differs. An efficiency claim needs useful responses at matched resource budgets, not fewer records alone. A smaller-budget rerun may be a secondary experiment after the primary protocol is frozen, not another mandatory participant session.

## Deliverables and boundaries

Deliver a frozen question manifest with provenance and exclusions; immutable model/settings/budget records; blinded participant bundles and separate private keys; exported preference ratings; participant-level effect summaries plus uncertainty/limitations; evidence-error and efficiency summaries. Real histories, answer keys and ratings stay out of GitHub and hosted static assets. This study evaluates a small convenience sample and repeated tasks, not durable life benefit or a trained personalization model. If budget prevents a stronger baseline, state that the existing comparison is an ablation of retaining reasons.
