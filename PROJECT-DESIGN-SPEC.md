# Evidence Chronicle project design

## Intent

Recover a comprehensive chronological account from a person’s messages, notes and recordings while preserving their reasoning, changes of mind, criticism and original evidence. The result should be usable as a sourced nonfiction narrative and as one-message-per-slide production data without requiring the person to repeat the same context in each AI conversation.

## Required future modules

1. Versioned directive reconciliation and stale-output tracking.
2. Discord, conversation, note and transcript adapters with reconciled inventory receipts.
3. Logical-message/version normalization and exact source-span citations.
4. Transparent tiering plus human review queues.
5. Repeated-explanation discovery across recipients without deleting occurrences.
6. Proposal/outcome links with adoption and counterfactual limits.
7. Claim/counterevidence ledger and first-person narrative units.
8. Audio fragment mapping with decode, transcription and listening states.
9. One-message slide production manifest and local preview.
10. Separate allowlisted public candidate, human approval and immutable release bundle.

## Current vertical slice

The current CLI implements case scope, directives, Discord JSON ingestion, source hashing, logical-message deduplication, alternate versions, four editorial tiers, coverage receipts, one-message slide export and integrity verification. It does not claim semantic reconstruction, audio support, public release approval or model-based review.

## Non-negotiable evidence rules

- A message proves that a person sent recorded text, not that every event described in it occurred.
- A proposal, acknowledgment, adoption, implementation and verified result are different states.
- A later related failure does not prove an earlier proposal would have prevented it.
- Counterevidence is eligible for the highest editorial tier.
- Missing evidence is a gap, not evidence that an event did or did not happen.
- Machine processing, rule tiering, model consideration, human reading and public approval have separate counts.
- Raw input bytes are read-only and hash-checked; all writes go to the case directory.

## Public repository boundary

The repository may contain source code, documentation and fictional fixtures. It must never contain private cases, message IDs from a private dispute, source paths, transcripts, approval journals or generated private ledgers. AI participation in development and generated output must be disclosed by the consuming project.
