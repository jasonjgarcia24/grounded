# Spec: `grounded` — RAG From Scratch

*Source of truth for the v1 MVP. Upstream direction and discarded variants live in [`docs/ideas/grounded.md`](ideas/grounded.md).*

## Objective

Build a command-line Retrieval-Augmented Generation (RAG) system over a personal Gmail corpus that produces grounded, citation-bearing answers — implemented from primitives (NumPy, SQLite, stdlib) rather than framework glue.

**User:** Jason (owner) — for daily Q&A against his own mail. Interview reviewers — as a portfolio artifact demonstrating retrieval internals and evaluation methodology.

**Success — v1 private MVP:** the four-sentence version of "done":
1. `grounded ask "<question>"` returns a Claude-generated answer with inline `[chunk_id]` citations against the user's Gmail Takeout mbox.
2. The retrieval stack is hybrid dense (Voyage) + sparse (from-scratch BM25) fused by Reciprocal Rank Fusion (RRF).
3. An eval harness scores recall@k and MRR on a 10-question golden set, and the hybrid stack measurably beats a documented zero-RAG baseline.
4. The entire pipeline runs on a ≤5k-message corpus in under 5 minutes of wall time and under $1 of API spend, with zero third-party RAG frameworks in the dependency tree.

**Success — portfolio-v1 polish tier (+3–6 hrs after MVP):** public repo with design doc, architecture diagram, worked example screenshots, LLM-judged faithfulness scoring, and cross-encoder re-ranking.

## Tech Stack

| Layer | Choice | Version | Notes |
|---|---|---|---|
| Language | Python | 3.11+ | Match `.python-version` |
| Env/packaging | uv | latest | `pyproject.toml`-native, fast |
| Retrieval math | NumPy | ≥1.26 | Dense + BM25 impl |
| Storage | SQLite | stdlib | Chunk metadata, joins |
| Vectors | NumPy `.npy` | — | Memory-mapped on load |
| Embeddings | Voyage (direct HTTP via `httpx`) | `voyage-3` | Committed default per [ADR 0001](adr/0001-embedding-model-default.md); SDK skipped per [ADR 0002](adr/0002-voyage-direct-http.md); `voyage-multilingual-2` A/B in Phase 7 |
| Generation | Anthropic | `claude-sonnet-4-6` | Opus opt-in via `--model` |
| Re-rank (polish tier) | Voyage rerank or `bge-reranker-base` | — | Undecided, see Open Questions |
| Tests | pytest | ≥8 | |
| Lint/format | ruff | latest | |
| CLI | typer *or* argparse | — | Decide at build time; start stdlib |

**Forbidden dependencies:** `langchain`, `langchain-*`, `llama-index`, `haystack`, `semantic-kernel`, `chromadb`, `pinecone-client`, `weaviate-client`. Enforced via `pyproject.toml` + CI grep.

## Commands

```bash
# Setup (one-time)
uv sync                                   # install deps from pyproject.toml
cp .env.example .env && $EDITOR .env      # fill in API keys

# Pipeline
grounded ingest data/mail.mbox            # mbox → SQLite chunks (strip quotes/signatures)
grounded embed                            # batched Voyage calls → indexes/vectors.npy
grounded index                            # build BM25 inverted index
grounded ask "who did I email about X?"   # hybrid retrieve + Claude answer w/ citations
grounded baseline "<question>"            # zero-RAG: keyword search + stuff into Claude context
grounded eval evals/golden/v1.json        # run full eval harness, print metrics table

# Dev
pytest                                    # unit + integration tests
pytest -k retrieve                        # focused runs
ruff check .                              # lint
ruff format .                             # format
uv run python -m grounded.bench ingest    # optional perf probes
```

A top-level `grounded` console script is defined in `pyproject.toml` and resolves to `grounded.__main__:main`.

## Project Structure

