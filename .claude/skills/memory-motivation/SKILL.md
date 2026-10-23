---
name: memory-motivation
description: Build an agent's working memory of a user (persona DB) from their exported Claude data. Populates memory.db on first use; afterwards read and update it.
---

# User memory from Claude export

Turns a Claude data export (`conversations.json`) into `memory.db`, a SQLite graph of claims about the user, top-down: motivations → goals → preferences/constraints → events.

## First use

If `memory.db` does not exist, ask for the path to the export, then build it. If it exists, query it instead of rebuilding.

1. Read the user's messages (ignore assistant text except as context), oldest first, in chunks.
2. For each chunk, extract claims about the user as nodes (below). Prefer few, durable claims over many trivial ones.
3. Merge: if a claim restates an existing node, add evidence and bump `last_supported_at`. If it contradicts one, insert the new node and set the old one `superseded` plus a `supersedes` relation, keeping the old content in `revision`.
4. Link nodes top-down with `relations` (`motivates`, `serves`, `constrains`, `evidenced_by`, `supersedes`).
5. Print a short summary: node counts by type and status, and the top motivations.

## Node types (`type`)

| type | captures | example |
|---|---|---|
| motivation | why something matters | "Find out whether research is enjoyable before committing to a PhD." |
| goal | a desired outcome | "Get meaningful research experience." |
| preference | a favored way of doing something | "Prefers exploratory projects." |
| constraint | a limit on feasible actions | "Has eight hours per week available." |
| event | something that happened and may affect the above | "Completed an independent study and disliked working without feedback." |

## Schema

```sql
CREATE TABLE memory (
  id TEXT PRIMARY KEY,              -- stable identifier
  content TEXT NOT NULL,            -- concise claim about the user
  type TEXT NOT NULL CHECK (type IN ('motivation','goal','preference','constraint','event')),
  scope TEXT,                       -- JSON array: contexts where the claim applies
  evidence TEXT NOT NULL,           -- JSON array of {conversation, message, date}
  support TEXT NOT NULL CHECK (support IN ('explicit','inferred')),
  status TEXT NOT NULL CHECK (status IN ('active','uncertain','superseded','completed')),
  valid_from TEXT, valid_until TEXT,-- applicable period, if known
  last_supported_at TEXT,           -- latest supporting evidence
  revision TEXT                     -- JSON: superseded records and update evidence
);
CREATE TABLE relations (
  src TEXT REFERENCES memory(id),
  dst TEXT REFERENCES memory(id),
  kind TEXT NOT NULL                -- motivates | serves | constrains | evidenced_by | supersedes
);
```

## Rules

- `explicit` = the user said it; `inferred` = you concluded it. Inferred claims start `uncertain` unless repeated across conversations.
- Never store secrets, credentials, or third parties' private details.
- Every node needs at least one evidence entry; no evidence, no node.
