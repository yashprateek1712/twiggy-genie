# Twiggy Genie — AI Food-Ordering Assistant

**India AI Open · Round 2**

Twiggy Genie is a safety-first, conversational food-ordering application built around a shared commerce service layer. It combines a FastAPI commerce backend, an authenticated remote Model Context Protocol (MCP) server, an LLM-powered agent, and a Next.js web interface.

The project is designed as a competition-ready prototype with explicit server-side safety controls. The phrase *production-style* describes its architecture; it should not be read as a claim that the current deployment has undergone a production security audit or operational hardening.

## System at a glance

1. **Twiggy Commerce API** — FastAPI, SQLAlchemy 2.0, and PostgreSQL/SQLite. Provides authentication, user dietary and allergen profiles, restaurant and menu search, carts, checkout, order tracking, cancellation, and server-sent events (SSE).
2. **Twiggy MCP Server** — Official MCP Python SDK v2, exposed through Streamable HTTP at `/mcp`. It exposes exactly eight authenticated, typed tools and calls the same domain services used by the REST API.
3. **Genie Agent** — A controlled multi-turn orchestrator that calls a configurable Gemini, Groq, or OpenAI-compatible model and invokes commerce actions through a real MCP `ClientSession` over HTTP.
4. **Genie Web App** — Next.js 15, React 19, TypeScript, and Tailwind CSS. Includes authentication, chat streaming, tool-call traces, restaurant/menu browsing, cart management, and live order tracking.

## Feature and requirement status

| Area | Status | Implementation |
| --- | --- | --- |
| M1 — Authentication and profiles | Implemented | Registration, login, HS256 JWTs (`PyJWT`), bcrypt password hashing, diet/allergen preferences, city, address, budget, and per-user data isolation. Includes `POST /api/eval/token` for isolated evaluator accounts. |
| M2 — Commerce API | Implemented | Restaurant search and filtering, menu retrieval, cart operations, price/ETA calculation, preview and order placement, order lifecycle tracking, and cancellation only while an order is `PLACED` or `ACCEPTED`. |
| M3 — Remote MCP server | Implemented | Bearer-token authentication, Streamable HTTP at `/mcp`, exactly eight typed tools, and user-bound expiring single-use order confirmation IDs. |
| M4 — Genie agent | Implemented | Multi-turn orchestration, provider-configurable LLM calls, real HTTP MCP tool execution, SSE token streaming, conversation history, preference context, tool traces, and confirmation gates. |
| M5 — Backend guardrails | Implemented | Deterministic server-side diet/allergen checks, closed-restaurant blocking, high-value confirmation, confirmation replay/expiry/user/cart checks, and delivery-address override protection. Catalog text is treated as untrusted input at the LLM boundary. |
| M6 — Evaluation harness | Implemented; both modes exercised | Deterministic guardrails mode: 40/40 intents and 9/9 security checks passed. Live LLM mode: the first 10 intents completed with 10/10 passed. A larger live run did not complete because the Groq daily request quota was reached. |
| Bonus capabilities | Implemented | SSE agent chat, visible MCP tool traces, preference context derived from order history, order-status SSE, and an optional in-process lifecycle simulator. |

## Technology stack

| Layer | Technology | Role |
| --- | --- | --- |
| Frontend | Next.js 15, React 19, TypeScript, Tailwind CSS, `lucide-react` | App Router UI, chat, catalog, cart, and order tracking |
| Backend | Python 3.12 container, FastAPI, Uvicorn, Pydantic v2 | REST API, request validation, and SSE responses |
| Database | PostgreSQL with psycopg v3; SQLite for local development and tests | Persistent relational state; SQLite foreign keys enabled by connection hook |
| ORM | SQLAlchemy 2.0 | Models, queries, and unit-of-work/session management |
| MCP | Official `mcp` Python SDK v2 | Authenticated Streamable HTTP server with typed tool schemas |
| LLM integration | Gemini, Groq, or OpenAI-compatible API via `httpx2` | Streaming chat completions and tool calling |
| Authentication | `PyJWT` and `bcrypt` | HS256 tokens and password hashing |
| Tests and evaluation | `pytest`, custom `backend/scripts/run_eval.py` | Backend/MCP tests, deterministic contract checks, and live LLM evaluation |
| Deployment | Docker, Render Blueprint, Neon PostgreSQL, Vercel | Backend/API/MCP hosting, external persistent database, and frontend hosting |

