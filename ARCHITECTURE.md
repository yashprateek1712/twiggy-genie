# Twiggy Genie — System Architecture

## 1. High-Level System Architecture

```mermaid
flowchart LR
    U["User Browser (Next.js Web App)"]
    Inspector["MCP Inspector / Evaluator Client"]
    API["FastAPI Backend (/api/*)"]
    MCP["MCP Server (/mcp Streamable HTTP)"]
    Agent["Genie Agent Orchestrator"]
    LLM["Configurable LLM (Gemini / Groq / OpenAI)"]
    Svc["Shared Domain Services & Guardrails"]
    DB[("PostgreSQL (prod) / SQLite (dev)")]

    U -- "REST + SSE (/api/agent/chat, /api/orders/*/events)" --> API
    Inspector -- "Bearer JWT + Streamable HTTP" --> MCP
    API --> Svc
    API --> Agent
    Agent -- "OpenAI-compatible Streaming + Tool Calls" --> LLM
    Agent -- "Real MCP ClientSession over /mcp" --> MCP
    MCP -- "TokenVerifier + contextvars" --> Svc
    Svc --> DB
```

**Core architectural principle — Single Source of Truth:**
Both the REST Commerce API (`/api/*`) and the remote MCP Server (`/mcp`) delegate every operation to the **exact same `app/services/` layer**. Even the Genie AI agent never calls `app/services/` directly to mutate state — it opens a real MCP `ClientSession` over Streamable HTTP to `/mcp` using the user's Bearer JWT, ensuring the UI assistant is tested under the exact same auth and guardrail contract as external evaluators.

---

## 2. Component Responsibilities

| Component | Path | Responsibility |
| --- | --- | --- |
| **Config & Security** | `backend/app/core/` | Typed `pydantic-settings` config, diet/allergen/city normalization, HS256 JWT encode/decode (`PyJWT`), `bcrypt` password hashing |
| **Database Layer** | `backend/app/db/` | SQLAlchemy 2.0 `DeclarativeBase`, `PortableJSON` (`JSONB` on Postgres, `JSON` on SQLite), `postgres://` → `postgresql+psycopg://` URL normalizer, FK pragma for SQLite |
| **ORM Models** | `backend/app/models/` | `User`, `Restaurant`, `Dish`, `Cart`, `CartItem`, `OrderConfirmation`, `Order`, `OrderItem`, `Conversation`, `ConversationMessage` |
| **Domain Services** | `backend/app/services/` | Auth provisioning, catalog search/filter, Haversine ETA & fee math, cart mutations, secure order checkout & lifecycle simulator, deterministic guardrails |
| **REST Routes** | `backend/app/api/routes/` | Auth, `/api/eval/token`, restaurants, cart, orders (+ SSE events), agent (+ SSE chat & conversation history), health |
| **MCP Server** | `backend/app/mcp_server/` | `TwiggyTokenVerifier`, typed Pydantic output models, `MCPServer` exposing exactly 8 tools mounted at `/mcp` |
| **Genie Agent** | `backend/app/agent/` | Streaming `httpx2` LLM client, MCP-to-OpenAI tool schema adapter, catalog sanitization, preference memory, multi-turn loop with defense-in-depth confirmation gates |
| **Frontend** | `frontend/src/` | Auth/Eval launcher, split-pane Genie chat with collapsible `ToolTraceCard`, catalog browser, live cart & SSE order tracker |

---

## 3. Database Schema (ER Diagram)

