# Implementation Plan: `grounded` v1 MVP

*Breakdown of [`docs/SPEC.md`](docs/SPEC.md) into ordered, verifiable tasks. Each task is sized for a single focused session (~30–90 min of agent + human time).*

## Overview

Ship a from-scratch RAG pipeline over a Gmail Takeout mbox in ~10 hours of implementation time. Build vertically: a working end-to-end path (ingest → zero-RAG baseline → Claude answer) lands first, then retrieval sophistication is layered on and *measured* against that baseline via the eval harness.

## Architecture Decisions

- **Bottom-up foundations, top-down evaluation.** Store + ingest + CLI skeleton land first so every later phase has something to write into and something to call. The eval harness lands last so the comparison table captures *every* retrieval mode (baseline, BM25-only, dense-only, hybrid).
- **Baseline before sophistication.** The zero-RAG "keyword + stuff into context" path exists before BM25 or embeddings. This forces the rest of the system to justify itself on the eval table, not on vibes.
- **Deterministic chunk IDs.** `chunk_id = sha1(message_id + chunk_offset)[:12]`. Survives re-ingests so golden-set references don't rot.
- **Pure functions at the retrieval layer.** `bm25`, `retrieve`, and the fusion math take data structures in and return ranked lists. Storage/API concerns live at the edges. Makes unit-testing the math trivial.
- **One CLI, subcommand dispatch.** No separate scripts — every pipeline step is `grounded <verb>`.

## Dependency Graph

```
Scaffold (pyproject, CLI skeleton, tests)
    │
    ├── store.py (SQLite schema)
    │       │
    │       ├── ingest.py (mbox → messages)
    │       │       │
    │       │       └── chunk.py (messages → chunks, quote/sig strip)
    │       │               │
    │       │               ├── baseline.py ── generate.py ── `grounded ask --baseline`
    │       │               │                       │
    │       │               ├── bm25.py ───────────┤
    │       │               │                       │
    │       │               └── embed.py ── retrieve.py (dense + RRF) ── `grounded ask` (hybrid)
    │       │                                       │
    │       │                                       └── eval.py (goldens + metrics table)
```

## Task List

### Phase 0: Scaffolding

#### Task 0.1: Initialize Python project + uv workspace ✅ *completed 2026-04-20*
- **Description:** Create `pyproject.toml` with project metadata, dependency pins, ruff + pytest config, and a `grounded` console-script entry point. Initialize `uv` venv.
- **Acceptance:**
  - [x] `uv sync` creates `.venv/` and installs declared deps (anthropic, httpx, numpy, pytest, ruff). *(`voyageai` SDK dropped per [ADR 0002](docs/adr/0002-voyage-direct-http.md) — Voyage called directly via `httpx`.)*
  - [x] `grounded --help` prints a stub help message.
  - [x] `pyproject.toml` + `uv.lock` contain no `langchain|llama[_-]index|haystack` substrings.
- **Verify:**
  - [x] `uv sync && uv run grounded --help` succeeds.
  - [x] `grep -Ei 'langchain|llama[_-]index|haystack' pyproject.toml uv.lock || echo "clean"` prints `clean`.
- **Dependencies:** None.
- **Files:** `pyproject.toml`, `.python-version`, `src/grounded/__init__.py`, `src/grounded/__main__.py`, `uv.lock`.
- **Scope:** S.

#### Task 0.2: CLI skeleton with subcommand dispatch
- **Description:** Stand up `argparse`-based subcommand routing for `ingest`, `embed`, `index`, `ask`, `baseline`, `eval`. Each subcommand prints a "not yet implemented" stub and exits 0. Establishes the integration surface every later task hooks into.
- **Acceptance:**
  - [ ] All six subcommands are listed under `grounded --help`.
  - [ ] `grounded ingest /dev/null` exits 0 with a stub message to stdout.
  - [ ] Each handler lives in its own module and is imported lazily.
- **Verify:**
  - [ ] `pytest tests/test_cli.py` (snapshot test of `--help` output).
- **Dependencies:** 0.1.
- **Files:** `src/grounded/__main__.py`, `tests/test_cli.py`.
- **Scope:** S.