## Repository layout

```text
twiggy-genie/
├── .env.example
├── .dockerignore
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── render.yaml                 # Render Docker web service; DATABASE_URL is external
├── README.md
├── ARCHITECTURE.md
├── data/raw/extracted/twiggy_genie_v1/
│   ├── restaurants.csv         # 120 restaurants
│   ├── restaurants.json
│   ├── dishes.csv              # 3,000 dishes
│   ├── dishes.json
│   └── intents.json            # 40 evaluation intents
├── evals/
│   ├── guardrails_report_20261226.json
│   └── live_report_after_allergy_fix.json
├── backend/
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── app/
│   │   ├── main.py             # FastAPI app factory; mounts REST routes and /mcp
│   │   ├── core/               # Settings, constants, logging, JWT/password security
│   │   ├── db/                 # SQLAlchemy Base, engine, sessions, URL normalization
│   │   ├── models/             # User, restaurant, dish, cart, order, confirmation, conversation
│   │   ├── schemas/            # Pydantic API schemas
│   │   ├── services/           # Auth, catalog, ETA, cart, order, guardrails
│   │   ├── api/routes/         # Health, auth, eval, restaurants, cart, orders, agent
│   │   ├── mcp_server/         # Bearer verifier, typed outputs, eight MCP tools
│   │   └── agent/              # LLM client, MCP bridge, prompts, orchestrator
│   ├── scripts/
│   │   ├── seed_db.py
│   │   ├── order_simulator.py
│   │   └── run_eval.py
│   └── tests/
└── frontend/
    ├── package.json
    ├── package-lock.json
    ├── vercel.json
    ├── .env.example
    └── src/
        ├── app/
        ├── components/
        └── lib/
```

## Local setup

### 1. Prerequisites

- Python 3.12 recommended (the production Docker image uses `python:3.12-slim`).
- Node.js compatible with the installed Next.js 15 toolchain and npm.
- An LLM API key for conversational agent use. The deterministic guardrails evaluation does not require an LLM key.

### 2. Backend environment

From the repository root, copy the example file and generate a strong JWT secret:

**Windows CMD**

```cmd
copy .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

**macOS/Linux**

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Put the generated value in `JWT_SECRET_KEY`. Set the API key for the selected provider in `.env`. Do not commit `.env` or share its contents.

| Variable | Default / example | Purpose |
| --- | --- | --- |
| `ENVIRONMENT` | `development` | Set to `production` on the hosted backend. |
| `DATABASE_URL` | SQLite URL in `.env.example` | SQLAlchemy database URL. PostgreSQL URLs beginning `postgres://` or `postgresql://` are normalized to `postgresql+psycopg://`. Use a persistent PostgreSQL database for hosted deployments. |
| `JWT_SECRET_KEY` | Example placeholder | HS256 signing key. Production validation rejects known placeholders and requires at least 32 characters. |
| `JWT_EXPIRE_MINUTES` | `1440` | JWT lifetime in minutes. |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated allowed frontend origins. |
| `ENABLE_EVAL_TOKEN_ENDPOINT` | `true` | Enables the evaluator token endpoint. Disable it where it is not needed. |
| `CONFIRMATION_TTL_MINUTES` | `10` | Lifetime of an order preview confirmation. |
| `PUBLIC_BASE_URL` | `http://localhost:8000` | Public backend URL used for MCP auth metadata and the default MCP endpoint. |
| `MCP_SERVER_URL` | Empty; defaults to `${PUBLIC_BASE_URL}/mcp` | Optional explicit MCP URL used by the Genie agent. |
| `MCP_ENABLE_DNS_REBINDING_PROTECTION` | `false` | Enables the MCP transport host protection setting. |
| `MCP_ALLOWED_HOSTS` | Localhost examples | Host allowlist used when MCP DNS-rebinding protection is enabled. |
| `ENABLE_ORDER_SIMULATOR` | `false` | Enables the in-process order lifecycle simulator. |
| `SIMULATOR_INTERVAL_SECONDS` | `15` | Simulator polling interval. |
| `SIMULATOR_MIN_STEP_AGE_SECONDS` | `10` | Minimum age before an active order advances. |
| `LLM_PROVIDER` | `groq` in `.env.example` | `gemini`, `groq`, or `openai`. |
| `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENAI_API_KEY` | Empty | Provider API key. Set the key matching `LLM_PROVIDER`. `LLM_API_KEY` can also supply a direct key. |
| `LLM_MODEL` | Provider default | Optional model override. Current Groq default is `openai/gpt-oss-120b`. |
| `LLM_BASE_URL` | Provider default | Optional OpenAI-compatible API base URL override. |
| `LLM_TIMEOUT_SECONDS` | `45` | LLM request timeout. |
| `MAX_AGENT_TOOL_STEPS` | `8` | Maximum tool-call loop steps per agent turn. |
| `DATASET_DIR` | `../data/raw/extracted/twiggy_genie_v1` | Dataset directory; relative paths resolve from the backend package base directory. |

