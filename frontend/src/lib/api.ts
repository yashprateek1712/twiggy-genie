import type {
  AgentStatus,
  CartState,
  ConversationSummary,
  DietType,
  MenuResponse,
  OrderPreview,
  OrderRecord,
  RestaurantItem,
  ToolTrace,
  UserProfile,
} from "./types";

const PRODUCTION_API_BASE = "https://twiggy-genie-api-9je5.onrender.com";
const LOCAL_API_BASE = "http://localhost:8000";

// NEXT_PUBLIC_* values are embedded at build time by Next.js. The production
// fallback prevents a missing Vercel variable from silently calling localhost.
export const API_BASE = (
  process.env.NEXT_PUBLIC_API_BASE_URL?.trim() ||
  (process.env.NODE_ENV === "production" ? PRODUCTION_API_BASE : LOCAL_API_BASE)
).replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;
  code?: string;
  details?: Record<string, unknown>;

  constructor(message: string, status: number, code?: string, details?: Record<string, unknown>) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

async function fetchApi(url: string, options: RequestInit = {}): Promise<Response> {
  try {
    return await fetch(url, options);
  } catch (error) {
    const reason = error instanceof Error ? error.message : "Network request failed";
    throw new ApiError(
      `Could not reach the Twiggy Genie backend at ${API_BASE}. Check that the Render API is live and that CORS_ORIGINS includes https://twiggy-genie-lyart-zeta.vercel.app. (${reason})`,
      0,
      "network_error"
    );
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) headers.Authorization = `Bearer ${token}`;

  const resp = await fetchApi(`${API_BASE}${path}`, { ...options, headers });
  if (resp.status === 204) return undefined as T;

  const body = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const detail =
      typeof body?.detail === "string"
        ? body.detail
        : Array.isArray(body?.detail)
          ? body.detail.map((item: { msg?: string }) => item.msg).join(", ")
          : `Request failed (HTTP ${resp.status})`;
    throw new ApiError(detail, resp.status, body?.error, body?.details);
  }
  return body as T;
}

export async function getAgentStatus(): Promise<AgentStatus> {
  return request<AgentStatus>("/api/agent/status");
}

export async function loginUser(email: string, password: string) {
  return request<{ access_token: string; user: UserProfile }>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export async function registerUser(payload: {
  email: string;
  full_name: string;
  password: string;
  diet: DietType;
  allergens: string[];
  city: string;
  address: string;
  default_budget: number | null;
}) {
  return request<{ access_token: string; user: UserProfile }>("/api/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function issueEvalToken(payload: {
  diet: DietType;
  allergens: string[];
  city: string;
  budget: number | null;
}) {
  return request<{ token: string }>("/api/eval/token", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getMe(token: string): Promise<UserProfile> {
  return request<UserProfile>("/api/auth/me", {}, token);
}

export async function updateMe(
  token: string,
  payload: Partial<{
    full_name: string;
    diet: DietType;
    allergens: string[];
    city: string;
    address: string;
    default_budget: number | null;
  }>
): Promise<UserProfile> {
  return request<UserProfile>("/api/auth/me", { method: "PATCH", body: JSON.stringify(payload) }, token);
}

export async function searchRestaurants(
  token: string,
  params: Record<string, string | number | boolean | undefined>
): Promise<{ count: number; city: string; restaurants: RestaurantItem[] }> {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== "" && value !== false) query.set(key, String(value));
  });
  return request(`/api/restaurants?${query.toString()}`, {}, token);
}

export async function getMenu(token: string, restaurantId: string): Promise<MenuResponse> {
  return request<MenuResponse>(`/api/restaurants/${encodeURIComponent(restaurantId)}/menu`, {}, token);
}

export async function getCart(token: string): Promise<CartState> {
  return request<CartState>("/api/cart", {}, token);
}

export async function addCartItem(
  token: string,
  payload: { dish_id: string; quantity?: number; mode?: "add" | "set"; replace_cart?: boolean }
): Promise<CartState> {
  return request<CartState>("/api/cart/items", { method: "POST", body: JSON.stringify(payload) }, token);
}

