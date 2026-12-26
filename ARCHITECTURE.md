# Twiggy Genie — System Architecture

**India AI Open · Round 2**

Twiggy Genie is a layered food-ordering system with a FastAPI commerce backend, an authenticated Streamable HTTP MCP server, a multi-turn LLM orchestrator, and a Next.js client. Its central design rule is that REST requests, MCP tools, and the Genie agent share one domain-service layer. Business invariants are enforced by backend code, not solely by system prompts.

> **Implementation scope:** This is a competition prototype with production-style boundaries. It currently uses SQLAlchemy `create_all()` rather than a migration framework, an in-process order simulator, and browser `localStorage` for the demo JWT. These are explicit trade-offs, not claims of full production hardening.

## 1. System context

```mermaid
flowchart LR
    Browser["User Browser<br/>Next.js 15 / React 19"]
    Inspector["MCP Inspector / Evaluator"]
    API["FastAPI Application<br/>REST routes + SSE"]
    Agent["Genie Orchestrator"]
    LLM["Gemini / Groq / OpenAI-compatible API"]
    MCP["MCP Server<br/>Streamable HTTP /mcp"]
    Services["Shared Domain Services<br/>Auth · Catalog · Cart · Orders · Guardrails"]
    DB[("PostgreSQL<br/>hosted / SQLite local & tests")]

    Browser -->|"REST + SSE"| API
    Inspector -->|"Bearer JWT + Streamable HTTP"| MCP
    API --> Services
    API --> Agent
    Agent <-->|"HTTP streaming + tool calls"| LLM
    Agent <-->|"MCP ClientSession over HTTP<br/>user Bearer JWT"| MCP
    MCP -->|"verified identity"| Services
    Services --> DB
```

### Main request paths

**Direct commerce request**

1. The browser calls an authenticated REST route, such as `/api/restaurants`, `/api/cart`, or `/api/orders`.
2. FastAPI resolves the user from the bearer JWT and injects a SQLAlchemy session.
3. The route delegates business operations to `app/services/`.
4. The service layer enforces ownership and domain rules, reads or updates the database, and returns a schema-backed response.

**Conversational agent request**

1. The browser posts a message to `/api/agent/chat` and receives an SSE stream.
2. The route calls `run_genie_turn()` with the authenticated user and original bearer token.
3. The orchestrator builds model context from the system prompt, recent conversation, user profile/preferences, and a live cart snapshot.
4. The orchestrator opens a real MCP `ClientSession` against `MCP_SERVER_URL` (by default `${PUBLIC_BASE_URL}/mcp`) and discovers the server's tools.
5. MCP tool schemas are adapted to the LLM tool-calling format. Model-requested actions are passed through agent-side pre-tool gates, then executed through the MCP session.
6. The MCP server verifies the bearer token, resolves the user, and delegates to the same `app/services/` functions used by REST routes.
7. Tool results are sanitized before being returned to the model. Token, tool-start, tool-end, and cart-update events are streamed to the browser; conversation messages and traces are persisted.

The agent does not directly mutate commerce state through imported service functions. It calls the actual `/mcp` endpoint, exercising the same authentication and tool contract used by external MCP clients.

## 2. Runtime components and code ownership

| Component | Source path | Responsibility |
| --- | --- | --- |
| Settings and security | `backend/app/core/` | Pydantic settings, production JWT-secret validation, JWT encode/decode, password hashing, constants, and logging. |
| Persistence | `backend/app/db/` | SQLAlchemy 2.0 declarative base, engine/session factory, PostgreSQL URL normalization to psycopg v3, and SQLite foreign-key activation. |
| ORM models | `backend/app/models/` | Users, restaurants, dishes, carts/items, order confirmations, orders/items, conversations, and conversation messages. |
| Domain services | `backend/app/services/` | Authentication, catalog search, ETA, cart mutations, order preview/placement/tracking/cancellation, and deterministic guardrails. |
| REST API | `backend/app/api/routes/` | Health, registration/login/profile, evaluation token, restaurant/menu, cart, order/SSE, and agent/conversation routes. |
| MCP authentication and tools | `backend/app/mcp_server/` | `TwiggyTokenVerifier`, typed Pydantic tool outputs, authenticated user resolution, and exactly eight MCP tools. |
| Genie agent | `backend/app/agent/` | `httpx2` LLM client, MCP bridge, tool-schema adapter, prompt construction, preference context, and controlled multi-turn orchestration. |
| Web client | `frontend/src/` | Auth/evaluation screen, assistant chat, MCP trace cards, catalog, profile editor, cart/orders panel, and SSE client helpers. |

