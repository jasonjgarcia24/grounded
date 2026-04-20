# grounded — ideation one-pager

*Produced via the `idea-refine` skill. Captures the divergent exploration that led to the chosen direction for this repo.*

## Problem Statement

**How Might We** give a working TPM credible, hands-on experience with Glean-class enterprise RAG — indexing messy real-world knowledge (email, docs, tickets, chat), retrieval with permissions and freshness awareness, and grounded answers with citations — without access to Glean itself, in a form that produces genuine interview-ready depth rather than buzzwords?

## Context

- **Owner:** Jason J. Garcia — TPM targeting Senior+ TPM / EPM / Senior Integration Engineer roles at AI-first companies (Anthropic, Deepgram, OpenAI, DeepMind, Cohere) and infra-heavy shops (NVIDIA, Apple, Microsoft).
- **Success criteria (picked in Phase 1):**
  - Portfolio artifact (public GitHub repo + writeup) AND
  - Deep technical learning (implement retrieval internals from primitives, not glue libraries together).
- **Corpus target:** Gmail, Google Drive, local filesystem, and the Linear/Slack/GitHub trio — ultimately. MVP indexes one.
- **Budget shape:** ~10-hour MVP then ongoing side project.
- **Stack:** API-based (Claude for generation, Voyage/OpenAI for embeddings). Local-first for storage (SQLite, NumPy).

## Seven variants considered

Each variant was generated through a different ideation lens (inversion, simplification, audience-shift, 10x, expert-eye). They are intentionally non-overlapping directions, not incremental variations.

### 1. Glean-Lite (the obvious one)
Monorepo with connectors for each source, unified vector index (Qdrant/pgvector), chat UI with citations. Broad surface, clean demo, familiar shape.
- **Strength:** portfolio optics, feature breadth.
- **Weakness:** low learning depth — mostly gluing libraries. Generic interview story at AI-lab loops.

### 2. RAG From Scratch (the chosen direction) ⭐
Single corpus (Gmail). Implement chunking, BM25, dense embeddings, hybrid fusion, cross-encoder re-ranking, and a small eval harness — all from NumPy + SQLite, no LangChain or LlamaIndex.
- **Strength:** every line is explainable in an interview; differentiated signal; fits the "implement, don't wire" tenet.
- **Weakness:** narrower surface area than Glean-Lite; risk of reinventing wheels if not timeboxed.

### 3. Eval-First RAG (the contrarian move)
Invert the normal flow: start with a golden Q&A set (~50 self-authored questions with known answers), then an eval harness that scores retrieval (recall@k, MRR) and generation (faithfulness, citation accuracy). Every subsequent change gets measured.
- **Strength:** exactly the conversation AI-lab interviewers want. Forces rigor.
- **Weakness:** without a baseline system to evaluate, there's nothing to measure on day one.
- **Disposition:** folded into direction #2 as the first deliverable (eval harness ships before the first "real" component).

### 4. Permissions Demo (Glean's actual moat)
Index Gmail + a shared Drive folder. Model two "users" (self, a coworker persona). Show that the same question returns different answers depending on who's asking, with enforcement at query time.
- **Strength:** Glean's real differentiator is ACLs, not retrieval — almost no hobby RAG does this.
- **Weakness:** narrow story; doesn't exercise retrieval internals.
- **Disposition:** candidate for a follow-on phase after the core retrieval stack lands.

### 5. Connector Framework (the engineering reality)
Design a clean connector SDK (shared interface: auth → list → fetch → normalize → emit), ship 3–4 connectors against it. This is what Glean's actual engineering org builds day-to-day.
- **Strength:** best fit for a Senior Integration Engineer framing; "architecture doc" quality artifact.
- **Weakness:** connector plumbing is mostly undifferentiated from what LangChain already ships; educationally thin on retrieval.
- **Disposition:** deferred. Will matter when expanding beyond the single-source MVP.

### 6. Personal Work Graph (10x version)
Extract entities (people, projects, meetings, decisions) across sources, build a queryable graph (SQLite + embeddings on nodes), then RAG on top. Answers questions like "who did I last talk to about eye-tracking ground truth and when."
- **Strength:** distinctive and TPM-flavored.
- **Weakness:** extraction quality + graph schema are separate hard problems; high blow-up risk for a side project.
- **Disposition:** not pursued. Could become a separate project once core RAG is stable.

### 7. 10x-Simpler (the sanity check)
No embeddings. Pull the 30 most recent Gmail threads matching a keyword, stuff them into Claude's 200k context, ask the question. Ship in 90 minutes.
- **Strength:** honest baseline; knowing *when* a vector index earns its keep is a stronger interview answer than defaulting to one.
- **Weakness:** not a project on its own.
- **Disposition:** folded into direction #2 as the zero-RAG baseline the eval harness will compare against.