### 3. Run the backend and MCP server

```bash
cd backend
python -m venv .venv
```

Activate the environment:

```cmd
.venv\Scripts\activate
```

or on macOS/Linux:

```bash
source .venv/bin/activate
```

Install dependencies, seed the database, and start the API:

```bash
python -m pip install -r requirements-dev.txt
python -m scripts.seed_db --with-demo-user
uvicorn app.main:app --reload --port 8000
```

The REST API is available at `http://localhost:8000`; the MCP endpoint is `http://localhost:8000/mcp`; FastAPI's interactive docs are at `http://localhost:8000/docs`.

Alternatively, run the local Docker Compose stack:

```bash
docker compose up --build
```

### 4. Run the frontend

In a second terminal:

```bash
cd frontend
```

Create `frontend/.env.local` from `frontend/.env.example` and set `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000`. Then:

```bash
npm ci
npm run dev
```

Open `http://localhost:3000`.

### 5. Demo account

The optional `--with-demo-user` seed flag creates a local demo account:

- Email: `demo@example.com`
- Password: `TwiggyDemo@123`
- Profile: vegetarian, peanut allergen, Bengaluru, ₹500 budget

This is a local demonstration credential only. Do not use it for a public production deployment. The sign-in screen also provides a **Quick Eval Profile** option that uses `POST /api/eval/token` to create an isolated evaluator account.

## MCP tools

The MCP server uses Streamable HTTP at `/mcp` and requires `Authorization: Bearer <JWT>`.

It exposes exactly these eight tools:

