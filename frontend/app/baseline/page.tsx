"use client";

import { useEffect, useState } from "react";
import { apiPost } from "@/lib/api";
import { Play } from "lucide-react";

export default function BaselinePage() {
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState("");

  async function runBaseline() {
    setRunning(true);
    setError("");
    try {
      setResult(await apiPost<any>("/api/benchmark/baseline"));
    } catch (caught: any) {
      setError(caught.message);
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="mx-auto max-w-[1280px] px-6 py-8 lg:px-8">
      <div className="mb-6 flex items-end justify-between">
        <div>
          <div className="text-[12px] font-medium uppercase tracking-[0.12em] text-slate-500">Experiment</div>
          <h1 className="mt-2 text-[26px] font-semibold tracking-tight">Baseline Evaluation</h1>
        </div>
        <button onClick={runBaseline} disabled={running} className="flex h-9 items-center gap-2 rounded-md bg-slate-950 px-4 text-[12px] font-semibold text-white disabled:opacity-50">
          <Play size={14} fill="currentColor" /> {running ? "Running…" : "Run baseline"}
        </button>
      </div>
      {error && <div className="mb-6 rounded-lg border border-red-200 bg-red-50 p-4 text-[12px] text-red-700">{error}</div>}
      {result ? (
        <>
          <div className="grid gap-4 md:grid-cols-3">
            {[
              ["Examples", result.metrics.example_count],
              ["Execution accuracy", `${(result.metrics.execution_accuracy * 100).toFixed(1)}%`],
              ["Schema hallucination", `${(result.metrics.schema_hallucination_rate * 100).toFixed(1)}%`],
            ].map(([label, value]) => (
              <div key={String(label)} className="rounded-xl border border-slate-200 bg-white p-5">
                <div className="text-[11px] font-medium text-slate-500">{label}</div>
                <div className="mt-2 text-[22px] font-semibold">{value}</div>
              </div>
            ))}
          </div>
          <section className="mt-6 overflow-hidden rounded-xl border border-slate-200 bg-white">
            <div className="border-b border-slate-200 px-5 py-4 text-[13px] font-semibold">Saved predictions</div>
            <div className="overflow-auto">
              <table className="w-full text-left text-[12px]">
                <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                  <tr><th className="px-5 py-3 font-medium">Tier</th><th className="px-5 py-3 font-medium">Question</th><th className="px-5 py-3 font-medium">SQL</th><th className="px-5 py-3 font-medium">Status</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {result.predictions.map((item: any) => (
                    <tr key={item.example_id}><td className="px-5 py-4 font-medium">{item.tier}</td><td className="max-w-[360px] px-5 py-4">{item.question}</td><td className="max-w-[380px] px-5 py-4"><pre className="truncate font-mono">{item.sql}</pre></td><td className="px-5 py-4">{item.failure_category}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      ) : (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-12 text-center">
          <div className="text-[13px] font-medium text-slate-700">No baseline run available</div>
          <div className="mt-2 text-[12px] text-slate-500">Run the fixed custom evaluation to save untuned model predictions.</div>
        </div>
      )}
    </div>
  );
}