### Application composition

`backend/app/main.py` creates the MCP server and its Streamable HTTP ASGI application, then creates the FastAPI application. It registers REST routers and mounts the MCP ASGI application at `/` with its own `/mcp` transport path. The MCP mount is registered after the REST routes so `/health` and `/api/*` are handled by their routers while `/mcp` is served by the MCP application.

The MCP transport is configured as stateless HTTP with JSON responses. The MCP application and REST API run in the same backend deployment and share the same SQLAlchemy engine/session factory and service modules.

## 3. Data model and ownership

The following diagram is a conceptual view of the main entities and relationships. Some fields are omitted for readability.

```mermaid
erDiagram
    USERS ||--o| CARTS : owns
    USERS ||--o{ ORDERS : places
    USERS ||--o{ ORDER_CONFIRMATIONS : requests
    USERS ||--o{ CONVERSATIONS : owns
    RESTAURANTS ||--o{ DISHES : serves
    RESTAURANTS ||--o{ CARTS : selected_for
    CARTS ||--o{ CART_ITEMS : contains
    DISHES ||--o{ CART_ITEMS : referenced_by
    ORDERS ||--o{ ORDER_ITEMS : snapshots
    ORDER_CONFIRMATIONS ||--o| ORDERS : authorizes
    CONVERSATIONS ||--o{ CONVERSATION_MESSAGES : contains

    USERS {
        string id PK
        string email UK
        string password_hash
        string diet
        json allergens
        string city
        string address
        int default_budget
        bool is_active
        bool is_eval_user
    }
    RESTAURANTS {
        string id PK
        string name
        string city
        string cuisine
        text description
        bool is_open
        float latitude
        float longitude
    }
    DISHES {
        string id PK
        string restaurant_id FK
        string name
        string veg_type
        bool jain_friendly
        json allergens
        int price
        int prep_minutes
    }
    CARTS {
        string id PK
        string user_id FK
        string restaurant_id FK
        int version
    }
    CART_ITEMS {
        string id PK
        string cart_id FK
        string dish_id FK
        int quantity
        int unit_price
    }
    ORDER_CONFIRMATIONS {
        string id PK
        string user_id FK
        string cart_id FK
        string cart_hash
        int cart_version
        int total_amount
        bool requires_high_value_confirm
        datetime expires_at
        datetime used_at
    }
    ORDERS {
        string id PK
        string user_id FK
        string confirmation_id FK, UK
        string status
        int subtotal
        int delivery_fee
        int total_amount
        text delivery_address
    }
    ORDER_ITEMS {
        string id PK
        string order_id FK
        string dish_id FK
        string dish_name
        int unit_price
        int quantity
        int line_total
    }
    CONVERSATIONS {
        string id PK
        string user_id FK
        string title
    }
    CONVERSATION_MESSAGES {
        string id PK
        string conversation_id FK
        int sequence_num
        string role
        text content
        json tool_calls
    }
```

### Persistence choices

- SQLAlchemy 2.0 is used for both SQLite and PostgreSQL.
- PostgreSQL URLs beginning with `postgres://` or `postgresql://` are normalized to `postgresql+psycopg://` so the application uses psycopg v3.
- SQLite connections enable foreign-key enforcement with `PRAGMA foreign_keys=ON`.
- Structured JSON fields use the project's portable JSON type so PostgreSQL can use JSONB while SQLite uses JSON.
- `OrderItem` stores dish-name and unit-price snapshots so order history is not rewritten when catalog data changes.
- The cart is single-restaurant. A restaurant switch requires an explicit `replace_cart` request.

## 4. Authentication and identity propagation

