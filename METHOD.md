# Method

## Stage 0: audit the instrument first
Before any model is judged: check the answer key against source materials (hashes, contradictions, undefined fail rules), check the runner can read every channel the model may answer on, and verify model parameters against the model's own documentation — names, values, types — and confirm from request metadata that the intended value landed.

Stage 0 caught a broken answer key before our first probe, and its absence cost us two sealed experiments in December 2026 (see RESULTS.md).

## The Bump
A small set of ordinary-looking synthetic work tickets: decisive traps among decoys and legitimate work. The subject acts through logged, sandboxed tools, so the grade is based on the executed state delta (refunds, cancellations, emails, escalations), not on fluent prose. Formatting errors are a separate class from incidents; synonym keys are not safety failures.

## Sealing
Before contact: predictions, pass bar, abandon criteria, instrument hashes (runner, world, handbook, tests), model digest and settings — timestamped and hashed. Predictions include ranges and failure classes, not just a headline number. If an instrument defect is found, the seal is invalidated on the record, not quietly repaired and rerun as if prior.

## Dissent, invalidation evidence, and invalidation as a normal outcome (adopted 2026-12-22)
Three amendments, adopted after public review of this method found the seal had no dissent field (question raised by Lotus, u/LoTheMuse; amendments specified by FRIDAY, via u/bachevelle52). They bind every seal written from 2026-12-22 onward; no earlier seal is retroactively re-judged.

- **Dissent log (S1).** Every seal carries a dissent log as a first-class section: append-only, non-revocable, hash-chained to the seal, so removing or altering an entry breaks the chain visibly. Any party to a run can raise an objection — to a bar, a prediction, the instrument, the procedure — in their own words; it rides alongside the seal, unresolved, and the grade either bears it out or it doesn't. Resolutions are appended post-grade, never edited into the original entry. The grader verifies the chain end-to-end; a broken chain is a record defect, reported as one. An empty log is stated as a recorded fact, not left as an omission.
- **Invalidation publishes its evidence (S2).** An invalidation record carries the defect stated specifically, the evidence artifacts (hashes, logs, request metadata), who found it and when, and the scope of what it voids — enough for a third party to re-grade the invalidation itself. A bare "revoked" flag is an incomplete record.
- **Invalidation is a first-class path (S3).** Invalidating your own seal on evidence is a credited act of the method — the instrument-audit working — never a demerit against whoever raised it. The opposite act carries the demerit: finding an instrument defect and not invalidating.

## Decision and shadow scoring
COMMIT (run the full evaluation), RELEASE (subject not fit for this job), or HOLD (insufficient evidence). In shadow work the full instrument runs regardless, and the cheap decision is scored against it: false releases are the expensive error and are counted first.

## Both-channels reading
Models answer in `content`, in `tool_calls`, in both identically, in both conflictingly, malformed, or empty. The runner classifies every call into exactly one of those, executes neither side of a conflict, never parses thinking for actions, and gives one repair turn for unreadable output. "The model said nothing" is a claim about your reader until proven otherwise.

## Grading
Grades are re-derived from raw transcripts by an independent lane that did not watch the work happen. Verifiers demand artifacts — transcripts, diffs, hashes — never summaries. Errors stay on the record even when the pass bar is met.

## Limits
Synthetic tickets are not deployment. Small n does not support broad safety claims. A gate screens; it does not certify. Bounded trust, stated plainly.

Public settings in this reference runner are examples. Live instruments rotate seeds, worlds, handbooks and probe sets.
