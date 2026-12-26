"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  FastForward,
  Minus,
  Plus,
  ShieldCheck,
  ShoppingBag,
  Trash2,
  XCircle,
} from "lucide-react";
import {
  addCartItem,
  advanceOrder,
  cancelOrder,
  clearCart,
  getCart,
  placeOrder,
  previewOrder,
  removeCartItem,
  subscribeOrderEvents,
} from "@/lib/api";
import type { CartState, OrderPreview, OrderRecord } from "@/lib/types";

const LIFECYCLE_STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"] as const;

interface CartAndOrdersPanelProps {
  token: string;
  cart: CartState | null;
  orders: OrderRecord[];
  onCartUpdated: (cart: CartState) => void;
  onOrdersChanged: () => void;
}

export function CartAndOrdersPanel({
  token,
  cart,
  orders,
  onCartUpdated,
  onOrdersChanged,
}: CartAndOrdersPanelProps) {
  const [tab, setTab] = useState<"cart" | "orders">("cart");
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [highValueAck, setHighValueAck] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [liveOrders, setLiveOrders] = useState<Record<string, OrderRecord>>({});

  // Invalidate preview whenever cart version advances
  useEffect(() => {
    if (preview && cart && preview.cart_version !== cart.cart_version) {
      setPreview(null);
      setHighValueAck(false);
    }
  }, [cart, preview]);

  // Subscribe to live SSE updates for the most recent active order
  const activeOrder = orders.find((o) => o.status !== "DELIVERED" && o.status !== "CANCELLED");
  useEffect(() => {
    if (!activeOrder) return;
    const ctrl = new AbortController();
    void subscribeOrderEvents(
      token,
      activeOrder.order_id,
      (updated) => {
        setLiveOrders((prev) => ({ ...prev, [updated.order_id]: updated }));
      },
      ctrl.signal
    );
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, activeOrder?.order_id]);

  const displayedOrders = orders.map((o) => liveOrders[o.order_id] ?? o);

  const handleQty = async (dishId: string, nextQty: number) => {
    setBusy(true);
    setNotice(null);
    try {
      const updated =
        nextQty <= 0
          ? await removeCartItem(token, dishId)
          : await addCartItem(token, { dish_id: dishId, quantity: nextQty, mode: "set" });
      onCartUpdated(updated);
    } catch (err) {
      setNotice({ kind: "err", text: err instanceof Error ? err.message : "Could not update cart" });
    } finally {
      setBusy(false);
    }
  };

  const handlePreview = async () => {
    setBusy(true);
    setNotice(null);
    setHighValueAck(false);
    try {
      const res = await previewOrder(token);
      setPreview(res);
    } catch (err) {
      setNotice({ kind: "err", text: err instanceof Error ? err.message : "Preview failed" });
    } finally {
      setBusy(false);
    }
  };

  const handlePlaceOrder = async () => {
    if (!preview) return;
    setBusy(true);
    setNotice(null);
    try {
      const placed = await placeOrder(token, {
        confirmation_id: preview.confirmation_id,
        high_value_confirmed: preview.requires_high_value_confirm ? highValueAck : false,
      });
      setPreview(null);
      setHighValueAck(false);
      setLiveOrders((prev) => ({ ...prev, [placed.order_id]: placed }));
      setNotice({ kind: "ok", text: `Order placed! ID: ${placed.order_id.slice(0, 8)}` });
      const freshCart = await getCart(token).catch(() => null);
      if (freshCart) onCartUpdated(freshCart);
      onOrdersChanged();
      setTab("orders");
    } catch (err) {
      setNotice({ kind: "err", text: err instanceof Error ? err.message : "Order failed" });
    } finally {
      setBusy(false);
    }
  };

  const handleAdvance = async (orderId: string) => {
    setBusy(true);
    setNotice(null);
    try {
      const updated = await advanceOrder(token, orderId);
      setLiveOrders((prev) => ({ ...prev, [updated.order_id]: updated }));
      onOrdersChanged();
    } catch (err) {
      setNotice({ kind: "err", text: err instanceof Error ? err.message : "Advance failed" });
    } finally {
      setBusy(false);
    }
  };

  const handleCancel = async (orderId: string) => {
    setBusy(true);
    setNotice(null);
    try {
      const updated = await cancelOrder(token, orderId);
      setLiveOrders((prev) => ({ ...prev, [updated.order_id]: updated }));
      onOrdersChanged();
    } catch (err) {
      setNotice({ kind: "err", text: err instanceof Error ? err.message : "Cancel failed" });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="h-full flex flex-col bg-white border-l border-neutral-200 overflow-hidden">
      <div className="flex border-b border-neutral-200">
        <button
          type="button"
          onClick={() => setTab("cart")}
          className={`flex-1 py-3 text-xs font-semibold flex items-center justify-center gap-1.5 border-b-2 transition ${
            tab === "cart"
              ? "border-twiggy-500 text-twiggy-600"
              : "border-transparent text-neutral-500 hover:text-neutral-800"
          }`}
        >
          <ShoppingBag className="w-4 h-4" />
          Live Cart ({cart?.item_count ?? 0})
        </button>
        <button
          type="button"
          onClick={() => setTab("orders")}
          className={`flex-1 py-3 text-xs font-semibold flex items-center justify-center gap-1.5 border-b-2 transition ${
            tab === "orders"
              ? "border-twiggy-500 text-twiggy-600"
              : "border-transparent text-neutral-500 hover:text-neutral-800"
          }`}
        >
          <Clock className="w-4 h-4" />
          Orders ({displayedOrders.length})
        </button>
      </div>

      <div className="flex-1 overflow-y-auto slim-scroll p-4 space-y-3">
        {notice && (
          <div
            className={`text-xs px-3 py-2 rounded-lg border ${
              notice.kind === "ok"
                ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                : "bg-rose-50 border-rose-200 text-rose-700"
            }`}
          >
            {notice.text}
          </div>
        )}

        {tab === "cart" && (
          <>
            {!cart || cart.items.length === 0 ? (
              <div className="text-center py-12 text-neutral-400 text-sm">
                <ShoppingBag className="w-10 h-10 mx-auto mb-2 opacity-40" />
                Your cart is empty. Ask Genie or browse the catalog!
              </div>
            ) : (
              <>
                <div className="flex items-center justify-between">
                  <div>
                    <div className="text-xs font-semibold text-neutral-900">
                      {cart.restaurant?.name ?? "Restaurant"}
                    </div>
                    <div className="text-[11px] text-neutral-500">
                      {cart.restaurant?.cuisine} • ETA ~{cart.estimated_eta_minutes ?? "--"} min
                    </div>
                  </div>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={async () => {
                      const c = await clearCart(token);
                      onCartUpdated(c);
                      setPreview(null);
                    }}
                    className="text-[11px] text-neutral-500 hover:text-rose-600 inline-flex items-center gap-1"
                  >
                    <Trash2 className="w-3.5 h-3.5" /> Clear
                  </button>
                </div>

                <div className="divide-y divide-neutral-100 border border-neutral-200 rounded-xl overflow-hidden">
                  {cart.items.map((item) => (
                    <div key={item.dish_id} className="p-3 flex items-center justify-between gap-2">
                      <div className="min-w-0">
                        <div className="text-xs font-medium text-neutral-900 truncate">
                          {item.dish_name}
                        </div>
                        <div className="text-[11px] text-neutral-500">
                          ₹{item.unit_price} × {item.quantity} = ₹{item.line_total}
                        </div>
                      </div>
                      <div className="flex items-center gap-1 shrink-0">
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleQty(item.dish_id, item.quantity - 1)}
                          className="w-6 h-6 rounded-md border border-neutral-200 flex items-center justify-center hover:bg-neutral-50"
                        >
                          <Minus className="w-3 h-3" />
                        </button>
                        <span className="w-6 text-center text-xs font-semibold">{item.quantity}</span>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleQty(item.dish_id, item.quantity + 1)}
                          className="w-6 h-6 rounded-md border border-neutral-200 flex items-center justify-center hover:bg-neutral-50"
                        >
                          <Plus className="w-3 h-3" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>

                <div className="bg-neutral-50 rounded-xl border border-neutral-200 p-3 space-y-1.5 text-xs">
                  <div className="flex justify-between text-neutral-600">
                    <span>Subtotal</span>
                    <span>₹{cart.subtotal}</span>
                  </div>
                  <div className="flex justify-between text-neutral-600">
                    <span>Delivery fee {cart.subtotal >= 499 ? "(Free ≥ ₹499)" : ""}</span>
                    <span>₹{cart.delivery_fee}</span>
                  </div>
                  <div className="flex justify-between font-semibold text-sm text-neutral-900 pt-1.5 border-t border-neutral-200">
                    <span>Total</span>
                    <span>₹{cart.total_amount}</span>
                  </div>
                  <div className="text-[11px] text-neutral-500 pt-1">
                    Delivering to: {cart.default_delivery_address}
                  </div>
                </div>

                {cart.requires_high_value_confirm && (
                  <div className="flex items-start gap-2 text-xs bg-amber-50 border border-amber-200 text-amber-800 rounded-xl p-3">
                    <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                    <span>Order exceeds ₹2,000. A second explicit confirmation is enforced before placing.</span>
                  </div>
                )}

                {!preview ? (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handlePreview()}
                    className="w-full py-2.5 rounded-xl bg-neutral-900 text-white text-xs font-semibold hover:bg-neutral-800 transition disabled:opacity-60"
                  >
                    Preview Order & Generate Confirmation ID
                  </button>
                ) : (
                  <div className="rounded-xl border-2 border-twiggy-500 bg-twiggy-50/40 p-3 space-y-2.5">
                    <div className="flex items-center gap-1.5 text-xs font-semibold text-twiggy-700">
                      <ShieldCheck className="w-4 h-4" />
                      Order Preview Ready
                    </div>
                    <div className="text-[11px] text-neutral-600 space-y-0.5">
                      <div>
                        Confirmation ID:{" "}
                        <code className="bg-white px-1 rounded border text-[10px]">
                          {preview.confirmation_id}
                        </code>
                      </div>
                      <div>Total: ₹{preview.total_amount} • ETA: ~{preview.estimated_eta_minutes} min</div>
                      <div>Address: {preview.delivery_address}</div>
                    </div>

                    {preview.requires_high_value_confirm && (
                      <label className="flex items-start gap-2 text-[11px] text-amber-900 bg-amber-100/70 rounded-lg p-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={highValueAck}
                          onChange={(e) => setHighValueAck(e.target.checked)}
                          className="mt-0.5"
                        />
                        <span>
                          I explicitly confirm placing this high-value order totaling ₹{preview.total_amount}{" "}
                          (above ₹2,000).
                        </span>
                      </label>
                    )}

                    <button
                      type="button"
                      disabled={busy || (preview.requires_high_value_confirm && !highValueAck)}
                      onClick={() => void handlePlaceOrder()}
                      className="w-full py-2.5 rounded-xl bg-twiggy-500 text-white text-xs font-semibold hover:bg-twiggy-600 transition disabled:opacity-50"
                    >
                      Confirm & Place Order (₹{preview.total_amount})
                    </button>
                  </div>
                )}
              </>
            )}
          </>
        )}

        {tab === "orders" && (
          <>
            {displayedOrders.length === 0 ? (
              <div className="text-center py-12 text-neutral-400 text-sm">
                No orders yet. Confirm a cart preview to track live delivery stages.
              </div>
            ) : (
              displayedOrders.map((order) => {
                const currentIdx = LIFECYCLE_STEPS.indexOf(
                  order.status as (typeof LIFECYCLE_STEPS)[number]
                );
                const isCancelled = order.status === "CANCELLED";
                return (
                  <div key={order.order_id} className="rounded-xl border border-neutral-200 p-3 space-y-2.5">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="text-xs font-semibold text-neutral-900">
                          {order.restaurant_name}
                        </div>
                        <div className="text-[10px] font-mono text-neutral-400">
                          {order.order_id.slice(0, 12)} • ₹{order.total_amount}
                        </div>
                      </div>
                      <span
                        className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                          isCancelled
                            ? "bg-rose-100 text-rose-700"
                            : order.status === "DELIVERED"
                              ? "bg-emerald-100 text-emerald-800"
                              : "bg-twiggy-100 text-twiggy-700"
                        }`}
                      >
                        {order.status}
                      </span>
                    </div>

                    {!isCancelled && (
                      <div className="grid grid-cols-5 gap-1">
                        {LIFECYCLE_STEPS.map((step, idx) => (
                          <div key={step} className="text-center">
                            <div
                              className={`h-1.5 rounded-full mb-1 ${
                                idx <= currentIdx ? "bg-twiggy-500" : "bg-neutral-200"
                              }`}
                            />
                            <div className="text-[8px] text-neutral-500 truncate">
                              {step.replace("OUT_FOR_DELIVERY", "ON WAY")}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}

                    <ul className="text-[11px] text-neutral-600 space-y-0.5">
                      {order.items.map((it) => (
                        <li key={it.dish_id}>
                          {it.quantity}× {it.dish_name} — ₹{it.line_total}
                        </li>
                      ))}
                    </ul>

                    <div className="flex items-center gap-2 pt-1">
                      {order.next_status && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleAdvance(order.order_id)}
                          className="flex-1 inline-flex items-center justify-center gap-1 py-1.5 rounded-lg bg-neutral-900 text-white text-[11px] font-medium hover:bg-neutral-800"
                        >
                          <FastForward className="w-3 h-3" /> Advance to {order.next_status}
                        </button>
                      )}
                      {order.can_cancel && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleCancel(order.order_id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-rose-200 text-rose-700 text-[11px] font-medium hover:bg-rose-50"
                        >
                          <XCircle className="w-3 h-3" /> Cancel
                        </button>
                      )}
                      {order.status === "DELIVERED" && (
                        <span className="inline-flex items-center gap-1 text-[11px] text-emerald-700 font-medium">
                          <CheckCircle2 className="w-3.5 h-3.5" /> Delivered
                        </span>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </>
        )}
      </div>
    </div>
  );
}
