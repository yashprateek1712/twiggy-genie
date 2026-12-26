# Twiggy Genie — AI Food-Ordering Assistant (India AI Open Round 2)

A production-style, safety-first AI food-ordering platform consisting of three connected components:

1. **Twiggy Commerce API** (FastAPI + SQLAlchemy + PostgreSQL/SQLite): authentication, user dietary/allergen profiles, restaurant search & filters, menu retrieval, cart management, Haversine ETA estimation, secure order confirmation, lifecycle tracking & simulator, and SSE live status streaming.
2. **Twiggy MCP Server** (Official MCP Python SDK v2, Streamable HTTP at `/mcp`): exposes **exactly 8 authenticated, typed tools** sharing the exact same backend service layer and deterministic guardrails.
3. **Genie Web App** (Next.js 15 + React 19 + Tailwind CSS): conversational AI ordering assistant with SSE token streaming, visible MCP tool-call traces, live cart panel, catalog browser, and real-time order tracker.

---

## Features & Mandatory Requirements Status

| Requirement | Status | Details |
| --- | --- | --- |
| **M1. Auth & User Profiles** | Done | Register, login, JWT (HS256 via `PyJWT`), `bcrypt` password hashing, `veg` / `nonveg` / `jain` / `egg` (`eggetarian`), allergens, city, address, budget, strict per-user cart/order isolation, and `POST /api/eval/token` |
| **M2. Commerce API** | Done | Search + filters (city, cuisine, veg/jain, price, spice, rating, open status, ETA), menus, carts, orders, cancellation (`PLACED`/`ACCEPTED` only), closed-restaurant blocking, Haversine ETA, lifecycle simulator (`PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`) |
| **M3. Remote MCP Server** | Done | Streamable HTTP at `/mcp`, Bearer JWT auth, exact 8 tools with typed input/output schemas, user-bound expiring single-use cart-hashed `confirmation_id` |
| **M4. Genie AI Agent** | Done | Multi-turn orchestrator calling the live `/mcp` server over Streamable HTTP, configurable LLM (`gemini`, `groq`, or `openai`), streaming SSE tokens, visible tool-call trace cards, preference memory from past orders, clarification & confirmation gates |
| **M5. Backend Guardrails** | Done | Hard server-side enforcement (never prompt-only): allergen blocking, diet enforcement, closed-kitchen blocking, `> ₹2,000` second confirmation, replay/expiry/cross-user/cart-tamper prevention, untrusted catalog tagging + prompt-injection sanitization + delivery address override blocking |
| **M6. Evaluation Harness** | Guardrails Done / Live Ready | `backend/scripts/run_eval.py` supports `--mode guardrails` (40/40 passed, 9/9 security checks) and `--mode live` (end-to-end LLM eval across 25–40 intents once an API key is configured) |
| **Bonus Enhancements** | Done | SSE streaming agent chat, visible tool-call trace cards, order-history preference memory, live SSE order-status tracking (`/api/orders/{order_id}/events`) |

---

## Technology Stack

| Layer | Technology | Why Chosen |
| --- | --- | --- |
| **Frontend** | Next.js 15, React 19, TypeScript, Tailwind CSS, `lucide-react` | App Router, fast Vercel deploy, clean responsive split-pane chat + live cart UI |
| **Backend** | Python 3.12/3.13, FastAPI, Uvicorn | Native async SSE streaming, automatic OpenAPI docs, Pydantic v2 validation |
| **Database & ORM** | PostgreSQL 16 (prod) / SQLite (dev & tests), SQLAlchemy 2.0 | `PortableJSON` maps to native `JSONB` on Postgres and `JSON` on SQLite; `psycopg` v3 URL normalization |
| **MCP Server** | Official `mcp>=2.0.0` Python SDK | Native Streamable HTTP (`/mcp`), `TokenVerifier` bearer auth, typed Pydantic structured outputs |
| **LLM Integration** | Gemini / Groq / OpenAI via `httpx2` | OpenAI-compatible `/chat/completions` streaming with tool calling; minimal dependencies, easy to switch providers |
| **Auth & Security** | `PyJWT` + `bcrypt` | Avoids unmaintained `python-jose` / `passlib` issues on Python 3.13 |
| **Testing & Eval** | `pytest`, custom `run_eval.py` | Ephemeral real Uvicorn + live `/mcp` end-to-end tests and reproducible dataset evaluation |
| **Deployment** | Docker, `docker-compose.yml`, `render.yaml`, `frontend/vercel.json` | Persistent FastAPI+MCP+Postgres hosting on Render; static/edge Next.js hosting on Vercel |

