"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Bot,
  LogOut,
  MessageSquarePlus,
  Send,
  Settings2,
  Sparkles,
  Store,
  User as UserIcon,
  UtensilsCrossed,
} from "lucide-react";
import { AuthScreen } from "@/components/AuthScreen";
import { CartAndOrdersPanel } from "@/components/CartAndOrdersPanel";
import { CatalogPanel } from "@/components/CatalogPanel";
import { ProfileModal } from "@/components/ProfileModal";
import { ToolTraceCard } from "@/components/ToolTraceCard";
import {
  getAgentStatus,
  getCart,
  getConversation,
  getMe,
  listConversations,
  listOrders,
  streamGenieChat,
} from "@/lib/api";
import type {
  AgentStatus,
  CartState,
  ChatMessage,
  ConversationSummary,
  OrderRecord,
  ToolTrace,
  UserProfile,
} from "@/lib/types";

const STORAGE_KEY = "twiggy_genie_jwt";

const SUGGESTED_PROMPTS = [
  "Order something spicy under ₹300, vegetarian, no peanuts, delivered within 30 minutes.",
  "Show me top-rated options in my city.",
  "Something nice",
  "Preview my cart before I confirm.",
];

export default function HomePage() {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [booting, setBooting] = useState(true);
  const [agentStatus, setAgentStatus] = useState<AgentStatus | null>(null);
  const [activePane, setActivePane] = useState<"chat" | "catalog">("chat");
  const [showProfileModal, setShowProfileModal] = useState(false);

  const [cart, setCart] = useState<CartState | null>(null);
  const [orders, setOrders] = useState<OrderRecord[]>([]);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const refreshWorkspace = useCallback(async (jwt: string) => {
    const [c, o, convs] = await Promise.all([
      getCart(jwt),
      listOrders(jwt),
      listConversations(jwt),
    ]);
    setCart(c);
    setOrders(o.orders);
    setConversations(convs.conversations);
  }, []);

  useEffect(() => {
    void getAgentStatus().then(setAgentStatus).catch(() => setAgentStatus(null));
    const saved = typeof window !== "undefined" ? window.localStorage.getItem(STORAGE_KEY) : null;
    if (!saved) {
      setBooting(false);
      return;
    }
    getMe(saved)
      .then(async (profile) => {
        setToken(saved);
        setUser(profile);
        await refreshWorkspace(saved);
      })
      .catch(() => {
        window.localStorage.removeItem(STORAGE_KEY);
      })
      .finally(() => setBooting(false));
  }, [refreshWorkspace]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const handleAuthenticated = async (jwt: string, profile: UserProfile) => {
    window.localStorage.setItem(STORAGE_KEY, jwt);
    setToken(jwt);
    setUser(profile);
    setMessages([]);
    setConversationId(null);
    await refreshWorkspace(jwt);
  };

  const handleLogout = () => {
    window.localStorage.removeItem(STORAGE_KEY);
    setToken(null);
    setUser(null);
    setCart(null);
    setOrders([]);
    setMessages([]);
    setConversationId(null);
  };

  const handleLoadConversation = async (id: string) => {
    if (!token) return;
    const detail = await getConversation(token, id);
    setConversationId(detail.id);
    setMessages(
      detail.messages.map((m) => ({
        id: m.id,
        role: m.role,
        content: m.content,
        tool_calls: m.tool_calls || [],
        latency_ms: m.latency_ms,
      }))
    );
    setActivePane("chat");
  };

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!token || !trimmed || sending) return;

    setActivePane("chat");
    setInput("");
    setSending(true);

    const userMsgId = `u-${Date.now()}`;
    const assistantMsgId = `a-${Date.now() + 1}`;
    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", content: trimmed, tool_calls: [] },
      { id: assistantMsgId, role: "assistant", content: "", tool_calls: [] },
    ]);

    try {
      await streamGenieChat(token, trimmed, conversationId, (eventName, data) => {
        if (eventName === "meta" && typeof data.conversation_id === "string") {
          setConversationId(data.conversation_id);
        } else if (eventName === "token" && typeof data.delta === "string") {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId ? { ...m, content: m.content + data.delta } : m
            )
          );
        } else if (eventName === "tool_start") {
          const started: ToolTrace = {
            call_id: String(data.call_id),
            name: String(data.name),
            arguments: (data.arguments as Record<string, unknown>) || {},
            running: true,
          };
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId ? { ...m, tool_calls: [...m.tool_calls, started] } : m
            )
          );
        } else if (eventName === "tool_end") {
          const finished: ToolTrace = {
            call_id: String(data.call_id),
            name: String(data.name),
            arguments: (data.arguments as Record<string, unknown>) || {},
            ok: Boolean(data.ok),
            duration_ms: Number(data.duration_ms ?? 0),
            summary: String(data.summary ?? ""),
            result: (data.result as Record<string, unknown>) || {},
            running: false,
          };
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId
                ? {
                    ...m,
                    tool_calls: m.tool_calls.map((tc) =>
                      tc.call_id === finished.call_id ? finished : tc
                    ),
                  }
                : m
            )
          );
        } else if (eventName === "cart_update") {
          setCart(data as unknown as CartState);
        } else if (eventName === "done") {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId
                ? {
                    ...m,
                    content: String(data.message || m.content),
                    latency_ms: Number(data.latency_ms ?? 0),
                  }
                : m
            )
          );
          void refreshWorkspace(token);
        } else if (eventName === "error") {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId
                ? { ...m, content: String(data.message || "Agent error"), error: true }
                : m
            )
          );
        }
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to reach Genie agent.";
      setMessages((prev) =>
        prev.map((m) => (m.id === assistantMsgId ? { ...m, content: msg, error: true } : m))
      );
    } finally {
      setSending(false);
    }
  };

  if (booting) {
    return (
      <div className="min-h-screen flex items-center justify-center text-sm text-neutral-500">
        Loading Twiggy Genie...
      </div>
    );
  }

  if (!token || !user) {
    return <AuthScreen onAuthenticated={(t, u) => void handleAuthenticated(t, u)} />;
  }

  return (
    <div className="h-screen flex flex-col overflow-hidden bg-[#f6f7f9]">
      {/* Top Navbar */}
      <header className="h-14 shrink-0 bg-neutral-950 text-white px-4 flex items-center justify-between gap-3 border-b border-white/10">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-8 h-8 rounded-lg bg-twiggy-500 flex items-center justify-center shrink-0">
            <UtensilsCrossed className="w-4 h-4 text-white" />
          </div>
          <span className="font-bold tracking-tight whitespace-nowrap">Twiggy Genie</span>

          <div className="hidden md:flex items-center gap-1.5 text-[11px] ml-2">
            <span className="px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 font-medium uppercase">
              {user.diet}
            </span>
            {user.allergens.map((a) => (
              <span key={a} className="px-2 py-0.5 rounded-full bg-rose-500/20 text-rose-300">
                no {a.replace("_", " ")}
              </span>
            ))}
            <span className="px-2 py-0.5 rounded-full bg-white/10 text-neutral-300">
              {user.city}
            </span>
            {user.default_budget && (
              <span className="px-2 py-0.5 rounded-full bg-white/10 text-neutral-300">
                ≤ ₹{user.default_budget}
              </span>
            )}
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {agentStatus && (
            <span
              className={`hidden sm:inline-flex items-center gap-1 text-[11px] px-2.5 py-1 rounded-full ${
                agentStatus.api_key_configured
                  ? "bg-emerald-500/15 text-emerald-300"
                  : "bg-amber-500/20 text-amber-300"
              }`}
            >
              <Sparkles className="w-3 h-3" />
              {agentStatus.api_key_configured
                ? `${agentStatus.provider} · ${agentStatus.model}`
                : "LLM key not set"}
            </span>
          )}
          <button
            type="button"
            onClick={() => setShowProfileModal(true)}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-white/10 hover:bg-white/20 text-xs"
          >
            <Settings2 className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Profile</span>
          </button>
          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-white/10 hover:bg-rose-500/30 text-xs"
            title="Sign out"
          >
            <LogOut className="w-3.5 h-3.5" />
          </button>
        </div>
      </header>

      {/* Main Split Workspace */}
      <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 min-h-0">
        {/* Left pane: Genie Chat or Catalog */}
        <div className="lg:col-span-8 flex flex-col min-h-0">
          <div className="px-4 py-2 bg-white border-b border-neutral-200 flex items-center justify-between gap-2">
            <div className="flex items-center gap-1 bg-neutral-100 rounded-lg p-0.5 text-xs font-medium">
              <button
                type="button"
                onClick={() => setActivePane("chat")}
                className={`px-3 py-1 rounded-md inline-flex items-center gap-1.5 ${
                  activePane === "chat" ? "bg-white text-neutral-900 shadow-sm" : "text-neutral-500"
                }`}
              >
                <Bot className="w-3.5 h-3.5" /> Genie Assistant
              </button>
              <button
                type="button"
                onClick={() => setActivePane("catalog")}
                className={`px-3 py-1 rounded-md inline-flex items-center gap-1.5 ${
                  activePane === "catalog" ? "bg-white text-neutral-900 shadow-sm" : "text-neutral-500"
                }`}
              >
                <Store className="w-3.5 h-3.5" /> Browse Catalog
              </button>
            </div>

            {activePane === "chat" && (
              <div className="flex items-center gap-2">
                {conversations.length > 0 && (
                  <select
                    value={conversationId ?? ""}
                    onChange={(e) => e.target.value && void handleLoadConversation(e.target.value)}
                    className="text-xs border border-neutral-200 rounded-lg px-2 py-1 max-w-[180px] text-neutral-600"
                  >
                    <option value="">History ({conversations.length})</option>
                    {conversations.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.title}
                      </option>
                    ))}
                  </select>
                )}
                <button
                  type="button"
                  onClick={() => {
                    setConversationId(null);
                    setMessages([]);
                  }}
                  className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg border border-neutral-200 hover:bg-neutral-50"
                >
                  <MessageSquarePlus className="w-3.5 h-3.5" /> New
                </button>
              </div>
            )}
          </div>

          {activePane === "catalog" ? (
            <div className="flex-1 min-h-0">
              <CatalogPanel token={token} userCity={user.city} onCartUpdated={setCart} />
            </div>
          ) : (
            <div className="flex-1 flex flex-col min-h-0">
              {agentStatus && !agentStatus.api_key_configured && (
                <div className="mx-4 mt-3 flex items-start gap-2 text-xs bg-amber-50 border border-amber-200 text-amber-900 rounded-xl px-3.5 py-2.5">
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>
                    No LLM API key configured on the backend yet. Add <code>GEMINI_API_KEY</code> or{" "}
                    <code>GROQ_API_KEY</code> to <code>.env</code> and restart to chat with Genie. You can
                    still test the full catalog, guardrails, cart, preview confirmation, and live order
                    tracker in <strong>Browse Catalog</strong>.
                  </span>
                </div>
              )}

              <div className="flex-1 overflow-y-auto slim-scroll p-4 space-y-4">
                {messages.length === 0 ? (
                  <div className="max-w-xl mx-auto py-12 text-center space-y-5">
                    <div className="w-12 h-12 rounded-2xl bg-twiggy-500/15 text-twiggy-600 flex items-center justify-center mx-auto">
                      <Sparkles className="w-6 h-6" />
                    </div>
                    <div>
                      <h2 className="text-lg font-semibold text-neutral-900">
                        What are you craving in {user.city}?
                      </h2>
                      <p className="text-sm text-neutral-500 mt-1">
                        Genie calls the live <code>/mcp</code> tools under your dietary &amp; allergen rules
                        and always previews before placing an order.
                      </p>
                    </div>
                    <div className="grid sm:grid-cols-2 gap-2 text-left">
                      {SUGGESTED_PROMPTS.map((prompt) => (
                        <button
                          key={prompt}
                          type="button"
                          onClick={() => void sendMessage(prompt)}
                          className="text-xs p-3 rounded-xl bg-white border border-neutral-200 hover:border-twiggy-500 text-neutral-700 transition shadow-sm"
                        >
                          “{prompt}”
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  messages.map((msg) => (
                    <div
                      key={msg.id}
                      className={`flex gap-2.5 ${msg.role === "user" ? "justify-end" : "justify-start"}`}
                    >
                      {msg.role === "assistant" && (
                        <div className="w-7 h-7 rounded-lg bg-neutral-900 text-white flex items-center justify-center shrink-0 mt-0.5">
                          <Bot className="w-4 h-4" />
                        </div>
                      )}
                      <div className={`max-w-[82%] space-y-2 ${msg.role === "user" ? "items-end" : ""}`}>
                        {msg.tool_calls.length > 0 && (
                          <div className="space-y-1.5">
                            {msg.tool_calls.map((tc) => (
                              <ToolTraceCard key={tc.call_id} trace={tc} />
                            ))}
                          </div>
                        )}
                        {(msg.content || (msg.role === "assistant" && sending)) && (
                          <div
                            className={`rounded-2xl px-4 py-2.5 text-sm whitespace-pre-wrap leading-relaxed shadow-sm ${
                              msg.role === "user"
                                ? "bg-twiggy-500 text-white"
                                : msg.error
                                  ? "bg-rose-50 border border-rose-200 text-rose-800"
                                  : "bg-white border border-neutral-200 text-neutral-800"
                            }`}
                          >
                            {msg.content || (
                              <span className="text-neutral-400 italic">Thinking &amp; calling tools...</span>
                            )}
                          </div>
                        )}
                        {typeof msg.latency_ms === "number" && msg.latency_ms > 0 && (
                          <div className="text-[10px] text-neutral-400 px-1">
                            {msg.latency_ms}ms · {msg.tool_calls.length} MCP tool call(s)
                          </div>
                        )}
                      </div>
                      {msg.role === "user" && (
                        <div className="w-7 h-7 rounded-lg bg-twiggy-100 text-twiggy-700 flex items-center justify-center shrink-0 mt-0.5">
                          <UserIcon className="w-4 h-4" />
                        </div>
                      )}
                    </div>
                  ))
                )}
                <div ref={bottomRef} />
              </div>

              {/* Composer */}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  void sendMessage(input);
                }}
                className="p-3 bg-white border-t border-neutral-200 flex gap-2"
              >
                <input
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  placeholder='Try: "Make it two" or "Order paneer tikka"'
                  disabled={sending}
                  className="flex-1 px-4 py-2.5 text-sm rounded-xl border border-neutral-200 focus:outline-none focus:ring-2 focus:ring-twiggy-500/40 disabled:bg-neutral-50"
                />
                <button
                  type="submit"
                  disabled={sending || !input.trim()}
                  className="px-4 py-2.5 rounded-xl bg-twiggy-500 text-white font-medium text-sm hover:bg-twiggy-600 inline-flex items-center gap-1.5 disabled:opacity-50"
                >
                  <Send className="w-4 h-4" />
                  Send
                </button>
              </form>
            </div>
          )}
        </div>

        {/* Right pane: Live Cart & Order Tracker */}
        <div className="lg:col-span-4 min-h-0 h-[42vh] lg:h-auto">
          <CartAndOrdersPanel
            token={token}
            cart={cart}
            orders={orders}
            onCartUpdated={setCart}
            onOrdersChanged={() => void refreshWorkspace(token)}
          />
        </div>
      </div>

      {showProfileModal && (
        <ProfileModal
          token={token}
          user={user}
          onClose={() => setShowProfileModal(false)}
          onUpdated={(u) => {
            setUser(u);
            void refreshWorkspace(token);
          }}
        />
      )}
    </div>
  );
}