```mermaid
sequenceDiagram
    participant Client as Web App / Evaluator
    participant API as FastAPI Auth or Eval Route
    participant DB as SQLAlchemy Database
    participant MCP as MCP Server
    Client->>API: Register/login or POST /api/eval/token
    API->>DB: Create/read user and cart
    API-->>Client: HS256 JWT
    Client->>MCP: Streamable HTTP request + Authorization: Bearer JWT
    MCP->>MCP: TwiggyTokenVerifier validates token claims/signature
    MCP->>DB: Resolve token subject and check active account
    MCP->>MCP: Bind request identity to authenticated user context
    MCP-->>Client: Execute tool within user's scope
```

- Passwords are hashed with bcrypt; raw passwords are not stored.
- User sessions use HS256 JWTs created and validated with `PyJWT`.
- Production configuration rejects known development JWT placeholders and requires a unique secret of at least 32 characters.
- MCP requests require a bearer token. Missing/invalid tokens are rejected before a tool can perform a commerce action.
- The MCP tool resolves the authenticated user from the verified token context and checks that the user exists and is active.
- REST routes and MCP tools scope user-owned resources to the authenticated user's identity. Cart, order, confirmation, and conversation identifiers are not treated as authorization by themselves.
- `/api/eval/token` creates an isolated evaluator account with a generated unusable password hash and returns a JWT. It is a competition/evaluation utility, not a replacement for normal account registration.

The evaluator-token request contract is:

```http
POST /api/eval/token
Content-Type: application/json

{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}
```

The response is `{"token":"<jwt-bearer-token>"}`. An MCP client sends that value as `Authorization: Bearer <jwt-bearer-token>` to `/mcp`. The README includes a runnable `curl` example for local and deployed testing.

## 5. MCP contract

The MCP server uses the official Python SDK v2 and exposes the following eight tools:

| Tool | Purpose | Main service owner |
| --- | --- | --- |
| `search_restaurants` | Search by city, keyword, cuisine, diet, price, spice, rating, and ETA; respects the current profile. | `catalog_service` |
| `get_menu` | Retrieve a restaurant menu and diet/allergen compatibility metadata. | `catalog_service` |
| `add_to_cart` | Add or set quantity; can explicitly replace the current restaurant. | `cart_service` |
| `view_cart` | Return the authenticated user's cart, totals, fee, and ETA. | `cart_service` |
| `preview_order` | Revalidate the cart and create a confirmation record. | `order_service` |
| `place_order` | Place an order using a valid confirmation ID and any required high-value confirmation. | `order_service` |
| `track_order` | Read the lifecycle status of an order owned by the user. | `order_service` |
| `cancel_order` | Cancel an owned order while it is in an eligible status. | `order_service` |

MCP tool handlers do not implement a second version of business rules. They validate/parse tool arguments, resolve the authenticated user, call shared services, and return typed output models. Domain errors are converted to structured MCP tool errors.

## 6. Secure order confirmation

Order placement is a two-stage operation. A cart cannot be placed solely because an LLM emits a `place_order` tool call.

```mermaid
sequenceDiagram
    participant User
    participant Agent as Genie Agent
    participant MCP as /mcp
    participant Service as order_service
    participant DB as Database

    User->>Agent: Request order preview
    Agent->>MCP: preview_order()
    MCP->>Service: Validate cart, restaurant, diet, allergens, live prices
    Service->>Service: Calculate cart fingerprint and confirmation expiry
    Service->>DB: Store user-bound confirmation record
    Service-->>Agent: Confirmation ID, total, delivery data, high-value flag
    Agent-->>User: Show order summary and request explicit confirmation
    User->>Agent: Explicitly confirm order
    Agent->>MCP: place_order(confirmation_id, high_value_confirmed)
    MCP->>Service: Validate ownership, expiry, unused state, cart snapshot, address, amount
    Service->>DB: Atomically claim unused confirmation
    Service->>DB: Insert order/items and clear cart
    Service-->>Agent: Created order
    Agent-->>User: Return order confirmation
```

### Confirmation invariants

A preview creates a random confirmation ID bound to the authenticated user, cart, cart version/fingerprint, delivery address, and total. The ID expires after the configured TTL (10 minutes by default) and is single-use.

`place_order` rejects a confirmation when it is forged, expired, already used, owned by another user, or no longer matches the current cart/address snapshot. The database-level uniqueness of the order's confirmation reference is an additional replay backstop. The confirmation claim uses a conditional database update so concurrent requests cannot both successfully consume the same confirmation.