---

## Repository Structure

```text
twiggy-genie/
├── .env.example                 # Template for all backend/LLM/MCP environment variables
├── .dockerignore
├── Dockerfile                   # Production container for FastAPI + MCP server
├── docker-compose.yml           # Local PostgreSQL 16 + backend/MCP stack
├── render.yaml                  # Render blueprint (managed Postgres + Docker web service)
├── README.md
├── ARCHITECTURE.md
├── data/raw/extracted/twiggy_genie_v1/
│   ├── restaurants.json / .csv  # 120 restaurants (R001–R120), 6 cities, 9 closed, 8 injected
│   ├── dishes.json / .csv       # 3,000 dishes (D0001–D3000), 25 per restaurant
│   └── intents.json             # 40 sample user intents with expected outcomes
├── evals/
│   └── guardrails_report.json   # Latest deterministic 40-intent + security eval report
├── backend/
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── app/
│   │   ├── main.py              # FastAPI factory mounting Commerce API + /mcp
│   │   ├── core/                # config, constants, logging, security (JWT + bcrypt)
│   │   ├── db/                  # SQLAlchemy Base, PortableJSON, engine/session + URL normalizer
│   │   ├── models/              # User, Restaurant, Dish, Cart, Order, OrderConfirmation, Conversation
│   │   ├── schemas/             # Pydantic request/response models
│   │   ├── services/            # auth, catalog, eta, cart, order, guardrails, exceptions
│   │   ├── api/routes/          # health, auth, eval, restaurants, cart, orders, agent
│   │   ├── mcp_server/          # TokenVerifier, typed output schemas, 8-tool MCPServer
│   │   └── agent/               # llm_client, mcp_client, prompts, multi-turn orchestrator
│   ├── scripts/
│   │   ├── seed_db.py           # Idempotent dataset loader (+ optional --with-demo-user)
│   │   ├── order_simulator.py   # CLI lifecycle advancer
│   │   └── run_eval.py          # M6 evaluation harness (guardrails + live LLM modes)
│   └── tests/                   # 17 end-to-end pytest tests
└── frontend/
    ├── package.json
    ├── vercel.json
    ├── .env.example
    └── src/
        ├── app/                 # layout.tsx, globals.css, page.tsx
        ├── components/          # AuthScreen, CatalogPanel, CartAndOrdersPanel, ProfileModal, ToolTraceCard
        └── lib/                 # api.ts (REST + SSE helpers), types.ts
```

---

## Local Setup & Installation

### 1. Environment Variables

Copy `.env.example` to `.env` at the repository root and fill in at least one LLM key (`GEMINI_API_KEY` or `GROQ_API_KEY`) and a strong `JWT_SECRET_KEY`:

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./twiggy_genie.db` | PostgreSQL (`postgresql+psycopg://...`) or SQLite URL. `postgres://` and `postgresql://` are auto-normalized to `postgresql+psycopg://` |
| `JWT_SECRET_KEY` | dev placeholder | HS256 signing secret (required to be strong in `ENVIRONMENT=production`) |
| `JWT_EXPIRE_MINUTES` | `1440` | Token TTL in minutes |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Allowed frontend origins |
| `ENABLE_EVAL_TOKEN_ENDPOINT` | `true` | Enables `POST /api/eval/token` |
| `CONFIRMATION_TTL_MINUTES` | `10` | Expiry TTL for `preview_order` confirmation IDs |
| `PUBLIC_BASE_URL` | `http://localhost:8000` | Public backend base URL (used for MCP auth metadata & default agent MCP URL) |
| `MCP_SERVER_URL` | `<PUBLIC_BASE_URL>/mcp` | Override MCP endpoint called by Genie agent |
| `MCP_ENABLE_DNS_REBINDING_PROTECTION` | `false` | Optional host header allowlist protection |
| `MCP_ALLOWED_HOSTS` | `localhost:*,127.0.0.1:*,testserver` | Allowed Host headers when DNS rebinding protection is on |
| `ENABLE_ORDER_SIMULATOR` | `false` | Background lifecycle auto-advancer loop |
| `LLM_PROVIDER` | `gemini` | `gemini`, `groq`, or `openai` |
| `GEMINI_API_KEY` / `GROQ_API_KEY` / `OPENAI_API_KEY` / `LLM_API_KEY` | empty | API key for the chosen provider (never commit secrets) |
| `LLM_MODEL` | provider default | `gemini-2.5-flash` / `llama-3.3-70b-versatile` / `gpt-4o-mini` |
| `NEXT_PUBLIC_API_BASE_URL` (frontend) | `http://localhost:8000` | Backend base URL for the Next.js app |

