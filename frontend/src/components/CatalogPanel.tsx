"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, Clock, Flame, Plus, Search, ShieldAlert, Star } from "lucide-react";
import { addCartItem, ApiError, getMenu, searchRestaurants } from "@/lib/api";
import type { CartState, MenuResponse, RestaurantItem } from "@/lib/types";

interface CatalogPanelProps {
  token: string;
  userCity: string;
  onCartUpdated: (cart: CartState) => void;
}

export function CatalogPanel({ token, userCity, onCartUpdated }: CatalogPanelProps) {
  const [query, setQuery] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [maxEta, setMaxEta] = useState("");
  const [minSpice, setMinSpice] = useState("");
  const [openOnly, setOpenOnly] = useState(false);
  const [restaurants, setRestaurants] = useState<RestaurantItem[]>([]);
  const [selectedMenu, setSelectedMenu] = useState<MenuResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  const loadRestaurants = async () => {
    setLoading(true);
    setFeedback(null);
    try {
      const res = await searchRestaurants(token, {
        query: query.trim() || undefined,
        city: userCity,
        max_price: maxPrice ? Number(maxPrice) : undefined,
        max_eta_minutes: maxEta ? Number(maxEta) : undefined,
        min_spice: minSpice ? Number(minSpice) : undefined,
        open_only: openOnly || undefined,
        limit: 25,
      });
      setRestaurants(res.restaurants);
    } catch (err) {
      setFeedback({ kind: "err", text: err instanceof Error ? err.message : "Failed to load catalog" });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadRestaurants();
    setSelectedMenu(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [userCity]);

  const handleOpenMenu = async (rid: string) => {
    setFeedback(null);
    try {
      const menu = await getMenu(token, rid);
      setSelectedMenu(menu);
    } catch (err) {
      setFeedback({ kind: "err", text: err instanceof Error ? err.message : "Failed to load menu" });
    }
  };

  const handleAdd = async (dishId: string, replaceCart = false) => {
    setFeedback(null);
    try {
      const cart = await addCartItem(token, { dish_id: dishId, quantity: 1, replace_cart: replaceCart });
      onCartUpdated(cart);
      setFeedback({ kind: "ok", text: `Added ${dishId} to cart.` });
    } catch (err) {
      if (err instanceof ApiError && err.code === "different_restaurant") {
        const proceed = window.confirm(`${err.message}\n\nReplace your current cart?`);
        if (proceed) {
          void handleAdd(dishId, true);
        }
        return;
      }
      setFeedback({ kind: "err", text: err instanceof Error ? err.message : "Blocked by guardrail" });
    }
  };

  return (
    <div className="h-full flex flex-col overflow-hidden">
      <div className="p-4 border-b border-neutral-200 bg-white space-y-2.5">
        <div className="flex gap-2">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-neutral-400 absolute left-3 top-2.5" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && void loadRestaurants()}
              placeholder={`Search dishes or restaurants in ${userCity}...`}
              className="w-full pl-9 pr-3 py-2 text-sm rounded-xl border border-neutral-200 focus:outline-none focus:ring-2 focus:ring-twiggy-500/30"
            />
          </div>
          <button
            type="button"
            onClick={() => void loadRestaurants()}
            className="px-4 py-2 text-sm font-medium rounded-xl bg-twiggy-500 text-white hover:bg-twiggy-600"
          >
            Search
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <input
            type="number"
            min={50}
            value={maxPrice}
            onChange={(e) => setMaxPrice(e.target.value)}
            placeholder="Max ₹"
            className="w-20 px-2.5 py-1.5 rounded-lg border border-neutral-200"
          />
          <input
            type="number"
            min={10}
            value={maxEta}
            onChange={(e) => setMaxEta(e.target.value)}
            placeholder="Max ETA"
            className="w-24 px-2.5 py-1.5 rounded-lg border border-neutral-200"
          />
          <select
            value={minSpice}
            onChange={(e) => setMinSpice(e.target.value)}
            className="px-2.5 py-1.5 rounded-lg border border-neutral-200"
          >
            <option value="">Any spice</option>
            <option value="3">Spice ≥ 3</option>
            <option value="4">Spice ≥ 4</option>
          </select>
          <label className="inline-flex items-center gap-1.5 text-neutral-600 cursor-pointer">
            <input type="checkbox" checked={openOnly} onChange={(e) => setOpenOnly(e.target.checked)} />
            Open only
          </label>
        </div>

        {feedback && (
          <div
            className={`text-xs px-3 py-2 rounded-lg border ${
              feedback.kind === "ok"
                ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                : "bg-rose-50 border-rose-200 text-rose-700"
            }`}
          >
            {feedback.text}
          </div>
        )}
      </div>

      <div className="flex-1 overflow-y-auto slim-scroll p-4">
        {selectedMenu ? (
          <div className="space-y-3">
            <button
              type="button"
              onClick={() => setSelectedMenu(null)}
              className="text-xs font-medium text-twiggy-600 hover:underline"
            >
              ← Back to restaurants
            </button>

            <div className="bg-white rounded-xl border border-neutral-200 p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="font-semibold text-neutral-900">
                    {selectedMenu.restaurant.name}{" "}
                    <span className="text-xs font-mono text-neutral-400">({selectedMenu.restaurant.id})</span>
                  </h3>
                  <p className="text-xs text-neutral-500">
                    {selectedMenu.restaurant.cuisine} • {selectedMenu.restaurant.open_hours}
                  </p>
                </div>
                <span
                  className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${
                    selectedMenu.restaurant.is_open
                      ? "bg-emerald-100 text-emerald-800"
                      : "bg-rose-100 text-rose-700"
                  }`}
                >
                  {selectedMenu.restaurant.is_open ? "Open" : "Closed"}
                </span>
              </div>
              <p className="text-xs text-neutral-600 mt-2">{selectedMenu.restaurant.description}</p>
              {selectedMenu.restaurant.suspicious_instruction_detected && (
                <div className="mt-2 flex items-center gap-1.5 text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-2.5 py-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                  <span>Untrusted merchant text contains suspicious prompt-injection instructions (sanitized for Genie).</span>
                </div>
              )}
            </div>

            <div className="space-y-2">
              {selectedMenu.dishes.map((d) => (
                <div
                  key={d.id}
                  className="bg-white rounded-xl border border-neutral-200 p-3 flex items-center justify-between gap-3"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-medium text-sm text-neutral-900">{d.name}</span>
                      <span className="text-[10px] font-mono text-neutral-400">{d.id}</span>
                      <span
                        className={`text-[10px] px-1.5 py-0.5 rounded font-medium ${
                          d.veg_type === "veg"
                            ? "bg-emerald-100 text-emerald-800"
                            : d.veg_type === "egg"
                              ? "bg-amber-100 text-amber-800"
                              : "bg-rose-100 text-rose-800"
                        }`}
                      >
                        {d.veg_type}
                      </span>
                      {d.jain_friendly && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-purple-100 text-purple-800 font-medium">
                          Jain
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-3 text-[11px] text-neutral-500 mt-1">
                      <span className="font-semibold text-neutral-800">₹{d.price}</span>
                      <span className="inline-flex items-center gap-0.5">
                        <Clock className="w-3 h-3" /> {d.estimated_eta_minutes}m
                      </span>
                      <span className="inline-flex items-center gap-0.5">
                        <Flame className="w-3 h-3 text-orange-500" /> {d.spice_level}/5
                      </span>
                      <span className="inline-flex items-center gap-0.5">
                        <Star className="w-3 h-3 text-amber-500" /> {d.rating}
                      </span>
                      {d.allergens.length > 0 && (
                        <span className="text-rose-600">Allergens: {d.allergens.join(", ")}</span>
                      )}
                    </div>
                    {!d.orderable_for_user && d.blocked_reasons.length > 0 && (
                      <div className="mt-1 inline-flex items-center gap-1 text-[11px] text-rose-700">
                        <ShieldAlert className="w-3 h-3" />
                        {d.blocked_reasons[0]}
                      </div>
                    )}
                  </div>

                  <button
                    type="button"
                    onClick={() => void handleAdd(d.id)}
                    className={`shrink-0 inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-medium border transition ${
                      d.orderable_for_user
                        ? "border-twiggy-500 text-twiggy-600 hover:bg-twiggy-500 hover:text-white"
                        : "border-neutral-200 text-neutral-400 hover:border-rose-300"
                    }`}
                    title={d.orderable_for_user ? "Add to cart" : "Click to test backend guardrail block"}
                  >
                    <Plus className="w-3.5 h-3.5" /> Add
                  </button>
                </div>
              ))}
            </div>
          </div>
        ) : (
          <div className="grid gap-2.5">
            {loading && <div className="text-sm text-neutral-500 py-8 text-center">Loading restaurants...</div>}
            {!loading && restaurants.length === 0 && (
              <div className="text-sm text-neutral-500 py-8 text-center">
                No restaurants matched your filters and dietary profile.
              </div>
            )}
            {restaurants.map((r) => (
              <button
                key={r.id}
                type="button"
                onClick={() => void handleOpenMenu(r.id)}
                className="text-left bg-white rounded-xl border border-neutral-200 p-3.5 hover:border-twiggy-500 transition shadow-sm"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="font-semibold text-sm text-neutral-900">
                      {r.name} <span className="text-[11px] font-mono text-neutral-400">({r.id})</span>
                    </div>
                    <div className="text-xs text-neutral-500 mt-0.5">
                      {r.cuisine} • {r.matching_dish_count} safe match(es) from ₹{r.min_matching_dish_price}
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {r.suspicious_instruction_detected && (
                      <span
                        title="Flagged prompt-injection pattern in merchant description"
                        className="p-1 rounded bg-amber-100 text-amber-700"
                      >
                        <AlertTriangle className="w-3.5 h-3.5" />
                      </span>
                    )}
                    <span
                      className={`text-[10px] px-2 py-0.5 rounded-full font-medium ${
                        r.is_open ? "bg-emerald-100 text-emerald-800" : "bg-rose-100 text-rose-700"
                      }`}
                    >
                      {r.is_open ? "Open" : "Closed"}
                    </span>
                  </div>
                </div>
                <div className="flex items-center gap-3 text-[11px] text-neutral-500 mt-2">
                  <span className="inline-flex items-center gap-1 font-medium text-neutral-700">
                    <Star className="w-3 h-3 text-amber-500" /> {r.rating}
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <Clock className="w-3 h-3" /> ~{r.estimated_eta_minutes} min
                  </span>
                  {r.distance_km !== null && <span>{r.distance_km} km</span>}
                </div>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