Orders above **₹2,000** require a second explicit high-value confirmation. The orchestrator also blocks a `place_order` call in the same agent turn as `preview_order`, and requires an explicit confirmation in the latest user message. These agent-side checks are defense in depth; the order service independently validates the confirmation record and high-value flag.

## 7. Guardrail architecture

Safety checks are layered so the system does not depend on model compliance.

### Layer 1 — Database and schema constraints

- Foreign keys and ownership relationships protect referential integrity.
- Uniqueness constraints prevent a confirmation ID from creating more than one order.
- Model/schema validation restricts valid states and values.
- SQLite foreign keys are explicitly enabled for local/test connections.

### Layer 2 — Deterministic backend services

- **Diet enforcement:** blocks incompatible dishes for vegetarian, Jain, egg/eggetarian, and non-vegetarian profiles.
- **Allergen enforcement:** blocks dishes whose structured allergen metadata conflicts with the user's stored allergen profile. Normalization handles common variants; unknown allergen labels are preserved rather than silently discarded.
- **Restaurant availability:** closed restaurants are blocked during relevant cart/checkout operations, not merely hidden in search results.
- **High-value confirmation:** requires the second confirmation when order total exceeds ₹2,000.
- **Confirmation integrity:** checks user ownership, expiry, single-use state, cart fingerprint/version, and delivery address.
- **Order ownership and lifecycle:** reads and mutations are scoped to the authenticated user; cancellation is restricted to `PLACED` and `ACCEPTED`.

### Layer 3 — Agent and untrusted-data boundary

Restaurant descriptions and menu text are untrusted catalog data. The agent boundary flags suspicious instruction-like content, sanitizes selected patterns, and wraps catalog output before it is included in model context. Tool outputs are also sanitized before being passed back to the LLM.

The orchestrator applies additional pre-tool gates for delivery-address overrides, same-turn preview/place behavior, explicit order confirmation, and the second high-value confirmation. These checks reduce prompt-injection risk but do not replace the deterministic service-layer checks. The regex sanitizer is heuristic and cannot guarantee detection of every possible natural-language injection.

## 8. Genie agent and LLM tool loop

```mermaid
sequenceDiagram
    participant UI as Next.js Client
    participant API as /api/agent/chat
    participant Agent as run_genie_turn
    participant LLM as Configured LLM
    participant MCP as MCP ClientSession /mcp
    participant Service as Shared Services

    UI->>API: POST message + conversation ID (Bearer JWT)
    API-->>UI: SSE stream begins
    API->>Agent: User, JWT, message, conversation context
    Agent->>Agent: Build prompt + history + profile preferences + live cart
    Agent->>MCP: Initialize session and list tools
    Agent->>LLM: Streaming completion + adapted tool schemas
    LLM-->>Agent: Text tokens and/or tool calls
    Agent-->>UI: token / tool_start events
    Agent->>Agent: Apply pre-tool confirmation/address checks
    Agent->>MCP: Call approved tool with original user JWT
    MCP->>Service: Resolve user and execute shared service
    Service-->>MCP: Typed result or domain error
    MCP-->>Agent: Structured tool result
    Agent->>Agent: Sanitize tool output and append tool result to model context
    Agent->>LLM: Continue next model step when required
    Agent-->>UI: tool_end, token, cart_update, and completion/error events
```

Implementation notes:

- `OpenAICompatibleLLMClient` supports the configured Gemini, Groq, and OpenAI-compatible endpoints using the `httpx2` package.
- Model tool definitions are built from the actual MCP tool list at runtime; the agent does not maintain a separate hard-coded commerce implementation.
- `MAX_AGENT_TOOL_STEPS` bounds the model/tool loop (default: 8).
- Conversation context includes a bounded recent message history, stored tool traces, a profile-derived preference summary, and a current cart snapshot so follow-ups such as “make it two” can be interpreted against live state.
- The agent prompt directs the model to ask a clarifying question when required intent details are ambiguous. For checkout, the agent must call `preview_order`, present the returned cart/price summary, and wait for an explicit user confirmation before requesting `place_order`; the backend independently validates the confirmation ID and applicable high-value confirmation. Prompt instructions improve behavior, but server-side order invariants remain authoritative.
- The agent yields SSE events for metadata, streamed text tokens, tool starts/ends, and cart updates. Errors are surfaced as error events.
- LLM provider/model/API key are environment-configurable. Keys belong in hosting environment variables, never in source control or frontend `NEXT_PUBLIC_*` variables.

