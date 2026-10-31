# Goals-only build report

- Cutoff: 2025-04-01 · build model: claude-opus-5-5
- Input: 3 conversations, 7 messages, 1 batches; dropped after cutoff: 2, unknown time: 0
- Batches done: [1]; pending: []
- User messages cited: 4/4
- Skipped sources: 0; ambiguous conversations: 1; excluded branches: 1
- Records: {'goal': 2, 'fact': 1, 'experience': 1, 'preference': 2, 'constraint': 1} · {'active': 7}
- Sizes (tokens): compact memory 348 / budget 2000; index+metadata 612; archive 936
- Validation: ok 

## Ambiguous messages (inspect)

- `conv-A/a1`: Combines outcomes (considering a PhD; seeking independent research) with the user's stated reason for the order. Goals-only keeps the two goals and drops the reason.

## Boundary flags (purpose-clause heuristic)

- none