## Recommended Direction — #2 with #3 and #7 folded in

Direction #2 (RAG From Scratch) wins on both stated outcomes simultaneously. It produces a shareable public artifact *and* it forces real depth in retrieval internals, because the design tenet prohibits the frameworks that normally paper over learning gaps. The usual trap — "portfolio projects optimize for polish over understanding" — is neutralized by the from-scratch constraint.

Directions #3 and #7 don't stand alone but are load-bearing inside #2:

- **#3 becomes the methodology.** The eval harness + golden Q&A set is the *first* deliverable after ingest. No component change lands without a measurable retrieval/generation delta.
- **#7 becomes the baseline.** A "keyword-search + stuff-into-Claude" path is implemented first (couple hours) and stays in the eval harness as the lower bound every future component must beat.

Directions #4 (Permissions) and #5 (Connectors) are labeled as **Phase 2** ambitions — valuable, but only once the core retrieval stack is stable and instrumented.

## Key Assumptions to Validate

- [ ] **A single-corpus (Gmail) project produces enough depth for AI-lab TPM interview stories.** *Test:* after shipping MVP, draft three interview-ready narratives (retrieval quality tradeoffs, eval methodology, failure-mode analysis). If they feel thin, add a second connector.
- [ ] **Tiny-n eval (~10–50 golden Q&As) produces signal, not noise.** *Test:* deliberately regress a component (e.g., disable BM25), confirm eval scores move in the expected direction and magnitude.
- [ ] **Building from primitives is worth the time vs. reading library source.** *Test:* per-component timebox. If any component runs >2x its budget, fall back to a library, document the tradeoff in an ADR, and keep moving.
- [ ] **Gmail Takeout mbox parsing doesn't eat the budget.** *Test:* first 2 hours of MVP go to ingest. If it's not producing clean chunks by then, downsize the corpus to a single label's worth of threads.
- [ ] **API costs stay negligible.** *Test:* cap initial embedding run to ~5k chunks (~$0.50 on Voyage). Decide on scale-up only after the eval harness exists.

## MVP Scope

**In — the 10-hr private MVP:**
- Gmail Takeout (mbox) ingest → cleaned per-message chunks with quoted-reply stripping
- Dense embeddings via Voyage, stored in a NumPy array + SQLite chunk table
- BM25 from scratch (inverted index + canonical scoring)
- Hybrid retrieval via Reciprocal Rank Fusion (RRF)
- Claude-generated answers with forced `[chunk_id]` citations
- Eval harness: 10 self-authored golden Q&As, recall@k and MRR scoring
- Zero-RAG baseline (keyword → stuff-into-context) for comparison
- CLI-only interface

**Deferred — "portfolio v1" add-ons (+3–6 hrs polish):**
- Cross-encoder re-ranking (bge-reranker-base locally, or Voyage/Cohere rerank API)
- README-grade design doc, architecture diagram, 2–3 example Q&A screenshots
- LLM-judged faithfulness + citation-accuracy metrics
- Public GitHub push with data-free seed corpus for reproducibility

**Deferred — Phase 2 (ongoing side project):**
- Additional connectors (Drive, Linear, local FS) against a clean connector interface
- Permissions-aware retrieval (Variant #4)
- Incremental / freshness-aware indexing
- Web UI and chat history
- Agent loop over retrieval (multi-step search → read → cite)

## Not Doing (and Why)

- **LangChain, LlamaIndex, Haystack** — the from-scratch constraint *is* the learning vehicle. Using them deletes the project's reason for existing.
- **Self-hosted LLM / embeddings** — API stack was picked deliberately in Phase 1; it shortens iteration loops and mirrors how Glean actually operates. A local-only variant is a different project.
- **Multi-source ingest in the MVP** — spreading across Gmail + Drive + Linear at once turns a retrieval project into a connectors project. Defer until single-source quality is credible.
- **A web UI in the MVP** — CLI surfaces all the retrieval signal a demo needs. Web UI is portfolio polish, not substance.
- **Graph extraction, entity resolution (Variant #6)** — a separate hard problem. Worth its own project later.
- **Permissions modeling (Variant #4) in the MVP** — genuinely interesting but meaningless on a single-user corpus. Revisit when a second "user" exists.

## Open Questions

- Voyage vs. OpenAI vs. Cohere embed for a multilingual-ish mailbox (yours has some Hebrew/Spanish)? Needs a short empirical shootout — fold into SPEC open questions.
- Where does re-ranking live in the MVP scope vs. the "+3–6 hrs polish" tier? Default: polish tier, but be willing to pull it in if baseline retrieval quality is embarrassing.
- How is sensitive-thread filtering handled (Meta separation docs, severance email, medical)? Default: `.mbox_excludes` file of sender/subject patterns stripped pre-indexing. Documented in SPEC.
