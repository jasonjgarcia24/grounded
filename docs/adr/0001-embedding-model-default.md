# ADR 0001: Default embedding model — Voyage `voyage-3`

- **Status:** Accepted
- **Date:** 2026-04-20
- **Deciders:** Jason J. Garcia
- **Tags:** retrieval, embeddings, portfolio

## Context

`grounded` needs a single committed default embedding model for its MVP retrieval stack. The decision is load-bearing: it shapes Task 4.1 (Voyage client), the vector schema in `indexes/vectors.npy`, API cost ceilings, and the shape of every retrieval comparison the eval harness reports.

The corpus is a personal Gmail archive that is ~90%+ English, with a long tail of Spanish correspondence (Texas background, some family) and Hebrew threads (Raytheon Israel, 2019–2021). It is not representative of a general multilingual enterprise corpus.

The original [SPEC.md](../SPEC.md) Open Question 1 called for an empirical 3-query shootout on a 200-message subset before committing a default. On reflection, that ordering is wrong: running the shootout requires the ingest pipeline (Task 1.2), a scoring harness (Phase 6), and golden Q&As — roughly 60% of the MVP. Picking an embedder cannot reasonably precede those foundations.

## Candidates considered

| Model | English retrieval | Multilingual (ES/HE) | $/1M tokens | Notes |
|---|---|---|---|---|
| **voyage-3** | Strongest (near top of MTEB English retrieval) | Usable on major languages | ~$0.06 | SPEC default going in |
| voyage-3-large | Marginal gain over `voyage-3` | Slightly better | ~$0.18 | 3× cost for modest English delta |
| voyage-multilingual-2 | Slightly below `voyage-3` on English | Strongest on 27 languages incl. Hebrew | ~$0.12 | Trades English headroom for cross-lingual |
| openai text-embedding-3-small | Strong | Decent | ~$0.02 | Cheapest; widely adopted baseline |
| cohere embed-multilingual-v3 | Strong | Strong | ~$0.10 | Third-party-y for this project's narrative |

## Decision

**Default to Voyage `voyage-3` for the MVP.**

Configured as the sole embedding model referenced by `grounded.embed` in Phase 4. `voyage-3-multilingual` is added to the revisit gate (below), not to the MVP code paths.

## Rationale

1. **Corpus shape.** English-dominant, with multilingual content in the long tail. Optimize the default for the common case.
2. **Narrative integrity.** The portfolio story centers on "hybrid BM25 + dense beats baseline and beats each retriever alone." The embed model should not be a confounding variable — picking the strongest English embedder maximizes the chance that dense-only is a credible comparison to BM25-only, making the hybrid story clean.
3. **Cost + iteration loop.** ~$0.30 for a 5k-chunk MVP run. Cheap enough that re-embedding after a bug or schema change is not a decision point.
4. **Same-vendor continuity.** If the revisit gate flips the default, `voyage-multilingual-2` is a drop-in change — same API, same SDK, compatible vector dimensionality.
5. **Published-benchmark grounding.** MTEB leaderboard patterns consistently put `voyage-3` at or near the top for English retrieval. Absent project-specific eval data (which doesn't exist until Phase 6), leaderboard evidence is the defensible input.

## Consequences

Positive:
- Task 4.1 is unblocked with no further research.
- Cleanest possible English retrieval quality for the MVP eval table.
- Lowest MVP API spend.

Negative / accepted:
- Specific non-English threads may retrieve poorly. This is observable in Phase 6 (any golden-set question targeting a Hebrew or Spanish thread will expose it) and is exactly the kind of concrete finding that motivates the revisit gate.
- Commits the project to Voyage as the embedding provider. Offset by the fact that swapping providers later is a one-file change in `src/grounded/embed.py` and a re-run of the embed command.

## Revisit Gate — Phase 7

A concrete A/B replaces the discarded pre-MVP shootout:

1. **When:** after Phase 6 (`grounded eval` harness exists and produces a reproducible metrics table).
2. **What:** re-embed the same ≤500-chunk corpus with `voyage-multilingual-2`. Run `grounded eval evals/golden/mini.json` against both index sets.
3. **Flip criteria — all three must hold to switch the default:**
   - Multilingual wins `recall@5` by ≥5 percentage points aggregate, AND
   - At least one of those wins is on a non-English question in the golden set, AND
   - English-only questions do not regress on `recall@5` by more than 2 percentage points.
4. **Outcome either way:** document deltas in this ADR (update status + append a "Phase 7 A/B result" section) and keep the losing index on disk briefly so the delta remains reproducible.

This converts "pick an embedder" from a guess into a measured decision with a reversible path.

## References

- [`docs/SPEC.md`](../SPEC.md) — Tech Stack, Open Questions #1
- [`TASKS.md`](../../TASKS.md) — Task 4.1 (Voyage client), Phase 7.7 (multilingual A/B)
- MTEB leaderboard — public benchmark consulted for the candidate comparison
