# Participant workflow

Use the [main README](../README.md) for copyable setup and launch commands. This checklist describes the current automated workflow, not the older manual bundle process.

1. **Set up:** create/activate `.venv`, install `pipeline/requirements.txt`, and configure Tinker credentials in ignored `.env`.
2. **Export:** download and unpack original conversation history; keep the JSON outside Git. Agree on provider processing and any historical cutoff.
3. **Launch:** run `python -m pipeline.study --export EXPORT --memory MEMORY --participant ID --study-dir STUDY`. Each person gets a separate coded ID, memory folder and study folder. The memory folder and study folder must not contain each other.
4. **Build:** extraction and chronological consolidation create one goals+rationales store. The evaluation derives matched goals-only and no-clustering snapshots automatically; do not build a separate goals-only store for this ablation.
5. **Automatic handoff:** after the build validates, the browser opens and personalized question drafting starts. No extra launch command is needed. If memory is already complete, omit `--export`.
6. **Review:** approve/edit/replace up to 12 history-grounded questions. The other 24 are common prompts. Invalid candidates are logged privately and skipped. Relevance approval is distinct from researcher evidence/rubric validation.
7. **Generate:** final approval freezes questions and assignment, then starts four-condition answer generation. Architectures run concurrently for each question.
8. **Rate:** compare two blinded answers at a time. The full design has 48 judgments in two sessions. Prefer A/B, equally preferable and cannot judge are distinct outcomes. Ratings save locally after every response.
9. **Analyze:** register the study folder with the separate aggregate watcher. Use pilot and new-participant report groups separately. Local aggregate outputs update from saved ratings; uploads and researcher notifications remain manual.

## Data separation

The memory contains parsed original history, records and evidence. The study contains personalized prompts, proposed rubrics, frozen snapshots, answers, private condition keys and ratings. Both are sensitive even with coded participant IDs. `evals/private/` prevents accidental ordinary Git staging but is not an access-control boundary.

Never use labeled Chat answers before rating the corresponding evaluation questions. Researchers should inspect original-message references, chronology, interpretation, forbidden assumptions and rationale leakage. An exact quote check cannot establish semantic validity.

For held-out temporal claims, build from the same earlier history prefix for every condition and keep later requests/labels outside the memory build. Filtering a finished store by date cannot undo updates from later evidence. This app otherwise marks approved prompts as development cases.

## Resume

Rerun the original command to resume a build; omit `--export` to reopen evaluation only. Keep explicit settings and paths identical. The app offers explicit Resume actions after interrupted jobs. Completed drafts/answers are reused, but unsaved interrupted provider calls can repeat. Changed settings or sources require a new study folder. Existing studies retain their original protocol.
