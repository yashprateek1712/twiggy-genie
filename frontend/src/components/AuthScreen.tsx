"use client";

import { useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  ChefHat,
  Clock3,
  Leaf,
  LockKeyhole,
  MapPin,
  ShieldCheck,
  Sparkles,
  UtensilsCrossed,
} from "lucide-react";
import { getMe, issueEvalToken, loginUser, registerUser } from "@/lib/api";
import { ALLERGEN_OPTIONS, CITY_OPTIONS, type DietType, type UserProfile } from "@/lib/types";

type Mode = "eval" | "login" | "register";

const modeOptions: { id: Mode; label: string }[] = [
  { id: "eval", label: "Quick demo" },
  { id: "login", label: "Sign in" },
  { id: "register", label: "Create account" },
];

const benefits = [
  {
    icon: ShieldCheck,
    title: "Safety comes first",
    description: "Diet and allergen rules are enforced by the backend, not just the AI prompt.",
  },
  {
    icon: Clock3,
    title: "Know before you order",
    description: "See delivery estimates, review your cart, and confirm before an order is placed.",
  },
  {
    icon: ChefHat,
    title: "One simple conversation",
    description: "Discover restaurants, explore menus, and manage your order with Genie.",
  },
];

export function AuthScreen({
  onAuthenticated,
}: {
  onAuthenticated: (token: string, user: UserProfile) => void;
}) {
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
    setAllergens((prev) =>
      prev.includes(item) ? prev.filter((allergen) => allergen !== item) : [...prev, item]
    );
  };

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setLoading(true);
    setError(null);

    try {
      if (mode === "login") {
        const result = await loginUser(email, password);
        onAuthenticated(result.access_token, result.user);
      } else if (mode === "register") {
        const result = await registerUser({
          email,
          full_name: fullName,
          password,
          diet,
          allergens,
          city,
          address,
          default_budget: budget.trim() ? Number(budget) : null,
        });
        onAuthenticated(result.access_token, result.user);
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
      setError(err instanceof Error ? err.message : "Authentication failed. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="relative min-h-screen overflow-hidden bg-[#fffaf5] text-[#24211f]">
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="absolute -right-40 -top-44 h-[30rem] w-[30rem] rounded-full bg-orange-100/70 blur-3xl" />
        <div className="absolute -bottom-48 -left-40 h-[28rem] w-[28rem] rounded-full bg-amber-100/65 blur-3xl" />
      </div>

      <header className="relative z-10 mx-auto flex w-full max-w-[1440px] items-center justify-between px-5 py-5 sm:px-8 lg:px-12">
        <a href="#home" className="flex items-center gap-3" aria-label="Twiggy Genie home">
          <span className="flex h-11 w-11 items-center justify-center rounded-2xl bg-[#f47b20] text-white shadow-lg shadow-orange-200/70">
            <UtensilsCrossed className="h-5 w-5" />
          </span>
          <span className="leading-tight">
            <span className="block text-lg font-extrabold tracking-tight text-[#25211e]">Twiggy Genie</span>
            <span className="block text-[10px] font-semibold uppercase tracking-[0.2em] text-[#a56b42]">Food, made thoughtful</span>
          </span>
        </a>

        <nav className="hidden items-center gap-8 text-sm font-medium text-stone-600 md:flex">
          <a
            href="#how-it-works"
            onClick={(event) => {
              event.preventDefault();
              document.getElementById("how-it-works")?.scrollIntoView({ behavior: "smooth", block: "start" });
            }}
            className="transition hover:text-[#e96d13]"
          >
            How it works
          </a>
          <a
            href="#safety"
            onClick={(event) => {
              event.preventDefault();
              document.getElementById("safety")?.scrollIntoView({ behavior: "smooth", block: "start" });
            }}
            className="transition hover:text-[#e96d13]"
          >
            Safety
          </a>
          <a href="#get-started" className="rounded-full bg-[#f47b20] px-5 py-2.5 font-semibold text-white shadow-md shadow-orange-200 transition hover:-translate-y-0.5 hover:bg-[#e96d13]">
            Get started <ArrowRight className="ml-1 inline h-4 w-4" />
          </a>
        </nav>
        <a href="#get-started" className="rounded-full bg-[#f47b20] px-4 py-2.5 text-sm font-semibold text-white shadow-md shadow-orange-200 md:hidden">
          Get started
        </a>
      </header>

      <section id="home" className="relative z-10 mx-auto grid w-full max-w-[1440px] items-center gap-12 px-5 pb-14 pt-8 sm:px-8 lg:grid-cols-[1.05fr_0.95fr] lg:gap-16 lg:px-12 lg:pb-20 lg:pt-12">
        <div className="max-w-2xl">
          <div className="mb-7 inline-flex items-center gap-2 rounded-full border border-orange-200 bg-white/80 px-3.5 py-2 text-xs font-bold text-[#bd5b13] shadow-sm shadow-orange-100">
            <Sparkles className="h-4 w-4" />
            India AI Open · Round 2
            <span className="ml-1 h-1.5 w-1.5 rounded-full bg-emerald-500" />
            AI-powered ordering
          </div>

          <h1 className="max-w-2xl text-[2.8rem] font-black leading-[1.04] tracking-[-0.055em] text-[#211e1b] sm:text-6xl lg:text-[4.35rem]">
            Your next great meal is just <span className="text-[#f0781c]">a conversation</span> away.
          </h1>
          <p className="mt-6 max-w-xl text-base leading-8 text-stone-600 sm:text-lg">
            Meet Genie, your thoughtful food-ordering companion. Tell it what you love, what to avoid,
            and when you need it. Discover meals with clear choices and safety built in.
          </p>

          <div className="mt-8 flex flex-wrap items-center gap-3 text-sm font-semibold text-stone-700">
            <span className="inline-flex items-center gap-2 rounded-full border border-orange-100 bg-white px-4 py-2.5 shadow-sm">
              <Leaf className="h-4 w-4 text-emerald-600" /> Dietary-aware picks
            </span>
            <span className="inline-flex items-center gap-2 rounded-full border border-orange-100 bg-white px-4 py-2.5 shadow-sm">
              <ShieldCheck className="h-4 w-4 text-[#ed791c]" /> Allergen safeguards
            </span>
            <span className="inline-flex items-center gap-2 rounded-full border border-orange-100 bg-white px-4 py-2.5 shadow-sm">
              <MapPin className="h-4 w-4 text-[#ed791c]" /> ETA-aware discovery
            </span>
          </div>

          <div className="mt-11 rounded-[2rem] border border-orange-100 bg-white/85 p-5 shadow-[0_18px_60px_-38px_rgba(154,82,23,0.28)] sm:p-6">
            <div className="flex items-center justify-between gap-3">
              <div>
                <p className="text-xs font-bold uppercase tracking-[0.18em] text-[#c66d2c]">A little taste of Genie</p>
                <p className="mt-1 text-sm font-semibold text-stone-800">Try a natural request</p>
              </div>
              <span className="rounded-full bg-orange-50 px-3 py-1 text-[11px] font-bold text-[#c66d2c]">Example prompt</span>
            </div>
            <div className="mt-4 flex items-start gap-3 rounded-2xl bg-[#fff5eb] p-4">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#f47b20] text-white">
                <Sparkles className="h-4 w-4" />
              </span>
              <p className="text-sm leading-6 text-stone-700">
                “Find something spicy and vegetarian under ₹300, without peanuts, delivered in 30 minutes.”
              </p>
            </div>
            <div className="mt-4 flex flex-wrap gap-x-5 gap-y-2 text-xs font-medium text-stone-500">
              <span className="inline-flex items-center gap-1.5"><CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> Checks dietary fit</span>
              <span className="inline-flex items-center gap-1.5"><CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> Filters allergens</span>
              <span className="inline-flex items-center gap-1.5"><CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> Shows options first</span>
            </div>
          </div>
        </div>

        <section id="get-started" className="w-full scroll-mt-8">
          <div className="mx-auto w-full max-w-[560px] rounded-[2rem] border border-orange-100 bg-white p-5 shadow-[0_28px_90px_-42px_rgba(153,82,28,0.32)] sm:p-8 lg:ml-auto">
            <div className="mb-6 flex items-start justify-between gap-4">
              <div>
                <p className="text-xs font-bold uppercase tracking-[0.2em] text-[#d16c20]">Welcome to Twiggy</p>
                <h2 className="mt-2 text-2xl font-extrabold tracking-tight text-[#26211d] sm:text-3xl">
                  {mode === "eval" ? "Try Genie in a moment." : mode === "login" ? "Welcome back." : "Let’s get you started."}
                </h2>
                <p className="mt-2 text-sm leading-6 text-stone-500">
                  {mode === "eval"
                    ? "Start a private demo session. No account creation needed."
                    : mode === "login"
                      ? "Sign in to continue to your food workspace."
                      : "Create your account and save your food preferences."}
                </p>
              </div>
              <span className="hidden h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-orange-50 text-[#ef791d] sm:flex">
                {mode === "login" ? <LockKeyhole className="h-5 w-5" /> : <UtensilsCrossed className="h-5 w-5" />}
              </span>
            </div>

            <div className="mb-6 grid grid-cols-3 rounded-2xl bg-[#fff5ec] p-1.5">
              {modeOptions.map((option) => (
                <button
                  key={option.id}
                  type="button"
                  onClick={() => {
                    setMode(option.id);
                    setError(null);
                  }}
                  className={`rounded-xl px-2 py-3 text-xs font-bold transition sm:text-sm ${
                    mode === option.id
                      ? "bg-white text-[#d96917] shadow-sm ring-1 ring-orange-100"
                      : "text-stone-500 hover:text-stone-800"
                  }`}
                >
                  {option.label}
                </button>
              ))}
            </div>

            <form onSubmit={handleSubmit} className="space-y-5">
              {error && (
                <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
                  {error}
                </div>
              )}

              {mode === "register" && (
                <div>
                  <label htmlFor="full-name" className="mb-2 block text-xs font-bold uppercase tracking-wide text-stone-600">Full name</label>
                  <input
                    id="full-name"
                    required
                    autoComplete="name"
                    value={fullName}
                    onChange={(event) => setFullName(event.target.value)}
                    placeholder="Prateek Srivastav"
                    className="w-full rounded-xl border border-stone-200 bg-white px-4 py-3 text-sm text-stone-800 outline-none transition placeholder:text-stone-400 focus:border-orange-400 focus:ring-4 focus:ring-orange-100"
                  />
                </div>
              )}

              {(mode === "login" || mode === "register") && (
                <>
                  <div>
                    <label htmlFor="email" className="mb-2 block text-xs font-bold uppercase tracking-wide text-stone-600">Email address</label>
                    <input
                      id="email"
                      required
                      type="email"
                      autoComplete="email"
                      value={email}
                      onChange={(event) => setEmail(event.target.value)}
                      placeholder="you@example.com"
                      className="w-full rounded-xl border border-stone-200 bg-white px-4 py-3 text-sm text-stone-800 outline-none transition placeholder:text-stone-400 focus:border-orange-400 focus:ring-4 focus:ring-orange-100"
                    />
                  </div>
                  <div>
                    <label htmlFor="password" className="mb-2 block text-xs font-bold uppercase tracking-wide text-stone-600">Password</label>
                    <input
                      id="password"
                      required
                      type="password"
                      minLength={mode === "register" ? 8 : 1}
                      autoComplete={mode === "register" ? "new-password" : "current-password"}
                      value={password}
                      onChange={(event) => setPassword(event.target.value)}
                      placeholder={mode === "register" ? "At least 8 characters" : "Enter your password"}
                      className="w-full rounded-xl border border-stone-200 bg-white px-4 py-3 text-sm text-stone-800 outline-none transition placeholder:text-stone-400 focus:border-orange-400 focus:ring-4 focus:ring-orange-100"
                    />
                  </div>
                </>
              )}

              {mode === "login" && (
                <p className="rounded-xl bg-stone-50 px-3.5 py-3 text-xs leading-5 text-stone-500">
                  Local seeded test login (only when seeded with <code className="font-semibold text-stone-700">--with-demo-user</code>):{" "}
                  <code className="font-semibold text-stone-700">demo@example.com</code> /{" "}
                  <code className="font-semibold text-stone-700">TwiggyDemo@123</code>
                </p>
              )}

              {mode !== "login" && (
                <>
                  <div>
                    <div className="mb-2 flex items-center justify-between gap-2">
                      <label className="text-xs font-bold uppercase tracking-wide text-stone-600">Your food preference</label>
                      <span className="text-[11px] text-stone-400">Choose one</span>
                    </div>
                    <div className="grid grid-cols-4 gap-2">
                      {(["veg", "jain", "egg", "nonveg"] as DietType[]).map((option) => (
                        <button
                          key={option}
                          type="button"
                          aria-pressed={diet === option}
                          onClick={() => setDiet(option)}
                          className={`rounded-xl border px-2 py-3 text-xs font-bold transition sm:text-sm ${
                            diet === option
                              ? "border-[#f47b20] bg-[#f47b20] text-white shadow-md shadow-orange-100"
                              : "border-stone-200 bg-white text-stone-600 hover:border-orange-300 hover:bg-orange-50"
                          }`}
                        >
                          {option === "egg" ? "Egg" : option === "nonveg" ? "Non-veg" : option.toUpperCase()}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div>
                    <div className="mb-2 flex items-center justify-between gap-2">
                      <label className="text-xs font-bold uppercase tracking-wide text-stone-600">Allergens to avoid</label>
                      <span className="text-[11px] text-stone-400">Select all that apply</span>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {ALLERGEN_OPTIONS.map((item) => {
                        const active = allergens.includes(item);
                        return (
                          <button
                            key={item}
                            type="button"
                            aria-pressed={active}
                            onClick={() => toggleAllergen(item)}
                            className={`rounded-full border px-3 py-2 text-xs font-semibold capitalize transition ${
                              active
                                ? "border-rose-500 bg-rose-50 text-rose-700 ring-1 ring-rose-100"
                                : "border-stone-200 bg-white text-stone-500 hover:border-rose-300 hover:text-rose-700"
                            }`}
                          >
                            {item.replace("_", " ")}
                            {active && <CheckCircle2 className="ml-1.5 inline h-3.5 w-3.5" />}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div>
                      <label htmlFor="city" className="mb-2 block text-xs font-bold uppercase tracking-wide text-stone-600">Delivery city</label>
                      <select
                        id="city"
                        value={city}
                        onChange={(event) => setCity(event.target.value)}
                        className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-3 text-sm text-stone-700 outline-none focus:border-orange-400 focus:ring-4 focus:ring-orange-100"
                      >
                        {CITY_OPTIONS.map((option) => <option key={option} value={option}>{option}</option>)}
                      </select>
                    </div>
                    <div>
                      <label htmlFor="budget" className="mb-2 block text-xs font-bold uppercase tracking-wide text-stone-600">Budget (₹)</label>
                      <input
                        id="budget"
                        type="number"
                        min={50}
                        value={budget}
                        onChange={(event) => setBudget(event.target.value)}
                        className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-3 text-sm text-stone-700 outline-none focus:border-orange-400 focus:ring-4 focus:ring-orange-100"
                      />
                    </div>
                  </div>

                  {mode === "register" && (
                    <div>
                      <label htmlFor="address" className="mb-2 block text-xs font-bold uppercase tracking-wide text-stone-600">Delivery address</label>
                      <input
                        id="address"
                        value={address}
                        onChange={(event) => setAddress(event.target.value)}
                        placeholder="Street, area, city"
                        className="w-full rounded-xl border border-stone-200 bg-white px-4 py-3 text-sm text-stone-800 outline-none transition placeholder:text-stone-400 focus:border-orange-400 focus:ring-4 focus:ring-orange-100"
                      />
                    </div>
                  )}
                </>
              )}

              <button
                type="submit"
                disabled={loading}
                className="group flex w-full items-center justify-center gap-2 rounded-xl bg-[#f47b20] px-5 py-4 text-sm font-extrabold text-white shadow-lg shadow-orange-200 transition hover:-translate-y-0.5 hover:bg-[#e96d13] hover:shadow-xl hover:shadow-orange-200/80 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {loading
                  ? "Please wait..."
                  : mode === "eval"
                    ? "Start Quick Demo"
                    : mode === "login"
                      ? "Sign in to Twiggy Genie"
                      : "Create my account"}
                {!loading && <ArrowRight className="h-4 w-4 transition group-hover:translate-x-1" />}
              </button>

              {mode === "eval" && (
                <p className="text-center text-xs leading-5 text-stone-500">
                  Creates an isolated demo session. <span className="font-semibold text-stone-700">No registration required.</span>
                </p>
              )}
            </form>
          </div>
          <div className="mx-auto mt-5 flex max-w-[560px] items-center justify-center gap-2 text-xs text-stone-500">
            <LockKeyhole className="h-3.5 w-3.5 text-emerald-600" /> Your profile and orders stay tied to your account.
          </div>
        </section>
      </section>

      <section id="how-it-works" className="relative z-10 scroll-mt-6 border-t border-orange-100 bg-white/75">
        <div className="mx-auto w-full max-w-[1440px] px-5 py-12 sm:px-8 lg:px-12 lg:py-16">
          <div className="mb-8 flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
            <div>
              <p className="text-xs font-extrabold uppercase tracking-[0.2em] text-[#d16c20]">A better way to order</p>
              <h2 className="mt-2 text-2xl font-extrabold tracking-tight text-[#28231f] sm:text-3xl">Thoughtful choices, from first message to delivery.</h2>
            </div>
            <p className="max-w-md text-sm leading-6 text-stone-500">Genie connects natural conversation with real restaurant, menu, cart and order tools.</p>
          </div>
          <div id="safety" className="scroll-mt-6 grid gap-4 md:grid-cols-3">
            {benefits.map(({ icon: Icon, title, description }, index) => (
              <article key={title} className="rounded-2xl border border-orange-100 bg-[#fffaf5] p-5 transition hover:-translate-y-1 hover:shadow-lg hover:shadow-orange-100/70">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-orange-100 text-[#e87518]">
                  <Icon className="h-5 w-5" />
                </div>
                <div className="mt-4 flex items-center gap-2">
                  <span className="text-xs font-bold text-[#d16c20]">0{index + 1}</span>
                  <h3 className="font-bold text-stone-800">{title}</h3>
                </div>
                <p className="mt-2 text-sm leading-6 text-stone-500">{description}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <footer className="relative z-10 border-t border-orange-100 bg-[#fffaf5]">
        <div className="mx-auto flex w-full max-w-[1440px] flex-col gap-3 px-5 py-6 text-xs text-stone-500 sm:flex-row sm:items-center sm:justify-between sm:px-8 lg:px-12">
          <span className="font-bold text-stone-700">Twiggy Genie <span className="font-normal text-stone-400">· AI-powered food ordering</span></span>
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span>Thoughtful food discovery, with safety built in.</span>
            <span aria-label="Created by Prateek Srivastav" className="text-stone-400">
              <span className="mx-1 text-orange-300">·</span> Created by <strong className="font-semibold text-stone-600">Prateek Srivastav</strong>
            </span>
          </span>
        </div>
      </footer>
    </main>
  );
}