```
grounded/
├── src/grounded/
│   ├── __init__.py
│   ├── __main__.py         # CLI dispatch
│   ├── ingest.py           # mbox parse → normalized messages
│   ├── chunk.py            # thread → message → windowed chunks; quote/signature stripping
│   ├── store.py            # SQLite schema + chunk/thread persistence
│   ├── embed.py            # Voyage client, batching, rate-limiting, checkpointing
│   ├── bm25.py             # inverted index + canonical BM25 scoring (no external dep)
│   ├── retrieve.py         # dense + sparse + RRF fusion
│   ├── generate.py         # Claude prompt, citation enforcement, JSON-shaped output
│   ├── baseline.py         # zero-RAG: keyword → stuff-into-context
│   └── eval.py             # golden-set runner; recall@k, MRR, (polish) faithfulness
├── tests/                  # pytest; fixtures/ holds a tiny synthetic mbox
├── data/                   # gitignored — raw mbox, Takeout extracts
├── indexes/                # gitignored — SQLite + vectors + BM25 posting lists
├── evals/
│   ├── golden/             # sanitized Q&A sets (committable; personal.json gitignored)
│   └── runs/               # gitignored — per-run metric JSON
├── docs/
│   ├── SPEC.md             # this file
│   ├── ideas/grounded.md   # upstream idea-refine one-pager
│   └── adr/                # Architecture Decision Records
├── pyproject.toml
├── README.md
├── TASKS.md                # produced via planning-and-task-breakdown
└── LICENSE
```

## Code Style

One example beats a style guide. This is the target:

```python
# src/grounded/bm25.py
"""BM25 scoring from scratch — reference implementation, not performance-tuned."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass

K1 = 1.5
B = 0.75


@dataclass(slots=True, frozen=True)
class BM25Index:
    doc_freq: dict[str, int]
    doc_lens: list[int]
    postings: dict[str, list[tuple[int, int]]]  # term -> [(doc_id, tf), ...]
    n_docs: int
    avg_doc_len: float

    def score(self, query_terms: list[str], doc_id: int) -> float:
        doc_len = self.doc_lens[doc_id]
        length_norm = 1 - B + B * (doc_len / self.avg_doc_len)
        total = 0.0
        for term in query_terms:
            postings = self.postings.get(term)
            if not postings:
                continue
            tf = next((f for d, f in postings if d == doc_id), 0)
            if tf == 0:
                continue
            df = self.doc_freq[term]
            idf = math.log((self.n_docs - df + 0.5) / (df + 0.5) + 1)
            total += idf * (tf * (K1 + 1)) / (tf + K1 * length_norm)
        return total
```

Conventions:
- `from __future__ import annotations` everywhere
- Type hints on every public function signature; `mypy` not required for MVP but annotations aren't optional
- `@dataclass(slots=True, frozen=True)` for value types
- Short module docstring stating the module's one job; no function-level docstrings unless the *why* is non-obvious
- `snake_case` for modules and functions; `PascalCase` for classes and dataclasses
- No comments narrating what the code does; comments only when the reason is not obvious from the code
- Ruff defaults with line length 100

## Testing Strategy

- **Framework:** pytest 8+. Tests under `tests/` mirroring `src/grounded/` (`tests/test_bm25.py`, etc.).
- **Fixtures:** one tiny synthetic mbox (`tests/fixtures/mini.mbox`, ~15 messages hand-authored) plus a 5-chunk golden set. Covers multipart, quoted replies, HTML body, attachment, non-ASCII.
- **Levels:**
  - *Unit:* one module per test file. Pure-function modules (`chunk`, `bm25`, `retrieve` fusion math) get the heaviest coverage.
  - *Integration:* one end-to-end test that runs ingest → embed (mocked Voyage) → index → ask (mocked Claude) on `mini.mbox`.
- **No network in tests.** API clients are dependency-injected; tests pass fakes. A `@pytest.mark.live` marker is reserved for manual/opt-in runs against real APIs, default-skipped.
- **Coverage target:** none enforced for MVP — discipline over percentage. The BM25 math and RRF fusion must have numerical regression tests with hand-computed expected values.

## Boundaries