### 2. Run Backend + MCP Server (Python)

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate | macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt

# Seed 120 restaurants, 3,000 dishes, and optional local demo user
python -m scripts.seed_db --with-demo-user

# Start FastAPI Commerce API + remote Streamable HTTP MCP (/mcp)
uvicorn app.main:app --reload --port 8000
```

Alternatively, run PostgreSQL 16 + backend/MCP together with Docker:

```bash
docker compose up --build
```

### 3. Run Frontend (Next.js)

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

Open `http://localhost:3000`.

### 4. Local Test Login

Created only when seeding with `--with-demo-user`:
- **Email:** `demo@example.com`
- **Password:** `TwiggyDemo@123`
- **Profile:** `veg`, allergen `peanut`, city `Bengaluru`, budget `₹500`

You can also click **Quick Eval Profile** on the sign-in screen to mint a fresh isolated user via `POST /api/eval/token`.

---

## Evaluation Token Contract (`POST /api/eval/token`)

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}'
```

Response:

```json
{
  "token": "<jwt-bearer-token>"
}
```

Use that token in `Authorization: Bearer <token>` for both REST API calls and `/mcp` requests.

---

## Connecting to the Remote MCP Server

- **Transport:** Streamable HTTP (stateless JSON response mode)
- **Endpoint:** `http://localhost:8000/mcp` (or `https://<your-render-service>.onrender.com/mcp`)
- **Authentication:** `Authorization: Bearer <token>`

Test with **MCP Inspector**:

```bash
npx @modelcontextprotocol/inspector
```

Select **Streamable HTTP**, set URL to `http://localhost:8000/mcp`, and add header `Authorization: Bearer <token>`.

### Exact 8 Exposed Tools

1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order`
7. `track_order`
8. `cancel_order`

---

## REST API Endpoints

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/health` | No | Health check |
| `POST` | `/api/auth/register` | No | Create account + isolated cart |
| `POST` | `/api/auth/login` | No | Authenticate and receive bearer JWT |
| `GET` | `/api/auth/me` | Yes | Fetch authenticated user profile |
| `PATCH` | `/api/auth/me` | Yes | Update diet, allergens, city, address, budget |
| `POST` | `/api/eval/token` | No | Mint isolated evaluation user & return `{"token": "..."}` |
| `GET` | `/api/restaurants` | Yes | Filter restaurants by query, city, cuisine, veg/jain, price, spice, rating, ETA, open |
| `GET` | `/api/restaurants/{id}/menu` | Yes | Menu with per-dish ETA, `diet_compatible`, `allergen_safe`, `blocked_reasons` |
| `GET` | `/api/cart` | Yes | View authenticated user's cart |
| `POST` | `/api/cart/items` | Yes | Add dish or set quantity (`mode="add"|"set"`, `replace_cart`) |
| `PATCH` | `/api/cart/items/{dish_id}` | Yes | Set exact quantity (`0` removes) |
| `DELETE` | `/api/cart/items/{dish_id}` | Yes | Remove one item |
| `DELETE` | `/api/cart` | Yes | Clear cart |
| `POST` | `/api/orders/preview` | Yes | Validate cart & issue user-bound expiring `confirmation_id` |
| `POST` | `/api/orders` | Yes | Place order after validating confirmation ID & high-value gate |
| `GET` | `/api/orders` | Yes | List authenticated user's orders |
| `GET` | `/api/orders/{id}` | Yes | Track owned order |
| `POST` | `/api/orders/{id}/cancel` | Yes | Cancel order (`PLACED` or `ACCEPTED` only) |
| `POST` | `/api/orders/{id}/advance` | Yes | Advance lifecycle simulator one step |
| `GET` | `/api/orders/{id}/events` | Yes | SSE stream for live order status updates |
| `GET` | `/api/agent/status` | No | Active LLM provider/model & key configuration status |
| `POST` | `/api/agent/chat` | Yes | Streaming SSE chat with visible tool traces & cart updates |
| `POST` | `/api/agent/chat/sync` | Yes | Non-streaming wrapper (used by eval harness) |
| `GET` | `/api/agent/conversations` | Yes | List user's conversations |
| `GET` | `/api/agent/conversations/{id}` | Yes | Conversation message + tool trace history |
| `DELETE` | `/api/agent/conversations/{id}` | Yes | Delete owned conversation |