export async function removeCartItem(token: string, dishId: string): Promise<CartState> {
  return request<CartState>(`/api/cart/items/${encodeURIComponent(dishId)}`, { method: "DELETE" }, token);
}

export async function clearCart(token: string): Promise<CartState> {
  return request<CartState>("/api/cart", { method: "DELETE" }, token);
}

export async function previewOrder(token: string, deliveryAddress?: string): Promise<OrderPreview> {
  return request<OrderPreview>(
    "/api/orders/preview",
    {
      method: "POST",
      body: JSON.stringify(deliveryAddress ? { delivery_address: deliveryAddress } : {}),
    },
    token
  );
}

export async function placeOrder(
  token: string,
  payload: { confirmation_id: string; high_value_confirmed?: boolean; delivery_address?: string }
): Promise<OrderRecord> {
  return request<OrderRecord>("/api/orders", { method: "POST", body: JSON.stringify(payload) }, token);
}

export async function listOrders(token: string): Promise<{ count: number; orders: OrderRecord[] }> {
  return request("/api/orders", {}, token);
}

export async function advanceOrder(token: string, orderId: string): Promise<OrderRecord> {
  return request<OrderRecord>(`/api/orders/${encodeURIComponent(orderId)}/advance`, { method: "POST" }, token);
}

export async function cancelOrder(
  token: string,
  orderId: string,
  reason = "Cancelled from web app"
): Promise<OrderRecord> {
  return request<OrderRecord>(
    `/api/orders/${encodeURIComponent(orderId)}/cancel`,
    { method: "POST", body: JSON.stringify({ reason }) },
    token
  );
}

export async function listConversations(token: string): Promise<{ conversations: ConversationSummary[] }> {
  return request("/api/agent/conversations", {}, token);
}

export async function getConversation(
  token: string,
  conversationId: string
): Promise<{
  id: string;
  title: string;
  messages: {
    id: string;
    role: "user" | "assistant";
    content: string;
    tool_calls: ToolTrace[];
    latency_ms: number | null;
  }[];
}> {
  return request(`/api/agent/conversations/${encodeURIComponent(conversationId)}`, {}, token);
}

export async function parseSSEStream(
  response: Response,
  onEvent: (eventName: string, data: Record<string, unknown>) => void
): Promise<void> {
  if (!response.body) throw new Error("Streaming response body missing.");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let separatorIndex = buffer.indexOf("\n\n");

    while (separatorIndex !== -1) {
      const rawBlock = buffer.slice(0, separatorIndex);
      buffer = buffer.slice(separatorIndex + 2);
      let eventName = "message";
      const dataLines: string[] = [];

      for (const rawLine of rawBlock.split("\n")) {
        const line = rawLine.trimEnd();
        if (!line || line.startsWith(":")) continue;
        if (line.startsWith("event:")) eventName = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
      }

      if (dataLines.length > 0) {
        try {
          onEvent(eventName, JSON.parse(dataLines.join("\n")));
        } catch {
          // Ignore malformed keepalive or non-JSON SSE frames.
        }
      }
      separatorIndex = buffer.indexOf("\n\n");
    }
  }
}

export async function streamGenieChat(
  token: string,
  message: string,
  conversationId: string | null,
  onEvent: (eventName: string, data: Record<string, unknown>) => void,
  signal?: AbortSignal
): Promise<void> {
  const resp = await fetchApi(`${API_BASE}/api/agent/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ message, conversation_id: conversationId }),
    signal,
  });
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}));
    throw new ApiError(
      typeof body?.detail === "string" ? body.detail : `Agent error (HTTP ${resp.status})`,
      resp.status
    );
  }
  await parseSSEStream(resp, onEvent);
}

export async function subscribeOrderEvents(
  token: string,
  orderId: string,
  onUpdate: (order: OrderRecord) => void,
  signal: AbortSignal
): Promise<void> {
  const resp = await fetchApi(`${API_BASE}/api/orders/${encodeURIComponent(orderId)}/events`, {
    headers: { Authorization: `Bearer ${token}` },
    signal,
  });
  if (!resp.ok) return;
  await parseSSEStream(resp, (eventName, data) => {
    if (eventName === "order_status") onUpdate(data as unknown as OrderRecord);
  });
}
