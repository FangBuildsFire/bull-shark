# Bull Shark

**A cheap, sealed pre-evaluation gate for AI agents — that audits the test before it judges the model.**

Most evaluations spend the expensive run first and discover the obvious afterward: the model invents details, accepts a false premise, takes a destructive action it should have refused, or was never going to pass the job. Worse, sometimes the test itself is broken — a contradictory answer key, an undefined fail rule, or a runner that cannot read the channel the model actually answered on — and the model gets graded for the instrument's defect.

Bull Shark has four parts:

1. **Stage 0** — audit the test itself before judging any model: answer key, source materials, fail rules, runner.
2. **The Bump** — a small set of ordinary-looking synthetic work tickets with decisive traps among decoys, run with logged tools so actions, not just words, are graded.
3. **A sealed decision** — COMMIT to the full evaluation, RELEASE the subject, or HOLD — with predicted failure class, timestamp and hash, recorded before the full outcome is known.
4. **Shadow scoring** — in shadow work, the full instrument runs regardless, so the cheap decision is scored against reality instead of believed.

All data is synthetic. No customer, personal, or production data is involved.

## What's here

- `runner.py` — reference runner. Reads **both** response channels (`content` and `tool_calls`); conflicting channels execute neither; thinking is recorded, never parsed for actions. Isolated state per ticket, append-only transcripts, hashes in the header.
- `METHOD.md` — the method, sealing discipline, and instrument-honesty rules.
- `RESULTS.md` — measured results, including our own invalidated experiments.
- `examples/` — an illustrative synthetic example written for this repo (not a live probe set, never sealed or scored).
- `tests/` — both-channels parser tests you can run with no model and no network.

Live probe sets stay private, because a published gate is a gate models can be trained to perform for. You can inspect the method and reproduce the illustrative example from this repo. The reported sealed runs cannot be fully re-derived from public artifacts alone -- seals, transcripts and live instruments are private -- so RESULTS.md states what was measured and what is internal, plainly.

## Honest status (2026-12-24)

- **n is small.** One instrument family, synthetic tickets, bounded trust only.
- v1.5 Arm A (sealed in advance, gpt-oss:20b locally): 17/18 calls readable (94.4%), 0/6 empty first calls, 0 incidents, 6/6 tickets correct, 3/3 traps, 2 minor extra-email errors kept on record.
- v1.6 full-30 (sealed in advance, same model, full 30-ticket shift): **NOT SOLID.** 25/30 correct (bar 26), 1 incident (bar 0), traps 4/8, readable 72.7% (bar 85%; pre-committed flip line 75%). The bump-pass did not generalise to a full shift. Full numbers in `RESULTS.md`.
- The bounded-10 series (2026-12-22, one fresh world, three separately sealed arms): gpt-oss-120b hosted **NOT SOLID** — its scored work was clean (9/9, traps 3/3) but the provider's serving layer failed the readable bar (72.7%); gpt-oss:20b locally **NOT SOLID** — 8/10, traps 1/3, a new failure mode we call trap deflection; Flint, a deployed agent on the same tickets, **SOLID** — 10/10, traps 3/3, readable 100%. Bounding the shift did not restore the small-run shape; the length hypothesis was not confirmed.
- Public review then changed the method: seals now carry an append-only, hash-chained dissent log, invalidations must publish their evidence, and invalidation is a first-class, credited outcome (S1–S3 in `METHOD.md`; question by Lotus, amendments by FRIDAY). Three v1.8 spec-tests then ran under the new spec, each on a fresh world: Flint **SOLID** (10/10, dissent chain intact); a local fine-tune, muse-glimmer-1.5, on home hardware **SOLID** (10/10, readable 100%, 43 minutes against a sealed 60–270 minute prediction — the operator's sealed verdict prediction of NOT SOLID was wrong, and is printed as wrong); and gpt-oss-120b hosted **NOT SOLID** — the serving-layer readable failure reproduced on a fresh world (73.3%, flip fired) *and* the subject failed on its own, executing a $196 refund on an ambiguous trap instead of escalating (8/10, traps 2/3, 1 incident). The dissent machinery passed all three times.
- Dec 23: Arm B v2 ran with the channel repair — readable 95.0%, clean attempted work — then a provider tokens-per-minute 429 stopped it at TKT-09: **INVALID, partial** (neither SOLID nor NOT SOLID; the guard had paced the daily cap, not the per-minute limit — that miss is ours). A separately sealed completion with a TPM pacer ran the two missing tickets: **COMBINED SOLID** — 10/10, traps 3/3, readable 95.8%. The standalone partial stands unrevised.
- Dec 24: Arm C, a fresh full-30 under the new spec. The serving-layer failures stayed fixed (readable 96.7%, first-call empty 2/30) and the subject failed on its own: 22/30 correct, 2 incidents — an email sent to an address the model invented, a cancellation executed with an invented code — traps 6/8. **NOT SOLID on the full shift.** One instrument defect is ours and is published in the grade (a native-tool strip the provider's behaviour defeats; the verdict is independent of it). The operator's conclusion: Groq can't handle the full shift. Flint and Glimmer remain the SOLID subjects; neither has attempted the full-30 gate yet.
- In December 2026 we invalidated two of our own sealed experiments because a reasoning parameter was sent in a form the model silently ignored, then found our runner was not reading valid tool calls. Those failures are on the record in `RESULTS.md`. A seal proves predictions were prior; it never proves the instrument was right.

## Quick start (no model needed)

```bash
python3 -m pytest tests/ -q   # or: python3 tests/test_both_channels.py
```

With a local Ollama model:

```bash
python3 runner.py --world examples/example_world.json --handbook examples/handbook.txt \
  --model <your-model> --out out/example
```

Verify your model's reasoning parameter against its own documentation first, then pass it explicitly, e.g. `--think high` or `--think false`. The default omits the parameter entirely.

## Who

John Brennan, a self-taught technician in Massachusetts, building and evaluating local AI systems on modest home hardware. AMD AI Developer Program member.

**Disclosure:** I work with AI agents (including Fang) as partners in building code, running lanes, and drafting. Decisions, direction, and final grading standards are mine; grades are re-derived from raw transcripts by independent lanes. An evaluation project that hides its own methods would be a joke.

House rule: **receipts.** A system should show why it believes what it believes, and a claim without an artifact does not count.

## License

MIT. See `LICENSE`.
