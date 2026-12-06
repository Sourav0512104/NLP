export default function ComparisonPage() {
  return (
    <div className="mx-auto max-w-[1280px] px-6 py-8 lg:px-8">
      <div className="mb-6">
        <div className="text-[12px] font-medium uppercase tracking-[0.12em] text-slate-500">Before / after</div>
        <h1 className="mt-2 text-[26px] font-semibold tracking-tight">Model Comparison</h1>
      </div>
      <div className="rounded-xl border border-slate-200 bg-white p-12 text-center">
        <div className="text-[13px] font-semibold text-slate-800">Fine-tuned model not yet registered</div>
        <div className="mx-auto mt-2 max-w-lg text-[12px] leading-5 text-slate-500">
          Person two should complete QLoRA training, merge and quantize the adapter, then expose the GGUF model through the local inference server before running this comparison.
        </div>
      </div>
    </div>
  );
}
