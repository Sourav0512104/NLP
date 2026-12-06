"use client";

import { useEffect, useState } from "react";
import { apiGet } from "@/lib/api";
import { ArrowRight, Database, FlaskConical, RefreshCw, ShieldCheck } from "lucide-react";
import Link from "next/link";

export default function OverviewPage() {
  const [health, setHealth] = useState<any>(null);
  const [database, setDatabase] = useState<any>(null);

  async function refreshHealth() {
    try {
      setHealth(await apiGet<any>("/api/health"));
    } catch {
      setHealth(null);
    }
  }

  useEffect(() => {
    refreshHealth();
    apiGet<any>("/api/database/schema").then(setDatabase).catch(() => setDatabase(null));
    const timer = window.setInterval(refreshHealth, 10000);
    return () => window.clearInterval(timer);
  }, []);

  const cards = [
    { label: "Database tables", value: database?.tables?.length ?? "—", icon: Database },
    { label: "Baseline model", value: "Qwen 1.5B", icon: ShieldCheck },
    { label: "Evaluation tiers", value: "T0–T3", icon: FlaskConical },
  ];

  return (
    <div className="mx-auto max-w-[1280px] px-6 py-8 lg:px-8">
      <div className="mb-8">
        <div className="text-[12px] font-medium uppercase tracking-[0.12em] text-slate-500">Overview</div>
        <h1 className="mt-2 text-[26px] font-semibold tracking-tight text-slate-950">Research evaluation workspace</h1>
        <p className="mt-2 max-w-2xl text-[13px] leading-6 text-slate-500">
          Evaluate text-to-SQL reliability under controlled schema noise, custom database contexts, and fixed model settings.
        </p>
      </div>

      <section className="grid gap-4 md:grid-cols-3">
        {cards.map((card) => (
          <div key={card.label} className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
            <div className="flex items-start justify-between">
              <div>
                <div className="text-[12px] font-medium text-slate-500">{card.label}</div>
                <div className="mt-3 text-[24px] font-semibold tracking-tight text-slate-950">{card.value}</div>
              </div>
              <div className="grid h-9 w-9 place-items-center rounded-lg bg-slate-100 text-slate-600">
                <card.icon size={17} strokeWidth={1.8} />
              </div>
            </div>
          </div>
        ))}
      </section>

      <section className="mt-6 grid gap-6 lg:grid-cols-[1fr_360px]">
        <div className="rounded-xl border border-slate-200 bg-white">
          <div className="border-b border-slate-200 px-5 py-4">
            <h2 className="text-[14px] font-semibold text-slate-900">Experiment workflow</h2>
          </div>
          <div className="divide-y divide-slate-100">
            {[
              ["1", "Configure a database", "Use the built-in demo or define a custom schema.", "/databases"],
              ["2", "Run baseline inference", "Test the untuned Qwen 1.5B model on real queries.", "/playground"],
              ["3", "Persist the benchmark", "Save predictions and execution metrics before fine-tuning.", "/baseline"],
            ].map(([number, title, copy, href]) => (
              <Link key={number} href={href} className="flex items-center gap-4 px-5 py-5 transition hover:bg-slate-50">
                <div className="grid h-8 w-8 shrink-0 place-items-center rounded-full border border-slate-200 text-[12px] font-semibold text-slate-600">{number}</div>
                <div className="min-w-0 flex-1">
                  <div className="text-[13px] font-semibold text-slate-900">{title}</div>
                  <div className="mt-1 text-[12px] text-slate-500">{copy}</div>
                </div>
                <ArrowRight size={16} className="text-slate-400" />
              </Link>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-[14px] font-semibold text-slate-900">Runtime status</h2>
            <button onClick={refreshHealth} aria-label="Refresh runtime status" className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100">
              <RefreshCw size={14} />
            </button>
          </div>
          <div className="mt-5 space-y-4 text-[12px]">
            <div className="flex items-center justify-between">
              <span className="text-slate-500">Backend</span>
              <span className="font-medium text-emerald-700">Connected</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-500">Ollama inference</span>
              <span className={health?.baseline_model?.available ? "font-medium text-emerald-700" : "font-medium text-amber-700"}>
                {health?.baseline_model?.available ? "Available" : "Not connected"}
              </span>
            </div>
            {health?.baseline_model?.url && (
              <div className="flex items-center justify-between gap-2">
                <span className="text-slate-500">Ollama URL</span>
                <code className="text-[11px] text-slate-700">{health.baseline_model.url}</code>
              </div>
            )}
            <div className="flex items-center justify-between">
              <span className="text-slate-500">Model</span>
              <span className="font-medium text-slate-800">{health?.baseline_model?.model || "qwen2.5-coder:1.5b"}</span>
            </div>
            {!health?.baseline_model?.available && health?.baseline_model?.message && (
              <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-[11px] leading-5 text-amber-900">
                {health.baseline_model.message}
                <div className="mt-1 text-amber-800">Status checks automatically every 10 seconds.</div>
              </div>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