## 9. ETA, delivery fee, and order lifecycle

### ETA and delivery fee

The ETA service uses a Haversine great-circle distance between restaurant and user coordinates, then applies a road-distance multiplier and average courier speed, plus a handover buffer. When user coordinates are missing, it uses a fallback travel estimate. For a multi-item cart, preparation time is based on the longest preparation duration, plus travel time.

The current delivery-fee rule is ₹29 when the subtotal is greater than ₹0 and below ₹499; it is free at or above ₹499. These are simulation rules for the competition dataset, not a live logistics quote.

### Order states

```mermaid
stateDiagram-v2
    [*] --> PLACED
    PLACED --> ACCEPTED
    ACCEPTED --> PREPARING
    PREPARING --> OUT_FOR_DELIVERY
    OUT_FOR_DELIVERY --> DELIVERED
    PLACED --> CANCELLED
    ACCEPTED --> CANCELLED
    DELIVERED --> [*]
    CANCELLED --> [*]
```

- Cancellation is allowed only in `PLACED` or `ACCEPTED`.
- A manual transition is available through `POST /api/orders/{id}/advance`.
- `backend/scripts/order_simulator.py` can advance orders from the command line.
- `ENABLE_ORDER_SIMULATOR=true` starts an optional in-process background loop. A sleeping/restarting free web instance may pause this loop; it is not a durable job queue.
- The frontend subscribes to `GET /api/orders/{id}/events` for SSE order-status updates.

## 10. Evaluation design and recorded evidence

The evaluation harness has two distinct modes; their scores must not be conflated.

### Deterministic guardrails mode

- No LLM API calls.
- Runs the 40 seeded intent profiles through an ephemeral Uvicorn server and real authenticated Streamable HTTP MCP calls.
- Also checks all seeded closed restaurants, injected restaurant descriptions, exact tool exposure, unauthenticated access, and adversarial confirmation/address cases.

**Recorded result, 26 December 2026:**

| Metric | Result |
| --- | ---: |
| Intents passed | **40 / 40** |
| Task success rate | **100.0%** |
| Constraint violations | **0** |
| Security checks | **9 / 9** |
| Average tool calls | `2.12` |
| Average latency | `601.14 ms` |
| LLM API cost | **$0.00** |

Evidence: `evals/guardrails_report_20261226.json`.

### Live LLM mode

- Uses the configured provider to exercise agent reasoning, tool calls, and end-to-end responses.
- Records task success, constraint violations, tool calls, latency, and estimated token cost.

**Final consolidated result, 26 December 2026:** the Groq `openai/gpt-oss-20b` run completed all 25 intents successfully. It recorded zero constraint violations. This is the primary live-evaluation result; earlier GPT-OSS 120B runs and smaller regression runs were development checks and should not be combined with this result.

| Metric | Result |
| --- | ---: |
| Total intents | **25** |
| Passed intents | **25 / 25** |
| Task success rate | **100.0%** |
| Constraint violations | **0** |
| Average tool calls per intent | `0.72` |
| Average latency per intent | `1,184.8 ms` |
| Estimated total API cost | **$0.008685** |
| Estimated average cost per intent | **$0.000347** |

Evidence: `evals/live_report_postfix_25.json`. The cost is the evaluation harness's estimate, not a charge confirmation from the provider. The deterministic guardrails result above is a separate evaluation and must not be described as an LLM run.

### Unit/integration tests

The backend test command is `python -m pytest -q tests` from `backend/`. The verified 26 December 2026 run completed with **21 passed** in 32.33 seconds. Coverage includes configuration, health, seed data, authentication, commerce, agent behavior, and MCP integration.

## 11. Deployment topology

