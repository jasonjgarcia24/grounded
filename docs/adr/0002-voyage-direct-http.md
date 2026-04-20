# ADR 0002: Skip the Voyage SDK — call the embeddings API via direct HTTP

- **Status:** Accepted
- **Date:** 2026-04-20
- **Deciders:** Jason J. Garcia
- **Tags:** dependencies, retrieval, embeddings, no-frameworks

## Context

The project's design tenet (`docs/SPEC.md` → Boundaries → Forbidden dependencies) explicitly prohibits `langchain`, `langchain-*`, `llama-index`, `haystack`, and other retrieval-framework packages from appearing in the dependency tree — enforced via `grep -E 'langchain|llama[_-]index|haystack' pyproject.toml uv.lock`.

During Task 0.1 (`uv sync` of the initial scaffold), the resolution lockfile failed that grep:

```
uv.lock:name = "langchain-core"
uv.lock:name = "langchain-text-splitters"
```

Tracing with `uv tree`:

```
voyageai v0.3.7
├── langchain-text-splitters v1.1.2
│   └── langchain-core v1.3.0
│       └── langsmith, jsonpatch, ...
```

The official `voyageai` Python SDK v0.3.7 declares `langchain-text-splitters` as a hard (non-optional) runtime dependency. Declaring `voyageai` in `grounded`'s project dependencies therefore transitively pulls the entire `langchain-core` stack into `uv.lock` — a direct violation of the forbidden-deps boundary.

[ADR 0001](0001-embedding-model-default.md) committed Voyage `voyage-3` as the MVP embedding default. That decision stands. The question resolved here is *how* to talk to Voyage, not *whether* to use Voyage.

## Options considered

| Option | Effect on lockfile | Effect on narrative | Effect on code |
|---|---|---|---|
| **A. Drop SDK, call Voyage via direct HTTP** (chosen) | Clean | Strengthens — "no frameworks" applies to the dependency tree itself | +~20 LoC in `embed.py` |
| B. Accept `langchain-*` as acceptable transitive of an official SDK | Dirty (requires relaxing the boundary) | Weakens — reviewers will see `langchain-*` in lockfile | No code change |
| C. Pin `voyageai<X` to a version pre-`langchain` dep | Possibly clean | Fragile | Locks us to stale SDK; unknown feature/bug surface |
| D. Swap to OpenAI embeddings | Clean | Invalidates ADR 0001 | Rewrite A/B plan; give up best-in-class English retrieval |

## Decision

**Call Voyage's `/v1/embeddings` endpoint directly over HTTP using `httpx`.** Remove `voyageai` from project dependencies. Add `httpx>=0.27` as an explicit dependency (it was already a transitive via `anthropic`; taking it directly avoids coupling to `anthropic`'s internal choice).

Task 4.1 (the embed client) is responsible for:
- Request construction (`POST https://api.voyageai.com/v1/embeddings` with `Authorization: Bearer`, `Content-Type: application/json`, body `{"input": [...], "model": "voyage-3", "input_type": "document"}`).
- Response parsing and shape validation.
- Batching (Voyage's max is ~128 inputs per request).
- Token-budget awareness and 429 / 5xx retry with exponential backoff.
- Checkpointing (already in Task 4.1 acceptance criteria).

None of these are offloaded to the SDK today — Task 4.1 requires custom batching/checkpointing logic the SDK doesn't implement for us. We lose nothing functional; we gain a clean tree.

## Consequences

Positive:
- `uv.lock` no longer contains any `langchain-*`, `llama-*`, `haystack-*`, or adjacent packages. The acceptance-grep for Task 0.1 passes.
- The "no frameworks" design tenet now applies literally — not just at the retrieval layer, but all the way down the dependency tree. This tightens the interview narrative.
- Full visibility into request/response shape. Future decisions about retries, batching strategy, or swapping to `voyage-multilingual-2` (ADR 0001 Phase 7 gate) are local to `embed.py`.
- Removes 60+ transitive packages that the SDK would have pulled in (`langchain-core`, `langsmith`, `jsonpatch`, `tokenizers`, `pydantic`'s full surface beyond what `anthropic` needs, `typer`, `rich`, `shellingham`, etc.). Faster installs, smaller wheels.

Negative / accepted:
- We own maintenance of the request/response shape. If Voyage evolves the API (new `input_type` values, new auth schemes), we update `embed.py` manually. Low risk — the `/v1/embeddings` contract has been stable since launch.
- No "SDK upgrade for free" — but the SDK's main value-add (batching, retries, checkpointing) is already something we implement ourselves per Task 4.1.

## Implementation notes (for Task 4.1)

Reference shape (pre-implementation, not yet landed):

```python
# src/grounded/embed.py (sketch — lands in Task 4.1)
import httpx

VOYAGE_URL = "https://api.voyageai.com/v1/embeddings"


def embed_batch(
    client: httpx.Client,
    texts: list[str],
    model: str = "voyage-3",
    *,
    input_type: str = "document",
    api_key: str,
) -> list[list[float]]:
    response = client.post(
        VOYAGE_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        json={"input": texts, "model": model, "input_type": input_type},
        timeout=60,
    )
    response.raise_for_status()
    return [row["embedding"] for row in response.json()["data"]]
```

Query-side calls pass `input_type="query"`. Retry/backoff + batch-chunking wrap this primitive in Task 4.1.

## References

- [`docs/SPEC.md`](../SPEC.md) — Tech Stack, Boundaries → Forbidden dependencies
- [ADR 0001](0001-embedding-model-default.md) — Voyage `voyage-3` as the committed default
- [`TASKS.md`](../../TASKS.md) — Task 4.1 (Voyage embed client with batching + checkpointing)
- Voyage AI API docs: `/v1/embeddings` endpoint contract