1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order`
7. `track_order`
8. `cancel_order`

Each tool resolves the authenticated user from the verified bearer token and delegates to the shared service layer. To inspect the tools, run `npx @modelcontextprotocol/inspector`, choose Streamable HTTP, set the server URL, and supply a valid bearer token in the request headers.

## REST API surface

All routes below are mounted on the FastAPI application. Routes marked **Yes** require a valid bearer JWT.

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/health` | No | Health check |
| `POST` | `/api/auth/register` | No | Register a user and create an isolated cart |
| `POST` | `/api/auth/login` | No | Authenticate and issue JWT |
| `GET` | `/api/auth/me` | Yes | Read the current profile |
| `PATCH` | `/api/auth/me` | Yes | Update dietary/allergen preferences and delivery profile |
| `POST` | `/api/eval/token` | No | Create an isolated evaluation user and issue JWT |
| `GET` | `/api/restaurants` | Yes | Search and filter restaurants |
| `GET` | `/api/restaurants/{id}/menu` | Yes | Read a menu with diet/allergen compatibility metadata |
| `GET` | `/api/cart` | Yes | Read the current user's cart |
| `POST` | `/api/cart/items` | Yes | Add an item or set quantity; optionally replace the cart's restaurant |
| `PATCH` | `/api/cart/items/{dish_id}` | Yes | Set an item's exact quantity (`0` removes it) |
| `DELETE` | `/api/cart/items/{dish_id}` | Yes | Remove an item |
| `DELETE` | `/api/cart` | Yes | Clear the cart |
| `POST` | `/api/orders/preview` | Yes | Validate cart and issue confirmation ID |
| `POST` | `/api/orders` | Yes | Place order using a valid confirmation ID |
| `GET` | `/api/orders` | Yes | List the current user's orders |
| `GET` | `/api/orders/{id}` | Yes | Read an owned order |
| `POST` | `/api/orders/{id}/cancel` | Yes | Cancel an order in an eligible state |
| `POST` | `/api/orders/{id}/advance` | Yes | Advance the order lifecycle by one step |
| `GET` | `/api/orders/{id}/events` | Yes | Stream order-status events over SSE |
| `GET` | `/api/agent/status` | No | Report selected provider/model and key configuration status |
| `POST` | `/api/agent/chat` | Yes | Stream an agent turn and tool traces over SSE |
| `POST` | `/api/agent/chat/sync` | Yes | Synchronous agent wrapper used by evaluation |
| `GET` | `/api/agent/conversations` | Yes | List the user's conversations |
| `GET` | `/api/agent/conversations/{id}` | Yes | Read an owned conversation and its traces |
| `DELETE` | `/api/agent/conversations/{id}` | Yes | Delete an owned conversation |

## Testing and evaluation

### Backend tests

From the `backend/` directory:

```bash
python -m pytest -q tests
```

**Verified on 26 December 2026: 20 tests passed.** The suite covers configuration, health, seeding, authentication, commerce, MCP, and agent behavior, including real Uvicorn/Streamable HTTP MCP integration tests.

### Deterministic guardrails evaluation — no LLM calls

From `backend/`:

```bash
python scripts/run_eval.py --mode guardrails --limit 40 --output ..\evals\guardrails_report_20261226.json
```

Recorded result: `evals/guardrails_report_20261226.json`.

| Metric | Recorded result |
| --- | ---: |
| Intents passed | **40 / 40** |
| Task success rate | **100.0%** |
| Constraint violations | **0** |
| Security checks | **9 / 9 passed** |
| Average tool calls per intent | `2.12` |
| Average latency per intent | `601.14 ms` |
| Estimated LLM API cost | **$0.00** |

This mode starts an ephemeral local FastAPI/MCP test server backed by a temporary SQLite database. It checks the 40 intent profiles through authenticated MCP calls and runs additional adversarial/security checks. It does not call an LLM; the zero API cost is therefore expected. The nine security checks include unauthenticated MCP rejection, closed-restaurant blocking, injection flagging/sanitization, forged/expired/replayed/cross-user confirmation rejection, address-hijack rejection, and the high-value confirmation gate.

### Live LLM evaluation — real model calls

The live mode exercises the agent through the evaluation-token endpoint, synchronous agent chat, the configured LLM, and the real MCP endpoint. It requires a valid provider key and sufficient provider quota.

Run from `backend/`:

```bash
python scripts/run_eval.py --mode live --limit 25 --output ..\evals\live_report.json
```

For a hosted backend:

```bash
python scripts/run_eval.py --mode live --base-url https://YOUR-API.onrender.com --limit 25 --output ..\evals\live_report.json
```

**Recorded live result (Groq, `openai/gpt-oss-120b`):** the first 10 intents completed with **10/10 passed**, **0 constraint violations**, `979.4 ms` average latency, `0.8` average tool calls, and an estimated total cost of `$0.013384`. Evidence: `evals/live_report_after_allergy_fix.json`.

