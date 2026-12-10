# Evidence Chronicle

Evidence Chronicle turns exported messages into an auditable first-person chronology. It is designed for documentary, memoir, incident review and project-history work where a person has explained the same events across multiple conversations and needs one cohesive account without losing the original evidence or the strongest criticism.

This is a local-first vertical slice of the proposed **Thought Reconstruction: Nonfiction** workflow. It addresses recurring production failures exposed by a complex documentary reconstruction: directives lost between sessions, incomplete coverage described as review, source links separated from prose, proposal confused with implementation, counterevidence omitted, and a timeline that cannot be turned directly into footage.

## What it does

- creates a private case with an explicit owner, time boundary and source roots;
- keeps directives in an append-only ledger;
- reads DiscordChatExporter JSON without modifying it;
- preserves source hashes, duplicate observations and edited variants;
- assigns transparent editorial tiers to every in-scope message;
- records direct Discord links and local/UTC timestamps;
- exports one selected message per slide;
- reports machine-processed counts separately from human review and approval;
- verifies endpoint, uniqueness, chronology and slide integrity.

It does not determine whether an allegation is true, infer another person’s intent, approve publication or deploy anything. Rule tiers are review queues, not truth scores.

## Quick start

```sh
python3 evidence_chronicle.py init ./my-case \
  --owner-id OWNER_ID \
  --timezone America/Chicago \
  --from 2025-01-01T00:00:00+00:00 \
  --through 2026-12-31T23:59:59+00:00

python3 evidence_chronicle.py directive ./my-case \
  "Explain why each decision made sense at the time and retain counterevidence."

python3 evidence_chronicle.py ingest ./my-case /path/to/discord/exports \
  --keyword project-name --keyword handoff --keyword permission

python3 evidence_chronicle.py export-slides ./my-case --max-tier 2
python3 evidence_chronicle.py verify ./my-case
```

`init` creates only case state. `ingest` reads input files and writes derived JSONL plus a coverage receipt under the case directory. Run it again after adding directives or source roots; each receipt records the exact source hashes and configuration revision used.

## Tier contract

- Tier 1: IDs explicitly designated as anchors or material counterevidence.
- Tier 2: messages matching a case keyword or direct reply/reference to an anchor.
- Tier 3: local context around Tier 1 or Tier 2 candidates.
- Tier 4: all remaining messages inside the declared scope.

Every in-scope message gets a tier. Automatic tiering never sets `human_reviewed` or `approved_public`. A future review interface can add separate decisions without rewriting the original ledger.

## Private/public boundary

Case directories contain private derived data and must stay outside the source repository. The project ignores `cases/` as defense in depth. `export-slides` produces a private production manifest only. A public release pipeline requires a separate allowlist and hash-bound human approval and is intentionally absent from this vertical slice.

## Relationship to Thought Reconstruction

The intended long-term home is the existing Thought Reconstruction application, which already models source evidence, evolving positions and corrections. This small project makes the nonfiction ingestion and slide contract runnable while that checkout is repaired and the module is integrated. It uses only Python’s standard library and keeps its schema deliberately explicit for migration.

See [PROJECT-DESIGN-SPEC.md](PROJECT-DESIGN-SPEC.md) for the full product contract.
