"use client";

import Image from "next/image";
import { useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  Clock3,
  Leaf,
  LockKeyhole,
  MapPin,
  ShieldCheck,
  Sparkles,
  UtensilsCrossed,
  UserRound,
  UserRoundPlus,
  Zap,
} from "lucide-react";
import { getMe, issueEvalToken, loginUser, registerUser } from "@/lib/api";
import { ALLERGEN_OPTIONS, CITY_OPTIONS, type DietType, type UserProfile } from "@/lib/types";

type Mode = "eval" | "login" | "register";

const modeOptions: { id: Mode; label: string }[] = [
  { id: "eval", label: "Quick Demo" },
  { id: "login", label: "Sign In" },
  { id: "register", label: "Register" },
];

const dietOptions: DietType[] = ["veg", "jain", "egg", "nonveg"];

export function AuthScreen({
  onAuthenticated,
}: {
  onAuthenticated: (token: string, user: UserProfile) => void;
}) {
  const [mode, setMode] = useState<Mode>("eval");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("Prateek Srivastav");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>(["peanut"]);
  const [city, setCity] = useState("Bengaluru");
  const [address, setAddress] = useState("Indiranagar 100 Feet Road, Bengaluru");
  const [budget, setBudget] = useState("500");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleAllergen = (item: string) => {
    setAllergens((previous) =>
      previous.includes(item)
        ? previous.filter((allergen) => allergen !== item)
        : [...previous, item]
    );
  };

  const handleModeChange = (nextMode: Mode) => {
    setMode(nextMode);
    setError(null);
  };

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setLoading(true);
    setError(null);

    try {
      if (mode === "login") {
        const result = await loginUser(email.trim(), password);
        onAuthenticated(result.access_token, result.user);
      } else if (mode === "register") {
        const result = await registerUser({
          email: email.trim(),
          full_name: fullName.trim(),
          password,
          diet,
          allergens,
          city,
          address: address.trim(),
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
      setError(err instanceof Error ? err.message : "Unable to connect. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  const panelCopy = {
    eval: {
      eyebrow: "NO SIGN-UP NEEDED",
      title: "Start with a quick demo",
      description: "Try Genie instantly with an isolated food profile.",
    },
    login: {
      eyebrow: "WELCOME BACK",
      title: "Sign in to Twiggy Genie",
      description: "Continue to your food assistant and saved orders.",
    },
    register: {
      eyebrow: "JOIN TWIGGY GENIE",
      title: "Create your account",
      description: "Save your food preferences and keep your orders together.",
    },
  }[mode];

  return (
    <main className="tg-auth-shell relative flex h-[100svh] min-h-[660px] flex-col overflow-hidden bg-[#fffaf5] text-[#201d1b]">
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="absolute -right-36 -top-44 h-[30rem] w-[30rem] rounded-full bg-orange-100/70 blur-3xl" />
        <div className="absolute -left-32 bottom-[-15rem] h-[28rem] w-[28rem] rounded-full bg-amber-100/70 blur-3xl" />
      </div>

      <header className="tg-auth-header relative z-20 flex h-[66px] shrink-0 items-center justify-between border-b border-orange-200/80 bg-white/80 px-5 backdrop-blur sm:px-8 lg:px-12">
        <a href="#top" className="flex items-center gap-2.5" aria-label="Twiggy Genie home">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#f47b20] text-white shadow-md shadow-orange-200">
            <UtensilsCrossed className="h-5 w-5" />
          </span>
          <span className="text-[19px] font-extrabold tracking-tight">
            Twiggy <span className="text-[#f0781c]">Genie</span>
          </span>
        </a>

        <div className="hidden items-center gap-5 text-xs font-semibold text-stone-600 md:flex lg:gap-7">
          <span className="inline-flex items-center gap-1.5"><ShieldCheck className="h-4 w-4 text-[#f0781c]" /> Safe Food</span>
          <span className="inline-flex items-center gap-1.5"><Zap className="h-4 w-4 text-[#f0781c]" /> Smart AI</span>
          <span className="inline-flex items-center gap-1.5"><MapPin className="h-4 w-4 text-[#f0781c]" /> Real-Time Tracking</span>
          <span className="h-5 w-px bg-orange-200" />
          <span className="inline-flex items-center gap-1.5"><Sparkles className="h-4 w-4 text-[#f0781c]" /> Powered by MCP</span>
        </div>
        <span className="rounded-full bg-orange-50 px-3 py-1.5 text-[10px] font-bold uppercase tracking-[0.14em] text-[#bd5b13] md:hidden">
          AI Food Assistant
        </span>
      </header>

      <section id="top" className="tg-auth-main relative z-10 mx-auto grid min-h-0 w-full max-w-[1540px] flex-1 grid-cols-1 items-center gap-5 px-4 py-3 sm:px-6 lg:grid-cols-[0.96fr_1.04fr] lg:gap-7 lg:px-8 xl:gap-10 xl:px-12">
        <section className="relative flex h-full min-h-0 flex-col justify-center pb-[clamp(150px,19vh,176px)] lg:pb-[clamp(158px,20vh,180px)]">
          <div className="mb-3 inline-flex w-fit items-center gap-2 rounded-full border border-orange-200 bg-white/90 px-3 py-1.5 text-[10px] font-extrabold uppercase tracking-[0.14em] text-[#bd5b13] shadow-sm sm:text-[11px]">
            <Sparkles className="h-3.5 w-3.5" /> India AI Open · Round 2
            <span className="ml-1 h-1.5 w-1.5 rounded-full bg-emerald-500" />
            Built for safer ordering
          </div>

          <h1 className="max-w-[680px] text-[clamp(2.35rem,4.2vw,4.15rem)] font-black leading-[0.99] tracking-[-0.055em] text-[#171717]">
            Twiggy Genie<br />
            Your <span className="text-[#f0781c]">Smart Food</span><br />
            Companion
          </h1>
          <p className="mt-3 max-w-[590px] text-sm leading-6 text-stone-600 sm:text-[15px] sm:leading-7">
            Discover restaurants with confidence, get thoughtful recommendations, and order safely with allergen-aware AI.
          </p>

          <div className="mt-4 grid max-w-[620px] grid-cols-3 gap-2 sm:gap-3">
            <div className="flex min-h-[52px] items-center gap-2 rounded-2xl border border-orange-100 bg-white/90 px-2.5 py-2 shadow-sm sm:px-3">
              <ShieldCheck className="h-5 w-5 shrink-0 text-[#f0781c] sm:h-6 sm:w-6" />
              <span className="text-[10px] font-semibold leading-tight text-stone-700 sm:text-xs">Allergen<br className="hidden sm:block" /> protection</span>
            </div>
            <div className="flex min-h-[52px] items-center gap-2 rounded-2xl border border-orange-100 bg-white/90 px-2.5 py-2 shadow-sm sm:px-3">
              <Sparkles className="h-5 w-5 shrink-0 text-[#f0781c] sm:h-6 sm:w-6" />
              <span className="text-[10px] font-semibold leading-tight text-stone-700 sm:text-xs">AI-powered<br className="hidden sm:block" /> recommendations</span>
            </div>
            <div className="flex min-h-[52px] items-center gap-2 rounded-2xl border border-orange-100 bg-white/90 px-2.5 py-2 shadow-sm sm:px-3">
              <MapPin className="h-5 w-5 shrink-0 text-[#f0781c] sm:h-6 sm:w-6" />
              <span className="text-[10px] font-semibold leading-tight text-stone-700 sm:text-xs">Live order<br className="hidden sm:block" /> tracking</span>
            </div>
          </div>

          <div className="mt-4 max-w-[620px] rounded-2xl border border-orange-100 bg-white/85 px-3.5 py-2.5 shadow-sm sm:px-4">
            <div className="flex items-center gap-2 text-[10px] font-bold uppercase tracking-[0.14em] text-[#c56a25]">
              <Sparkles className="h-3.5 w-3.5" /> Ask Genie naturally
            </div>
            <p className="mt-1 text-xs leading-5 text-stone-600 sm:text-sm">
              “Find spicy vegetarian food under ₹300, without peanuts, delivered in 30 minutes.”
            </p>
          </div>

          <div
            aria-hidden="true"
            className="tg-auth-mascot pointer-events-none absolute bottom-0 left-0 z-0 h-[clamp(150px,19vh,178px)] w-[clamp(150px,17vw,205px)]"
          >
            <Image
              src="/images/twiggy-chef-mascot.png"
              alt=""
              fill
              priority
              sizes="(max-width: 1023px) 165px, 205px"
              className="object-contain object-bottom"
            />
          </div>
        </section>

        <section aria-label="Get started with Twiggy Genie" className="flex h-full min-h-0 items-center justify-center lg:justify-end">
          <div className="tg-auth-card flex max-h-full w-full max-w-[650px] flex-col overflow-hidden rounded-[26px] border border-orange-100 bg-white/95 p-4 shadow-[0_25px_85px_-42px_rgba(153,82,28,0.38)] sm:p-5 lg:p-5 xl:p-6">
            <div className="mb-3 flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="text-[9px] font-extrabold uppercase tracking-[0.18em] text-[#d16c20] sm:text-[10px]">{panelCopy.eyebrow}</p>
                <h2 className="mt-1 text-xl font-extrabold leading-tight tracking-tight text-[#26211d] sm:text-[23px]">{panelCopy.title}</h2>
                <p className="mt-1 text-xs leading-5 text-stone-500">{panelCopy.description}</p>
              </div>
              <span className="hidden h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-orange-50 text-[#ef791d] sm:flex">
                {mode === "login" ? <UserRound className="h-5 w-5" /> : mode === "register" ? <UserRoundPlus className="h-5 w-5" /> : <UtensilsCrossed className="h-5 w-5" />}
              </span>
            </div>

            <div className="mb-3 grid grid-cols-3 rounded-xl bg-[#fff4e9] p-1">
              {modeOptions.map((option) => (
                <button
                  key={option.id}
                  type="button"
                  aria-pressed={mode === option.id}
                  onClick={() => handleModeChange(option.id)}
                  className={`rounded-lg px-2 py-2.5 text-[11px] font-bold transition sm:text-xs ${
                    mode === option.id
                      ? "bg-[#f47b20] text-white shadow-md shadow-orange-100"
                      : "text-stone-600 hover:bg-white/80 hover:text-[#bd5b13]"
                  }`}
                >
                  {option.label}
                </button>
              ))}
            </div>

            <form onSubmit={handleSubmit} className="tg-auth-form min-h-0 space-y-3 overflow-y-auto pr-1">
              {error && (
                <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs leading-5 text-rose-700">
                  {error}
                </div>
              )}

              {(mode === "login" || mode === "register") && (
                <>
                  {mode === "register" && (
                    <div>
                      <label htmlFor="full-name" className="mb-1.5 block text-[10px] font-bold uppercase tracking-wide text-stone-600">Full name</label>
                      <input
                        id="full-name"
                        required
                        autoComplete="name"
                        value={fullName}
                        onChange={(event) => setFullName(event.target.value)}
                        placeholder="Your full name"
                        className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-800 outline-none transition placeholder:text-stone-400 focus:border-orange-400 focus:ring-4 focus:ring-orange-100"
                      />
                    </div>
                  )}
                  <div>
                    <label htmlFor="email" className="mb-1.5 block text-[10px] font-bold uppercase tracking-wide text-stone-600">Email address</label>
                    <input
                      id="email"
                      required
                      type="email"
                      autoComplete="email"
                      value={email}
                      onChange={(event) => setEmail(event.target.value)}
                      placeholder="you@example.com"
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-800 outline-none transition placeholder:text-stone-400 focus:border-orange-400 focus:ring-4 focus:ring-orange-100"
                    />
                  </div>
                  <div>
                    <label htmlFor="password" className="mb-1.5 block text-[10px] font-bold uppercase tracking-wide text-stone-600">Password</label>
                    <input
                      id="password"
                      required
                      type="password"
                      minLength={mode === "register" ? 8 : 1}
                      autoComplete={mode === "register" ? "new-password" : "current-password"}
                      value={password}
                      onChange={(event) => setPassword(event.target.value)}
                      placeholder={mode === "register" ? "At least 8 characters" : "Enter your password"}
                      className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-800 outline-none transition placeholder:text-stone-400 focus:border-orange-400 focus:ring-4 focus:ring-orange-100"
                    />
                  </div>
                </>
              )}

              {mode !== "login" && (
                <>
                  <div>
                    <div className="mb-1.5 flex items-center justify-between gap-2">
                      <label className="text-[10px] font-bold uppercase tracking-wide text-stone-600">Food preference</label>
                      <span className="text-[10px] text-stone-400">Choose one</span>
                    </div>
                    <div className="grid grid-cols-4 gap-1.5 sm:gap-2">
                      {dietOptions.map((option) => (
                        <button
                          key={option}
                          type="button"
                          aria-pressed={diet === option}
                          onClick={() => setDiet(option)}
                          className={`rounded-xl border px-1.5 py-2.5 text-[11px] font-bold transition sm:text-xs ${
                            diet === option
                              ? "border-[#f47b20] bg-[#f47b20] text-white shadow-md shadow-orange-100"
                              : "border-stone-200 bg-white text-stone-600 hover:border-orange-300 hover:bg-orange-50"
                          }`}
                        >
                          {option === "egg" ? "Egg" : option === "nonveg" ? "Non-Veg" : option.toUpperCase()}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div>
                    <div className="mb-1.5 flex items-center justify-between gap-2">
                      <label className="text-[10px] font-bold uppercase tracking-wide text-stone-600">Allergens to avoid</label>
                      <span className="text-[10px] text-stone-400">Select all that apply</span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {ALLERGEN_OPTIONS.map((item) => {
                        const active = allergens.includes(item);
                        return (
                          <button
                            key={item}
                            type="button"
                            aria-pressed={active}
                            onClick={() => toggleAllergen(item)}
                            className={`rounded-full border px-2.5 py-1.5 text-[10px] font-semibold capitalize transition sm:text-[11px] ${
                              active
                                ? "border-rose-400 bg-rose-50 text-rose-700 ring-1 ring-rose-100"
                                : "border-stone-200 bg-white text-stone-600 hover:border-rose-300 hover:text-rose-700"
                            }`}
                          >
                            {item.replace("_", " ")}
                            {active && <CheckCircle2 className="ml-1 inline h-3 w-3" />}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-2.5">
                    <div>
                      <label htmlFor="city" className="mb-1.5 block text-[10px] font-bold uppercase tracking-wide text-stone-600">Delivery city</label>
                      <select
                        id="city"
                        value={city}
                        onChange={(event) => setCity(event.target.value)}
                        className="w-full rounded-xl border border-stone-200 bg-white px-2.5 py-2.5 text-xs text-stone-700 outline-none focus:border-orange-400 focus:ring-4 focus:ring-orange-100 sm:text-sm"
                      >
                        {CITY_OPTIONS.map((option) => <option key={option} value={option}>{option}</option>)}
                      </select>
                    </div>
                    <div>
                      <label htmlFor="budget" className="mb-1.5 block text-[10px] font-bold uppercase tracking-wide text-stone-600">Budget (₹)</label>
                      <input
                        id="budget"
                        type="number"
                        min={50}
                        value={budget}
                        onChange={(event) => setBudget(event.target.value)}
                        className="w-full rounded-xl border border-stone-200 bg-white px-3 py-2.5 text-xs text-stone-700 outline-none focus:border-orange-400 focus:ring-4 focus:ring-orange-100 sm:text-sm"
                      />
                    </div>
                  </div>

                  {mode === "register" && (
                    <div>
                      <label htmlFor="address" className="mb-1.5 block text-[10px] font-bold uppercase tracking-wide text-stone-600">Delivery address</label>
                      <input
                        id="address"
                        value={address}
                        onChange={(event) => setAddress(event.target.value)}
                        placeholder="Street, area, city"
                        className="w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-stone-800 outline-none transition placeholder:text-stone-400 focus:border-orange-400 focus:ring-4 focus:ring-orange-100"
                      />
                    </div>
                  )}
                </>
              )}

              <button
                type="submit"
                disabled={loading}
                className="group flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#ff831c] to-[#f36d0b] px-4 py-3 text-sm font-extrabold text-white shadow-lg shadow-orange-200/80 transition hover:-translate-y-0.5 hover:shadow-xl disabled:cursor-not-allowed disabled:opacity-60"
              >
                {loading
                  ? "Connecting..."
                  : mode === "eval"
                    ? "Start Quick Demo"
                    : mode === "login"
                      ? "Sign In"
                      : "Create Account"}
                {!loading && <ArrowRight className="h-4 w-4 transition group-hover:translate-x-1" />}
              </button>
              {mode === "eval" && (
                <p className="text-center text-[10px] leading-4 text-stone-500">
                  Creates a private demo session. <strong className="text-stone-700">No registration required.</strong>
                </p>
              )}
              {mode === "login" && (
                <p className="text-center text-[10px] leading-4 text-stone-500">
                  Your account, preferences and orders stay private.
                </p>
              )}
              {mode === "register" && (
                <p className="text-center text-[10px] leading-4 text-stone-500">
                  Your profile helps Genie respect your dietary and allergen preferences.
                </p>
              )}
            </form>
          </div>
        </section>
      </section>

      <footer className="relative z-20 flex h-[38px] shrink-0 items-center justify-center border-t border-orange-200/80 bg-white/75 px-4 text-[10px] text-stone-500">
        <span className="text-center">
          <strong className="text-stone-700">Twiggy Genie</strong>
          <span className="mx-2 text-orange-300">•</span>
          Thoughtful food discovery, with safety built in.
          <span className="mx-2 text-orange-300">•</span>
          Created by <strong className="text-[#e86f16]">Prateek Srivastav</strong>
        </span>
      </footer>

      <style jsx global>{`
        .tg-auth-form { scrollbar-width: thin; scrollbar-color: #f4c59e transparent; }
        .tg-auth-form::-webkit-scrollbar { width: 5px; }
        .tg-auth-form::-webkit-scrollbar-thumb { background: #f4c59e; border-radius: 999px; }
        @media (max-height: 700px) and (min-width: 1024px) {
          .tg-auth-shell { min-height: 620px; }
          .tg-auth-header { height: 56px; }
          .tg-auth-main { padding-top: 6px; padding-bottom: 6px; gap: 18px; }
          .tg-auth-card { padding: 14px; }
          .tg-auth-mascot { height: 126px; width: 140px; }
        }
        @media (max-width: 1023px) {
          .tg-auth-shell { height: auto; min-height: 100svh; overflow: visible; }
          .tg-auth-main { min-height: 0; grid-template-columns: minmax(0, 1fr); padding-top: 20px; padding-bottom: 20px; }
          .tg-auth-main > section:first-child { min-height: 510px; }
          .tg-auth-mascot { height: 150px; width: 165px; }
          .tg-auth-card { max-height: none; }
          .tg-auth-form { overflow: visible; }
        }
      `}</style>
    </main>
  );
}