#### Task 0.3: Synthetic test-fixture mbox + pytest wiring
- **Description:** Hand-author `tests/fixtures/mini.mbox` (~15 messages: multipart, quoted reply chain, HTML body, non-ASCII, attachment stub). Commit it. Add a `conftest.py` fixture `mini_mbox_path`.
- **Acceptance:**
  - [ ] `mini.mbox` parses with `mailbox.mbox(...)` in a smoke test.
  - [ ] Fixture messages include: one thread of ≥3 replies, one HTML-only, one with a Spanish or Hebrew subject line, one with an attachment MIME part.
  - [ ] No personal data in the fixture.
- **Verify:**
  - [ ] `pytest tests/test_fixtures.py`.
- **Dependencies:** 0.1.
- **Files:** `tests/fixtures/mini.mbox`, `tests/conftest.py`, `tests/test_fixtures.py`.
- **Scope:** S.

### Checkpoint — Scaffolding
- [ ] `uv sync` + `grounded --help` + `pytest` all green.
- [ ] Forbidden-deps grep clean.
- [ ] Repo is installable and testable by a fresh clone.

---

### Phase 1: Ingest Pipeline (Vertical slice — messages land in storage)

#### Task 1.1: SQLite store schema + migrations
- **Description:** Define `threads`, `messages`, `chunks` tables with foreign keys and useful indexes (subject, from, sent_at, message_id). Implement an idempotent `init_schema(conn)` and a `connect()` helper pointing at `indexes/grounded.sqlite`. Deterministic chunk-ID helper lives here.
- **Acceptance:**
  - [ ] `grounded.store.connect()` creates the sqlite file if missing and applies schema.
  - [ ] Re-running on an existing DB is a no-op.
  - [ ] `chunk_id(message_id, offset)` returns a stable 12-char hex.
- **Verify:**
  - [ ] `pytest tests/test_store.py` (schema round-trip + idempotency test).
- **Review:** code-reviewer (schema decisions shape everything downstream).
- **Dependencies:** 0.1.
- **Files:** `src/grounded/store.py`, `tests/test_store.py`.
- **Scope:** M.

#### Task 1.2: mbox → normalized message rows
- **Description:** Parse a Takeout `.mbox` via `mailbox.mbox`. Extract `message_id`, `thread_id` (from `In-Reply-To` / `References` headers), `from`, `to`, `subject`, `sent_at`, and best-effort plain-text body (preferring `text/plain`, falling back to HTML → text conversion via `html.parser`). Upsert into `messages`. Respect a `.mbox_excludes` file for skipping sensitive threads.
- **Acceptance:**
  - [ ] `grounded ingest tests/fixtures/mini.mbox` populates `messages` with ≥15 rows, thread assignments stable across runs.
  - [ ] Multipart + HTML-only messages produce a non-empty `body_text`.
  - [ ] A pattern in `.mbox_excludes` matching a subject or sender excludes that message before persistence.
- **Verify:**
  - [ ] `pytest tests/test_ingest.py`.
- **Review:** security-auditor (parsing untrusted input; exclude-list correctness is security-adjacent).
- **Dependencies:** 1.1.
- **Files:** `src/grounded/ingest.py`, `tests/test_ingest.py`, `.mbox_excludes.example`.
- **Scope:** M.

#### Task 1.3: Chunking with quote + signature stripping
- **Description:** For each message, strip quoted replies (lines starting with `>`, "On ... wrote:" blocks) and common signature patterns (`-- \n`). Produce chunks via a sliding window over tokens (~300 tokens, ~50 overlap — deterministic tokenizer, even a whitespace split is fine for MVP). Write `chunks` rows with deterministic IDs.
- **Acceptance:**
  - [ ] Quoted text from a reply chain does not appear verbatim in the latest message's chunks.
  - [ ] A 10k-token message produces ≥30 chunks; each chunk has a valid `chunk_id` and back-reference to `message_id`.
  - [ ] Re-chunking a message produces identical `chunk_id`s.
- **Verify:**
  - [ ] `pytest tests/test_chunk.py` (fixture-based assertions on quote stripping and chunk counts).