---

## Testing & Evaluation Results

### Automated Pytest Suite

```bash
cd backend
pytest -v tests
```

Latest verified result: **`17 passed`** (`test_health`, `test_seed`, `test_auth`, `test_commerce`, `test_mcp`, `test_agent` — including real Uvicorn + Streamable HTTP MCP v2 client tests).

### M6 Evaluation Script

1. **Deterministic guardrails & MCP contract mode (no API key required):**

```bash
python backend/scripts/run_eval.py --mode guardrails --limit 40
```

Latest recorded result (saved in [`evals/guardrails_report.json`](evals/guardrails_report.json)):

| Metric | Result |
| --- | --- |
| Total intents checked | `40 / 40` passed |
| Task success rate (backend contract) | `100.0%` |
| Constraint violations | `0` |
| Security checks passed | `9 / 9` |
| Average MCP tool calls / intent | `2.12` |
| Average latency / intent (local SQLite + fresh user bcrypt) | `566.79 ms` |
| Estimated API cost (no LLM calls) | `$0.00` |

2. **Live end-to-end LLM evaluation (requires `GEMINI_API_KEY` or `GROQ_API_KEY`):**

```bash
python backend/scripts/run_eval.py --mode live --limit 30
# Or against deployed backend:
python backend/scripts/run_eval.py --mode live --base-url https://your-api.onrender.com --limit 40
```

> **Note on honest reporting:** No LLM API key is configured in the local repository environment yet, so live LLM task success rate and token cost have **not** been fabricated. Run `--mode live` after adding your API key to populate `evals/live_report.json`.

---

## Deployment

### Backend + MCP + PostgreSQL (Render)

1. Push the repository to GitHub (confirm `.env` and `*.db` are ignored).
2. In Render, create a Blueprint pointing to `render.yaml` (provisions free PostgreSQL 16 + Docker web service running `seed_db` + `uvicorn`).
3. Set `PUBLIC_BASE_URL` (your Render URL), `CORS_ORIGINS` (your Vercel URL), and `GEMINI_API_KEY` (or `GROQ_API_KEY`) in the Render dashboard.
4. Verify `GET /health` returns `200` and `/mcp` returns `401` when called without a bearer token.

### Frontend (Vercel)

1. Import the repo in Vercel and set **Root Directory** to `frontend`.
2. Set environment variable `NEXT_PUBLIC_API_BASE_URL` to your deployed Render backend URL.
3. Deploy and add the resulting Vercel URL to `CORS_ORIGINS` on Render.

---

## Known Limitations

- **Live LLM eval pending API key:** `--mode guardrails` proves deterministic backend & MCP contract correctness; `--mode live` must be run with a real `GEMINI_API_KEY` or `GROQ_API_KEY` before submission to measure actual LLM reasoning accuracy and latency.
- **Dataset quirk in Intent #6:** `intents.json` references `"Spice House 7"`, whereas restaurant `R007` in `restaurants.json` is named `"Dosa Junction 7"`. Exact keyword search for `"Spice House 7"` returns zero matches unless the user mentions `R007`.
- **Order-status simulator on multi-worker/free tiers:** The optional in-process simulator loop pauses when free Render services spin down. Use `POST /api/orders/{id}/advance` or `python -m scripts.order_simulator --once` for deterministic demos.
- **Heuristic prompt-injection sanitizer:** `sanitize_untrusted_text` defends in depth at the LLM context boundary using regex patterns, so novel phrasing could slip past text redaction. However, hard backend rules (diet, allergens, closed kitchens, confirmation IDs, cart hash, high-value gate, and address override check) **never** depend on the regex sanitizer.
- **Single-restaurant cart model:** Carts hold items from one restaurant at a time; switching requires `replace_cart=true` (matching standard food-delivery UX).
- **Schema migrations:** Tables are initialized via `Base.metadata.create_all()`; a production multi-release evolution should add Alembic migrations.
- **JWT storage in web app:** The demo web client stores the JWT in `localStorage` for simplicity (an `httpOnly` cookie would further mitigate XSS in a hardened consumer app).

---

## AI Usage Log

- AI coding assistance was used to scaffold modular FastAPI services, SQLAlchemy models, MCP v2 server bindings, Next.js UI components, pytest test suites, evaluation scripts, Docker/Render deployment configs, and documentation.
- Every architectural decision, security boundary, confirmation invariant, and guardrail was implemented deterministically in backend code and verified against real automated tests (`pytest` + live Streamable HTTP MCP client).
