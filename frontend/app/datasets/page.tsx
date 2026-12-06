"use client";

import { useEffect, useState } from "react";
import { apiGet, apiPost } from "@/lib/api";
import { Database, Download } from "lucide-react";

export default function DatasetsPage() {
  const [status, setStatus] = useState<any>(null);
  const [samples, setSamples] = useState<any>(null);
  const [downloading, setDownloading] = useState("");
  const [birdResult, setBirdResult] = useState<any>(null);

  useEffect(() => {
    apiGet<any>("/api/datasets/bird/status").then(setStatus).catch(() => setStatus({ available: false }));
  }, []);

  async function loadSamples() {
    try {
      setSamples(await apiGet<any>("/api/datasets/bird/samples?limit=10&split=dev"));
    } catch (error: any) {
      setSamples({ error: error.message });
    }
  }

  async function runBirdSample(sample: any) {
    setBirdResult(null);
    try {
      setBirdResult(await apiPost<any>("/api/datasets/bird/inference", {
        db_id: sample.db_id,
        question: sample.question,
      }));
    } catch (error: any) {
      setBirdResult({ error: error.message });
    }
  }

  async function downloadBird(kind: "split" | "archive", value: string) {
    setDownloading(value);
    try {
      const result = await apiPost<any>("/api/datasets/bird/download", kind === "split" ? { split: value } : { archive: value });
      setStatus(result.status);
    } catch (error: any) {
      setStatus((current: any) => ({ ...current, error: error.message }));
    } finally {
      setDownloading("");
    }
  }

  return (
    <div className="mx-auto max-w-[1280px] px-6 py-8 lg:px-8">
      <div className="mb-6">
        <div className="text-[12px] font-medium uppercase tracking-[0.12em] text-slate-500">Sources</div>
        <h1 className="mt-2 text-[26px] font-semibold tracking-tight">Datasets</h1>
      </div>

      <section className="rounded-xl border border-slate-200 bg-white">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <div className="flex items-center gap-3">
            <div className="grid h-9 w-9 place-items-center rounded-lg bg-slate-100 text-slate-600"><Database size={16} /></div>
            <div><div className="text-[13px] font-semibold">BIRD Benchmark</div><div className="mt-1 text-[11px] text-slate-500">Text-to-SQL training and held-out evaluation source</div></div>
          </div>
          <span className={`rounded-full px-2.5 py-1 text-[11px] font-medium ${status?.available ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"}`}>
            {status?.available ? "Prepared" : "Not prepared"}
          </span>
        </div>
        <div className="p-5">
          {!status?.available ? (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
              <div className="text-[12px] font-semibold text-slate-800">Download online BIRD resources</div>
              <div className="mt-3 text-[11px] leading-5 text-slate-500">Metadata and SQLite databases are downloaded from the official BIRD Hugging Face and OSS sources.</div>
              <div className="mt-4 flex flex-wrap gap-2">
                <button onClick={() => downloadBird("split", "mini_dev_sqlite")} disabled={!!downloading} className="h-9 rounded-md border border-slate-200 bg-white px-3 text-[11px] font-semibold text-slate-700 disabled:opacity-50">
                  {downloading === "mini_dev_sqlite" ? "Downloading…" : "Mini-Dev SQLite metadata"}
                </button>
                <button onClick={() => downloadBird("archive", "mini_dev")} disabled={!!downloading} className="h-9 rounded-md border border-slate-200 bg-white px-3 text-[11px] font-semibold text-slate-700 disabled:opacity-50">
                  {downloading === "mini_dev" ? "Downloading…" : "Mini-Dev databases"}
                </button>
                <button onClick={() => downloadBird("split", "train_filtered")} disabled={!!downloading} className="h-9 rounded-md border border-slate-200 bg-white px-3 text-[11px] font-semibold text-slate-700 disabled:opacity-50">
                  {downloading === "train_filtered" ? "Downloading…" : "Filtered training metadata"}
                </button>
              </div>
              {status?.error && <div className="mt-3 text-[11px] text-red-700">{status.error}</div>}
            </div>
          ) : (
            <button onClick={loadSamples} className="flex h-9 items-center gap-2 rounded-md border border-slate-200 px-3 text-[12px] font-semibold text-slate-700"><Download size={14} /> Load dev samples</button>
          )}
          {samples && (
            <div className="mt-5 divide-y divide-slate-100 border-t border-slate-100">
              {samples.error ? <div className="py-4 text-[12px] text-red-700">{samples.error}</div> : samples.samples.map((sample: any, index: number) => (
                <div key={index} className="py-4">
                  <div className="text-[11px] font-medium text-slate-400">{sample.db_id}</div>
                  <div className="mt-1 text-[13px] text-slate-800">{sample.question}</div>
                  <pre className="mt-3 overflow-auto rounded-md bg-slate-950 p-3 text-[11px] text-slate-300">{sample.sql}</pre>
                  <button onClick={() => runBirdSample(sample)} className="mt-3 h-8 rounded-md border border-slate-200 px-3 text-[11px] font-semibold text-slate-700">Run baseline on sample</button>
                </div>
              ))}
            </div>
          )}
          {birdResult && (
            <div className="mt-5 rounded-lg border border-slate-200 bg-slate-50 p-4">
              {birdResult.error ? (
                <div className="text-[12px] text-red-700">{birdResult.error}</div>
              ) : (
                <>
                  <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Generated SQL</div>
                  <pre className="mt-2 whitespace-pre-wrap rounded-md bg-slate-950 p-3 text-[11px] text-slate-200">{birdResult.sql}</pre>
                  <div className="mt-3 text-[11px] text-slate-600">Verifier: {birdResult.verifier.valid ? "Valid" : birdResult.verifier.issues.join(" · ")}</div>
                </>
              )}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