- **Review:** test-engineer (chunk strategy correctness isn't obvious; hand-authored fixtures matter).
- **Dependencies:** 1.2.
- **Files:** `src/grounded/chunk.py`, `tests/test_chunk.py`.
- **Scope:** M.

### Checkpoint — Ingest
- [ ] `grounded ingest tests/fixtures/mini.mbox` produces a populated sqlite DB and chunks table.
- [ ] All Phase 0–1 tests pass; `ruff check` clean.
- [ ] Manual: open the sqlite DB, confirm chunk text looks clean (no reply-chain duplication).

---

### Phase 2: Zero-RAG Baseline (First end-to-end `ask`)

#### Task 2.1: Keyword-match baseline retriever
- **Description:** Implement `grounded.baseline.retrieve(query, limit_tokens=120_000)`: tokenize query, fetch messages whose `subject + body` contain any query term (sqlite `LIKE` or `FTS5` — FTS5 preferred), order by `sent_at DESC`, accumulate until the token budget is near Claude's context ceiling.
- **Acceptance:**
  - [ ] Returns a list of `(message_id, body_text)` with total tokens ≤ budget.
  - [ ] Deterministic given same corpus + query.
- **Verify:**
  - [ ] `pytest tests/test_baseline.py`.
- **Dependencies:** 1.3.
- **Files:** `src/grounded/baseline.py`, `tests/test_baseline.py`.
- **Scope:** S.

#### Task 2.2: Claude answer-generation wrapper with citation enforcement
- **Description:** `grounded.generate.answer(question, context_chunks)` builds a prompt that forces inline `[chunk_id:NNNN]` citations, calls Claude (`claude-sonnet-4-6` default), and post-validates that at least one cited ID is in the provided context. Uses the Anthropic SDK; enables prompt caching on the system block for repeated eval runs.
- **Acceptance:**
  - [ ] Answer string contains ≥1 `[chunk_id:…]` reference.
  - [ ] Post-validation rejects hallucinated chunk IDs (returns `RetryNeeded` / raises).
  - [ ] Prompt-cache header is set on the system block.
- **Verify:**
  - [ ] `pytest tests/test_generate.py` with a mocked Anthropic client.
- **Review:** claude-api skill guidance (prompt caching + latest model); code-reviewer (prompt engineering + retry logic).
- **Dependencies:** 0.1.
- **Files:** `src/grounded/generate.py`, `tests/test_generate.py`.
- **Scope:** M.

#### Task 2.3: Wire `grounded ask --baseline` end-to-end
- **Description:** Connect subcommand `ask` with a `--baseline` flag to the keyword retriever + generator. Emit answer to stdout with a footer listing cited chunk IDs and their source message-id + sent-at.
- **Acceptance:**
  - [ ] `grounded ask --baseline "what meetings did I have last week?"` prints an answer with a footer listing ≥1 cited chunk's source.
  - [ ] A question with zero matches exits 0 and says "no matching threads."
- **Verify:**
  - [ ] `pytest tests/test_ask_baseline.py` (mocked Anthropic, real sqlite fixture).
  - [ ] Manual smoke test against `mini.mbox`.
- **Dependencies:** 2.1, 2.2.
- **Files:** `src/grounded/__main__.py`, `tests/test_ask_baseline.py`.
- **Scope:** S.

### Checkpoint — Baseline working
- [ ] `grounded ask --baseline` returns cited answers on the fixture mbox.
- [ ] First end-to-end slice proven; everything after this is quality improvements measured against it.

---

### Phase 3: BM25 Retrieval

#### Task 3.1: BM25 index + scoring from scratch
- **Description:** Build an in-memory inverted index from the `chunks` table (tokenize with a simple regex, lowercase, strip punctuation). Implement canonical BM25 scoring per SPEC.md's reference snippet. Persist the index to `indexes/bm25.pkl` for reuse.
- **Acceptance:**
  - [ ] `grounded index` builds and saves `indexes/bm25.pkl` from the current chunks table.
  - [ ] `BM25Index.score(query_terms, doc_id)` matches hand-computed expected values on a 3-document fixture (numerical regression test).
- **Verify:**
  - [ ] `pytest tests/test_bm25.py` with a hand-computed expected-value test.
- **Review:** test-engineer (math correctness), code-reviewer (this is the "from-scratch" showpiece).
- **Dependencies:** 1.3.
- **Files:** `src/grounded/bm25.py`, `tests/test_bm25.py`.
- **Scope:** M.

#### Task 3.2: `grounded ask --sparse` and retrieve.py skeleton
- **Description:** Create `grounded.retrieve` with `sparse_topk(query, k)` using the BM25 index. Add an `ask --sparse` mode that runs BM25 top-k → generate. Retrieve module is the integration point for dense + hybrid later.
- **Acceptance:**
  - [ ] `grounded ask --sparse "<q>" --k 10` returns an answer citing chunks from BM25 top-10.
  - [ ] Sparse mode is measurably different from baseline on at least one fixture query (hand-verified).
- **Verify:**
  - [ ] `pytest tests/test_retrieve_sparse.py`.
- **Dependencies:** 3.1, 2.2.
- **Files:** `src/grounded/retrieve.py`, `src/grounded/__main__.py`, `tests/test_retrieve_sparse.py`.
- **Scope:** S.

### Checkpoint — Two retrieval paths
- [ ] Baseline + sparse both runnable; outputs differ on fixture.
- [ ] BM25 numerical regression test pinned.

---

### Phase 4: Dense Embeddings

#### Task 4.1: Voyage embed client with batching + checkpointing
- **Description:** `grounded.embed.run(conn)` reads chunks missing an embedding, batches (Voyage limit ~128/req), writes resulting vectors to `indexes/vectors.npy` at sequential slots, writes `(chunk_id, vector_slot)` mapping to a sqlite table, and checkpoints after every batch to `indexes/embed.checkpoint.json`. A killed-and-resumed run never re-bills.
- **Acceptance:**
  - [ ] Fresh run on 100 fixture chunks writes exactly 100 vectors and 100 mappings.
  - [ ] Simulated mid-run kill (test forces exception after batch 2) → next `grounded embed` resumes at batch 3 and final state matches the uninterrupted run.
  - [ ] Logs record chunk counts, never chunk content at INFO.
- **Verify:**
  - [ ] `pytest tests/test_embed.py` (mocked Voyage client + chaos-injection test).
- **Review:** code-reviewer (checkpoint logic is subtle), security-auditor (API key handling, logging).
- **Dependencies:** 1.3.
- **Files:** `src/grounded/embed.py`, `tests/test_embed.py`.
- **Scope:** M.

#### Task 4.2: Dense retrieval + `ask --dense`
- **Description:** Extend `retrieve.py` with `dense_topk(query, k)`: embed the query (single Voyage call), cosine against the loaded `vectors.npy`, return top-k chunk IDs. Wire `ask --dense` mode.
- **Acceptance:**
  - [ ] `grounded ask --dense "<q>"` returns an answer citing chunks from dense top-k.
  - [ ] Cosine similarity on hand-picked pairs matches expected ordering in a regression test.
- **Verify:**
  - [ ] `pytest tests/test_retrieve_dense.py`.
- **Dependencies:** 4.1, 2.2.
- **Files:** `src/grounded/retrieve.py`, `src/grounded/__main__.py`, `tests/test_retrieve_dense.py`.
- **Scope:** S.

### Checkpoint — Three retrieval modes
- [ ] Baseline, sparse, dense all runnable; outputs differ on fixture.
- [ ] Real Voyage run (opt-in, `@pytest.mark.live`) completed once against a small subset to confirm auth + pricing matches estimate.

---

### Phase 5: Hybrid Retrieval

#### Task 5.1: Reciprocal Rank Fusion
- **Description:** Implement RRF over N ranked lists: `score(doc) = Σ 1/(k_rrf + rank_i(doc))` with `k_rrf=60`. Pure function in `retrieve.py`. Hand-computed regression test.
- **Acceptance:**
  - [ ] `rrf([ranked_a, ranked_b], k=60)` returns expected fused ordering for a hand-computed 5-doc case.
  - [ ] Monotonic: if a doc appears higher in both lists, it cannot rank lower in the fused output.
- **Verify:**
  - [ ] `pytest tests/test_rrf.py`.
- **Review:** test-engineer (fusion math).
- **Dependencies:** 3.2, 4.2.
- **Files:** `src/grounded/retrieve.py`, `tests/test_rrf.py`.
- **Scope:** S.

#### Task 5.2: Default `grounded ask` = hybrid
- **Description:** Make hybrid (BM25 top-k ⊕ dense top-k → RRF → top-k') the default mode. `--baseline`, `--sparse`, `--dense` remain as explicit overrides. Tune `k` (per-retriever depth) and `top_k_final` (fused depth fed to Claude) from config.
- **Acceptance:**
  - [ ] `grounded ask "<q>"` (no flag) runs hybrid.
  - [ ] Answer cites chunks drawn from the fused top-k.
  - [ ] Config values (`k_sparse=50, k_dense=50, top_k_final=10`) documented in README.
- **Verify:**
  - [ ] `pytest tests/test_ask_hybrid.py`.
- **Dependencies:** 5.1.
- **Files:** `src/grounded/__main__.py`, `src/grounded/retrieve.py`, `tests/test_ask_hybrid.py`, `README.md`.
- **Scope:** S.

### Checkpoint — Full retrieval stack
- [ ] Four modes (baseline, sparse, dense, hybrid) all runnable and all tested.
- [ ] Manual: fixture question that is better answered by dense than BM25 confirms hybrid captures it.

---

### Phase 6: Eval Harness

#### Task 6.1: Golden Q&A format + loader
- **Description:** Define JSON schema: `[{ "id": str, "question": str, "expected_chunks": [str], "expected_answer_substring": str | None, "notes": str | None }]`. Ship `evals/golden/mini.json` (5 Q&As against `mini.mbox`) committed as a public asset. User's personal golden set at `evals/golden/personal.json` is gitignored.
- **Acceptance:**
  - [ ] `grounded.eval.load(path)` validates schema and returns typed records.
  - [ ] `evals/golden/mini.json` covers: one BM25-favorable question, one dense-favorable question, one multi-hop question, one date-sensitive question, one "no good answer" negative case.
- **Verify:**
  - [ ] `pytest tests/test_eval_loader.py`.
- **Dependencies:** 0.3.
- **Files:** `src/grounded/eval.py`, `evals/golden/mini.json`, `tests/test_eval_loader.py`.
- **Scope:** S.

#### Task 6.2: Retrieval metrics — recall@k, MRR
- **Description:** Implement `recall_at_k(ranked_chunk_ids, expected)` and `mean_reciprocal_rank(...)` as pure functions. Hand-computed regression tests for both.
- **Acceptance:**
  - [ ] `recall@5` on a curated case matches hand-computed value.
  - [ ] MRR on a curated case matches hand-computed value.
- **Verify:**
  - [ ] `pytest tests/test_metrics.py`.
- **Review:** test-engineer.
- **Dependencies:** 6.1.
- **Files:** `src/grounded/eval.py`, `tests/test_metrics.py`.
- **Scope:** S.

#### Task 6.3: `grounded eval` comparison-table runner
- **Description:** Run the golden set against each mode (baseline, sparse, dense, hybrid). Compute recall@5, recall@10, MRR per mode. Write per-run JSON to `evals/runs/<timestamp>.json` (gitignored). Print a markdown table to stdout. Assert that hybrid beats every other mode on `recall@5` for the committed `mini.json` — failure is a non-zero exit code (eventual CI gate).
- **Acceptance:**
  - [ ] `grounded eval evals/golden/mini.json` prints a 4-row × 3-column table.
  - [ ] Hybrid ≥ dense and hybrid ≥ sparse on recall@5; exits non-zero otherwise.
  - [ ] Run artifact JSON contains per-question breakdown, not just aggregates.
- **Verify:**
  - [ ] `pytest tests/test_eval_runner.py` (mocked API calls).
  - [ ] Manual: `grounded eval evals/golden/mini.json` prints a clean table.
- **Review:** code-reviewer (this is the repo's centerpiece; it gets read).
- **Dependencies:** 6.2, 5.2.
- **Files:** `src/grounded/eval.py`, `src/grounded/__main__.py`, `tests/test_eval_runner.py`.
- **Scope:** M.

### Checkpoint — MVP complete
- [ ] All six MVP success criteria in SPEC.md check off.
- [ ] `grounded eval evals/golden/mini.json` passes on committed fixture + golden set.
- [ ] `ruff check` + `pytest` clean; no forbidden deps; no network in default tests.
- [ ] README updated with worked example + results table from the fixture eval run.
- [ ] **MVP is demoable.** Stop here, cut a tag (`v0.1.0-mvp`), write interview-story notes.

---

### Phase 7: Polish Tier (post-MVP, +3–6 hrs)

Gated: only start Phase 7 after MVP is tagged and at least one interview-ready story has been drafted from the MVP experience.

- [ ] **7.1** ADR `docs/adr/0001-no-framework.md` documenting the from-scratch decision + tradeoffs.
- [ ] **7.2** Cross-encoder re-rank stage (Voyage rerank API *or* local `bge-reranker-base`). Added to eval table as fifth row. Decision captured in ADR 0002.
- [ ] **7.3** LLM-as-judge faithfulness metric (Claude scores each answer on 1–5 groundedness against its cited chunks). Added to eval artifact JSON.
- [ ] **7.4** README architecture diagram + worked-example GIF or screenshot sequence from the synthetic fixture.
- [ ] **7.5** Expand `evals/golden/mini.json` to 10 Q&As and publish the eval table into the README.
- [ ] **7.6** Optional: GitHub Actions workflow running `ruff` + `pytest` + `grounded eval evals/golden/mini.json` on PR.
- [ ] **7.7** Embedding-model A/B: re-embed ≤500-chunk subset with `voyage-multilingual-2`; run the golden set against both; apply the flip gate in [ADR 0001](docs/adr/0001-embedding-model-default.md); append an "A/B result" section to that ADR regardless of outcome.

### Checkpoint — Portfolio v1
- [ ] Public repo passes CI (if 7.6 shipped).
- [ ] README reads as a standalone artifact — someone landing on it from LinkedIn understands what, why, how, and results.

---

## Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| mbox parsing eats the budget (multipart, encoding, HTML) | High | Timebox 1.2 to 2 hrs. Fallback: cap MVP to `text/plain`-only messages and document the limitation in the README. |
| Voyage rate limits / transient 5xx on bulk embed | Med | Batching + checkpointing is Task 4.1's acceptance criteria. Retry with exponential backoff is in scope. |
| Quoted-reply stripping misses non-English quote headers | Low | Accept imperfection for MVP; add a regression fixture when observed in the real corpus. |
| Tiny golden set (5 Q&As) produces noisy metrics | Med | Document tiny-n limitation in README *and* in the eval artifact; expand to 10 in polish 7.5; never claim the eval as statistically conclusive. |
| Hybrid fails to beat dense/sparse on committed fixture | High — blocks Checkpoint 6 | Tune `k_sparse/k_dense` and `k_rrf` on the fixture *before* committing the eval assertion. Fixture is hand-built; if no tuning works, the fixture is wrong and needs redesign. |
| Accidentally commit `data/` or `indexes/` | High (public repo) | `.gitignore` in place pre-first-commit; pre-commit hook check in 7.6 enforces it in CI. |
| Sensitive-thread filter misses something | High (personal data in embeddings) | Run `grounded ingest --dry-run` reporting *which* messages would be excluded before first real ingest. Manual review the dry-run output. |

## Open Questions

Inherited from `docs/SPEC.md` — resolve before the tasks they block:

- ~~Embed model for multilingual mailbox~~ — **Resolved** in [ADR 0001](docs/adr/0001-embedding-model-default.md): default Voyage `voyage-3`; multilingual A/B scheduled as Phase 7.7.
- **Re-ranking placement** — blocks Phase 7.2. Default: polish tier; revisit if hybrid recall@5 is below a published baseline.
- **Sensitive-thread filtering config location** — blocks Task 1.2. Default: `.mbox_excludes` (patterns only, committable example) + `.mbox_excludes.personal` (gitignored).
- **Deterministic chunk IDs across re-ingests** — resolved in this plan: yes, SHA1-based.
- **Public seed corpus source** — resolved: hand-author `tests/fixtures/mini.mbox` (Task 0.3); same fixture powers `evals/golden/mini.json`.

## Task Summary

| Phase | Tasks | Scope | Est. wall time |
|---|---|---|---|
| 0 — Scaffolding | 0.1–0.3 | S / S / S | 1.5 hr |
| 1 — Ingest | 1.1–1.3 | M / M / M | 3 hr |
| 2 — Baseline | 2.1–2.3 | S / M / S | 1.5 hr |
| 3 — BM25 | 3.1–3.2 | M / S | 1.5 hr |
| 4 — Dense | 4.1–4.2 | M / S | 1.5 hr |
| 5 — Hybrid | 5.1–5.2 | S / S | 1 hr |
| 6 — Eval | 6.1–6.3 | S / S / M | 1.5 hr |
| **MVP total** | 17 tasks | | **~11.5 hr** (+30% buffer → ~15 hr realistic) |
| 7 — Polish | 7.1–7.6 | — | +3–6 hr |
