"use client";

import { Fragment, useEffect, useMemo, useState } from "react";
import { ChevronDown, ChevronRight, Play } from "lucide-react";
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
import { ExecutionTable } from "@/components/execution-table";
import {
  apiGet,
  apiPost,
  type BenchmarkRun,
  type BenchmarkRunSummary,
  type BirdStatus,
  type PredictionRecord,
  type TierMetrics,
} from "@/lib/api";

function computeFallbackPerTier(predictions: PredictionRecord[]): Record<string, TierMetrics> {
  const result: Record<string, TierMetrics> = {};
  for (const tier of ["T0", "T1", "T2", "T3"]) {
    const items = predictions.filter((p) => p.tier === tier);
    if (!items.length) continue;
    const total = items.length;
    result[tier] = {
      count: total,
      execution_accuracy: items.filter((i) => i.execution_correct === true).length / total,
      schema_hallucination_rate: items.filter((i) => i.failure_category === "schema_hallucination").length / total,
      distractor_leakage_rate: items.filter((i) => Boolean(i.distractor_leakage)).length / total,
      abstention_rate: items.filter((i) => i.sql?.trim().toUpperCase().startsWith("UNANSWERABLE")).length / total,
      format_error_rate: items.filter((i) => Boolean(i.format_error)).length / total,
    };
  }
  return result;
}

function computeFallbackFailures(predictions: PredictionRecord[]): Record<string, number> {
  const counts: Record<string, number> = {};
  for (const p of predictions) {
    const key = p.failure_category || "unknown";
    counts[key] = (counts[key] || 0) + 1;
  }
  return counts;
}