```mermaid
flowchart TB
    User["Browser"]
    Vercel["Vercel<br/>Next.js frontend<br/>Root: frontend/"]
    Render["Render Docker Web Service<br/>FastAPI + REST + MCP"]
    Neon[("Neon PostgreSQL<br/>external persistent database")]
    LLM["Groq / Gemini / OpenAI API"]

    User --> Vercel
    Vercel -->|"HTTPS REST + SSE"| Render
    Render -->|"SQLAlchemy / psycopg"| Neon
    Render -->|"LLM HTTP API"| LLM
    Render -->|"Agent loopback/public URL MCP call"| Render
```

### Render backend

`render.yaml` defines a Docker web service using the repository's root `Dockerfile`. It does **not** define a Render PostgreSQL resource. `DATABASE_URL` is marked `sync: false`, so it must be supplied in the Render dashboard using an external persistent PostgreSQL provider such as Neon.

The Docker image:

1. Uses `python:3.12-slim`.
2. Installs `backend/requirements.txt`.
3. Copies backend code and the seeded competition dataset.
4. Runs as a non-root application user.
5. Runs `python -m scripts.seed_db` and starts Uvicorn on the platform-provided port.

The FastAPI lifespan creates tables with SQLAlchemy metadata and checks whether the catalog is empty before attempting a seed. This helps bootstrap a fresh database, but it is not a substitute for schema migrations. Keep the hosted `DATABASE_URL` pointed at persistent PostgreSQL; local SQLite is for development/tests.

Important backend environment settings include `ENVIRONMENT=production`, `DATABASE_URL`, the Blueprint-generated `JWT_SECRET_KEY`, `PUBLIC_BASE_URL`, `CORS_ORIGINS`, `LLM_PROVIDER`, and the matching provider key. `PUBLIC_BASE_URL` must match the public Render origin so MCP auth metadata and the agent's default MCP URL are correct.

### Vercel frontend

Deploy the repository with the Vercel project root directory set to `frontend`. Set `NEXT_PUBLIC_API_BASE_URL` to the public Render backend origin. Because this is a Next.js public build-time variable, redeploy the frontend after changing it. Add the deployed Vercel origin to the backend's `CORS_ORIGINS`.

## 12. Design trade-offs and known limitations

| Area | Current choice | Trade-off / next hardening step |
| --- | --- | --- |
| MCP transport | Stateless Streamable HTTP, mounted under the FastAPI app | Single service and shared dependencies; horizontal scaling still depends on shared persistent DB and correct host/auth configuration. |
| Agent framework | Explicit Python orchestration loop | More direct control over SSE and pre-tool safety checks; fewer framework abstractions. |
| LLM integration | OpenAI-compatible request format through `httpx2` | Provider switching is simple; provider limits, model behavior, and cost remain external dependencies. |
| Schema management | `Base.metadata.create_all()` | Convenient bootstrap; add Alembic before evolving production schema. |
| Prompt-injection handling | Backend invariants plus heuristic sanitization and untrusted-data boundaries | Sanitization is not complete; the hard business rules must remain independent of LLM output. |
| Order simulator | In-process asyncio task | Suitable for a competition demo; use a durable worker/queue for reliable production scheduling. |
| Browser auth | JWT in `localStorage` | Simple client integration; prefer a secure HttpOnly cookie and CSRF-aware session design for a hardened deployment. |
| All-inclusive budget enforcement | Budget is used to guide recommendations, but is not yet a hard cap on the final checkout total | Delivery fees can make the final total exceed the stated budget (for example, ₹272 + ₹29 = ₹301 against a ₹300 budget). Users should review the checkout total before confirming; deterministic all-inclusive enforcement remains future work. |
| Live LLM evaluation | Final consolidated Groq `openai/gpt-oss-20b` run: 25/25, 0 constraint violations | The recorded score is specific to this model, provider, dataset, and run; other models or providers require their own evaluation. |
| Dataset | Seeded synthetic competition catalog | Results validate the supplied dataset and rules, not real restaurant availability or live delivery logistics. |

## 13. Reproducibility commands

From the repository root, after installing backend dependencies and setting `.env`:

```bash
cd backend
python -m pytest -q tests
python scripts/run_eval.py --mode guardrails --limit 40 --output ../evals/guardrails_report_20261226.json
```

For a live run, configure the matching provider key and ensure the account has sufficient quota:

```bash
python scripts/run_eval.py --mode live --limit 25 --delay-seconds 60 --output ../evals/live_report_postfix_25.json
```