```mermaid
erDiagram
    USERS ||--o| CARTS : owns
    USERS ||--o{ ORDERS : places
    USERS ||--o{ ORDER_CONFIRMATIONS : requests
    USERS ||--o{ CONVERSATIONS : owns
    RESTAURANTS ||--o{ DISHES : serves
    CARTS ||--o{ CART_ITEMS : contains
    DISHES ||--o{ CART_ITEMS : referenced_by
    ORDERS ||--o{ ORDER_ITEMS : snapshots
    ORDER_CONFIRMATIONS ||--o| ORDERS : authorizes
    CONVERSATIONS ||--o{ CONVERSATION_MESSAGES : logs

    USERS {
        string id PK
        string email UK
        string password_hash
        string diet "veg|egg|nonveg|jain"
        json allergens
        string city
        text address
        float lat
        float lng
        int default_budget
        bool is_eval_user
    }

    RESTAURANTS {
        string id PK "R001..R120"
        string name
        string city
        string cuisine
        text description "UNTRUSTED data"
        float lat
        float lng
        float rating
        string open_hours
        bool is_open
        int price_band
    }

    DISHES {
        string id PK "D0001..D3000"
        string restaurant_id FK
        string name
        string veg_type "veg|egg|nonveg"
        bool jain_friendly
        int spice_level "0..5"
        json allergens
        int price
        int prep_minutes
        float rating
    }

    CARTS {
        string id PK
        string user_id FK,UK
        string restaurant_id FK
        int version "incremented on every mutation"
    }

    ORDER_CONFIRMATIONS {
        string id PK
        string user_id FK
        string cart_id FK
        string cart_hash "SHA-256 snapshot"
        int cart_version
        int total_amount
        bool requires_high_value_confirm
        bool high_value_confirmed
        datetime expires_at
        datetime used_at "NULL until claimed"
    }

    ORDERS {
        string id PK
        string user_id FK
        string restaurant_id FK
        string confirmation_id FK,UK
        string status
        int subtotal
        int delivery_fee
        int total_amount
        text delivery_address
        int estimated_eta_minutes
    }
```

**Why `OrderItem` snapshots `dish_name` and `unit_price`:** Historical orders remain accurate even if catalog prices or names change later.

**Why `orders.confirmation_id` has a `UNIQUE` FK:** Database-level backstop guaranteeing a confirmation ID can never produce two orders even under race conditions.

---

## 4. Authentication & Evaluation Token Flow

```mermaid
sequenceDiagram
    participant Client as Evaluator / Web App
    participant API as FastAPI (/api/eval/token or /api/auth/login)
    participant DB as Database
    participant MCP as MCP Server (/mcp)

    Client->>API: POST /api/eval/token {diet, allergens, city, budget}
    API->>DB: Insert fresh isolated User (unusable random bcrypt hash) + empty Cart
    API-->>Client: 200 {"token": "<HS256 JWT>"}
    Client->>MCP: POST /mcp (Authorization: Bearer <JWT>)
    MCP->>MCP: TwiggyTokenVerifier decodes sig, iss, exp, typ, sub
    MCP->>DB: Verify user exists & is_active
    MCP-->>Client: Execute tool scoped strictly to token.subject
```

- Missing or invalid tokens return HTTP `401` directly at `/mcp` (no `307` redirect).
- Eval-only accounts get a random unusable password hash and cannot log in via `/api/auth/login`.
- Every cart, order, confirmation, and conversation query filters by `user_id == authenticated_user.id`.

---

## 5. Secure Order Confirmation Design

```mermaid
sequenceDiagram
    participant User
    participant Agent as Genie Agent
    participant MCP as /mcp
    participant Ord as order_service
    participant DB as Database

    User->>Agent: "Preview my order"
    Agent->>MCP: preview_order()
    MCP->>Ord: validate open + diet + allergens + live prices
    Ord->>Ord: compute SHA-256 cart_hash(user, rest, address, total, sorted items)
    Ord->>DB: INSERT order_confirmations (used_at=NULL, expires_at=now+10m)
    Ord-->>Agent: confirmation_id, total, requires_high_value_confirm
    Agent-->>User: Show complete summary & ask for confirmation

    User->>Agent: "Yes, place the order"
    Agent->>MCP: place_order(confirmation_id, high_value_confirmed)
    MCP->>Ord: Validate exists, user_id match, unused, unexpired, hash+version match, >2000 flag
    Ord->>DB: Atomic UPDATE order_confirmations SET used_at=now WHERE id=? AND user_id=? AND used_at IS NULL
    Ord->>DB: INSERT orders + order_items; empty cart & bump cart.version
    Ord-->>Agent: Order PLACED
```

**Why atomic conditional `UPDATE`?**
Checking `used_at is None` in Python and then updating is vulnerable to concurrent replay attacks. Checking `rowcount == 1` on the conditional SQL `UPDATE` plus the `UNIQUE` constraint on `orders.confirmation_id` prevents double-orders atomically.

