"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Database, Download, XCircle } from "lucide-react";
import { ExecutionTable } from "@/components/execution-table";
import {
  apiGet,
  apiPost,
  type BirdInferenceResponse,
  type BirdSample,
  type BirdSamplesResponse,
  type BirdStatus,
} from "@/lib/api";

export default function DatasetsPage() {
  const [status, setStatus] = useState<BirdStatus | null>(null);
  const [samples, setSamples] = useState<BirdSamplesResponse | null>(null);
  const [downloading, setDownloading] = useState("");
  const [tier, setTier] = useState("T0");
  const [runningSampleKey, setRunningSampleKey] = useState<string>("");
  const [resultsBySample, setResultsBySample] = useState<Record<string, BirdInferenceResponse>>({});

  useEffect(() => {
    let active = true;
    apiGet<BirdStatus>("/api/datasets/bird/status")
      .then((res) => {
        if (active) setStatus(res);
      })
      .catch(() => {
        if (active) setStatus({ available: false });
      });
    return () => {
      active = false;
    };
  }, []);

  async function loadSamples() {
    try {
      setSamples(await apiGet<BirdSamplesResponse>("/api/datasets/bird/samples?limit=10&split=dev"));
    } catch (error: unknown) {
      setSamples({ error: error instanceof Error ? error.message : "Failed to load BIRD samples" });
    }
  }

  async function runBirdSample(sample: BirdSample, key: string) {
    setRunningSampleKey(key);
    try {
      const response = await apiPost<BirdInferenceResponse>("/api/datasets/bird/inference", {
        db_id: sample.db_id,
        question: sample.question,
        reference_sql: sample.sql,
        evidence: sample.evidence,
        tier,
      });
      setResultsBySample((prev) => ({ ...prev, [key]: response }));
    } catch (error: unknown) {
      const message = error instanceof Error ? error.message : "Inference failed";
      setResultsBySample((prev) => ({ ...prev, [key]: { error: message } as BirdInferenceResponse }));
    } finally {
      setRunningSampleKey("");
    }
  }

  async function downloadBird(kind: "split" | "archive", value: string) {
    setDownloading(value);
    try {
      const result = await apiPost<{ status: BirdStatus }>(
        "/api/datasets/bird/download",
        kind === "split" ? { split: value } : { archive: value },
      );
      setStatus(result.status);
    } catch (error: unknown) {
      const message = error instanceof Error ? error.message : "Download failed";
      setStatus((current) => ({ available: current?.available ?? false, ...current, error: message }));
    } finally {
      setDownloading("");
    }
  }

  return (
    <div className="mx-auto max-w-[1280px] px-6 py-8 lg:px-8">
      <div className="mb-6">
        <div className="text-[12px] font-medium uppercase tracking-[0.12em] text-slate-500">Sources</div>
        <h1 className="mt-2 text-[26px] font-semibold tracking-tight">Datasets</h1>
        <p className="mt-1 text-[12px] text-slate-500">
          Inspect BIRD Mini-Dev queries alongside their reference SQL and test baseline generation under noise tiers.
        </p>
      </div>

      <section className="rounded-xl border border-slate-200 bg-white">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <div className="flex items-center gap-3">
            <div className="grid h-9 w-9 place-items-center rounded-lg bg-slate-100 text-slate-600">
              <Database size={16} />
            </div>
            <div>
              <div className="text-[13px] font-semibold">BIRD Benchmark</div>
              <div className="mt-1 text-[11px] text-slate-500">Text-to-SQL training and held-out evaluation source</div>
            </div>
          </div>
          <span
            className={`rounded-full px-2.5 py-1 text-[11px] font-medium ${
              status?.available ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"
            }`}
          >
            {status?.available ? "Prepared" : "Not prepared"}
          </span>
        </div>

        <div className="p-5">
          {!status?.available ? (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
              <div className="text-[12px] font-semibold text-slate-800">Download online BIRD resources</div>
              <div className="mt-3 text-[11px] leading-5 text-slate-500">
                Metadata and SQLite databases are downloaded from the official BIRD Hugging Face and OSS sources.
              </div>
              <div className="mt-4 flex flex-wrap gap-2">
                <button
                  onClick={() => void downloadBird("split", "mini_dev_sqlite")}
                  disabled={!!downloading}
                  className="h-9 rounded-md border border-slate-200 bg-white px-3 text-[11px] font-semibold text-slate-700 disabled:opacity-50"
                >
                  {downloading === "mini_dev_sqlite" ? "Downloading…" : "Mini-Dev SQLite metadata"}
                </button>
                <button
                  onClick={() => void downloadBird("archive", "mini_dev")}
                  disabled={!!downloading}
                  className="h-9 rounded-md border border-slate-200 bg-white px-3 text-[11px] font-semibold text-slate-700 disabled:opacity-50"
                >
                  {downloading === "mini_dev" ? "Downloading…" : "Mini-Dev databases"}
                </button>
                <button
                  onClick={() => void downloadBird("split", "train_filtered")}
                  disabled={!!downloading}
                  className="h-9 rounded-md border border-slate-200 bg-white px-3 text-[11px] font-semibold text-slate-700 disabled:opacity-50"
                >
                  {downloading === "train_filtered" ? "Downloading…" : "Filtered training metadata"}
                </button>
              </div>
              {status?.error && <div className="mt-3 text-[11px] text-red-700">{status.error}</div>}
            </div>
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <button
                onClick={() => void loadSamples()}
                className="flex h-9 items-center gap-2 rounded-md border border-slate-200 px-3 text-[12px] font-semibold text-slate-700 hover:bg-slate-50"
              >
                <Download size={14} /> Load dev samples
              </button>
              <div className="flex items-center gap-2 text-[12px]">
                <span className="text-slate-500">Noise tier for sample runs:</span>
                <select
                  value={tier}
                  onChange={(e) => setTier(e.target.value)}
                  className="h-9 rounded-md border border-slate-200 bg-white px-3 text-[12px]"
                >
                  <option value="T0">T0 — Clean (gold tables only)</option>
                  <option value="T1">T1 — Moderate noise (+5 distractors)</option>
                  <option value="T2">T2 — High noise (+15 distractors)</option>
                </select>
              </div>
            </div>
          )}

          {samples && (
            <div className="mt-5 divide-y divide-slate-200 border-t border-slate-200">
              {samples.error ? (
                <div className="py-4 text-[12px] text-red-700">{samples.error}</div>
              ) : (
                samples.samples?.map((sample, index) => {
                  const key = String(sample.question_id ?? index);
                  const res = resultsBySample[key];
                  return (
                    <div key={key} className="space-y-3 py-5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-medium text-slate-700">
                          db_id: {sample.db_id}
                        </span>
                        <button
                          onClick={() => void runBirdSample(sample, key)}
                          disabled={runningSampleKey === key}
                          className="h-8 rounded-md bg-slate-950 px-3 text-[11px] font-semibold text-white disabled:opacity-50"
                        >
                          {runningSampleKey === key ? "Running…" : `Run baseline (${tier})`}
                        </button>
                      </div>

                      <div className="text-[13px] font-medium text-slate-900">{sample.question}</div>
                      {sample.evidence && (
                        <div className="rounded-md bg-slate-50 px-3 py-2 text-[11px] text-slate-600">
                          <strong>Evidence:</strong> {sample.evidence}
                        </div>
                      )}

                      <div>
                        <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                          Reference SQL (Gold)
                        </div>
                        <pre className="overflow-auto rounded-md bg-slate-900 p-3 font-mono text-[11px] text-emerald-200">
                          {sample.sql}
                        </pre>
                      </div>

                      {res && (
                        <div className="space-y-4 rounded-lg border border-slate-200 bg-slate-50 p-4">
                          {res.error ? (
                            <div className="text-[12px] text-red-700">{res.error}</div>
                          ) : (
                            <>
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div className="text-[11px] text-slate-600">
                                  Tier <strong>{res.tier}</strong> · Relevant:{" "}
                                  <strong>{res.relevant_tables?.join(", ")}</strong> · Distractors:{" "}
                                  <strong>{res.distractors?.length ?? 0}</strong>
                                </div>
                                {res.comparison && (
                                  <span
                                    className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                                      res.comparison.execution_correct
                                        ? "bg-emerald-50 text-emerald-700"
                                        : "bg-red-50 text-red-700"
                                    }`}
                                  >
                                    {res.comparison.execution_correct ? (
                                      <CheckCircle2 size={12} />
                                    ) : (
                                      <XCircle size={12} />
                                    )}
                                    {res.comparison.execution_correct ? "Execution Match" : "Mismatch"} (
                                    {res.comparison.match_detail})
                                  </span>
                                )}
                              </div>

                              <div className="grid gap-3 md:grid-cols-2">
                                <div>
                                  <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                                    Generated SQL
                                  </div>
                                  <pre className="whitespace-pre-wrap rounded-md bg-slate-950 p-3 font-mono text-[11px] text-slate-100">
                                    {res.sql || "(empty)"}
                                  </pre>
                                </div>
                                <div>
                                  <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                                    Reference SQL (Gold)
                                  </div>
                                  <pre className="whitespace-pre-wrap rounded-md bg-slate-900 p-3 font-mono text-[11px] text-emerald-200">
                                    {res.reference_sql || sample.sql}
                                  </pre>
                                </div>
                              </div>

                              <div className="text-[11px] text-slate-600">
                                Verifier: {res.verifier.valid ? "Valid" : res.verifier.issues.join(" · ")}
                              </div>

                              <div className="grid gap-3 md:grid-cols-2">
                                <ExecutionTable title="Predicted Output" execution={res.verifier.execution} />
                                <ExecutionTable
                                  title="Expected Output (Reference SQL)"
                                  execution={res.comparison?.reference_execution}
                                />
                              </div>
                            </>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