function pct(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${(value * 100).toFixed(1)}%`;
}

export default function BaselinePage() {
  const [running, setRunning] = useState<string>("");
  const [runs, setRuns] = useState<BenchmarkRunSummary[]>([]);
  const [activeRun, setActiveRun] = useState<BenchmarkRun | null>(null);
  const [birdReady, setBirdReady] = useState(false);
  const [tierFilter, setTierFilter] = useState<string>("ALL");
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [error, setError] = useState("");

  async function loadRuns(selectRunId?: number) {
    const listRes = await apiGet<{ runs: BenchmarkRunSummary[] }>("/api/benchmark/runs");
    setRuns(listRes.runs);
    const targetId = selectRunId ?? listRes.runs[0]?.run_id;
    if (targetId) {
      const detail = await apiGet<BenchmarkRun>(`/api/benchmark/runs/${targetId}`);
      setActiveRun(detail);
    }
  }

  useEffect(() => {
    let active = true;
    async function init() {
      try {
        const [runsRes, birdRes] = await Promise.all([
          apiGet<{ runs: BenchmarkRunSummary[] }>("/api/benchmark/runs").catch(() => ({ runs: [] })),
          apiGet<BirdStatus>("/api/datasets/bird/status").catch(() => ({ available: false })),
        ]);
        if (!active) return;
        setRuns(runsRes.runs);
        setBirdReady(Boolean(birdRes.available && (birdRes as BirdStatus).database_files?.length));
        if (runsRes.runs.length > 0) {
          const detail = await apiGet<BenchmarkRun>(`/api/benchmark/runs/${runsRes.runs[0].run_id}`);
          if (active) setActiveRun(detail);
        }
      } catch (err: unknown) {
        if (active) setError(err instanceof Error ? err.message : "Failed to load saved runs");
      }
    }
    void init();
    return () => {
      active = false;
    };
  }, []);

  async function runCustomBaseline() {
    setRunning("custom");
    setError("");
    try {
      const result = await apiPost<BenchmarkRun>("/api/benchmark/baseline");
      setActiveRun(result);
      await loadRuns(result.run_id);
    } catch (caught: unknown) {
      setError(caught instanceof Error ? caught.message : "Baseline run failed");
    } finally {
      setRunning("");
    }
  }

  async function runBirdBaseline() {
    setRunning("bird");
    setError("");
    try {
      const result = await apiPost<BenchmarkRun>("/api/benchmark/bird", { limit: 5, split: "dev", run_type: "baseline" });
      setActiveRun(result);
      await loadRuns(result.run_id);
    } catch (caught: unknown) {
      setError(caught instanceof Error ? caught.message : "BIRD benchmark failed");
    } finally {
      setRunning("");
    }
  }

  async function selectRun(runId: number) {
    setError("");
    setExpandedId(null);
    try {
      const detail = await apiGet<BenchmarkRun>(`/api/benchmark/runs/${runId}`);
      setActiveRun(detail);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load run");
    }
  }

  const perTier = useMemo(() => {
    if (!activeRun) return {};
    return activeRun.metrics.per_tier && Object.keys(activeRun.metrics.per_tier).length > 0
      ? activeRun.metrics.per_tier
      : computeFallbackPerTier(activeRun.predictions);
  }, [activeRun]);

  const tierChartData = useMemo(() => {
    return ["T0", "T1", "T2", "T3"]
      .filter((t) => perTier[t])
      .map((t) => ({
        tier: t,
        accuracy: Number((perTier[t].execution_accuracy * 100).toFixed(1)),
        hallucination: Number((perTier[t].schema_hallucination_rate * 100).toFixed(1)),
        leakage: Number((perTier[t].distractor_leakage_rate * 100).toFixed(1)),
      }));
  }, [perTier]);

  const failureChartData = useMemo(() => {
    if (!activeRun) return [];
    const breakdown =
      activeRun.metrics.failure_breakdown && Object.keys(activeRun.metrics.failure_breakdown).length > 0
        ? activeRun.metrics.failure_breakdown
        : computeFallbackFailures(activeRun.predictions);
    return Object.entries(breakdown).map(([category, count]) => ({
      category: category.replace(/_/g, " "),
      count,
    }));
  }, [activeRun]);

  const filteredPredictions = useMemo(() => {
    if (!activeRun) return [];
    return activeRun.predictions.filter((p) => {
      if (tierFilter !== "ALL" && p.tier !== tierFilter) return false;
      if (statusFilter === "PASS" && p.execution_correct !== true) return false;
      if (statusFilter === "FAIL" && p.execution_correct === true) return false;
      return true;
    });
  }, [activeRun, tierFilter, statusFilter]);

  const t0Acc = perTier.T0?.execution_accuracy;
  const t2Acc = perTier.T2?.execution_accuracy;
  const noiseDrop =
    activeRun?.metrics.t0_to_t2_accuracy_drop ??
    (t0Acc !== undefined && t2Acc !== undefined ? t0Acc - t2Acc : null);

  return (
    <div className="mx-auto max-w-[1280px] px-6 py-8 lg:px-8">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[12px] font-medium uppercase tracking-[0.12em] text-slate-500">Experiment</div>
          <h1 className="mt-2 text-[26px] font-semibold tracking-tight">Baseline Evaluation</h1>
          <p className="mt-1 text-[12px] text-slate-500">
            Evaluate untuned model robustness across clean (T0), noisy (T1/T2), and unanswerable (T3) RAG contexts.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {runs.length > 0 && (
            <select
              value={activeRun?.run_id ?? ""}
              onChange={(e) => void selectRun(Number(e.target.value))}
              className="h-9 rounded-md border border-slate-200 bg-white px-3 text-[12px]"
            >
              {runs.map((r) => (
                <option key={r.run_id} value={r.run_id}>
                  Run #{r.run_id} · {r.dataset_id} ({(r.metrics.execution_accuracy * 100).toFixed(0)}%)
                </option>
              ))}
            </select>
          )}
          <button
            onClick={() => void runCustomBaseline()}
            disabled={!!running}
            className="flex h-9 items-center gap-2 rounded-md bg-slate-950 px-4 text-[12px] font-semibold text-white disabled:opacity-50"
          >
            <Play size={14} fill="currentColor" />
            {running === "custom" ? "Running paired suite…" : "Run custom paired suite"}
          </button>
          {birdReady && (
            <button
              onClick={() => void runBirdBaseline()}
              disabled={!!running}
              className="flex h-9 items-center gap-2 rounded-md border border-slate-300 bg-white px-4 text-[12px] font-semibold text-slate-800 disabled:opacity-50"
            >
              <Play size={14} fill="currentColor" />
              {running === "bird" ? "Running BIRD…" : "Run BIRD paired (5 Qs)"}
            </button>
          )}
        </div>
      </div>

      {error && <div className="mb-6 rounded-lg border border-red-200 bg-red-50 p-4 text-[12px] text-red-700">{error}</div>}

      {activeRun ? (
        <div className="space-y-6">
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              Interpretation Summary · Run #{activeRun.run_id} ({activeRun.model_name || "baseline"} on {activeRun.dataset_id || "dataset"})
            </div>
            <p className="mt-2 text-[13px] leading-6 text-slate-700">
              Overall execution accuracy is <strong>{pct(activeRun.metrics.execution_accuracy)}</strong> across{" "}
              <strong>{activeRun.metrics.example_count}</strong> examples.{" "}
              {t0Acc !== undefined && t2Acc !== undefined ? (
                <>
                  Moving from clean schema (<strong>T0: {pct(t0Acc)}</strong>) to heavy distractor noise (
                  <strong>T2: {pct(t2Acc)}</strong>) changed accuracy by{" "}
                  <strong className={noiseDrop && noiseDrop > 0 ? "text-red-700" : "text-slate-900"}>
                    {noiseDrop !== null ? `${noiseDrop >= 0 ? "-" : "+"}${Math.abs(noiseDrop * 100).toFixed(1)} pp` : "—"}
                  </strong>
                  .{" "}
                </>
              ) : null}
              {activeRun.metrics.distractor_leakage_rate !== undefined && (
                <>
                  Distractor tables leaked into SQL/schema links on{" "}
                  <strong>{pct(activeRun.metrics.distractor_leakage_rate)}</strong> of noisy queries.{" "}
                </>
              )}
              {activeRun.metrics.t3_abstention_accuracy !== null && activeRun.metrics.t3_abstention_accuracy !== undefined && (
                <>
                  T3 unanswerable abstention accuracy is <strong>{pct(activeRun.metrics.t3_abstention_accuracy)}</strong>.
                </>
              )}
            </p>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {[
              ["Overall Accuracy", pct(activeRun.metrics.execution_accuracy)],
              ["T0 → T2 Drop", noiseDrop !== null ? `${(noiseDrop * 100).toFixed(1)} pp` : "—"],
              ["Distractor Leakage", pct(activeRun.metrics.distractor_leakage_rate)],
              ["Schema Hallucination", pct(activeRun.metrics.schema_hallucination_rate)],
              ["T3 Abstention Acc.", pct(activeRun.metrics.t3_abstention_accuracy)],
            ].map(([label, value]) => (
              <div key={String(label)} className="rounded-xl border border-slate-200 bg-white p-4">
                <div className="text-[11px] font-medium text-slate-500">{label}</div>
                <div className="mt-2 text-[22px] font-semibold text-slate-950">{value}</div>
              </div>
            ))}
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <section className="rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="text-[13px] font-semibold text-slate-900">Accuracy & Noise Susceptibility by Tier (%)</h2>
              <div className="mt-4 h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={tierChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="tier" tick={{ fontSize: 12 }} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 12 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="accuracy" name="Execution Accuracy %" fill="#0f172a" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="leakage" name="Distractor Leakage %" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="hallucination" name="Schema Hallucination %" fill="#ef4444" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="text-[13px] font-semibold text-slate-900">Outcome & Failure Breakdown (Count)</h2>
              <div className="mt-4 h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={failureChartData} layout="vertical" margin={{ left: 32 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis type="number" allowDecimals={false} tick={{ fontSize: 12 }} />
                    <YAxis type="category" dataKey="category" width={130} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="count" name="Examples" fill="#334155" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>
          </div>

          <section className="overflow-hidden rounded-xl border border-slate-200 bg-white">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4">
              <div className="text-[13px] font-semibold">
                Per-Example Inspection ({filteredPredictions.length} / {activeRun.predictions.length})
              </div>
              <div className="flex flex-wrap gap-2">
                {["ALL", "T0", "T1", "T2", "T3"].map((t) => (
                  <button
                    key={t}
                    onClick={() => setTierFilter(t)}
                    className={`rounded-md px-2.5 py-1 text-[11px] font-medium ${
                      tierFilter === t ? "bg-slate-900 text-white" : "border border-slate-200 text-slate-600"
                    }`}
                  >
                    {t}
                  </button>
                ))}
                <select
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-[11px]"
                >
                  <option value="ALL">All outcomes</option>
                  <option value="PASS">Passed only</option>
                  <option value="FAIL">Failed only</option>
                </select>
              </div>
            </div>

            <div className="overflow-auto">
              <table className="w-full text-left text-[12px]">
                <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                  <tr>
                    <th className="w-8 px-4 py-3" />
                    <th className="px-4 py-3 font-medium">ID / Tier</th>
                    <th className="px-4 py-3 font-medium">Question</th>
                    <th className="px-4 py-3 font-medium">Outcome</th>
                    <th className="px-4 py-3 font-medium">Failure / Match Detail</th>
                    <th className="px-4 py-3 font-medium">Distractor Leakage</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredPredictions.map((item) => {
                    const isOpen = expandedId === item.example_id;
                    const passed = item.execution_correct === true;
                    return (
                      <Fragment key={item.example_id}>
                        <tr
                          onClick={() => setExpandedId(isOpen ? null : item.example_id)}
                          className="cursor-pointer hover:bg-slate-50"
                        >
                          <td className="px-4 py-3 text-slate-400">
                            {isOpen ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                          </td>
                          <td className="whitespace-nowrap px-4 py-3">
                            <span className="font-mono text-[11px] text-slate-500">{item.example_id}</span>
                            <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-700">
                              {item.tier}
                            </span>
                          </td>
                          <td className="max-w-[360px] px-4 py-3 text-slate-800">{item.question}</td>
                          <td className="px-4 py-3">
                            <span
                              className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                                passed ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"
                              }`}
                            >
                              {passed ? "Pass" : "Fail"}
                            </span>
                          </td>
                          <td className="px-4 py-3 text-[11px] text-slate-600">
                            <span className="font-medium text-slate-800">{item.failure_category}</span>
                            {item.match_detail ? ` · ${item.match_detail}` : ""}
                          </td>
                          <td className="px-4 py-3 text-[11px]">
                            {item.distractor_leakage ? (
                              <span className="rounded bg-amber-50 px-2 py-0.5 font-medium text-amber-800">
                                Leaked ({item.leaked_distractors?.join(", ")})
                              </span>
                            ) : (
                              <span className="text-slate-400">None</span>
                            )}
                          </td>
                        </tr>
                        {isOpen && (
                          <tr className="bg-slate-50/70">
                            <td colSpan={6} className="space-y-4 px-6 py-5">
                              <div className="flex flex-wrap gap-2 text-[11px]">
                                <span className="rounded border border-slate-200 bg-white px-2.5 py-1">
                                  Distractors injected: <strong>{item.distractor_tables?.length ?? 0}</strong>
                                  {item.distractor_tables?.length ? ` (${item.distractor_tables.join(", ")})` : ""}
                                </span>
                                {item.removed_field && (
                                  <span className="rounded border border-red-200 bg-red-50 px-2.5 py-1 text-red-700">
                                    Removed field: <strong>{item.removed_field}</strong>
                                  </span>
                                )}
                                {item.latency_ms && (
                                  <span className="rounded border border-slate-200 bg-white px-2.5 py-1">
                                    Latency: <strong>{item.latency_ms} ms</strong>
                                  </span>
                                )}
                              </div>

                              <div>
                                <div className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                                  Parsed Schema Link
                                </div>
                                <pre className="whitespace-pre-wrap rounded-md bg-slate-900 p-3 font-mono text-[11px] text-slate-200">
                                  {item.schema_link || "None"}
                                </pre>
                              </div>

                              <div className="grid gap-4 md:grid-cols-2">
                                <div>
                                  <div className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                                    Generated SQL
                                  </div>
                                  <pre className="whitespace-pre-wrap rounded-md bg-slate-950 p-3 font-mono text-[11px] text-slate-100">
                                    {item.sql || "(empty)"}
                                  </pre>
                                </div>
                                <div>
                                  <div className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                                    Reference SQL (Gold)
                                  </div>
                                  <pre className="whitespace-pre-wrap rounded-md bg-slate-900 p-3 font-mono text-[11px] text-emerald-200">
                                    {item.reference_sql}
                                  </pre>
                                </div>
                              </div>

                              {item.verifier?.issues?.length > 0 && (
                                <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-[11px] text-amber-800">
                                  <strong>Verifier issues:</strong> {item.verifier.issues.join(" · ")}
                                </div>
                              )}

                              <div className="grid gap-4 md:grid-cols-2">
                                <ExecutionTable title="Predicted Output" execution={item.verifier?.execution} />
                                <ExecutionTable title="Expected Output (Reference SQL)" execution={item.reference_execution} />
                              </div>
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-12 text-center">
          <div className="text-[13px] font-medium text-slate-700">No baseline run available</div>
          <div className="mt-2 text-[12px] text-slate-500">
            Run the custom paired evaluation to measure untuned model performance across T0–T3.
          </div>
        </div>
      )}
    </div>
  );
}
