"use client";

import { useEffect, useState } from "react";
import { apiGet, apiPost } from "@/lib/api";
import { Play, RotateCcw } from "lucide-react";

export default function PlaygroundPage() {
  const [question, setQuestion] = useState("How many units of each product were ordered?");
  const [tier, setTier] = useState("T0");
  const [schema, setSchema] = useState<any>(null);
  const [result, setResult] = useState<any>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    apiGet<any>("/api/database/schema").then(setSchema).catch(() => null);
  }, []);

  async function run() {
    setLoading(true);
    setResult(null);
    try {
      setResult(await apiPost<any>("/api/generate", { question, tier }));
    } catch (error: any) {
      setResult({ error: error.message });
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-[1280px] px-6 py-8 lg:px-8">
      <div className="mb-6 flex items-end justify-between">
        <div>
          <div className="text-[12px] font-medium uppercase tracking-[0.12em] text-slate-500">Inference</div>
          <h1 className="mt-2 text-[26px] font-semibold tracking-tight">SQL Playground</h1>
        </div>
        <button onClick={() => { setQuestion(""); setResult(null); }} className="flex h-9 items-center gap-2 rounded-md border border-slate-200 bg-white px-3 text-[12px] font-medium text-slate-600">
          <RotateCcw size={14} /> Reset
        </button>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_420px]">
        <div className="space-y-4">
          <section className="rounded-xl border border-slate-200 bg-white p-5">
            <label className="text-[12px] font-semibold text-slate-700">Natural-language question</label>
            <textarea value={question} onChange={(event) => setQuestion(event.target.value)} className="mt-3 min-h-28 w-full resize-none rounded-lg border border-slate-200 px-4 py-3 text-[13px] outline-none focus:border-slate-400" />
            <div className="mt-4 flex items-center justify-between">
              <select value={tier} onChange={(event) => setTier(event.target.value)} className="h-9 rounded-md border border-slate-200 bg-white px-3 text-[12px]">
                <option>T0 — Clean</option>
                <option>T1 — Moderate noise</option>
                <option>T2 — High noise</option>
                <option>T3 — Missing schema</option>
              </select>
              <button onClick={run} disabled={loading || !question.trim()} className="flex h-9 items-center gap-2 rounded-md bg-slate-950 px-4 text-[12px] font-semibold text-white disabled:opacity-50">
                <Play size={14} fill="currentColor" /> {loading ? "Running…" : "Run inference"}
              </button>
            </div>
          </section>

          {result && (
            <section className="rounded-xl border border-slate-200 bg-white">
              <div className="border-b border-slate-200 px-5 py-3 text-[12px] font-semibold">Generated result</div>
              {result.error ? (
                <div className="p-5 text-[13px] text-red-700">{result.error}</div>
              ) : (
                <div className="space-y-5 p-5">
                  <div>
                    <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">Schema link</div>
                    <pre className="whitespace-pre-wrap rounded-lg bg-slate-950 p-4 text-[12px] text-slate-200">{result.schema_link || "No schema link parsed"}</pre>
                  </div>
                  <div>
                    <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">SQL</div>
                    <pre className="whitespace-pre-wrap rounded-lg bg-slate-950 p-4 text-[12px] text-slate-200">{result.sql || "No valid SQL statement could be extracted."}</pre>
                  </div>
                  {result.format_error && (
                    <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-[12px] text-amber-800">
                      Output format issue: {result.format_error}
                    </div>
                  )}
                  {result.format_error && (
                    <details className="rounded-lg border border-slate-200 p-3">
                      <summary className="cursor-pointer text-[11px] font-semibold text-slate-600">View raw model response</summary>
                      <pre className="mt-3 whitespace-pre-wrap text-[11px] text-slate-600">{result.raw_response}</pre>
                    </details>
                  )}
                  <div className="grid grid-cols-2 gap-3">
                    <div className="rounded-lg border border-slate-200 p-3">
                      <div className="text-[11px] text-slate-500">Verifier</div>
                      <div className={`mt-1 text-[13px] font-semibold ${result.verifier.valid ? "text-emerald-700" : "text-amber-700"}`}>{result.verifier.valid ? "Valid" : "Issues found"}</div>
                    </div>
                    <div className="rounded-lg border border-slate-200 p-3">
                      <div className="text-[11px] text-slate-500">Result rows</div>
                      <div className="mt-1 text-[13px] font-semibold">{result.verifier.execution?.rows?.length ?? 0}</div>
                    </div>
                  </div>
                  {result.verifier.issues?.length > 0 && (
                    <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-[12px] text-amber-800">{result.verifier.issues.join(" · ")}</div>
                  )}
                </div>
              )}
            </section>
          )}
        </div>

        <aside className="rounded-xl border border-slate-200 bg-white">
          <div className="border-b border-slate-200 px-5 py-4 text-[13px] font-semibold">Database schema</div>
          <div className="max-h-[620px] space-y-2 overflow-auto p-4">
            {schema?.tables?.map((table: any) => (
              <details key={table.name} className="rounded-lg border border-slate-200" open>
                <summary className="cursor-pointer px-3 py-2 text-[12px] font-semibold text-slate-800">{table.name}</summary>
                <div className="border-t border-slate-100 px-3 py-2">
                  {table.columns.map((column: any) => (
                    <div key={column.name} className="flex justify-between py-1 text-[11px]"><span className="font-mono text-slate-700">{column.name}</span><span className="text-slate-400">{column.type}</span></div>
                  ))}
                </div>
              </details>
            ))}
          </div>
        </aside>
      </div>
    </div>
  );
}
