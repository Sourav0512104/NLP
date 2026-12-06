"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  Database,
  FlaskConical,
  FolderOpen,
  LayoutDashboard,
  Scale,
  TerminalSquare,
} from "lucide-react";
import { apiGet, type HealthStatus } from "@/lib/api";

const navigation = [
  { name: "Overview", href: "/", icon: LayoutDashboard },
  { name: "SQL Playground", href: "/playground", icon: TerminalSquare },
  { name: "Databases", href: "/databases", icon: Database },
  { name: "Datasets", href: "/datasets", icon: FolderOpen },
  { name: "Baseline Evaluation", href: "/baseline", icon: FlaskConical },
  { name: "Model Comparison", href: "/comparison", icon: Scale },
];

export function Sidebar() {
  const pathname = usePathname();
  const [health, setHealth] = useState<HealthStatus | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const data = await apiGet<HealthStatus>("/api/health");
        if (active) setHealth(data);
      } catch {
        if (active) setHealth(null);
      }
    }
    void load();
    const timer = window.setInterval(() => void load(), 15000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  const modelReady = Boolean(health?.baseline_model?.available);
  const backendReady = Boolean(health);

  return (
    <aside className="fixed inset-y-0 left-0 z-40 hidden w-[248px] border-r border-slate-200 bg-[#f8fafc] lg:block">
      <div className="flex h-16 items-center border-b border-slate-200 px-6">
        <div className="flex items-center gap-3">
          <div className="grid h-9 w-9 place-items-center rounded-lg bg-slate-950 text-sm font-semibold text-white">RS</div>
          <div>
            <div className="text-[13px] font-semibold tracking-tight text-slate-950">RobustSQL</div>
            <div className="text-[11px] text-slate-500">Evaluation Console</div>
          </div>
        </div>
      </div>
      <nav className="space-y-1 px-3 py-5">
        {navigation.map((item) => {
          const active = pathname === item.href;
          const Icon = item.icon;
          return (
            <Link
              key={item.name}
              href={item.href}
              className={`flex h-10 items-center gap-3 rounded-md px-3 text-[13px] font-medium transition ${
                active
                  ? "bg-white text-slate-950 shadow-sm ring-1 ring-slate-200"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-950"
              }`}
            >
              <Icon size={17} strokeWidth={1.8} />
              {item.name}
            </Link>
          );
        })}
      </nav>
      <div className="absolute bottom-0 w-full border-t border-slate-200 p-4">
        <div className="rounded-lg border border-slate-200 bg-white p-3">
          <div className="flex items-center gap-2 text-[12px] font-medium text-slate-700">
            <Activity size={14} className={modelReady ? "text-emerald-600" : backendReady ? "text-amber-600" : "text-red-600"} />
            System status
          </div>
          <div className="mt-2 text-[11px] text-slate-500">
            {modelReady
              ? `Ollama ready (${health?.baseline_model_id})`
              : backendReady
                ? "Backend ready · Ollama offline"
                : "Backend unreachable"}
          </div>
        </div>
      </div>
    </aside>
  );
}
