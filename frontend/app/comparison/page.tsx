"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiGet, type BenchmarkRunSummary } from "@/lib/api";

export default function ComparisonPage() {
  const [runs, setRuns] = useState<BenchmarkRunSummary[]>([]);
  const [baselineId, setBaselineId] = useState<number | null>(null);
  const [finetunedId, setFinetunedId] = useState<number | null>(null);

  useEffect(() => {
    let active = true;
    apiGet<{ runs: BenchmarkRunSummary[] }>("/api/benchmark/runs")
      .then((res) => {
        if (!active) return;
        const all = res.runs || [];
        setRuns(all);
        const firstBase = all.find((r) => r.run_type === "baseline") ?? all[0] ?? null;
        const firstFine = all.find((r) => r.run_type === "finetuned") ?? null;
        setBaselineId(firstBase?.run_id ?? null);
        setFinetunedId(firstFine?.run_id ?? null);
      })
      .catch(() => null);
    return () => {
      active = false;
    };
  }, []);

  const baselineRun = useMemo(() => runs.find((r) => r.run_id === baselineId) ?? null, [runs, baselineId]);
  const finetunedRun = useMemo(() => runs.find((r) => r.run_id === finetunedId) ?? null, [runs, finetunedId]);
  const finetunedRuns = useMemo(() => runs.filter((r) => r.run_type === "finetuned"), [runs]);

  const chartData = useMemo(() => {
    return ["T0", "T1", "T2", "T3"].map((tier) => ({
      tier,
      baseline: baselineRun?.metrics.per_tier?.[tier]
        ? Number((baselineRun.metrics.per_tier[tier].execution_accuracy * 100).toFixed(1))
        : 0,
      finetuned: finetunedRun?.metrics.per_tier?.[tier]
        ? Number((finetunedRun.metrics.per_tier[tier].execution_accuracy * 100).toFixed(1))
        : 0,
    }));
  }, [baselineRun, finetunedRun]);

  return (
    <div className="mx-auto max-w-[1280px] px-6 py-8 lg:px-8">
      <div className="mb-6">
        <div className="text-[12px] font-medium uppercase tracking-[0.12em] text-slate-500">Before / after</div>
        <h1 className="mt-2 text-[26px] font-semibold tracking-tight">Model Comparison</h1>
        <p className="mt-1 text-[12px] text-slate-500">
          Compare baseline untuned accuracy against QLoRA fine-tuned accuracy across T0–T3 noise tiers.
        </p>
      </div>

      {finetunedRuns.length === 0 ? (
        <div className="space-y-6">
          <div className="rounded-xl border border-slate-200 bg-white p-8">
            <div className="text-[14px] font-semibold text-slate-900">Fine-tuned model not yet registered</div>
            <p className="mt-2 max-w-2xl text-[12px] leading-5 text-slate-500">
              Complete QLoRA fine-tuning, register the GGUF adapter in Ollama (e.g.{" "}
              <code>OLLAMA_MODEL=robustsql-finetuned</code>), and trigger{" "}
              <code>POST /api/benchmark/baseline?run_type=finetuned</code> to populate the comparison chart.
            </p>
          </div>

          {baselineRun && (
            <div className="rounded-xl border border-slate-200 bg-white p-6">
              <div className="text-[12px] font-semibold text-slate-800">
                Current Baseline Reference (Run #{baselineRun.run_id} · {baselineRun.model_name})
              </div>
              <div className="mt-4 grid gap-4 sm:grid-cols-4">
                {["T0", "T1", "T2", "T3"].map((t) => {
                  const tm = baselineRun.metrics.per_tier?.[t];
                  return (
                    <div key={t} className="rounded-lg border border-slate-200 p-4">
                      <div className="text-[11px] font-medium text-slate-500">Tier {t}</div>
                      <div className="mt-1 text-[20px] font-semibold">
                        {tm ? `${(tm.execution_accuracy * 100).toFixed(1)}%` : "—"}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-6">
          <div className="flex flex-wrap gap-4 rounded-xl border border-slate-200 bg-white p-4">
            <label className="text-[12px] font-medium text-slate-700">
              Baseline run
              <select
                value={baselineId ?? ""}
                onChange={(e) => setBaselineId(Number(e.target.value))}
                className="ml-2 h-9 rounded-md border border-slate-200 bg-white px-3 text-[12px]"
              >
                {runs
                  .filter((r) => r.run_type === "baseline")
                  .map((r) => (
                    <option key={r.run_id} value={r.run_id}>
                      Run #{r.run_id} ({r.model_name})
                    </option>
                  ))}
              </select>
            </label>
            <label className="text-[12px] font-medium text-slate-700">
              Fine-tuned run
              <select
                value={finetunedId ?? ""}
                onChange={(e) => setFinetunedId(Number(e.target.value))}
                className="ml-2 h-9 rounded-md border border-slate-200 bg-white px-3 text-[12px]"
              >
                {finetunedRuns.map((r) => (
                  <option key={r.run_id} value={r.run_id}>
                    Run #{r.run_id} ({r.model_name})
                  </option>
                ))}
              </select>
            </label>
          </div>

          <section className="rounded-xl border border-slate-200 bg-white p-5">
            <h2 className="text-[13px] font-semibold text-slate-900">Execution Accuracy by Tier: Baseline vs Fine-Tuned (%)</h2>
            <div className="mt-4 h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="tier" tick={{ fontSize: 12 }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="baseline" name="Baseline %" fill="#64748b" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="finetuned" name="Fine-tuned %" fill="#0f172a" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