A larger 25-intent live run was attempted but did not complete: the Groq daily request quota was reached during execution. Therefore, this repository does **not** claim a completed 25- or 40-intent live LLM score. The 40-intent deterministic result and the 10-intent live result are separate measurements and should be described separately.

## Deployment

### Backend and MCP on Render

The committed `render.yaml` defines a **Docker web service only**. It does not provision a Render PostgreSQL database. Use an external persistent PostgreSQL provider, such as Neon, and add its connection string to the Render service as `DATABASE_URL`.

1. Create a PostgreSQL database and copy its connection string from the provider dashboard. Keep it private.
2. In Render, create a Blueprint from this GitHub repository and select the committed `render.yaml`.
3. In the web service environment, provide:
   - `DATABASE_URL` — the external PostgreSQL connection string (Neon pooled connection string is suitable for a web app).
   - `PUBLIC_BASE_URL` — the public Render service URL, for example `https://twiggy-genie-api.onrender.com`.
   - `CORS_ORIGINS` — the exact deployed Vercel origin, with no path (for example `https://twiggy-genie.vercel.app`).
   - `GROQ_API_KEY` or the key for the selected `LLM_PROVIDER`.
4. Keep the Blueprint-generated `JWT_SECRET_KEY`; do not replace it with a development placeholder.
5. Confirm the service starts, `GET /health` returns HTTP 200, and an unauthenticated request to `/mcp` is rejected with HTTP 401.

The Docker image runs the seed script before starting Uvicorn. The FastAPI lifespan also creates missing tables and seeds the catalog if the restaurant table is empty. Table creation uses SQLAlchemy metadata; this project does not yet include Alembic migrations.

### Frontend on Vercel

1. Import `https://github.com/yashprateek1712/twiggy-genie` into Vercel.
2. Set the project **Root Directory** to `frontend`.
3. Set `NEXT_PUBLIC_API_BASE_URL` to the deployed Render backend origin (for example `https://twiggy-genie-api.onrender.com`). This value is public and is embedded into the frontend build.
4. Deploy the frontend, then add its exact origin to the backend's `CORS_ORIGINS` and redeploy/restart the backend if required.
5. Test registration/login, restaurant search, chat, cart operations, checkout preview, and order tracking from the deployed frontend.

## Known limitations and scope

- **Live LLM evaluation coverage:** only the first 10 live intents have a completed recorded run. The attempted 25-intent run was interrupted by the Groq daily request quota. A full live benchmark needs sufficient provider quota.
- **Dataset naming inconsistency:** intent 6 refers to `Spice House 7`, while restaurant `R007` is named `Dosa Junction 7`. The exact name search therefore does not resolve to that seeded restaurant.
- **In-process order simulator:** the optional simulator runs inside the web process. It can pause when a free hosting instance sleeps or restarts. For deterministic demos, call `POST /api/orders/{id}/advance` or run `python -m scripts.order_simulator --once` from `backend/`.
- **Prompt-injection sanitizer:** regex-based catalog-text sanitization is defense in depth, not a complete natural-language prompt-injection solution. Deterministic commerce rules remain enforced in backend services and do not depend on the regex sanitizer.
- **Single-restaurant cart:** a cart contains items from one restaurant at a time. Switching restaurants requires `replace_cart=true`.
- **Schema evolution:** startup uses `Base.metadata.create_all()`. Alembic migrations should be added before evolving a persistent production schema across releases.
- **Browser token storage:** the demo frontend stores the JWT in `localStorage`. An `HttpOnly`, `Secure`, appropriately configured cookie-based session would be preferable for a hardened consumer application.
- **Operational hardening:** rate limiting, observability/alerting, backups, migration workflows, and a formal security review are outside the current competition prototype scope.

## AI usage note

AI coding assistance was used during implementation for scaffolding, code iteration, tests, and documentation. The application’s core commerce invariants—diet/allergen checks, restaurant-open checks, user scoping, confirmation expiry/replay/cart validation, and high-value order confirmation—are implemented in backend code rather than relying solely on prompt instructions. They are covered by automated tests and the deterministic MCP/guardrails evaluation.
