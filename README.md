# grounded

A from-scratch Retrieval-Augmented Generation (RAG) system for personal work corpora, built to understand retrieval internals — not to wire up a framework.

**Status:** pre-MVP. See [`docs/SPEC.md`](docs/SPEC.md) for the v1 target and [`TASKS.md`](TASKS.md) for current work.

## Why this exists

Enterprise "Work AI" platforms like [Glean](https://www.glean.com/) index everything a knowledge worker touches — email, docs, tickets, chat — and answer questions with citations, respecting permissions. Most hobby reproductions wire together LangChain + a vector database and call it done.

`grounded` takes the opposite approach: **implement the core retrieval stack from primitives** — chunking, BM25, dense embeddings, hybrid fusion, cross-encoder re-ranking, and an eval harness — using only NumPy, SQLite, and a handful of API clients. The goal is understanding every line, measuring every change, and producing a RAG system that can be explained end-to-end without hand-waving.

## Design tenets

1. **No retrieval framework.** No LangChain, no LlamaIndex. Libraries for embeddings (Voyage/OpenAI), generation (Claude), and math (NumPy) only.
2. **Eval-first.** A golden Q&A set and retrieval metrics exist before the first "real" feature lands.
3. **Citations are non-negotiable.** Every generated answer links back to specific chunk IDs.
4. **Incremental scope.** MVP indexes one corpus (Gmail). Additional connectors are deferred to labeled follow-on phases.

## Status at a glance

| Component | Status |
|---|---|
| Ingest (Gmail Takeout mbox) | 🔲 planned |
| Chunking (thread → message → window) | 🔲 planned |
| Dense embeddings (Voyage) | 🔲 planned |
| BM25 from-scratch | 🔲 planned |
| Hybrid retrieval (RRF) | 🔲 planned |
| Cross-encoder re-ranking | 🔲 planned |
| Answer generation (Claude, with citations) | 🔲 planned |
| Eval harness (recall@k, MRR, faithfulness) | 🔲 planned |

## License

[MIT](LICENSE).
