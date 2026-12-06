# Redstring Synthetic Dataset — Northstar Studio

A fictional, interconnected workspace for testing local indexing and GraphRAG-style questions.
All people, projects, dates, metrics, and events are invented.

## Suggested test sequence
1. Index all `.md` files in this folder.
2. Start with direct retrieval questions, then temporal and cross-document questions.
3. Compare answers against `evaluation_questions.md`.
4. For each answer, check whether it cites the right files and distinguishes superseded decisions from current ones.

The dataset intentionally includes:
- decisions that change over time;
- people with overlapping responsibilities;
- project dependencies and blockers;
- metrics with dates and definitions;
- a few explicit unresolved disagreements;
- meeting notes, project updates, research notes, and retrospectives.

Dates use ISO format. Treat the latest explicit decision as current unless a later note marks it as provisional or unresolved.
