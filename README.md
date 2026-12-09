# Motivation Memory

This project studies whether conversational assistants give better personalized answers when they remember **why** users pursue their goals. It builds a goal-centered memory from a ChatGPT or Claude conversation export and uses blinded comparisons to test how different ways of storing and retrieving that memory affect answer preferences.

## How it works

The pipeline extracts goals, rationales, preferences, and related facts from conversation history. It links memory records to excerpts from the original conversations and groups related records into clusters that participants can inspect.

In the local evaluation app, participants review proposed questions before comparing answers about their own goals and history. The study also includes control questions that require little or no personal context.

| Condition | Context available to the assistant |
| --- | --- |
| No memory | The question alone |
| Goals only | Clustered memory with explicit rationale records removed |
| Goals + rationales | Clustered memory with rationale records included |
| No clustering | The same goals-and-rationales memory, with records retrieved directly |

## What we found

In a seven-person pilot, participants generally preferred answers from all three memory conditions over answers without memory on questions about their goals and history. Direct retrieval without clustering performed best on those questions.

The comparison between goals with rationales and goals alone was inconclusive. The estimated preference for rationale-aware answers was 53%, with a 95% participant-bootstrap interval of 46–60%. Participants also identified stale goals during memory review, including completed tasks the system still treated as active.

## Try it

Run the interactive demo with fictional data from the repository root. It makes no model calls.

```sh
python examples/demo/serve_pair_demo.py
```

For a study using your own export, follow the [participant workflow](evals/participant_workflow.md) and the [guided app instructions](evals/GUIDED.md). The `python -m pipeline.study` launcher builds the memory and opens the evaluation app. Live runs send selected conversation text or memory to the configured model provider. Keep personal exports, generated memories, questions, and ratings out of Git.

## Documentation

- [Memory pipeline and retrieval](pipeline/README.md)
- [Study protocol](evals/draft_protocol.md)
- [Evaluation and analysis](evals/ANALYSIS.md)