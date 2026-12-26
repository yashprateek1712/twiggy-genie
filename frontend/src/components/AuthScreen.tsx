"use client";

import { useState } from "react";
import { ShieldCheck, Sparkles, UtensilsCrossed } from "lucide-react";
import { getMe, issueEvalToken, loginUser, registerUser } from "@/lib/api";
import { ALLERGEN_OPTIONS, CITY_OPTIONS, type DietType, type UserProfile } from "@/lib/types";

type Mode = "eval" | "login" | "register";

export function AuthScreen({ onAuthenticated }: { onAuthenticated: (token: string, user: UserProfile) => void }) {
  const [mode, setMode] = useState<Mode>("eval");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>(["peanut"]);
  const [city, setCity] = useState("Bengaluru");
  const [address, setAddress] = useState("Indiranagar 100 Feet Road, Bengaluru");
  const [budget, setBudget] = useState("500");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleAllergen = (item: string) => {
    setAllergens((prev) => (prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item]));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      if (mode === "login") {
        const res = await loginUser(email, password);
        onAuthenticated(res.access_token, res.user);
      } else if (mode === "register") {
        const res = await registerUser({
          email,
          full_name: fullName,
          password,
          diet,
          allergens,
          city,
          address,
          default_budget: budget.trim() ? Number(budget) : null,
        });
        onAuthenticated(res.access_token, res.user);
      } else {
        const { token } = await issueEvalToken({
          diet,
          allergens,
          city,
          budget: budget.trim() ? Number(budget) : null,
        });
        const profile = await getMe(token);
        onAuthenticated(token, profile);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-gradient-to-br from-neutral-950 via-neutral-900 to-orange-950">
      <div className="w-full max-w-4xl grid md:grid-cols-2 rounded-3xl overflow-hidden shadow-2xl border border-white/10 bg-white">
        {/* Left brand panel */}
        <div className="bg-neutral-950 text-white p-8 flex flex-col justify-between">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-twiggy-500/20 text-twiggy-500 text-xs font-medium mb-6">
              <Sparkles className="w-3.5 h-3.5" />
              India AI Open Round 2
            </div>
            <div className="flex items-center gap-2.5 mb-3">
              <div className="w-10 h-10 rounded-xl bg-twiggy-500 flex items-center justify-center">
                <UtensilsCrossed className="w-5 h-5 text-white" />
              </div>
              <h1 className="text-2xl font-bold tracking-tight">Twiggy Genie</h1>
            </div>
            <p className="text-neutral-400 text-sm leading-relaxed">
              Natural-language food ordering powered by a remote Streamable HTTP MCP server with
              server-enforced dietary, allergen, confirmation, and prompt-injection guardrails.
            </p>
          </div>

          <div className="space-y-3 pt-8 text-xs text-neutral-300">
            <div className="flex items-start gap-2.5">
              <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
              <span>Hard backend blocking for allergens, diet mismatches, and closed kitchens.</span>
            </div>
            <div className="flex items-start gap-2.5">
              <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
              <span>Single-use, cart-hashed confirmation IDs plus second check above ₹2,000.</span>
            </div>
            <div className="flex items-start gap-2.5">
              <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
              <span>Visible MCP tool-call traces on every assistant turn.</span>
            </div>
          </div>
        </div>

        {/* Right auth form */}
        <div className="p-8">
          <div className="flex rounded-xl bg-neutral-100 p-1 mb-6 text-xs font-medium">
            {(
              [
                ["eval", "Quick Eval Profile"],
                ["login", "Sign In"],
                ["register", "Register"],
              ] as [Mode, string][]
            ).map(([m, label]) => (
              <button
                key={m}
                type="button"
                onClick={() => {
                  setMode(m);
                  setError(null);
                }}
                className={`flex-1 py-2 rounded-lg transition ${
                  mode === m ? "bg-white text-neutral-900 shadow-sm" : "text-neutral-500 hover:text-neutral-800"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {error && (
              <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">
                {error}
              </div>
            )}

            {mode === "register" && (
              <div>
                <label className="block text-xs font-medium text-neutral-600 mb-1">Full Name</label>
                <input
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Aarav Sharma"
                  className="w-full rounded-lg border border-neutral-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-500/40"
                />
              </div>
            )}

            {(mode === "login" || mode === "register") && (
              <>
                <div>
                  <label className="block text-xs font-medium text-neutral-600 mb-1">Email</label>
                  <input
                    required
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    className="w-full rounded-lg border border-neutral-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-500/40"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-neutral-600 mb-1">Password</label>
                  <input
                    required
                    type="password"
                    minLength={mode === "register" ? 8 : 1}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder={mode === "register" ? "Min 8 characters" : "Password"}
                    className="w-full rounded-lg border border-neutral-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-500/40"
                  />
                </div>
              </>
            )}

            {mode === "login" && (
              <p className="text-[11px] text-neutral-500">
                Local seeded test login (with <code>--with-demo-user</code>):{" "}
                <code>demo@example.com</code> / <code>TwiggyDemo@123</code>
              </p>
            )}

            {mode !== "login" && (
              <>
                <div>
                  <label className="block text-xs font-medium text-neutral-600 mb-1.5">Diet</label>
                  <div className="grid grid-cols-4 gap-1.5">
                    {(["veg", "jain", "egg", "nonveg"] as DietType[]).map((opt) => (
                      <button
                        key={opt}
                        type="button"
                        onClick={() => setDiet(opt)}
                        className={`py-1.5 rounded-lg text-xs font-medium border transition ${
                          diet === opt
                            ? "bg-twiggy-500 text-white border-twiggy-500"
                            : "border-neutral-200 text-neutral-700 hover:border-twiggy-500"
                        }`}
                      >
                        {opt === "egg" ? "Egg" : opt === "nonveg" ? "Non-Veg" : opt.toUpperCase()}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-600 mb-1.5">Allergens</label>
                  <div className="flex flex-wrap gap-1.5">
                    {ALLERGEN_OPTIONS.map((item) => {
                      const active = allergens.includes(item);
                      return (
                        <button
                          key={item}
                          type="button"
                          onClick={() => toggleAllergen(item)}
                          className={`px-2.5 py-1 rounded-full text-[11px] border transition ${
                            active
                              ? "bg-rose-600 text-white border-rose-600"
                              : "bg-neutral-50 text-neutral-600 border-neutral-200 hover:border-rose-400"
                          }`}
                        >
                          {item.replace("_", " ")}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-medium text-neutral-600 mb-1">City</label>
                    <select
                      value={city}
                      onChange={(e) => setCity(e.target.value)}
                      className="w-full rounded-lg border border-neutral-200 px-3 py-2 text-sm"
                    >
                      {CITY_OPTIONS.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-neutral-600 mb-1">Budget (₹)</label>
                    <input
                      type="number"
                      min={50}
                      value={budget}
                      onChange={(e) => setBudget(e.target.value)}
                      className="w-full rounded-lg border border-neutral-200 px-3 py-2 text-sm"
                    />
                  </div>
                </div>

                {mode === "register" && (
                  <div>
                    <label className="block text-xs font-medium text-neutral-600 mb-1">Delivery Address</label>
                    <input
                      value={address}
                      onChange={(e) => setAddress(e.target.value)}
                      className="w-full rounded-lg border border-neutral-200 px-3 py-2 text-sm"
                    />
                  </div>
                )}
              </>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full py-2.5 rounded-xl bg-twiggy-500 text-white font-semibold text-sm hover:bg-twiggy-600 transition disabled:opacity-60"
            >
              {loading
                ? "Please wait..."
                : mode === "eval"
                  ? "Launch Isolated Session (/api/eval/token)"
                  : mode === "login"
                    ? "Sign In"
                    : "Create Account"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