**Always:**
- Strip quoted replies and common signature patterns before chunking. Quoted text duplicates context and poisons retrieval.
- Batch embed calls and checkpoint after every batch to `indexes/embed.checkpoint.json`. A crashed run resumes; it never re-bills from zero.
- Log mbox paths and chunk counts — never log chunk *content* at INFO. DEBUG may log content locally; CI logs must not.
- Run `ruff check` and `pytest` before every commit. A failing suite does not get committed.
- Treat `evals/golden/*.json` as test assets: if the hybrid stack regresses against a committed golden result, that's a P0 bug.

**Ask first:**
- Adding an external dependency beyond the stack above.
- Changing the SQLite schema once the MVP lands (will break existing indexes).
- Disabling anything in `.gitignore`.
- Increasing the embed budget above ~5k chunks per run.
- Swapping default models (Voyage → OpenAI, Sonnet → Opus) as the committed default.

**Never:**
- Commit `data/`, `indexes/`, `evals/runs/`, `*.personal.json`, or any real mbox / email content.
- Introduce `langchain`, `llama-index`, `haystack`, or any "RAG framework" package. This project's reason for existing is the from-scratch constraint.
- Make live network calls from the default test run.
- Store API keys outside `.env` / environment variables.
- Commit screenshots that include personal email content. Use the synthetic fixture for any public imagery.

## Success Criteria (testable)

MVP:
- [ ] `grounded ingest data/mail.mbox` on a ≤5k-message corpus completes in ≤2 min and populates `indexes/grounded.sqlite` with non-zero `chunks` and `threads` rows.
- [ ] `grounded embed` resumes from checkpoint after a forced mid-run kill; total API spend per full run ≤$1.
- [ ] `grounded ask "<q>"` emits a Claude answer that cites at least one `[chunk_id:N]` referring to a real row; no answer without at least one valid citation.
- [ ] `grounded baseline "<q>"` runs without touching the embed index and returns an answer over ≥1 keyword-matched thread.
- [ ] `grounded eval evals/golden/v1.json` prints a table with `recall@5, recall@10, MRR` for: (a) hybrid, (b) dense-only, (c) BM25-only, (d) zero-RAG baseline. Hybrid beats every other row on recall@5.
- [ ] `pytest` passes with zero live-network dependencies.
- [ ] `ruff check` passes clean.
- [ ] `pyproject.toml` contains no forbidden dependencies; `grep -E 'langchain|llama[_-]index|haystack' pyproject.toml uv.lock` returns nothing.

Portfolio polish tier:
- [ ] README includes an architecture diagram (ASCII or image) and a worked example showing the same question through baseline vs. hybrid.
- [ ] At least one ADR under `docs/adr/` documenting the no-framework decision.
- [ ] Cross-encoder re-ranking added as an optional stage with a measured delta vs. un-reranked hybrid in the eval table.
- [ ] LLM-as-judge faithfulness metric implemented and reported.
- [ ] Public repo pushed with a committable synthetic fixture sufficient to run `grounded eval` against a tiny committed golden set.

## Open Questions

1. ~~Embedding model for a multilingual-ish mailbox~~ — **Resolved 2026-04-20** in [ADR 0001](adr/0001-embedding-model-default.md). Default: Voyage `voyage-3`. A `voyage-multilingual-2` A/B is scheduled for Phase 7 with an explicit flip gate documented in the ADR.
2. **Re-ranking placement** — MVP table or polish tier? Default: polish tier, but willing to pull in if MVP hybrid recall@5 is embarrassingly below a published hybrid-RAG baseline.
3. **Sensitive-thread filtering** — Meta separation docs, medical, severance. Default plan: a `.mbox_excludes` config file listing sender and subject regex patterns; messages matching any pattern are dropped pre-chunking. Filter must be applied before text ever reaches a chunk row. Decision needed on whether excludes live in a committed file (patterns only, no content) or gitignored entirely.
4. **Chunk ID stability across re-ingests** — should chunk IDs be deterministic hashes of message-id + offset, or monotonically assigned? Deterministic hashes preserve golden-set references across re-ingests; monotonic is simpler. Default to deterministic.
5. **Public seed corpus** — a tiny synthetic mbox + golden set is needed for the portfolio-v1 polish tier so evaluators can reproduce results. Source: hand-authored, ~30 messages, uses fictional people/projects.