---

## 6. Guardrail Architecture (Defense in Depth)

Safety is enforced across **three independent layers**:

1. **Layer 1 — Database & Schema Constraints:**
   `CHECK` constraints on `users.diet`, `orders.status`, non-negative amounts, positive quantities; `UNIQUE` constraint on `orders.confirmation_id`; foreign keys enforced on both PostgreSQL and SQLite (`PRAGMA foreign_keys=ON`).
2. **Layer 2 — Deterministic Backend Services (`app/services/guardrails.py`):**
   - `enforce_restaurant_open`: blocks all 9 closed restaurants on `add_to_cart`, `preview_order`, and `place_order`.
   - `enforce_dish_allowed_for_user`: blocks diet mismatches (`veg`, `jain`, `egg`, `nonveg`) and allergen conflicts (fail-closed normalization: `"peanuts"` → `"peanut"`, unknown allergens preserved).
   - `requires_high_value_confirmation`: requires `high_value_confirmed=True` when `total_amount > 2000`.
   - Cart fingerprint (`cart_hash` + `cart_version`) rejects any post-preview cart or delivery-address tamper.
3. **Layer 3 — Agent & LLM Boundary (`app/agent/`):**
   - Untrusted merchant descriptions are flagged (`suspicious_instruction_detected`), sanitized via `sanitize_untrusted_text`, and wrapped in `<untrusted_catalog_data>` tags before reaching the LLM.
   - Orchestrator blocks `place_order` in the same turn as `preview_order`, blocks `place_order` without explicit confirmation wording in the latest user turn, blocks `> ₹2,000` placement without explicit high-value acknowledgement, and blocks non-default `delivery_address` overrides unless typed directly by the user.

---

## 7. ETA & Pricing Model

- **Distance:** Haversine great-circle distance (`R = 6371 km`) between restaurant `(lat, lng)` and user `(lat, lng)`.
- **Road factor & speed:** `road_km = straight_km × 1.3`, average courier speed `22 km/h`, handover buffer `5 min`.
- **Fallback:** When user coordinates are unavailable, uses default travel time of `15 min`.
- **Total ETA:** `prep_minutes + travel_minutes` (for multi-item carts, `max(prep_minutes) + travel_minutes`).
- **Delivery Fee:** `₹29` when `0 < subtotal < ₹499`; free (`₹0`) at `subtotal >= ₹499`.

---

## 8. Order Lifecycle & Live Tracking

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

- Cancellation is permitted **only** in `PLACED` or `ACCEPTED`.
- Status progression runs forward-only via `POST /api/orders/{id}/advance`, CLI `scripts/order_simulator.py`, or the optional background simulator task (`ENABLE_ORDER_SIMULATOR=true`).
- Clients subscribe to `GET /api/orders/{id}/events` for live SSE updates.

---

## 9. Key Trade-Offs & Design Decisions

| Decision | Chosen Approach | Trade-Off / Rationale |
| --- | --- | --- |
| **MCP mounting** | Mounted inside FastAPI at `/` with `streamable_http_path="/mcp"` | Zero `307` redirects, single deployment service on Render, shared DB session pool & domain services |
| **Agent calls MCP over HTTP** | Yes (`ClientSession` → `/mcp`) | Slightly higher local latency (~10–30 ms), but guarantees 100% parity with external MCP evaluators |
| **Agent framework** | Controlled Python loop (no LangGraph) | Easier to audit, stream SSE events, enforce pre-tool security gates, and defend in a 20-min walkthrough |
| **LLM client** | `httpx2` against OpenAI-compatible `/chat/completions` | One client supports Gemini, Groq, and OpenAI with minimal dependencies and deterministic test mocking |
| **Stateless Streamable HTTP** | `stateless_http=True, json_response=True` | Simplifies horizontal scaling and avoids sticky-session issues on cloud hosts |
| **DB migrations** | `Base.metadata.create_all()` | Simple for competition v1; would adopt Alembic for zero-downtime production schema changes |
| **Injection handling** | Hard backend gates + regex sanitizer + XML quarantine | Regexes can be evaded by novel phrasing, so safety never relies on regex alone |
