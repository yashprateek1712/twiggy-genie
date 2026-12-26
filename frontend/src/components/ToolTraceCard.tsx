"use client";

import { useState } from "react";
import { CheckCircle2, ChevronDown, ChevronRight, Loader2, ShieldAlert, Wrench } from "lucide-react";
import type { ToolTrace } from "@/lib/types";

export function ToolTraceCard({ trace }: { trace: ToolTrace }) {
  const [open, setOpen] = useState(false);

  const isRunning = trace.running === true;
  const isOk = trace.ok === true;
  const borderClass = isRunning
    ? "border-amber-200 bg-amber-50/60"
    : isOk
      ? "border-emerald-200 bg-emerald-50/50"
      : "border-rose-200 bg-rose-50/60";

  return (
    <div className={`rounded-lg border text-xs ${borderClass} overflow-hidden`}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="w-full flex items-center justify-between gap-2 px-2.5 py-1.5 text-left hover:bg-black/5 transition-colors"
      >
        <span className="flex items-center gap-1.5 min-w-0">
          {isRunning ? (
            <Loader2 className="w-3.5 h-3.5 text-amber-600 animate-spin shrink-0" />
          ) : isOk ? (
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
          ) : (
            <ShieldAlert className="w-3.5 h-3.5 text-rose-600 shrink-0" />
          )}
          <Wrench className="w-3 h-3 text-neutral-500 shrink-0" />
          <code className="font-semibold text-neutral-800 shrink-0">{trace.name}</code>
          {trace.summary && (
            <span className="text-neutral-600 truncate">— {trace.summary}</span>
          )}
        </span>
        <span className="flex items-center gap-1.5 shrink-0 text-neutral-500">
          {typeof trace.duration_ms === "number" && <span>{trace.duration_ms}ms</span>}
          {open ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
        </span>
      </button>

      {open && (
        <div className="border-t border-black/10 bg-white/80 p-2.5 space-y-2">
          <div>
            <div className="text-[10px] font-semibold uppercase tracking-wide text-neutral-400 mb-0.5">
              Arguments
            </div>
            <pre className="text-[11px] bg-neutral-900 text-neutral-100 rounded p-2 overflow-x-auto">
              {JSON.stringify(trace.arguments, null, 2)}
            </pre>
          </div>
          {trace.result && (
            <div>
              <div className="text-[10px] font-semibold uppercase tracking-wide text-neutral-400 mb-0.5">
                MCP Result
              </div>
              <pre className="text-[11px] bg-neutral-900 text-neutral-100 rounded p-2 overflow-x-auto max-h-48 slim-scroll">
                {JSON.stringify(trace.result, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
